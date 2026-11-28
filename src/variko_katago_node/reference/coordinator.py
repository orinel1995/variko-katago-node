"""Loopback reference peer; synthetic identities, no application rules or persistence."""

import asyncio
import hmac
from http import HTTPStatus

from websockets.asyncio.server import serve
from websockets.exceptions import ConnectionClosed

from variko_katago_node.protocol import MAX_MESSAGE_BYTES, ProtocolError, decode, encode, envelope

SYNTHETIC_TOKEN = "synthetic-local-conformance-only"


class Node:
    def __init__(self, socket, hello):
        self.socket, self.hello = socket, hello
        self.session = hello["session"]
        self.messages = []
        self.condition = asyncio.Condition()

    async def send(self, kind, **data):
        await self.socket.send(encode(envelope(kind, self.session, **data)))

    async def wait(self, kind, attempt=None, timeout=5):
        async with asyncio.timeout(timeout):
            async with self.condition:
                while True:
                    for index, message in enumerate(self.messages):
                        if (
                            message["type"] == kind
                            or isinstance(kind, tuple)
                            and message["type"] in kind
                        ) and (attempt is None or message.get("attempt_id") == attempt):
                            return self.messages.pop(index)
                    await self.condition.wait()

    async def assign(self, identity, *, lease=30, query=None, budget=None, required_outputs=()):
        await self.send(
            "assign",
            request_id=identity,
            attempt_id=identity,
            lease_seconds=lease,
            query=query
            or {
                "moves": [],
                "rules": "chinese",
                "komi": 7.5,
                "boardXSize": 9,
                "boardYSize": 9,
                "reportDuringSearchEvery": 0.05,
            },
            budget=budget or {"maxVisits": 100, "maxTime": 2},
            required_outputs=list(required_outputs),
        )

    async def cancel(self, identity):
        await self.send("cancel", request_id=identity, attempt_id=identity)

    async def renew(self, identity, *, seq, lease=30):
        await self.send(
            "renew", request_id=identity, attempt_id=identity, seq=seq, lease_seconds=lease
        )


class Coordinator:
    def __init__(
        self,
        *,
        host="127.0.0.1",
        port=0,
        token=SYNTHETIC_TOKEN,
        heartbeat=10,
        lease=30,
        ssl_context=None,
        authorize=None,
        on_node=None,
    ):
        if host not in {"127.0.0.1", "::1", "localhost"}:
            raise ValueError("reference_requires_loopback")
        self.host, self.port, self.token, self.heartbeat, self.lease = (
            host,
            port,
            token,
            heartbeat,
            lease,
        )
        self.nodes = asyncio.Queue(maxsize=16)
        self.server = None
        self.ssl_context, self.authorize, self.on_node = ssl_context, authorize, on_node

    async def __aenter__(self):
        self.server = await serve(
            self._handle,
            self.host,
            self.port,
            process_request=self._auth,
            max_size=MAX_MESSAGE_BYTES,
            max_queue=8,
            compression=None,
            close_timeout=1,
            ssl=self.ssl_context,
        )
        self.port = self.server.sockets[0].getsockname()[1]
        return self

    async def __aexit__(self, *exc):
        self.server.close()
        await self.server.wait_closed()

    @property
    def url(self):
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{'wss' if self.ssl_context else 'ws'}://{host}:{self.port}"

    async def _auth(self, connection, request):
        values = request.headers.get_all("Authorization")
        valid = len(values) == 1 and (
            self.authorize(values[0])
            if self.authorize
            else hmac.compare_digest(values[0], "Bearer " + self.token)
        )
        if not valid:
            return connection.respond(HTTPStatus.UNAUTHORIZED, "authentication_failed\n")

    async def _heartbeats(self, node):
        while True:
            await asyncio.sleep(self.heartbeat)
            await node.send("heartbeat", ready=True, active=0)

    async def _handle(self, socket):
        heartbeat = None
        try:
            hello = decode(await asyncio.wait_for(socket.recv(), 3))
            if hello["type"] != "hello":
                raise ProtocolError("hello_required")
            node = Node(socket, hello)
            await node.send("welcome", heartbeat_seconds=self.heartbeat, lease_seconds=self.lease)
            self.nodes.put_nowait(node)
            if self.on_node:
                self.on_node(node)
            heartbeat = asyncio.create_task(self._heartbeats(node))
            async for raw in socket:
                message = decode(raw)
                if message["session"] != node.session:
                    continue
                async with node.condition:
                    if len(node.messages) >= 2048:
                        raise ProtocolError("reference_consumer_slow")
                    node.messages.append(message)
                    node.condition.notify_all()
        except (ConnectionClosed, ProtocolError, TimeoutError, asyncio.QueueFull):
            await socket.close()
        finally:
            if heartbeat:
                heartbeat.cancel()
                await asyncio.gather(heartbeat, return_exceptions=True)

    async def next_node(self, timeout=5):
        return await asyncio.wait_for(self.nodes.get(), timeout)
