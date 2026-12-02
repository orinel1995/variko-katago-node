import asyncio
import hashlib
import json
from http import HTTPStatus

import pytest
from websockets.asyncio.server import serve

from variko_katago_node.agent import Agent, Backoff
from variko_katago_node.diagnostics import Diagnostics
from variko_katago_node.engine import Engine
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.resources import Policy, Resources


async def test_real_agent_reports_negotiated_phases_and_session_hash(fake_command):
    stop = asyncio.Event()
    events = []

    def emit(event):
        events.append(event)
        if event["phase"] == "availability_reported" and event["state"] == "observed":
            stop.set()

    diagnostics = Diagnostics(emit=emit)
    diagnostics.select(2, "paired")
    async with Coordinator() as peer:
        agent = Agent(
            Engine(fake_command), Resources(Policy()), diagnostics=diagnostics, binding_number=2
        )
        task = asyncio.create_task(agent.run(peer.url, peer.token, stop))
        try:
            node = await peer.next_node()
            await asyncio.wait_for(task, 4)
            phases = [event["phase"] for event in events]
            for phase in (
                "engine_starting",
                "engine_ready",
                "websocket_upgraded",
                "hello_sent",
                "welcome_received",
                "reconciliation_sent",
                "availability_reported",
            ):
                assert phase in phases
            ready = next(event for event in events if event["phase"] == "availability_reported")
            assert ready["session_fingerprint"] == hashlib.sha256(node.session.encode()).hexdigest()
            assert node.session not in json.dumps(events)
        finally:
            stop.set()
            await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize(
    "failure,expected",
    [
        ("403", "handshake_rejected"),
        ("close", "protocol_closed"),
        ("timeout", "negotiation_timeout"),
        ("invalid", "invalid_welcome"),
    ],
)
async def test_transport_boundaries_are_distinct_and_redacted(fake_command, failure, expected):
    stop = asyncio.Event()
    events = []

    def emit(event):
        events.append(event)
        if event["state"] == "failed":
            stop.set()

    diagnostics = Diagnostics(emit=emit)
    diagnostics.select(2, "paired")

    async def handshake(connection, _request):
        if failure == "403":
            return connection.respond(HTTPStatus.FORBIDDEN, "secret-http-body-marker")

    async def handler(socket):
        await socket.recv()
        if failure == "close":
            await socket.close(code=4403, reason="secret-close-marker")
        elif failure == "invalid":
            await socket.send('{"type":"welcome","secret":"secret-frame-marker"}')
        await socket.wait_closed()

    async with serve(handler, "127.0.0.1", 0, process_request=handshake) as peer:
        port = peer.sockets[0].getsockname()[1]
        agent = Agent(
            Engine(fake_command),
            Resources(Policy()),
            diagnostics=diagnostics,
            binding_number=2,
            negotiation_timeout=0.15,
        )
        await asyncio.wait_for(
            agent.run(f"ws://127.0.0.1:{port}/agent/v1", "private-token-marker", stop), 5
        )
    errors = [event for event in events if event["state"] == "failed"]
    assert any(event.get("code") == expected for event in errors)
    if failure == "403":
        assert errors[-1]["http_status"] == 403
    if failure == "close":
        assert errors[-1]["close_code"] == 4403
    assert not diagnostics.snapshot()["bindings"]["2"]["admission"]["ready"]
    assert "marker" not in json.dumps(diagnostics.snapshot())


async def test_reconnect_has_fresh_attempt_and_independent_session_fingerprint(fake_command):
    stop = asyncio.Event()
    events = []

    class DroppedFirst(Coordinator):
        count = 0

        async def _handle(self, socket):
            self.count += 1
            if self.count == 1:
                await socket.recv()
                await socket.close(code=4403)
            else:
                await super()._handle(socket)

    def emit(event):
        events.append(event)
        if event["phase"] == "availability_reported" and event["state"] == "observed":
            stop.set()

    diagnostics = Diagnostics(emit=emit)
    diagnostics.select(1, "paired")
    async with DroppedFirst() as peer:
        agent = Agent(
            Engine(fake_command), Resources(Policy()), diagnostics=diagnostics, binding_number=1
        )
        await asyncio.wait_for(
            agent.run(peer.url, peer.token, stop, backoff=Backoff(0.01, 0.02)), 5
        )
    starts = [event for event in events if event["phase"] == "connection_attempt"]
    hellos = [event for event in events if event["phase"] == "hello_sent"]
    assert len(starts) == len(hellos) == 2
    assert starts[0]["attempt_id"] != starts[1]["attempt_id"]
    assert hellos[0]["session_fingerprint"] != hellos[1]["session_fingerprint"]
    assert all("session_fingerprint" not in event for event in starts)


async def test_direct_coordinator_mode_reports_standalone_run_and_stopped_engine(
    tmp_path, fake_command, monkeypatch
):
    from types import SimpleNamespace

    from variko_katago_node import cli
    from variko_katago_node.diagnostics import connection_status

    async with Coordinator() as peer:
        config = SimpleNamespace(
            connection={"mode": "coordinator", "endpoint": peer.url},
            policy=Policy(),
            node_id="synthetic-direct-node",
            engine=SimpleNamespace(command=lambda: fake_command),
        )
        monkeypatch.setattr(cli, "verify_engine_files", lambda _config: None)
        # This test owns transport diagnostics; configured bundle qualification has
        # real artifact fixtures in test_model_bundle and must not consume this stub.
        monkeypatch.setattr(cli, "Engine", lambda command, **_kwargs: Engine(command))
        monkeypatch.setattr(cli, "credential", lambda _config: peer.token)
        monkeypatch.setattr(cli, "stop_signals", lambda _event: None)
        stop_requested = asyncio.Event()

        async def watch(_path, _agent, stop):
            await stop_requested.wait()
            stop.set()

        monkeypatch.setattr(cli, "watch_control", watch)
        config_path = tmp_path / "node.toml"
        task = asyncio.create_task(cli.run_agent(config, str(config_path)))
        try:
            node = await peer.next_node(timeout=5)
            await node.wait("availability")
            view = connection_status(tmp_path / "pairing")
            assert view["supervisor"]["mode"] == "coordinator"
            assert view["bindings"] == {}
            assert (
                view["standalone"]["transport"]["last_confirmed_phase"] == "availability_reported"
            )
        finally:
            stop_requested.set()
            await asyncio.wait_for(task, 5)
        stopped = connection_status(tmp_path / "pairing")
        assert stopped["supervisor"]["state"] == "stopped"
        assert stopped["engine"]["phase"] == "engine_stopped"
