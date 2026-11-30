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
            row = state["requests"][rid]
            if (
                row["stage"] in {"cancelled", "denied", "expired"}
                and changes.get("stage", row["stage"]) != row["stage"]
            ):
                return
            row.update(changes)

    def bindings(self):
        return self.read()["bindings"]

    def add_binding(self, rid, result, *, expected_binding_ids=None):
        validate(result, "result")
        if result["request_id"] != rid:
            raise PairingError("request_mismatch")
        with self.transaction() as state:
            if state["requests"][rid]["stage"] in {"cancelled", "expired", "denied"}:
                raise PairingError(state["requests"][rid]["stage"])
            site = state["requests"][rid]["site"]
            for local_id, row in state["bindings"].items():
                if row["site"] == site and row["request_id"] == rid:
                    # A replay refers to its original grant, even after replacement.
                    if any(
                        row[field] != result[field]
                        for field in (
                            "binding_id",
                            "created_at",
                            "compute_token",
                            "binding_token",
                            "connection",
                        )
                    ):
                        raise PairingError("result_changed")
                    return local_id
            previous = {
                local_id: row
                for local_id, row in state["bindings"].items()
                if row["site"] == site and row["binding_id"] == result["binding_id"]
            }
            if expected_binding_ids is not None and set(previous) != set(expected_binding_ids):
                raise PairingError("binding_changed")
            retired_tokens = {
                row[field]
                for row in previous.values()
                for field in ("compute_token", "binding_token")
            }
            if any(result[field] in retired_tokens for field in ("compute_token", "binding_token")):
                raise PairingError("revoked_credentials_reused")
            if len(state["bindings"]) >= 32:
                raise PairingError("binding_limit_reached")
            local_id = uuid.uuid4().hex
            for row in previous.values():
                if row["status"] not in {"revoked", "authorization_denied"}:
                    row["status"] = "revoked"
                row["notify_revoke"] = False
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

    def retry_authorization(self, binding):
        """Commit an explicit, HTTPS-proven retry without reopening retired authority."""
        with self.transaction() as state:
            row = state["bindings"].get(binding["local_id"])
            if (
                row != binding
                or row["status"] != "authorization_denied"
                or self._superseded(state["bindings"].values(), row)
            ):
                raise PairingError("binding_changed")
            request = state["requests"][row["request_id"]]
            if request["stage"] in {"cancelled", "denied", "expired"}:
                raise PairingError(request["stage"])
            row["status"] = "paired"
            return row["status"]

    @staticmethod
    def _superseded(rows, binding):
        return any(
            row["site"] == binding["site"]
            and row["binding_id"] == binding["binding_id"]
            and row["number"] > binding["number"]
            for row in rows
        )

    def superseded(self, binding):
        return self._superseded(self.bindings().values(), binding)

    def revoke(self, number):
        with self.transaction() as state:
            for local_id, row in state["bindings"].items():
                if row["number"] == number:
                    row.update(
                        status="revoked",
                        notify_revoke=not self._superseded(state["bindings"].values(), row),
                    )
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
