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
    pool = Tunnels(tmp_path, key_path=key, spawn=spawn, readiness=lambda _p: True)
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
    pool = Tunnels(tmp_path, key_path=key, spawn=spawn, readiness=lambda _p: True)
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
        tmp_path, key_path=key, spawn=spawn, readiness=lambda _p: True, connect_timeout=0.05
    )
    await pool.acquire("healthy", TRANSPORT)
    pool.readiness = lambda _p: False
    with pytest.raises(PairingError, match="ssh_connection_failed"):
        await pool.acquire("unreachable", {**TRANSPORT, "remote_port": 8766})
    assert children[0].returncode is None
    assert children[1].returncode is not None
    assert set(pool.bindings) == {"healthy"}
