import asyncio

import pytest

from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.tunnel import Tunnels, validate_transport

TRANSPORT = {
    "transport": "ssh",
    "host": "ssh.example.test",
    "port": 22,
    "user": "node",
    "remote_port": 8765,
    "host_key": "ssh-ed25519 " + "A" * 60,
}


async def test_tunnel_endpoint_negotiates_agent_path_with_real_websocket(tmp_path, fake_command):
    from variko_katago_node.agent import Agent, Backoff
    from variko_katago_node.engine import Engine
    from variko_katago_node.reference.coordinator import Coordinator
    from variko_katago_node.resources import Policy, Resources

    class RoutedCoordinator(Coordinator):
        async def _handle(self, socket):
            if socket.request.path != "/agent/v1":
                await socket.close(code=4403, reason="route_required")
                return
            await super()._handle(socket)

    relay = None
    forwarding = set()

    async with RoutedCoordinator() as peer:

        async def forward(reader, writer):
            forwarding.add(asyncio.current_task())
            remote_writer = None
            pumps = []
            try:
                remote_reader, remote_writer = await asyncio.open_connection("127.0.0.1", peer.port)

                async def pump(source, destination):
                    while data := await source.read(65536):
                        destination.write(data)
                        await destination.drain()

                pumps = [
                    asyncio.create_task(pump(reader, remote_writer)),
                    asyncio.create_task(pump(remote_reader, writer)),
                ]
                await asyncio.wait(pumps, return_when=asyncio.FIRST_COMPLETED)
            finally:
                for task in pumps:
                    task.cancel()
                await asyncio.gather(*pumps, return_exceptions=True)
                for stream in (writer, remote_writer):
                    if stream:
                        stream.close()
                        await stream.wait_closed()
                forwarding.discard(asyncio.current_task())

        async def spawn(args):
            nonlocal relay
            assert "StrictHostKeyChecking=yes" in args
            assert "HostKeyAlgorithms=ssh-ed25519" in args
            assert "IdentitiesOnly=yes" in args
            forward_spec = args[args.index("-L") + 1].split(":")
            assert forward_spec[0] == forward_spec[2] == "127.0.0.1"
            assert int(forward_spec[3]) == peer.port
            relay = await asyncio.start_server(forward, "127.0.0.1", int(forward_spec[1]))
            # Simulated SSH child plus real loopback TCP forwarding; no SSH server is required.
            return await asyncio.create_subprocess_exec(
                fake_command[0], "-c", "import time; time.sleep(60)"
            )

        key = tmp_path / "identity"
        key.write_text("synthetic-placeholder-only")
        pool = Tunnels(
            tmp_path,
            key_path=key,
            spawn=spawn,
            readiness=lambda _p: True,
            identity_check=lambda _path: None,
        )
        endpoint = await pool.acquire("two", {**TRANSPORT, "remote_port": peer.port})
        engine = Engine(fake_command)
        await engine.start()
        agent = Agent(engine, Resources(Policy()))
        stop = asyncio.Event()
        task = asyncio.create_task(
            agent.run(endpoint, peer.token, stop, backoff=Backoff(0.01, 0.05))
        )
        try:
            node = await peer.next_node(timeout=2)
            await node.wait("availability")
            assert node.hello["type"] == "hello"
            assert agent.current.negotiated
            assert node.socket.request.path == "/agent/v1"
        finally:
            stop.set()
            await asyncio.gather(task, return_exceptions=True)
            await pool.close()
            if relay:
                relay.close()
                await relay.wait_closed()
            for connection in list(forwarding):
                connection.cancel()
            await asyncio.gather(*forwarding, return_exceptions=True)


@pytest.fixture(autouse=True)
async def cleanup_tunnel_helpers(monkeypatch):
    pools = []
    original = Tunnels.__init__

    def initialize(self, *args, **kwargs):
        original(self, *args, **kwargs)
        pools.append(self)

    monkeypatch.setattr(Tunnels, "__init__", initialize)
    yield
    for pool in pools:
        await pool.close()


def test_no_request_controlled_shell_paths_or_host_identity_bypass():
    assert validate_transport(TRANSPORT) == TRANSPORT
    for changes in [
        {"host": "-oProxyCommand=bad"},
        {"host_key": ""},
        {"user": "../user"},
        {"private_key": "/other/path"},
    ]:
        with pytest.raises(PairingError):
            validate_transport({**TRANSPORT, **changes})


async def test_shared_owned_tunnel_refs_preserve_second_binding(tmp_path, fake_command):
    children = []

    async def spawn(args):
        assert "StrictHostKeyChecking=yes" in args
        assert "ExitOnForwardFailure=yes" in args
        assert "-N" in args and "-T" in args
        assert "127.0.0.1:" in args[args.index("-L") + 1]
        process = await asyncio.create_subprocess_exec(
            fake_command[0], "-c", "import time; time.sleep(60)"
        )
        children.append(process)
        return process

    key = tmp_path / "identity"
    key.write_text("synthetic-placeholder-only")
    pool = Tunnels(
        tmp_path,
        key_path=key,
        spawn=spawn,
        readiness=lambda _p: True,
        identity_check=lambda _path: None,
    )
    one = await pool.acquire("one", TRANSPORT)
    two = await pool.acquire("two", TRANSPORT)
    assert one == two and len(children) == 1
    assert (
        next(tmp_path.glob("*.known_hosts")).read_text().startswith("ssh.example.test ssh-ed25519 ")
    )
    await pool.release("one")
    assert children[0].returncode is None
    await pool.release("two")
    assert children[0].returncode is not None
    await pool.close()


async def test_dead_shared_tunnel_is_replaced_once(tmp_path, fake_command):
    children = []

    async def spawn(_args):
        p = await asyncio.create_subprocess_exec(
            fake_command[0], "-c", "import time; time.sleep(60)"
        )
        children.append(p)
        return p

    key = tmp_path / "identity"
    key.write_text("synthetic")
    pool = Tunnels(
        tmp_path,
        key_path=key,
        spawn=spawn,
        readiness=lambda _p: True,
        identity_check=lambda _path: None,
    )
    await pool.acquire("one", TRANSPORT)
    await pool.acquire("two", TRANSPORT)
    children[0].kill()
    await children[0].wait()
    await pool.release("one")
    await pool.acquire("one", TRANSPORT)
    await pool.acquire("two", TRANSPORT)
    assert len(children) == 2
    assert set(pool.bindings) == {"one", "two"}
    await pool.close()


async def test_unreachable_new_tunnel_cleans_only_its_child(tmp_path, fake_command):
    children = []

    async def spawn(_args):
        p = await asyncio.create_subprocess_exec(
            fake_command[0], "-c", "import time; time.sleep(60)"
        )
        children.append(p)
        return p

    key = tmp_path / "identity"
    key.write_text("synthetic")
    pool = Tunnels(
        tmp_path,
        key_path=key,
        spawn=spawn,
        readiness=lambda _p: True,
        connect_timeout=0.05,
        identity_check=lambda _path: None,
    )
    await pool.acquire("healthy", TRANSPORT)
    pool.readiness = lambda _p: False
    with pytest.raises(PairingError, match="ssh_connection_unknown"):
        await pool.acquire("unreachable", {**TRANSPORT, "remote_port": 8766})
    assert children[0].returncode is None
    assert children[1].returncode is not None
    assert set(pool.bindings) == {"healthy"}
