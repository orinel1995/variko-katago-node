import asyncio
import json

import pytest
from test_pairing_tunnel import TRANSPORT

from variko_katago_node.diagnostics import Diagnostics
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.tunnel import Tunnels, ensure_key


@pytest.mark.parametrize(
    "stderr,code",
    [
        ("Host key verification failed.", "ssh_host_key_mismatch"),
        ("Permission denied (publickey).", "ssh_authentication_rejected"),
        ("Could not resolve hostname secret-host-marker", "ssh_resolution_failed"),
        (
            "connect to host secret-host-marker port 22: Connection refused",
            "ssh_connection_refused",
        ),
        ("connect to host secret-host-marker port 22: Connection timed out", "ssh_connect_timeout"),
        ("open failed: administratively prohibited", "ssh_forward_rejected"),
        ("open failed: connect failed: Connection refused", "ssh_remote_unreachable"),
        ("Timeout, server not responding.", "ssh_keepalive_lost"),
        ("arbitrary-banner-marker", "ssh_process_exit"),
    ],
)
async def test_supported_ssh_failures_are_distinct_and_redacted(
    tmp_path, fake_command, stderr, code
):
    async def spawn(_args):
        process = await asyncio.create_subprocess_exec(
            fake_command[0],
            "-c",
            "import sys; sys.stderr.write(sys.argv[1]); sys.exit(255)",
            stderr,
            stderr=asyncio.subprocess.PIPE,
        )
        await process.wait()
        return process

    diagnostics = Diagnostics()
    diagnostics.select(2, "paired")
    pool = Tunnels(
        tmp_path,
        key_path=tmp_path / "synthetic",
        spawn=spawn,
        identity_check=lambda _path: None,
        diagnostics=diagnostics,
        connect_timeout=2,
    )
    with pytest.raises(PairingError, match=code):
        await pool.acquire("local-two", TRANSPORT, number=2)
    assert not pool.entries
    assert "marker" not in json.dumps(diagnostics.snapshot())


async def test_stderr_is_continuously_drained_with_no_raw_tail(tmp_path, fake_command):
    from variko_katago_node.pairing.ssh_diagnostics import SSHClassifier

    classifier = SSHClassifier()
    for _ in range(500):
        classifier.feed(b"private-key-path-marker arbitrary-banner-marker " * 100)
    classifier.feed(b"Permission denied (pub")
    classifier.feed(b"lickey).")
    assert classifier.code == "ssh_authentication_rejected"
    assert "marker" not in repr(vars(classifier))
    assert len(repr(vars(classifier))) < 8192

    async def spawn(_args):
        return await asyncio.create_subprocess_exec(
            fake_command[0],
            "-c",
            "import os; os.write(2,b'private-banner-marker'*100000+b'Permission denied (publickey).')",
            stderr=asyncio.subprocess.PIPE,
        )

    pool = Tunnels(
        tmp_path,
        key_path=tmp_path / "synthetic",
        spawn=spawn,
        readiness=lambda _p: True,
        identity_check=lambda _path: None,
    )
    try:
        await pool.acquire("two", TRANSPORT)
        entry = next(iter(pool.entries.values()))
        await asyncio.wait_for(entry["process"].wait(), 10)
        await asyncio.wait_for(entry["stderr_task"], 2)
        assert entry["classifier"].code == "ssh_authentication_rejected"
    finally:
        await pool.close()


def test_existing_identity_correspondence_and_missing_private_never_rotate(tmp_path):
    first, _ = ensure_key(tmp_path / "one")
    second, _ = ensure_key(tmp_path / "two")
    before = first.read_bytes()
    assert ensure_key(first.parent)[0] == first
    first.with_suffix(".pub").write_bytes(second.with_suffix(".pub").read_bytes())
    with pytest.raises(PairingError, match="ssh_identity_mismatch"):
        ensure_key(first.parent)
    assert first.read_bytes() == before
    first.unlink()
    with pytest.raises(PairingError, match="ssh_identity_unusable"):
        ensure_key(first.parent)
    assert not first.exists()


async def test_missing_ssh_client_has_distinct_code_before_any_connection(tmp_path, monkeypatch):
    import variko_katago_node.pairing.tunnel as tunnel

    original_is_file = tunnel.Path.is_file
    monkeypatch.setattr(tunnel.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        tunnel.Path,
        "is_file",
        lambda path: (
            False
            if str(path).replace("\\", "/").lower().endswith("/openssh/ssh.exe")
            else original_is_file(path)
        ),
    )
    pool = Tunnels(tmp_path, key_path=tmp_path / "synthetic", identity_check=lambda _path: None)
    with pytest.raises(PairingError, match="ssh_client_missing"):
        await pool.acquire("current", TRANSPORT)
    assert not pool.entries
