"""Opt-in real OpenSSH + isolated sshd. No host/admin keys or production access."""

import asyncio
import json
import os
import re
import subprocess
from pathlib import Path

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed, InvalidHandshake

from variko_katago_node.agent import Agent, Backoff
from variko_katago_node.diagnostics import Diagnostics
from variko_katago_node.engine import Engine
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.ssh_identity import validate_key
from variko_katago_node.pairing.tunnel import Tunnels, ensure_key
from variko_katago_node.resources import Policy, Resources

pytestmark = pytest.mark.skipif(
    os.environ.get("KATAGO_RUN_REAL_SSH") != "1",
    reason="Opt in with KATAGO_RUN_REAL_SSH=1; requires local Docker Linux daemon",
)
TOKEN = "synthetic-local-conformance-only"


def docker(*args):
    result = subprocess.run(
        ["docker.exe" if os.name == "nt" else "docker", *args],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if result.returncode:
        raise RuntimeError(f"isolated_docker_failed:{args[0]}")
    return result.stdout.strip()


@pytest.fixture(scope="module")
def image():
    wheelhouse = Path("artifacts/ssh-wheelhouse").resolve()
    if not wheelhouse.is_dir():
        pytest.skip("Prepare Linux wheels with the documented opt-in wheel download")
    docker(
        "build",
        "--build-context",
        f"wheelhouse={wheelhouse}",
        "-f",
        "tests/ssh/Dockerfile",
        "-t",
        "variko-node-ssh-test:local",
        ".",
    )
    return "variko-node-ssh-test:local"


@pytest.mark.asyncio
async def test_real_ssh_tunnel_websocket_compute_negatives_and_cleanup(
    tmp_path, fake_command, image
):
    checkout = Path.cwd().resolve()
    status = json.loads(
        docker(
            "run",
            "--rm",
            "--entrypoint",
            "variko-katago-node",
            "--mount",
            f"type=bind,source={checkout},target=/workspace",
            "-w",
            "/workspace",
            image,
            "runtime-status",
        )
    )
    assert status["status"] == "match"
    assert len(status["installed_package_digest"]) == 64
    assert set(status["contracts"]) == {"compute", "pairing"}
    permissions = docker(
        "run",
        "--rm",
        "--entrypoint",
        "python",
        image,
        "-c",
        "import tempfile; from pathlib import Path; "
        "from variko_katago_node.pairing.ssh_identity import ensure_key,validate_key; "
        "from variko_katago_node.pairing.contract import PairingError; "
        "p,_=ensure_key(Path(tempfile.mkdtemp())); p.chmod(0o644); "
        "\ntry: validate_key(p)\nexcept PairingError as exc: print(exc.code)",
    )
    assert permissions == "ssh_identity_permissions"
    identity, public = ensure_key(tmp_path / "identity")
    with pytest.raises(PairingError, match="ssh_identity_unusable"):
        validate_key(tmp_path / "identity/missing")
    (tmp_path / "authorized_keys").write_text(public + "\n", encoding="ascii")
    cid = docker(
        "run",
        "--rm",
        "-d",
        "-p",
        "127.0.0.1::2222",
        "--mount",
        f"type=bind,source={tmp_path},target=/workspace",
        "-e",
        f"KATAGO_SSH_TEST_TOKEN={TOKEN}",
        image,
    )
    diagnostics = Diagnostics()
    diagnostics.select(2, "paired")
    pool = None
    agent_task = None
    stop = asyncio.Event()
    stopped_container = False
    try:
        published = docker("port", cid, "2222/tcp")
        host_port = int(re.search(r"127\.0\.0\.1:(\d+)", published).group(1))
        host_public = docker("exec", cid, "cat", "/etc/ssh/ssh_host_ed25519_key.pub")
        host_key = " ".join(host_public.split()[:2])
        connection = {
            "transport": "ssh",
            "host": "127.0.0.1",
            "port": host_port,
            "user": "node",
            "remote_port": 8765,
            "host_key": host_key,
        }
        _other_identity, other_public = ensure_key(tmp_path / "other_identity")
        bad = {**connection, "host_key": other_public}
        wrong = Tunnels(tmp_path / "wrong", key_path=identity, connect_timeout=3)
        with pytest.raises(PairingError, match="ssh_host_key_mismatch"):
            await wrong.acquire("wrong", bad)
        await wrong.close()

        pool = Tunnels(
            tmp_path / "tunnels",
            key_path=identity,
            diagnostics=diagnostics,
            number_of=lambda _identity: 2,
        )
        endpoint = await pool.acquire("current", connection)
        assert await pool.acquire("neighbour", connection) == endpoint
        assert endpoint.endswith("/agent/v1")
        engine = Engine(fake_command)
        agent = Agent(engine, Resources(Policy()), diagnostics=diagnostics, binding_number=2)
        agent_task = asyncio.create_task(
            agent.run(endpoint, TOKEN, stop, backoff=Backoff(0.05, 0.2))
        )
        result = tmp_path / "result.json"
        async with asyncio.timeout(30):
            while not result.exists():
                await asyncio.sleep(0.1)
        evidence = json.loads(result.read_text(encoding="utf-8"))
        assert evidence == {
            "hello": True,
            "path": "/agent/v1",
            "result": True,
            "terminal": "completed",
        }
        assert (
            diagnostics.snapshot()["bindings"]["2"]["transport"]["last_confirmed_phase"]
            == "availability_reported"
        )
        assert pool.is_alive("current")
        blocked_endpoint = await pool.acquire("blocked", {**connection, "remote_port": 9999})
        with pytest.raises((OSError, TimeoutError, ConnectionClosed, InvalidHandshake)):
            async with connect(blocked_endpoint, open_timeout=2, proxy=None):
                pass
        blocked_entry = pool.entries[pool.bindings["blocked"]]
        async with asyncio.timeout(3):
            while blocked_entry["classifier"].code != "ssh_forward_rejected":
                await asyncio.sleep(0.05)
        await pool.release("blocked")
        await pool.release("current")
        assert pool.is_alive("neighbour")
        await asyncio.to_thread(docker, "stop", cid)
        stopped_container = True
        async with asyncio.timeout(5):
            while not any(
                event["component"] == "transport" and event["state"] == "failed"
                for event in diagnostics.snapshot()["events"]
            ):
                await asyncio.sleep(0.05)
        stop.set()
        await asyncio.wait_for(agent_task, 10)
        await pool.release("neighbour")
        assert not pool.entries
    finally:
        stop.set()
        if agent_task:
            await asyncio.gather(agent_task, return_exceptions=True)
        if pool:
            await pool.close()
        if not stopped_container:
            docker("stop", cid)
