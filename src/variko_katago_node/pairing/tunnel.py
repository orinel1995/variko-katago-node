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
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.ssh_diagnostics import SSHClassifier
from variko_katago_node.pairing.ssh_identity import ensure_key, validate_key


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


class Tunnels:
    def __init__(
        self,
        directory,
        *,
        key_path=None,
        spawn=None,
        readiness=None,
        connect_timeout=7,
        identity_check=validate_key,
        diagnostics=None,
        number_of=None,
    ):
        self.directory = Path(directory)
        self.key_path = key_path
        self.spawn = spawn or self._spawn
        self.readiness = readiness
        self.entries, self.bindings = {}, {}
        self.lock = asyncio.Lock()
        self.connect_timeout = connect_timeout
        self.identity_check, self.diagnostics, self.number_of = (
            identity_check,
            diagnostics,
            number_of,
        )

    def report(self, number, phase, state, **fields):
        if self.diagnostics and number is not None:
            self.diagnostics.record("ssh", phase, state, number=number, **fields)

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
            stderr=asyncio.subprocess.PIPE,
            **kwargs,
        )

    async def _drain(self, process, classifier, number):
        if process.stderr:
            previous = None
            authenticated = False
            while chunk := await process.stderr.read(4096):
                classifier.feed(chunk)
                if classifier.authenticated and not authenticated:
                    self.report(number, "ssh_authenticated", "observed")
                    authenticated = True
                if classifier.code and classifier.code != previous:
                    phase = (
                        "ssh_keepalive_lost"
                        if classifier.code == "ssh_keepalive_lost"
                        else "ssh_connection_failed"
                    )
                    self.report(number, phase, "failed", code=classifier.code)
                    previous = classifier.code

    async def acquire(self, local_id, connection, *, number=None):
        validate_transport(connection)
        number = (
            number if number is not None else self.number_of(local_id) if self.number_of else None
        )
        digest = hashlib.sha256(json.dumps(connection, sort_keys=True).encode()).hexdigest()
        async with self.lock:
            if digest in self.entries and self.entries[digest]["process"].returncode is not None:
                entry = self.entries[digest]
                await entry["stderr_task"]
                code = entry["classifier"].code or "ssh_process_exit"
                self.report(
                    number,
                    "ssh_process_exited",
                    "failed",
                    code=code,
                    exit_code=entry["process"].returncode,
                )
                await self._remove_entry(digest)
            if local_id in self.bindings:
                old = self.entries[self.bindings[local_id]]
                if old["process"].returncode is None:
                    self.report(number, "tunnel_reused", "observed")
                    return old["endpoint"]
                await self._remove_entry(self.bindings[local_id])
            if digest not in self.entries:
                self.directory.mkdir(parents=True, exist_ok=True)
                self.report(number, "identity_preparing", "started")
                if self.key_path is None:
                    self.key_path, _ = await asyncio.to_thread(ensure_key, self.directory)
                else:
                    await asyncio.to_thread(self.identity_check, self.key_path)
                self.report(number, "identity_ready", "observed")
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
                native_ssh = (
                    Path(os.environ.get("SystemRoot", "C:/Windows")) / "System32/OpenSSH/ssh.exe"
                    if os.name == "nt"
                    else None
                )
                executable = (
                    str(native_ssh) if native_ssh and native_ssh.is_file() else shutil.which("ssh")
                ) or ("ssh-test" if self.spawn != self._spawn else None)
                if not executable:
                    self.report(
                        number, "ssh_connection_failed", "failed", code="ssh_client_missing"
                    )
                    raise PairingError("ssh_client_missing")
                args = [
                    executable,
                    "-v",
                    "-N",
                    "-T",
                    "-F",
                    "NUL"
                    if os.name == "nt" and native_ssh and executable == str(native_ssh)
                    else "/dev/null",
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
                    self.report(number, "ssh_connecting", "started")
                    process = await self.spawn(args)
                except OSError:
                    self.report(
                        number, "ssh_connection_failed", "failed", code="ssh_client_missing"
                    )
                    raise PairingError("ssh_client_missing") from None
                # Test helper may not be a session leader; only own OS groups for real SSH.
                try:
                    tree = ProcessTree(process.pid) if self.spawn == self._spawn else None
                except OSError:
                    await kill_tree(process)
                    raise PairingError("ssh_connection_failed") from None
                classifier = SSHClassifier()
                stderr_task = asyncio.create_task(self._drain(process, classifier, number))
                self.entries[digest] = {
                    "process": process,
                    "tree": tree,
                    "refs": set(),
                    "endpoint": f"ws://127.0.0.1:{port}/agent/v1",
                    "classifier": classifier,
                    "stderr_task": stderr_task,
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
                            await stderr_task
                            raise PairingError(classifier.code or "ssh_process_exit")
                    self.report(number, "local_forward_ready", "observed")
                except BaseException as exc:
                    await self._remove_entry(digest)
                    if isinstance(exc, TimeoutError):
                        raise PairingError(classifier.code or "ssh_connection_unknown") from None
                    if isinstance(exc, PairingError):
                        self.report(number, "ssh_connection_failed", "failed", code=exc.code)
                    raise
            self.entries[digest]["refs"].add(local_id)
            self.bindings[local_id] = digest
            return self.entries[digest]["endpoint"]

    async def _remove_entry(self, digest):
        entry = self.entries.pop(digest, None)
        if entry:
            await kill_tree(entry["process"], entry["tree"])
            await entry["stderr_task"]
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
