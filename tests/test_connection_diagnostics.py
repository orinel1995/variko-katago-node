import hashlib
import json

import pytest


def test_projection_separates_history_bounds_events_and_hashes_sessions(tmp_path):
    from variko_katago_node.diagnostics import Diagnostics, read_diagnostics

    output = []
    owner = Diagnostics(tmp_path, emit=output.append)
    owner.start("bindings")
    owner.select(2, "verification_failed")
    first = owner.begin_attempt(2)
    owner.record("transport", "websocket_upgraded", "observed", number=2)
    owner.record("transport", "hello_sent", "observed", number=2, session="opaque-сессия")
    expected = hashlib.sha256("opaque-сессия".encode()).hexdigest()
    owner.record("transport", "welcome_received", "observed", number=2)
    owner.record("transport", "reconciliation_sent", "observed", number=2)
    owner.record("transport", "availability_reported", "observed", number=2, ready=True)
    owner.record("verification", "site_failed", "observed", number=2)
    state = owner.snapshot()
    row = state["bindings"]["2"]
    assert row["transport"]["phase"] == "availability_reported"
    assert row["transport"]["session_fingerprint"] == expected
    assert row["verification"]["phase"] == "site_failed"
    second = owner.begin_attempt(2)
    assert first != second
    assert owner.snapshot()["bindings"]["2"]["transport"]["session_fingerprint"] is None
    for _ in range(150):
        owner.record(
            "transport", "connection_failed", "failed", number=2, code="connection_refused"
        )
    assert len(owner.snapshot()["events"]) <= 64
    assert len(output) <= 64  # repeated identical states do not flood the console
    owner.close()
    persisted = read_diagnostics(tmp_path)
    assert persisted["supervisor"]["state"] == "stopped"
    assert persisted["bindings"]["2"]["verification"]["phase"] == "site_failed"
    assert "opaque-сессия" not in json.dumps(persisted, ensure_ascii=False)


def test_untrusted_fields_cannot_leak_or_fabricate_ready(tmp_path):
    from variko_katago_node.diagnostics import Diagnostics

    owner = Diagnostics(tmp_path)
    owner.start("bindings")
    owner.select(1, "paired")
    owner.begin_attempt(1)
    owner.record("transport", "availability_reported", "observed", number=1, ready=True)
    assert not owner.snapshot()["bindings"]["1"]["admission"]["ready"]
    with pytest.raises(ValueError):
        owner.record("transport", "secret-frame-marker", "failed", number=1)
    owner.record(
        "transport",
        "connection_failed",
        "failed",
        number=1,
        code="/private/secret-marker",
        http_status=403,
    )
    owner.record(
        "transport",
        "connection_failed",
        "failed",
        number=1,
        code={"private": "secret-object-marker"},
    )
    encoded = json.dumps(owner.snapshot())
    assert "secret-marker" not in encoded and "secret-frame-marker" not in encoded
    assert "secret-object-marker" not in encoded
    assert "unknown_failure" in encoded
    owner.close()


def test_reader_does_not_create_files_and_reports_no_supervisor(tmp_path):
    from variko_katago_node.diagnostics import read_diagnostics

    missing = tmp_path / "absent"
    assert read_diagnostics(missing)["supervisor"]["state"] == "not_running"
    assert not missing.exists()


def test_stopped_run_keeps_last_confirmed_history_without_claiming_live_transport(tmp_path):
    from variko_katago_node.diagnostics import Diagnostics, read_diagnostics

    owner = Diagnostics(tmp_path)
    owner.start("bindings")
    owner.select(2, "verification_failed")
    owner.begin_attempt(2)
    for phase in (
        "websocket_upgraded",
        "hello_sent",
        "welcome_received",
        "reconciliation_sent",
        "availability_reported",
    ):
        owner.record(
            "transport",
            phase,
            "observed",
            number=2,
            **({"ready": True} if phase == "availability_reported" else {}),
        )
    owner.close()
    row = read_diagnostics(tmp_path)["bindings"]["2"]
    assert row["transport"]["last_confirmed_phase"] == "availability_reported"
    assert row["transport"]["phase"] == "not_observed"
    assert not row["admission"]["ready"]


def test_coordinator_run_reports_transport_without_inventing_a_binding(tmp_path):
    from variko_katago_node.diagnostics import Diagnostics, read_diagnostics

    owner = Diagnostics(tmp_path)
    owner.start("coordinator")
    owner.begin_attempt(None)
    owner.record("transport", "websocket_upgraded", "observed", number=None)
    owner.record("transport", "hello_sent", "observed", number=None, session="standalone-session")
    assert owner.snapshot()["bindings"] == {}
    assert owner.snapshot()["standalone"]["transport"]["phase"] == "hello_sent"
    owner.close()
    current = read_diagnostics(tmp_path)
    assert current["supervisor"]["mode"] == "coordinator"
    assert current["standalone"]["transport"]["last_confirmed_phase"] == "hello_sent"
    assert current["standalone"]["transport"]["phase"] == "not_observed"


def test_read_only_status_distinguishes_new_image_from_still_running_old_package(tmp_path):
    from variko_katago_node.diagnostics import Diagnostics, connection_status
    from variko_katago_node.pairing.ownership import ExecutionLease

    owner = Diagnostics(tmp_path)
    with ExecutionLease(tmp_path):
        owner.start("bindings")
        current = connection_status(tmp_path)
        assert current["runtime"]["active_run_status"] == "match"
        path = tmp_path / "diagnostics/connection.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw["supervisor"]["runtime_package_digest"] = "a" * 64
        path.write_text(json.dumps(raw), encoding="utf-8")
        stale = connection_status(tmp_path)
        assert stale["runtime"]["active_run_status"] == "mismatch"
    owner.close()
    assert connection_status(tmp_path)["runtime"]["active_run_status"] == "not_running"


def test_diagnostic_write_error_has_stable_code_without_private_path(tmp_path, monkeypatch):
    import variko_katago_node.diagnostics as diagnostics
    from variko_katago_node.pairing.contract import PairingError

    def fail(*_args, **_kwargs):
        raise OSError("private-path-marker")

    monkeypatch.setattr(diagnostics.tempfile, "mkstemp", fail)
    owner = diagnostics.Diagnostics(tmp_path)
    with pytest.raises(PairingError, match="diagnostics_unavailable") as error:
        owner.start("bindings")
    assert "private-path-marker" not in str(error.value)
