"""Synthetic site/reference. Browser approval is a separate harness action."""

import asyncio
import hashlib
import hmac
import json
import secrets
import ssl
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from variko_katago_node.pairing.client import PREFIX
from variko_katago_node.pairing.contract import MAX_BYTES, PairingError, message, validate
from variko_katago_node.reference.coordinator import Coordinator


class PairingReference:
    def __init__(self, ssl_context, *, ttl=120, dev_local=False, port=0):
        if ssl_context is None and not dev_local:
            raise PairingError("dev_local_required")
        self.dev_local = dev_local
        self.port = port
        self.ssl_context, self.ttl = ssl_context, ttl
        self.requests, self.bindings = {}, {}
        self.lock = threading.Lock()
        self.tasks = set()
        self.coordinator = Coordinator(
            ssl_context=ssl_context, authorize=self._authorized, on_node=self._node, heartbeat=0.1
        )

    async def __aenter__(self):
        await self.coordinator.__aenter__()
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                self.handle_request()

            def do_POST(self):
                self.handle_request()

            def do_DELETE(self):
                self.handle_request()

            def handle_request(self):
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 <= length <= MAX_BYTES:
                        raise PairingError("invalid_request")
                    data = json.loads(self.rfile.read(length)) if length else None
                    result = owner.route(
                        self.command, self.path, self.headers.get("Authorization", ""), data
                    )
                    status = 200
                except PairingError as exc:
                    status = {"unauthorized": 401, "not_found": 404, "conflict": 409}.get(
                        exc.code, 400
                    )
                    result = message(
                        "error",
                        code=exc.code
                        if exc.code in {"unauthorized", "not_found", "conflict"}
                        else "invalid_request",
                    )
                except (ValueError, KeyError, TypeError):
                    status, result = 400, message("error", code="invalid_request")
                raw = json.dumps(result).encode()
                try:
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                except (OSError, ssl.SSLError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        self.server.daemon_threads = True
        if self.ssl_context:
            self.server.socket = self.ssl_context.wrap_socket(self.server.socket, server_side=True)
        scheme = "https" if self.ssl_context else "http"
        self.url = scheme + "://127.0.0.1:" + str(self.server.server_port)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    async def __aexit__(self, *exc):
        await asyncio.to_thread(self.server.shutdown)
        self.server.server_close()
        self.thread.join(timeout=2)
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        await self.coordinator.__aexit__(*exc)

    def _request_view(self, row):
        if time.time() >= row["expires_at"] and row["state"] in {"pending", "approved"}:
            row["state"] = "expired"
            if "result" in row and not row.get("acknowledged"):
                self.bindings[row["result"]["binding_id"]]["revoked"] = True
        return message(
            "request",
            **{
                k: row[k]
                for k in [
                    "request_id",
                    "state",
                    "expires_at",
                    "interval",
                    "confirmation_url",
                    "code",
                ]
            },
        )

    def route(self, method, path, authorization, data):
        parts = path.removeprefix(PREFIX).strip("/").split("/")
        with self.lock:
            if path == PREFIX + "/requests" and method == "POST":
                validate(data, "create")
                rid = data["request_id"]
                if rid not in self.requests:
                    self.requests[rid] = {
                        **data,
                        "state": "pending",
                        "expires_at": time.time() + self.ttl,
                        "interval": 0.05,
                        "code": secrets.token_hex(4).upper(),
                        "confirmation_url": self.url + "/confirm/" + rid,
                    }
                row = self.requests[rid]
                if row["poll_secret_sha256"] != data["poll_secret_sha256"]:
                    raise PairingError("conflict")
                return self._request_view(row)
            if len(parts) >= 2 and parts[0] == "requests" and parts[1] in self.requests:
                row = self.requests[parts[1]]
                proof = hashlib.sha256(authorization.removeprefix("Bearer ").encode()).hexdigest()
                if not hmac.compare_digest(proof, row["poll_secret_sha256"]):
                    raise PairingError("unauthorized")
                view = self._request_view(row)
                if method == "DELETE":
                    row["state"] = "cancelled"
                    if "result" in row:
                        self.bindings[row["result"]["binding_id"]]["revoked"] = True
                    return self._request_view(row)
                if len(parts) == 3 and parts[2] == "result":
                    if view["state"] != "approved":
                        raise PairingError("conflict")
                    return row["result"]
                if len(parts) == 3 and parts[2] == "ack":
                    row["acknowledged"] = True
                    return message("ack", request_id=row["request_id"])
                return view
            if len(parts) == 2 and parts[0] == "bindings" and parts[1] in self.bindings:
                row = self.bindings[parts[1]]
                if not hmac.compare_digest(authorization, "Bearer " + row["binding_token"]):
                    raise PairingError("unauthorized")
                if method == "DELETE":
                    row["revoked"] = True
                return message(
                    "binding_state",
                    binding_id=parts[1],
                    state="revoked" if row["revoked"] else "active",
                    verification=row["verification"],
                )
        raise PairingError("not_found")

    def approve(self, rid):
        # Called by the simulated authenticated browser, not exposed to node HTTP clients.
        with self.lock:
            row = self.requests[rid]
            if self._request_view(row)["state"] != "pending":
                return
            bid = "binding_" + uuid.uuid4().hex
            result = message(
                "result",
                request_id=rid,
                binding_id=bid,
                created_at=time.time(),
                connection={"transport": "direct", "endpoint": self.coordinator.url},
                compute_token=secrets.token_urlsafe(32),
                binding_token=secrets.token_urlsafe(32),
                verification={
                    "state": "pending",
                    "request_id": "pairing-check",
                    "attempt_id": "pairing-check",
                },
            )
            row.update(state="approved", result=result)
            self.bindings[bid] = {**result, "revoked": False, "sockets": set()}

    def deny(self, rid):
        with self.lock:
            if self._request_view(self.requests[rid])["state"] == "pending":
                self.requests[rid]["state"] = "denied"

    def _authorized(self, authorization):
        return any(
            not b["revoked"] and hmac.compare_digest(authorization, "Bearer " + b["compute_token"])
            for b in self.bindings.values()
        )

    def _node(self, node):
        authorization = node.socket.request.headers.get("Authorization", "")
        binding = next(
            b for b in self.bindings.values() if "Bearer " + b["compute_token"] == authorization
        )
        binding["sockets"].add(node.socket)
        binding["node"] = node
        self.coordinator.nodes.get_nowait()
        task = asyncio.create_task(self._binding_connection(node, binding))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def _binding_connection(self, node, binding):
        try:
            await self._verify_node(node, binding)
            await node.socket.wait_closed()
        finally:
            binding["sockets"].discard(node.socket)

    async def _verify_node(self, node, binding):
        try:
            await node.assign(
                "pairing-check",
                budget={"maxVisits": 1, "maxTime": 5}
                if self.dev_local
                else {"maxVisits": 30, "maxTime": 1},
            )
            await node.wait("accepted", "pairing-check")
            result = await node.wait("result", "pairing-check")
            terminal = await node.wait("terminated", "pairing-check")
            if (
                terminal["reason"] == "completed"
                and result["data"].get("rootInfo", {}).get("visits", 0) > 0
            ):
                binding["verification"] = {
                    "state": "verified",
                    "session": node.session,
                    "request_id": "pairing-check",
                    "attempt_id": "pairing-check",
                    "evidence_id": uuid.uuid4().hex,
                }
        except (TimeoutError, OSError):
            binding["verification"] = {"state": "failed"}

    async def revoke(self, bid):
        self.bindings[bid]["revoked"] = True
        for socket in list(self.bindings[bid]["sockets"]):
            await socket.close(code=4003, reason="binding_revoked")
