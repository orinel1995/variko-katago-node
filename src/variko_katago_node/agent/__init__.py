"""Outbound sessions, fenced attempts and a monotonic execution watchdog."""

import asyncio
import socket as network_socket
import ssl
import time
import uuid
from dataclasses import dataclass

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake, InvalidStatus

from variko_katago_node.engine import EngineError
from variko_katago_node.protocol import MAX_MESSAGE_BYTES, ProtocolError, decode, encode, envelope
from variko_katago_node.resources import AdmissionError


class AuthenticationError(RuntimeError):
    pass


class Backoff:
    def __init__(self, initial=0.25, maximum=10):
        self.initial, self.maximum, self.value = initial, maximum, initial

    def next(self):
        result = self.value
        self.value = min(self.maximum, self.value * 2)
        return result

    def reset(self):
        self.value = self.initial


@dataclass
class Attempt:
    request_id: str
    attempt_id: str
    permit: object
    handle: object
    expires: float
    renew_seq: int = 0
    seq: int = 0
    authoritative: bool = True
    reason: str | None = None


class Session:
    def __init__(self, owner, transport):
        self.owner = owner
        self.engine = owner.engine
        self.transport = transport
        self.id = uuid.uuid4().hex
        self.live = True
        self.negotiated = False
        self.attempts = {}
        self.seen = set()
        self.heartbeat = 10
        self.max_lease = 30
        self.last_rx = self.last_tx = owner.clock()
        self.created = owner.clock()
        self.send_lock = asyncio.Lock()

    @property
    def current(self):
        return self.live and self.owner.current is self and self.owner.engine is self.engine

    async def send(self, kind, **data):
        if not self.current:
            return False
        try:
            raw = encode(envelope(kind, self.id, **data))
            async with self.send_lock:
                if self.current:
                    await asyncio.wait_for(self.transport.send(raw), self.owner.send_timeout)
                    phase = {
                        "hello": "hello_sent",
                        "reconcile": "reconciliation_sent",
                        "availability": "availability_reported",
                    }.get(kind)
                    if phase:
                        self.owner.report(
                            phase,
                            "observed",
                            session=self.id,
                            **({"ready": data["ready"]} if kind == "availability" else {}),
                        )
                    return True
        except (ConnectionClosed, OSError, TimeoutError, ProtocolError):
            await self.lost()
        return False

    async def emit(self, attempt, kind, **data):
        if self.current:
            if self.owner.event_observer:
                self.owner.event_observer(self.id, attempt, kind, data)
            attempt.seq += 1
            await self.send(
                kind,
                request_id=attempt.request_id,
                attempt_id=attempt.attempt_id,
                seq=attempt.seq,
                **data,
            )

    async def availability(self):
        resources = self.owner.resources
        ready = self.negotiated and self.owner.engine.ready and not resources.paused
        await self.send(
            "availability",
            ready=bool(ready and resources.available),
            slots=resources.available if ready else 0,
        )

    async def receive(self, raw):
        if not self.current:
            return
        message = decode(raw)
        if message["session"] != self.id:
            return
        self.last_rx = self.owner.clock()
        kind = message["type"]
        if kind == "welcome":
            if self.negotiated:
                raise ProtocolError("repeated_welcome")
            self.negotiated = True
            self.owner.report("welcome_received", "observed", session=self.id)
            self.heartbeat = message["heartbeat_seconds"]
            self.max_lease = message["lease_seconds"]
            await self.send("reconcile", active=[])
            await self.availability()
            return
        if not self.negotiated:
            raise ProtocolError("welcome_required")
        if kind == "heartbeat":
            return
        if kind == "assign":
            await self.assign(message)
            return
        key = (message.get("request_id"), message.get("attempt_id"))
        attempt = self.attempts.get(key)
        if kind == "cancel":
            if attempt:
                attempt.authoritative = False
                attempt.reason = attempt.reason or "cancelled"
                await attempt.handle.cancel("cancelled")
                await self.send(
                    "cancelling", request_id=key[0], attempt_id=key[1], reason="cancelled"
                )
        elif kind == "renew":
            if (
                attempt
                and attempt.authoritative
                and attempt.handle.reason is None
                and message["seq"] > attempt.renew_seq
                and self.owner.clock() < attempt.expires
            ):
                attempt.renew_seq = message["seq"]
                attempt.expires = self.owner.clock() + min(message["lease_seconds"], self.max_lease)
        else:
            raise ProtocolError("unexpected_direction")

    async def assign(self, message):
        key = (message["request_id"], message["attempt_id"])
        if self.owner.admission_guard and not self.owner.admission_guard():
            await self.send(
                "rejected", request_id=key[0], attempt_id=key[1], reason="binding_revoked"
            )
            return
        if key in self.seen:
            return  # An accepted/rejected attempt cannot execute twice.
        if len(self.seen) >= 4096:
            await self.lost()  # Bound tombstones; next connection has a new generation.
            return
        self.seen.add(key)
        permit = None
        try:
            permit = self.owner.resources.admit(
                message["query"],
                message["budget"],
                required_outputs=message["required_outputs"],
                model=message.get("model"),
            )
            handle = await self.owner.resources.execute(self.owner.engine, permit)
        except (AdmissionError, EngineError) as exc:
            if permit:
                permit.release()
            await self.send("rejected", request_id=key[0], attempt_id=key[1], reason=str(exc))
            return
        attempt = Attempt(
            *key, permit, handle, self.owner.clock() + min(message["lease_seconds"], self.max_lease)
        )
        self.attempts[key] = attempt
        if not self.current:
            attempt.authoritative = False
            await handle.cancel("connection_lost")
        await self.send(
            "accepted",
            request_id=key[0],
            attempt_id=key[1],
            requested=permit.requested,
            accepted=permit.accepted,
        )
        task = asyncio.create_task(self.forward(attempt, message["required_outputs"]))
        self.owner.owned_tasks.add(task)
        task.add_done_callback(self.owner.owned_tasks.discard)
        await self.availability()

    async def forward(self, attempt, required):
        handle = attempt.handle
        try:
            while not handle.done.done() or not handle.events.empty():
                try:
                    event = await asyncio.wait_for(handle.events.get(), 0.02)
                except TimeoutError:
                    continue
                kind, data = event["kind"], event["data"]
                if kind in {"warning", "error"}:
                    await self.emit(attempt, kind, code=data["code"])
                elif attempt.authoritative and handle.reason is None:
                    if kind == "result" and not data.get("noResults"):
                        missing = [
                            name
                            for name in required
                            if name not in data
                            and name not in data.get("rootInfo", {})
                            and not (
                                data.get("moveInfos")
                                and all(name in move for move in data["moveInfos"])
                            )
                        ]
                        if missing:
                            handle.reason = "missing_required_output"
                            continue
                    await self.emit(attempt, kind, data=data)
            outcome = await handle.wait()
            # The Future's resource callback may still be queued on the event loop.
            attempt.permit.release()
            await self.emit(
                attempt,
                "terminated",
                reason=attempt.reason or handle.reason or outcome.reason,
                requested=attempt.permit.requested,
                accepted=attempt.permit.accepted,
                observed=outcome.observed,
            )
        finally:
            self.attempts.pop((attempt.request_id, attempt.attempt_id), None)
            await self.availability()

    async def lost(self):
        if not self.live:
            return
        self.live = False  # Fence before awaits or old reader callbacks.
        if self.owner.current is self:
            self.owner.current = None
        self.owner.report("session_lost", "stopped", session=self.id)
        for attempt in list(self.attempts.values()):
            attempt.authoritative = False
            attempt.reason = attempt.reason or "connection_lost"
            await attempt.handle.cancel("connection_lost")
        await self.transport.close()


class Agent:
    def __init__(
        self,
        engine,
        resources,
        *,
        node_id="local-node",
        clock=time.monotonic,
        send_timeout=2,
        manage_engine=True,
        ssl_context=None,
        event_observer=None,
        diagnostics=None,
        binding_number=1,
        negotiation_timeout=3,
    ):
        self.engine, self.resources = engine, resources
        engine.resources = resources
        self.node_id, self.clock, self.send_timeout = node_id, clock, send_timeout
        self.current = None
        self.owned_tasks = set()
        self.connections = 0
        self.last_error = None
        self.manage_engine, self.ssl_context, self.event_observer = (
            manage_engine,
            ssl_context,
            event_observer,
        )
        self.admission_guard = None
        self.diagnostics, self.binding_number = diagnostics, binding_number
        self.negotiation_timeout = negotiation_timeout

    def report(self, phase, state, **fields):
        if self.diagnostics:
            self.diagnostics.record("transport", phase, state, number=self.binding_number, **fields)

    def failure(self, code, **fields):
        self.last_error = code
        self.report("connection_failed", "failed", code=code, **fields)

    async def attach(self, transport):
        if self.engine.configuration:
            self.resources.bind_engine(self.engine)
        old = self.current
        session = self.current = Session(self, transport)
        if old:
            await old.lost()
        self.connections += 1
        await session.send(
            "hello",
            node_id=self.node_id,
            capabilities=self.resources.capabilities,
            engine=self.engine.identity,
        )
        return session

    async def tick(self):
        session = self.current
        if session is None:
            return
        if session.engine is not self.engine:
            await session.lost()
            return
        if self.admission_guard and not self.admission_guard():
            await session.lost()
            return
        now = self.clock()
        if not session.negotiated and now - session.created >= self.negotiation_timeout:
            self.failure("negotiation_timeout")
            await session.lost()
            return
        for attempt in list(session.attempts.values()):
            if now >= attempt.expires and attempt.authoritative:
                attempt.authoritative = False
                attempt.reason = attempt.reason or "lease_expired"
                await attempt.handle.cancel("lease_expired")
        if not self.engine.ready or now - session.last_rx >= session.heartbeat * 3:
            await session.lost()
        elif session.negotiated and now - session.last_tx >= session.heartbeat:
            session.last_tx = now
            await session.send(
                "heartbeat",
                ready=self.engine.ready and not self.resources.paused,
                active=self.resources.used,
            )
            await session.availability()

    async def _watch(self, stop):
        while not stop.is_set():
            await self.tick()
            await asyncio.sleep(0.02)
        if self.current:
            await self.current.lost()

    async def run(self, url, token, stop, *, backoff=None):
        retry = backoff or Backoff()
        watcher = asyncio.create_task(self._watch(stop))
        try:
            while not stop.is_set():
                try:
                    if not self.engine.ready:
                        if not self.manage_engine:
                            await asyncio.sleep(0.05)
                            continue
                        previous = self.engine
                        if previous.process:
                            await previous.close()
                            if self.current:
                                await self.current.lost()
                            self.engine = previous.replacement()
                        if self.diagnostics:
                            self.diagnostics.record("engine", "engine_starting", "started")
                        try:
                            await self.engine.start()
                        except EngineError:
                            if self.diagnostics:
                                self.diagnostics.record(
                                    "engine",
                                    "engine_failed",
                                    "failed",
                                    code="engine_startup_failed",
                                )
                            raise
                        if self.diagnostics:
                            self.diagnostics.record("engine", "engine_ready", "observed")
                    self.last_error = None
                    if self.diagnostics:
                        self.diagnostics.begin_attempt(self.binding_number)
                    self.report("websocket_handshake", "started")
                    async with connect(
                        url,
                        additional_headers={"Authorization": "Bearer " + token},
                        proxy=None,
                        max_size=MAX_MESSAGE_BYTES,
                        max_queue=8,
                        compression=None,
                        close_timeout=1,
                        open_timeout=3,
                        **(
                            {"ssl": self.ssl_context}
                            if self.ssl_context and url.startswith("wss:")
                            else {}
                        ),
                    ) as socket:
                        self.report("websocket_upgraded", "observed")
                        session = await self.attach(socket)
                        try:
                            async for raw in socket:
                                await session.receive(raw)
                                if session.negotiated:
                                    retry.reset()
                        finally:
                            await session.lost()
                except InvalidStatus as exc:
                    status = exc.response.status_code
                    self.failure(
                        "authentication_failed" if status == 401 else "handshake_rejected",
                        http_status=status,
                    )
                    if status == 401:
                        raise AuthenticationError(self.last_error) from None
                except ConnectionClosed as exc:
                    if self.last_error != "negotiation_timeout":
                        self.failure(
                            "protocol_closed", close_code=exc.rcvd.code if exc.rcvd else 1006
                        )
                except ProtocolError:
                    self.failure("invalid_frame" if session.negotiated else "invalid_welcome")
                except ssl.SSLCertVerificationError:
                    self.failure("tls_identity_failed")
                except network_socket.gaierror:
                    self.failure("resolution_failed")
                except ConnectionRefusedError:
                    self.failure("connection_refused")
                except TimeoutError:
                    self.failure("handshake_timeout")
                except EngineError:
                    self.last_error = "engine_startup_failed"
                except (
                    OSError,
                    InvalidHandshake,
                ):
                    self.failure("connection_lost")
                if not stop.is_set():
                    try:
                        await asyncio.wait_for(stop.wait(), retry.next())
                    except TimeoutError:
                        pass
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
            await self.close()
            self.report("terminal_cleanup", "stopped")

    async def close(self):
        if self.current:
            await self.current.lost()
        if self.manage_engine:
            await self.engine.close()
        await asyncio.gather(*list(self.owned_tasks), return_exceptions=True)
