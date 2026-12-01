"""One bounded, allowlisted operator projection; never a credential or payload log."""

import copy
import hashlib
import json
import math
import os
import re
import tempfile
import time
import uuid
from collections import deque
from pathlib import Path

from variko_katago_node.pairing.contract import PairingError

PHASES = {
    "engine": {"engine_starting", "engine_ready", "engine_failed", "engine_stopped"},
    "ssh": {
        "identity_preparing",
        "identity_ready",
        "ssh_connecting",
        "ssh_authenticated",
        "local_forward_ready",
        "tunnel_reused",
        "ssh_connection_failed",
        "ssh_process_exited",
        "ssh_keepalive_lost",
        "terminal_cleanup",
    },
    "transport": {
        "connection_attempt",
        "websocket_handshake",
        "websocket_upgraded",
        "hello_sent",
        "welcome_received",
        "reconciliation_sent",
        "availability_reported",
        "connection_failed",
        "connection_closed",
        "session_lost",
        "terminal_cleanup",
    },
    "verification": {
        "site_pending",
        "site_failed",
        "site_verified",
        "verification_executing",
        "verification_completed",
        "verification_failed",
        "verification_api_unavailable",
    },
}
STATES = {"started", "observed", "failed", "pending", "stopped", "retrying"}
LOCAL_STATES = {
    "paired",
    "connecting",
    "disconnected",
    "verification_pending",
    "verification_failed",
    "verified",
    "revoked",
    "authorization_denied",
    "unknown",
}
CODES = {
    "unknown_failure",
    "phase_not_confirmed",
    "engine_startup_failed",
    "engine_lost",
    "configuration_unavailable",
    "ssh_client_missing",
    "ssh_identity_unusable",
    "ssh_identity_mismatch",
    "ssh_identity_permissions",
    "ssh_host_key_mismatch",
    "ssh_resolution_failed",
    "ssh_connect_timeout",
    "ssh_connection_refused",
    "ssh_authentication_rejected",
    "ssh_forward_rejected",
    "ssh_remote_unreachable",
    "ssh_process_exit",
    "ssh_keepalive_lost",
    "ssh_connection_unknown",
    "connection_refused",
    "resolution_failed",
    "tls_identity_failed",
    "handshake_timeout",
    "handshake_rejected",
    "authentication_failed",
    "protocol_closed",
    "connection_lost",
    "negotiation_timeout",
    "invalid_welcome",
    "invalid_frame",
    "site_temporarily_unavailable",
    "api_not_available",
}
PREREQUISITES = {
    "hello_sent": "websocket_upgraded",
    "welcome_received": "hello_sent",
    "reconciliation_sent": "welcome_received",
    "availability_reported": "reconciliation_sent",
}


def _hex(value, size):
    return value if isinstance(value, str) and re.fullmatch(f"[a-f0-9]{{{size}}}", value) else None


def _safe_fields(fields):
    result = {}
    if fields.get("code") is not None:
        code = fields["code"]
        result["code"] = code if isinstance(code, str) and code in CODES else "unknown_failure"
    for key, low, high in (
        ("http_status", 100, 599),
        ("close_code", 1000, 4999),
        ("retry", 0, 1_000_000),
        ("exit_code", -1_000_000, 1_000_000),
    ):
        value = fields.get(key)
        if type(value) is int and low <= value <= high:
            result[key] = value
    for key, size in (("attempt_id", 32), ("session_fingerprint", 64)):
        if value := _hex(fields.get(key), size):
            result[key] = value
    if type(fields.get("ready")) is bool:
        result["ready"] = fields["ready"]
    return result


class Diagnostics:
    def __init__(self, directory=None, *, emit=None, clock=time.time):
        self.directory = Path(directory) if directory is not None else None
        self.emit, self.clock = emit, clock
        self.events = deque(maxlen=64)
        self.confirmed, self.previous = {}, {}
        self.output_times = deque(maxlen=64)
        self.last_flush = 0
        self.data = {
            "schema_version": 1,
            "supervisor": {"state": "not_running", "mode": "unknown"},
            "engine": {"phase": "not_observed", "state": "pending"},
            "standalone": {
                "transport": {
                    "phase": "not_observed",
                    "state": "pending",
                    "session_fingerprint": None,
                },
                "admission": {"ready": False},
            },
            "bindings": {},
        }

    def start(self, mode):
        from variko_katago_node.runtime_stamp import package_digest

        self.data["supervisor"] = {
            "state": "running",
            "mode": mode if mode in {"bindings", "coordinator"} else "unknown",
            "run_id": uuid.uuid4().hex,
            "runtime_package_digest": package_digest(Path(__file__).parent),
        }
        self.flush()

    def select(self, number, status):
        if type(number) is not int or not 1 <= number <= 32:
            raise ValueError("invalid_diagnostic_binding")
        row = self.data["bindings"].setdefault(
            str(number),
            {
                "transport": {
                    "phase": "not_observed",
                    "state": "pending",
                    "session_fingerprint": None,
                },
                "ssh": {"phase": "not_observed", "state": "pending"},
                "verification": {"phase": "not_observed", "state": "pending"},
                "admission": {"ready": False},
            },
        )
        row["local_state"] = status if status in LOCAL_STATES else "unknown"
        row["selected"] = status not in {"revoked", "authorization_denied"}
        return row

    def begin_attempt(self, number):
        row = (
            self.data["standalone"]
            if number is None
            else self.data["bindings"].get(str(number)) or self.select(number, "paired")
        )
        attempt = uuid.uuid4().hex
        row["transport"] = {"attempt_id": attempt, "session_fingerprint": None}
        row["admission"]["ready"] = False
        self.confirmed[number] = set()
        self.record("transport", "connection_attempt", "started", number=number)
        return attempt

    def record(self, component, phase, state, *, number=None, session=None, **fields):
        if phase not in PHASES.get(component, ()) or state not in STATES:
            raise ValueError("invalid_diagnostic_event")
        if component == "engine":
            target = self.data["engine"]
        else:
            row = (
                self.data["standalone"]
                if number is None and component == "transport"
                else self.data["bindings"].get(str(number)) or self.select(number, "paired")
            )
            target = row[component]
        clean = _safe_fields(fields)
        if component == "transport":
            confirmed = self.confirmed.setdefault(number, set())
            if state == "observed" and PREREQUISITES.get(phase) not in (None, *confirmed):
                state, clean["code"] = "pending", "phase_not_confirmed"
            if state == "observed":
                confirmed.add(phase)
                target["last_confirmed_phase"] = phase
            if session is not None:
                target["session_fingerprint"] = hashlib.sha256(session.encode("utf-8")).hexdigest()
            for key in ("attempt_id", "session_fingerprint"):
                if target.get(key):
                    clean[key] = target[key]
            row["admission"]["ready"] = bool(
                phase == "availability_reported" and state == "observed" and clean.get("ready")
            )
        event = {"component": component, "phase": phase, "state": state, **clean}
        if number is not None:
            event["binding_number"] = number
        key = (component, number)
        if self.previous.get(key) == event:
            return
        self.previous[key] = copy.deepcopy(event)
        target.update(phase=phase, state=state, **clean)
        if state == "failed":
            target["last_error"] = clean.get("code", "unknown_failure")
        now = self.clock()
        event["at"] = now
        self.events.append(event)
        self.flush()
        while self.output_times and now - self.output_times[0] >= 60:
            self.output_times.popleft()
        if self.emit and len(self.output_times) < 64:
            self.output_times.append(now)
            self.emit(copy.deepcopy(event))

    def snapshot(self):
        return copy.deepcopy({**self.data, "events": list(self.events)})

    def flush(self):
        if self.directory is None:
            return
        directory = self.directory / "diagnostics"
        name = None
        try:
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            self.data["supervisor"]["observed_at"] = self.clock()
            fd, name = tempfile.mkstemp(dir=directory, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(self.snapshot(), stream, allow_nan=False)
            os.replace(name, directory / "connection.json")
        except OSError:
            raise PairingError("diagnostics_unavailable") from None
        finally:
            if name is not None:
                Path(name).unlink(missing_ok=True)

    def close(self):
        self.data["supervisor"]["state"] = "stopped"
        if self.data["engine"]["phase"] == "engine_ready":
            self.data["engine"].update(
                phase="engine_stopped", state="stopped", last_confirmed_phase="engine_ready"
            )
        for row in self.data["bindings"].values():
            row["admission"]["ready"] = False
        self.data["standalone"]["admission"]["ready"] = False
        self.flush()

    def heartbeat(self):
        now = self.clock()
        if now - self.last_flush >= 5:
            self.flush()
            self.last_flush = now


def _owner_running(directory):
    try:
        with (Path(directory) / "execution.lock").open("rb") as stream:
            if os.name == "nt":
                import msvcrt

                try:
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBRLCK, 1)
                except OSError:
                    return True
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                try:
                    fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return True
                fcntl.flock(stream, fcntl.LOCK_UN)
        return False
    except OSError:
        return False


def read_diagnostics(directory):
    """Read an existing sanitized projection without creating files or probing the site."""
    empty = Diagnostics().snapshot()
    path = Path(directory) / "diagnostics/connection.json"
    try:
        if path.stat().st_size > 131072:
            return empty
        raw = json.loads(path.read_text(encoding="utf-8"))
        supervisor = raw.get("supervisor", {})
        mode = supervisor.get("mode")
        empty["supervisor"]["mode"] = mode if mode in {"bindings", "coordinator"} else "unknown"
        age = time.time() - supervisor.get("observed_at", 0)
        empty["supervisor"]["state"] = (
            "running"
            if 0 <= age < 15 and _owner_running(directory)
            else "stopped"
            if supervisor.get("state") == "stopped"
            else "not_running"
        )
        if run_id := _hex(supervisor.get("run_id"), 32):
            empty["supervisor"]["run_id"] = run_id
        if digest := _hex(supervisor.get("runtime_package_digest"), 64):
            empty["supervisor"]["runtime_package_digest"] = digest

        def component(value, name):
            phase, state = value.get("phase"), value.get("state")
            result = {
                "phase": phase if phase in PHASES[name] else "not_observed",
                "state": state if state in STATES else "pending",
                **_safe_fields(value),
            }
            if value.get("last_confirmed_phase") in PHASES[name]:
                result["last_confirmed_phase"] = value["last_confirmed_phase"]
            if value.get("last_error") in CODES:
                result["last_error"] = value["last_error"]
            return result

        empty["engine"] = component(raw.get("engine", {}), "engine")
        standalone = raw.get("standalone", {})
        empty["standalone"]["transport"] = component(standalone.get("transport", {}), "transport")
        empty["standalone"]["admission"] = {
            "ready": bool(standalone.get("admission", {}).get("ready"))
            and empty["supervisor"]["state"] == "running"
        }
        if empty["supervisor"]["state"] != "running":
            empty["standalone"]["transport"]["phase"] = "not_observed"
            empty["standalone"]["transport"]["state"] = "stopped"
        for key, row in list(raw.get("bindings", {}).items())[:32]:
            if not key.isdecimal() or not 1 <= int(key) <= 32:
                continue
            status = row.get("local_state")
            empty["bindings"][key] = {
                "local_state": status if status in LOCAL_STATES else "unknown",
                "selected": bool(row.get("selected")),
                **{
                    name: component(row.get(name, {}), name)
                    for name in ("transport", "ssh", "verification")
                },
                "admission": {
                    "ready": bool(row.get("admission", {}).get("ready"))
                    and empty["supervisor"]["state"] == "running"
                },
            }
            if empty["supervisor"]["state"] != "running":
                empty["bindings"][key]["transport"]["phase"] = "not_observed"
                empty["bindings"][key]["transport"]["state"] = "stopped"
                empty["bindings"][key]["ssh"]["phase"] = "not_observed"
                empty["bindings"][key]["ssh"]["state"] = "stopped"
        for event in raw.get("events", [])[-64:]:
            name = event.get("component")
            if (
                name not in PHASES
                or event.get("phase") not in PHASES[name]
                or event.get("state") not in STATES
            ):
                continue
            clean = {"component": name, **component(event, name)}
            number = event.get("binding_number")
            if type(number) is int and 1 <= number <= 32:
                clean["binding_number"] = number
            at = event.get("at")
            if type(at) in {int, float} and math.isfinite(at):
                clean["at"] = at
            empty["events"].append(clean)
        return empty
    except (OSError, ValueError, TypeError, AttributeError):
        return empty


def connection_status(directory, *, config_path=None):
    """One read-only view for CLI, doctor and the host launcher."""
    state = read_diagnostics(directory)
    vault = Path(directory) / "device.json"
    try:
        if vault.stat().st_size <= 2_000_000:
            raw = json.loads(vault.read_text(encoding="utf-8"))
            for binding in raw.get("bindings", {}).values():
                number = binding.get("number")
                if type(number) is int and 1 <= number <= 32:
                    key = str(number)
                    row = state["bindings"].setdefault(
                        key,
                        {
                            "transport": {"phase": "not_observed", "state": "pending"},
                            "ssh": {"phase": "not_observed", "state": "pending"},
                            "verification": {"phase": "not_observed", "state": "pending"},
                            "admission": {"ready": False},
                        },
                    )
                    status = binding.get("status")
                    row["local_state"] = status if status in LOCAL_STATES else "unknown"
                    row["selected"] = status not in {"revoked", "authorization_denied"}
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    if config_path:
        try:
            from variko_katago_node.config import load_config

            mode = load_config(config_path).connection["mode"]
            state["configured_mode"] = (
                mode if mode in {"bindings", "coordinator", "local"} else "unknown"
            )
        except Exception:
            state["configured_mode"] = "unavailable"
    from variko_katago_node.runtime_stamp import inspect_runtime

    checkout = Path("/workspace/src/variko_katago_node")
    state["runtime"] = inspect_runtime(
        checkout=checkout if checkout.is_dir() else None,
        stamp=os.environ.get("KATAGO_NODE_BUILD_STAMP"),
    )
    if state["supervisor"]["state"] == "running":
        running_digest = state["supervisor"].get("runtime_package_digest")
        state["runtime"]["active_run_status"] = (
            "unverified"
            if not running_digest
            else "match"
            if running_digest == state["runtime"]["installed_package_digest"]
            else "mismatch"
        )
    else:
        state["runtime"]["active_run_status"] = "not_running"
    return state
