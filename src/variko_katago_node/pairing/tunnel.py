"""Device-owned, pinned-host outbound SSH; no private key ever leaves the device."""

import asyncio
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
from pathlib import Path

from variko_katago_node.engine.process import ProcessTree, kill_tree
from variko_katago_node.onboarding.storage import protect
from variko_katago_node.pairing.contract import PairingError


def validate_transport(data):
    required = {"transport", "host", "port", "user", "remote_port", "host_key"}
    if (
        set(data) != required
        or data["transport"] != "ssh"
        or any(
            not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}", data[k]) for k in ["host", "user"]
        )
        or any(
            type(data[k]) is not int or not 1 <= data[k] <= 65535 for k in ["port", "remote_port"]
        )
        or not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]{40,100}", data["host_key"])
    ):
        raise PairingError("invalid_ssh_transport")
    return data


def ensure_key(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    protect(directory)
    path = directory / "device_ed25519"
    tool = shutil.which("ssh-keygen")
    if not path.exists():
        if not tool:
            raise PairingError("ssh_client_missing")
        result = subprocess.run(
            [tool, "-q", "-t", "ed25519", "-N", "", "-C", "node-device", "-f", str(path)],
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            path.unlink(missing_ok=True)
            raise PairingError("ssh_key_generation_failed")
        protect(path)
    try:
        public = path.with_suffix(".pub").read_text().split()
        key = " ".join(public[:2])
        if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]{40,100}", key):
            raise ValueError
        return path, key
    except (OSError, ValueError):
        raise PairingError("ssh_key_unavailable") from None


class Tunnels:
    def __init__(self, directory, *, key_path=None, spawn=None, readiness=None, connect_timeout=7):
        self.directory = Path(directory)
        self.key_path = key_path
        self.spawn = spawn or self._spawn
        self.readiness = readiness
        self.entries, self.bindings = {}, {}
        self.lock = asyncio.Lock()
        self.connect_timeout = connect_timeout

    async def _spawn(self, args):
        kwargs = (
            {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        return await asyncio.create_subprocess_exec(
            *args,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            **kwargs,
        )

    async def acquire(self, local_id, connection):
        validate_transport(connection)
        digest = hashlib.sha256(json.dumps(connection, sort_keys=True).encode()).hexdigest()
        async with self.lock:
            if digest in self.entries and self.entries[digest]["process"].returncode is not None:
                await self._remove_entry(digest)
            if local_id in self.bindings:
                old = self.entries[self.bindings[local_id]]
                if old["process"].returncode is None:
                    return old["endpoint"]
                await self._remove_entry(self.bindings[local_id])
            if digest not in self.entries:
                self.directory.mkdir(parents=True, exist_ok=True)
                if self.key_path is None:
                    self.key_path, _ = await asyncio.to_thread(ensure_key, self.directory)
                known = self.directory / (digest + ".known_hosts")
                host_label = (
                    connection["host"]
                    if connection["port"] == 22
                    else f"[{connection['host']}]:{connection['port']}"
                )
                known.write_text(f"{host_label} {connection['host_key']}\n")
                with socket.socket() as reserved:
                    reserved.bind(("127.0.0.1", 0))
                    port = reserved.getsockname()[1]
                executable = shutil.which("ssh") or (
                    "ssh-test" if self.spawn != self._spawn else None
                )
                if not executable:
                    raise PairingError("ssh_client_missing")
                args = [
                    executable,
                    "-N",
                    "-T",
                    "-F",
                    "NUL" if os.name == "nt" else "/dev/null",
                    "-i",
                    str(self.key_path),
                    "-p",
                    str(connection["port"]),
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "IdentitiesOnly=yes",
                    "-o",
                    "StrictHostKeyChecking=yes",
                    "-o",
                    "HostKeyAlgorithms=ssh-ed25519",
                    "-o",
                    "UserKnownHostsFile=" + str(known),
                    "-o",
                    "ExitOnForwardFailure=yes",
                    "-o",
                    "ConnectTimeout=5",
                    "-o",
                    "ServerAliveInterval=10",
                    "-o",
                    "ServerAliveCountMax=3",
                    "-L",
                    f"127.0.0.1:{port}:127.0.0.1:{connection['remote_port']}",
                    connection["user"] + "@" + connection["host"],
                ]
                try:
                    process = await self.spawn(args)
                except OSError:
                    raise PairingError("ssh_client_missing") from None
                # Test helper may not be a session leader; only own OS groups for real SSH.
                try:
                    tree = ProcessTree(process.pid) if self.spawn == self._spawn else None
                except OSError:
                    await kill_tree(process)
                    raise PairingError("ssh_connection_failed") from None
                self.entries[digest] = {
                    "process": process,
                    "tree": tree,
                    "refs": set(),
                    "endpoint": f"ws://127.0.0.1:{port}/agent/v1",
                }
                try:
                    async with asyncio.timeout(self.connect_timeout):
                        while process.returncode is None:
                            if self.readiness and self.readiness(port):
                                break
                            try:
                                reader, writer = await asyncio.open_connection("127.0.0.1", port)
                                writer.close()
                                await writer.wait_closed()
                                break
                            except OSError:
                                await asyncio.sleep(0.05)
                        else:
                            raise PairingError("ssh_connection_failed")
                except BaseException as exc:
                    await self._remove_entry(digest)
                    if isinstance(exc, TimeoutError):
                        raise PairingError("ssh_connection_failed") from None
                    raise
            self.entries[digest]["refs"].add(local_id)
            self.bindings[local_id] = digest
            return self.entries[digest]["endpoint"]

    async def _remove_entry(self, digest):
        entry = self.entries.pop(digest, None)
        if entry:
            await kill_tree(entry["process"], entry["tree"])
            if entry["tree"]:
                entry["tree"].close()
            for local_id in entry["refs"]:
                self.bindings.pop(local_id, None)

    async def release(self, local_id):
        async with self.lock:
            digest = self.bindings.pop(local_id, None)
            if digest in self.entries:
                self.entries[digest]["refs"].discard(local_id)
                if not self.entries[digest]["refs"]:
                    await self._remove_entry(digest)

    def is_alive(self, local_id):
        entry = self.entries.get(self.bindings.get(local_id))
        return bool(entry and entry["process"].returncode is None)

    async def close(self):
        async with self.lock:
            for digest in list(self.entries):
                await self._remove_entry(digest)
