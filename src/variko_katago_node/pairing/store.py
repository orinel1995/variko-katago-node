"""Private device vault; atomic updates under a process-wide filesystem lock."""

import contextlib
import copy
import json
import os
import secrets
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from variko_katago_node.onboarding.storage import protect
from variko_katago_node.pairing.contract import PairingError, origin, validate


class Store:
    def __init__(self, directory, *, dev_local=False):
        self.dev_local = dev_local
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.path = self.directory / "device.json"
        with self.transaction() as state:
            if "device_id" not in state:
                state.update(version=1, device_id=uuid.uuid4().hex, requests={}, bindings={})

    @contextlib.contextmanager
    def transaction(self):
        lock_path = self.directory / "device.lock"
        with lock_path.open("a+b") as lock:
            if lock.tell() == 0:
                lock.write(b"0")
                lock.flush()
            deadline = time.monotonic() + 3
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt

                        lock.seek(0)
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise PairingError("local_store_busy") from None
                    time.sleep(0.02)
            temporary = None
            try:
                state = self.read() if self.path.exists() else {}
                before = copy.deepcopy(state)
                yield state
                if before == state and self.path.exists():
                    return
                fd, name = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
                os.close(fd)
                temporary = Path(name)
                protect(temporary)
                with temporary.open("w", encoding="utf-8") as out:
                    json.dump(state, out, allow_nan=False)
                    out.flush()
                    os.fsync(out.fileno())
                replace_deadline = time.monotonic() + 2
                while True:
                    try:
                        os.replace(temporary, self.path)
                        break
                    except PermissionError:
                        if time.monotonic() >= replace_deadline:
                            raise
                        time.sleep(0.02)
            except (OSError, ValueError) as exc:
                if isinstance(exc, PairingError):
                    raise
                raise PairingError("local_store_failed") from None
            finally:
                if temporary:
                    temporary.unlink(missing_ok=True)
                if os.name == "nt":
                    import msvcrt

                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(lock, fcntl.LOCK_UN)

    def read(self):
        try:
            if self.path.stat().st_size > 2_000_000:
                raise ValueError
            return json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            raise PairingError("local_store_unavailable") from None

    def new_request(self, site, ssh_public_key=None):
        site = origin(site, dev_local=self.dev_local)
        row = {
            "request_id": uuid.uuid4().hex,
            "site": site,
            "secret": secrets.token_urlsafe(32),
            "deadline": time.time() + 600,
            "stage": "creating",
        }
        if ssh_public_key:
            row["ssh_public_key"] = ssh_public_key
        with self.transaction() as state:
            if len(state["requests"]) >= 100:
                raise PairingError("request_limit_reached")
            state["requests"][row["request_id"]] = row
        return row

    def update_request(self, rid, **changes):
        with self.transaction() as state:
            state["requests"][rid].update(changes)

    def bindings(self):
        return self.read()["bindings"]

    def add_binding(self, rid, result):
        validate(result, "result")
        if result["request_id"] != rid:
            raise PairingError("request_mismatch")
        with self.transaction() as state:
            if state["requests"][rid]["stage"] in {"cancelled", "expired", "denied"}:
                raise PairingError(state["requests"][rid]["stage"])
            site = state["requests"][rid]["site"]
            for local_id, row in state["bindings"].items():
                if row["site"] == site and row["binding_id"] == result["binding_id"]:
                    if row["request_id"] != rid:
                        if row["status"] not in {"revoked", "authorization_denied"}:
                            raise PairingError("binding_collision")
                        if any(
                            result[field] == row[field]
                            for field in ("compute_token", "binding_token")
                        ):
                            raise PairingError("revoked_credentials_reused")
                        # New browser-confirmed authority gets its own local record.
                        # Never mutate or revive the closed record, even if the site
                        # keeps its opaque binding ID across re-enrollment.
                        continue
                    return local_id
            if len(state["bindings"]) >= 32:
                raise PairingError("binding_limit_reached")
            local_id = uuid.uuid4().hex
            state["bindings"][local_id] = {
                **copy.deepcopy(result),
                "site": site,
                "local_id": local_id,
                "number": max((r["number"] for r in state["bindings"].values()), default=0) + 1,
                "status": "paired",
                "notify_revoke": False,
            }
            state["requests"][rid]["local_id"] = local_id
            return local_id

    def set_status(self, local_id, status):
        with self.transaction() as state:
            row = state["bindings"][local_id]
            if row["status"] not in {"revoked", "authorization_denied"}:
                row["status"] = status

    def revoke(self, number):
        with self.transaction() as state:
            for local_id, row in state["bindings"].items():
                if row["number"] == number:
                    row.update(status="revoked", notify_revoke=True)
                    return local_id
        raise PairingError("binding_not_found")

    def list_bindings(self):
        return [
            {
                **{k: row[k] for k in ["number", "site", "status"]},
                "created_at": datetime.fromtimestamp(row["created_at"], UTC).isoformat(),
            }
            for row in sorted(self.bindings().values(), key=lambda row: row["number"])
        ]
