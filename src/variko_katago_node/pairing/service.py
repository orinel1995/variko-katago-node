"""Persistent binding supervision around a single device execution owner."""

import asyncio
import subprocess
import time

from variko_katago_node.config import ConfigError
from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import PairingError, validate_connection
from variko_katago_node.pairing.ownership import ExecutionLease
from variko_katago_node.pairing.runtime import DeviceRuntime


class BindingService:
    def __init__(
        self,
        store,
        engine,
        resources,
        *,
        client=None,
        ssl_context=None,
        tunnels=None,
        diagnostics=None,
    ):
        self.store, self.client = store, client or PairingClient(store)
        self.diagnostics = diagnostics
        self.runtime = DeviceRuntime(
            engine,
            resources,
            ssl_context=ssl_context,
            node_id=store.read()["device_id"],
            diagnostics=diagnostics,
        )
        self.tunnels = tunnels
        self.stop = asyncio.Event()
        self.task = None
        self.pollers = {}
        self.completed = set()
        self.stages = {}
        self.retry_after = {}
        self.retry_delay = {}
        self.notification_retries = {}
        self.denying = set()
        self.lease = ExecutionLease(store.directory)

    async def __aenter__(self):
        self.lease.__enter__()
        started = False
        runtime_started = False
        try:
            if self.diagnostics:
                self.diagnostics.start("bindings")
                started = True
                self.diagnostics.record("engine", "engine_starting", "started")
            await self.runtime.__aenter__()
            runtime_started = True
            if self.diagnostics:
                self.diagnostics.record("engine", "engine_ready", "observed")
            self.task = asyncio.create_task(self._sync())
            return self
        except BaseException:
            try:
                if runtime_started:
                    await self.runtime.__aexit__(None, None, None)
                if self.diagnostics and started:
                    self.diagnostics.record(
                        "engine", "engine_failed", "failed", code="engine_startup_failed"
                    )
                    self.diagnostics.close()
            finally:
                self.lease.__exit__()
            raise

    async def __aexit__(self, *exc):
        runtime_closed = False
        try:
            self.stop.set()
            if self.task:
                self.task.cancel()
                await asyncio.gather(self.task, return_exceptions=True)
            for task in self.pollers.values():
                task.cancel()
            await asyncio.gather(*self.pollers.values(), return_exceptions=True)
        finally:
            try:
                await self.runtime.__aexit__(*exc)
                runtime_closed = True
            finally:
                try:
                    if self.tunnels:
                        await self.tunnels.close()
                finally:
                    try:
                        if self.diagnostics:
                            self.diagnostics.record(
                                "engine",
                                "engine_stopped" if runtime_closed else "engine_failed",
                                "stopped" if runtime_closed else "failed",
                                **({} if runtime_closed else {"code": "engine_lost"}),
                            )
                            self.diagnostics.close()
                    finally:
                        self.lease.__exit__()

    def observer(self, local_id):
        def observe(session, attempt, kind, data):
            if (
                kind == "terminated"
                and data.get("reason") == "completed"
                and any(count > 0 for count in data.get("observed", {}).get("visits", {}).values())
            ):
                if len(self.completed) >= 1024:
                    self.completed.clear()
                self.completed.add((local_id, session, attempt.request_id, attempt.attempt_id))

        return observe

    async def _sync(self):
        while not self.stop.is_set():
            bindings = self.store.bindings()
            for local_id, binding in bindings.items():
                if self.diagnostics:
                    self.diagnostics.select(binding["number"], binding["status"])
                if local_id in self.denying:
                    continue
                if binding["status"] in {"revoked", "authorization_denied"}:
                    await self.runtime.remove(local_id)
                    task = self.pollers.pop(local_id, None)
                    if task:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                    if self.tunnels:
                        await self.tunnels.release(local_id)
                    continue
                if (
                    binding["connection"]["transport"] == "ssh"
                    and self.tunnels
                    and local_id in self.runtime.entries
                    and not self.tunnels.is_alive(local_id)
                ):
                    await self.runtime.remove(local_id)
                    poller = self.pollers.pop(local_id, None)
                    if poller:
                        poller.cancel()
                        await asyncio.gather(poller, return_exceptions=True)
                    await self.tunnels.release(local_id)
                if self.runtime.denied(local_id):
                    await self._deny(local_id)
                    continue
                if local_id not in self.runtime.entries:
                    connection = binding["connection"]
                    validate_connection(connection, binding["site"], dev_local=self.store.dev_local)
                    if connection["transport"] == "ssh":
                        if time.monotonic() < self.retry_after.get(local_id, 0):
                            continue
                        if not self.tunnels:
                            self.stages[local_id] = "ssh_runtime_pending"
                            continue
                        try:
                            endpoint = await self.tunnels.acquire(local_id, connection)
                        except (
                            PairingError,
                            ConfigError,
                            OSError,
                            subprocess.SubprocessError,
                        ) as exc:
                            self.stages[local_id] = (
                                exc.code if isinstance(exc, PairingError) else "ssh_runtime_pending"
                            )
                            if self.diagnostics:
                                self.diagnostics.record(
                                    "ssh",
                                    "ssh_connection_failed",
                                    "failed",
                                    number=binding["number"],
                                    code=exc.code
                                    if isinstance(exc, PairingError)
                                    else "ssh_connection_unknown",
                                )
                            delay = min(10, self.retry_delay.get(local_id, 0.25) * 2)
                            self.retry_delay[local_id] = delay
                            self.retry_after[local_id] = time.monotonic() + delay
                            continue
                    else:
                        endpoint = connection["endpoint"]
                    if local_id in self.denying:
                        if self.tunnels and connection["transport"] == "ssh":
                            await self.tunnels.release(local_id)
                        continue
                    await self.runtime.add(
                        local_id,
                        endpoint,
                        binding["compute_token"],
                        observer=self.observer(local_id),
                        number=binding["number"],
                        guard=lambda identity=local_id: (
                            self.store.bindings()[identity]["status"]
                            not in {"revoked", "authorization_denied"}
                        ),
                    )
                    await asyncio.to_thread(self.store.set_status, local_id, "connecting")
                    self.stages[local_id] = "coordinator_connecting"
                    self.pollers[local_id] = asyncio.create_task(self._poll(local_id))
            if self.diagnostics:
                self.diagnostics.heartbeat()
            await asyncio.sleep(0.05)

    async def _deny(self, local_id):
        if local_id in self.denying:
            return
        self.denying.add(local_id)
        try:
            # Detach before publishing a retryable denial. Keep the supervisor from
            # recreating the connection while targeted cleanup is still running.
            await self.runtime.remove(local_id)
            task = self.pollers.get(local_id)
            if task and task is not asyncio.current_task():
                self.pollers.pop(local_id, None)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            if self.tunnels:
                await self.tunnels.release(local_id)
            self.stages.pop(local_id, None)
            await asyncio.to_thread(self.store.set_status, local_id, "authorization_denied")
        finally:
            self.denying.discard(local_id)

    async def _poll(self, local_id):
        delay = 0.1
        while not self.stop.is_set():
            row = self.store.bindings()[local_id]
            if row["status"] in {"revoked", "authorization_denied"}:
                return
            try:
                response = await self.client.status(row)
                if response["state"] == "revoked":
                    await asyncio.to_thread(self.store.revoke, row["number"])
                    return
                proof = response["verification"]
                if proof["state"] == "failed":
                    self.stages[local_id] = "verification_failed"
                    if self.diagnostics:
                        self.diagnostics.record(
                            "verification", "site_failed", "observed", number=row["number"]
                        )
                    await asyncio.to_thread(self.store.set_status, local_id, "verification_failed")
                    # Failure is a check outcome, not revoked authority. A later
                    # site-issued attempt can supply a fresh current-session receipt.
                    await asyncio.sleep(2)
                    continue
                entry = self.runtime.entries.get(local_id)
                current = entry[0].current if entry else None
                key = (
                    local_id,
                    proof.get("session"),
                    proof.get("request_id"),
                    proof.get("attempt_id"),
                )
                if (
                    proof["state"] == "verified"
                    and key in self.completed
                    and current
                    and current.id == proof.get("session")
                    and current.negotiated
                ):
                    await asyncio.to_thread(self.store.set_status, local_id, "verified")
                    self.stages[local_id] = "verified"
                    if self.diagnostics:
                        self.diagnostics.record(
                            "verification", "site_verified", "observed", number=row["number"]
                        )
                else:
                    self.stages[local_id] = "verification_pending"
                    if self.diagnostics:
                        self.diagnostics.record(
                            "verification", "site_pending", "pending", number=row["number"]
                        )
                    await asyncio.to_thread(
                        self.store.set_status,
                        local_id,
                        "verification_pending" if current else "disconnected",
                    )
                delay = 2
            except PairingError as exc:
                if exc.code == "unauthorized":
                    await self._deny(local_id)
                    return
                self.stages[local_id] = (
                    "verification_api_pending"
                    if exc.code == "api_not_available"
                    else "site_temporarily_unavailable"
                )
                if self.diagnostics:
                    self.diagnostics.record(
                        "verification",
                        "verification_api_unavailable",
                        "failed",
                        number=row["number"],
                        code=exc.code
                        if exc.code in {"api_not_available"}
                        else "site_temporarily_unavailable",
                    )
                delay = min(30, delay * 2)
            await asyncio.sleep(delay)

    async def verify(self, local_id, *, seconds=20):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            row = self.store.bindings()[local_id]
            if row["status"] in {"revoked", "authorization_denied"}:
                return {"stage": row["status"]}
            stage = self.stages.get(local_id, "coordinator_connecting")
            if stage in {"verified", "verification_failed"}:
                return {"stage": stage}
            if self.task and self.task.done():
                raise PairingError("binding_supervisor_failed") from self.task.exception()
            await asyncio.sleep(0.05)
        return {"stage": self.stages.get(local_id, "coordinator_connecting")}

    async def notify_revocations(self):
        for binding in self.store.bindings().values():
            next_try, delay = self.notification_retries.get(binding["local_id"], (0, 1))
            if binding.get("notify_revoke") and time.monotonic() >= next_try:
                try:
                    await self.client.notify_revoke(binding)
                except PairingError:
                    delay = min(30, delay * 2)
                    self.notification_retries[binding["local_id"]] = (
                        time.monotonic() + delay,
                        delay,
                    )
