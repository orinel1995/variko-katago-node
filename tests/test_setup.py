import io
import json
from pathlib import Path

import pytest

from variko_katago_node.config import ConfigError, from_dict, load_config
from variko_katago_node.onboarding.artifacts import ArtifactError, download
from variko_katago_node.onboarding.discovery import discover
from variko_katago_node.onboarding.doctor import doctor
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.onboarding.wizard import PROFILES, Wizard
from variko_katago_node.resources import Resources


@pytest.mark.parametrize(
    "profile,visits,slots", [("background", 50, 1), ("normal", 200, 2), ("full", 1000, 2)]
)
def test_manual_profiles_allow_five_minutes_without_raising_visit_or_slot_limits(
    profile, visits, slots
):
    owner = Resources(PROFILES[profile])
    query = {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9}
    permit = owner.admit(query, {"maxVisits": 5000, "maxTime": 300})
    assert permit.accepted == {"maxVisits": visits, "maxTime": 300}
    permit.release()
    assert owner.available == slots


def test_discovery_unknowns_and_separate_host_container_observations():
    def missing(command):
        return None

    report = discover(runner=missing, system="Windows", context="host")
    assert report["gpu"]["value"] is None
    assert report["gpu"]["code"] == "gpu_unknown"
    assert report["docker"]["code"] == "docker_missing"
    assert report["container_gpu"]["status"] == "unverified"
    assert report["context"] == "host"


@pytest.mark.parametrize(
    "daemon,code",
    [
        (None, "docker_missing"),
        ((1, ""), "docker_daemon_unavailable"),
        ((0, '{"OSType":"windows"}'), "linux_containers_required"),
    ],
)
def test_discovery_docker_stages(daemon, code):
    report = discover(
        runner=lambda cmd: daemon if cmd[0] == "docker" else None, system="Windows", context="host"
    )
    assert report["docker"]["code"] == code


def test_gpu_partial_telemetry_and_container_hidden():
    def runner(command):
        if command[0] == "nvidia-smi":
            return 0, "NVIDIA GeForce RTX 3060, [N/A], 555.1\n"
        if command[0] == "docker":
            return 0, '{"OSType":"linux","KernelVersion":"microsoft-standard-WSL2"}'
        return None

    host = discover(runner=runner, system="Windows", context="host")
    assert host["gpu"]["value"][0]["vram_mib"] is None
    assert host["container_gpu"]["value"] is None
    container = discover(runner=lambda cmd: (1, ""), context="container")
    assert container["container_gpu"]["code"] == "container_gpu_unavailable"


def test_atomic_save_confirmation_reconfigure_and_failure_preserve(tmp_path, monkeypatch):
    config = from_dict({"resources": {"max_visits": 17}})
    path = tmp_path / "node.json"
    with pytest.raises(ConfigError, match="confirmation_required"):
        save_config(config, path, confirmed=False)
    assert not path.exists()
    save_config(config, path, confirmed=True)
    original = path.read_bytes()
    with pytest.raises(ConfigError, match="reconfigure_required"):
        save_config(from_dict({}), path, confirmed=True)
    import variko_katago_node.onboarding.storage as storage

    monkeypatch.setattr(storage.os, "replace", lambda *args: (_ for _ in ()).throw(OSError()))
    with pytest.raises(ConfigError, match="configuration_write_failed"):
        save_config(from_dict({}), path, confirmed=True, reconfigure=True)
    assert path.read_bytes() == original
    assert not list(tmp_path.glob("*.tmp"))


def test_credential_is_separate_protected_and_backup_preserved(tmp_path):
    path = tmp_path / "node.json"
    cfg = from_dict({"connection": {"mode": "coordinator", "endpoint": "wss://example.test/node"}})
    save_config(cfg, path, confirmed=True, secret="synthetic-secret")
    saved = load_config(path)
    assert "synthetic-secret" not in path.read_text()
    token_path = Path(saved.connection["token_file"])
    assert token_path.read_text() == "synthetic-secret"
    previous = path.read_bytes()
    save_config(from_dict({}), path, confirmed=True, reconfigure=True)
    assert path.with_suffix(".json.bak").read_bytes() == previous
    assert token_path.read_text() == "synthetic-secret"


def test_download_integrity_interruption_and_cleanup(tmp_path):
    import hashlib

    dest = tmp_path / "synthetic-model.bin"
    digest = hashlib.sha256(b"synthetic").hexdigest()
    download(
        "https://example.test/model",
        dest,
        digest,
        opener=lambda *_a, **_kw: io.BytesIO(b"synthetic"),
    )
    assert dest.read_bytes() == b"synthetic"
    with pytest.raises(ArtifactError, match="integrity"):
        download(
            "https://example.test/model", dest, digest, opener=lambda *_a, **_kw: io.BytesIO(b"bad")
        )
    assert dest.read_bytes() == b"synthetic"

    class Interrupted(io.BytesIO):
        def read(self, *args):
            raise OSError("synthetic-private-url")

    with pytest.raises(ArtifactError, match="download_failed"):
        download(
            "https://example.test/model", dest, digest, opener=lambda *_a, **_kw: Interrupted()
        )
    assert not list(tmp_path.glob("*.part"))
    with pytest.raises(ArtifactError, match="https_required"):
        download("http://example.test/model", dest, digest)


async def test_wizard_offline_cancel_eof_and_profile_reuse(tmp_path):
    path = tmp_path / "node.json"
    answers = iter(["normal", "local", "", "yes", "none"])
    output = []
    wizard = Wizard(
        path, ask=lambda _q: next(answers), tell=output.append, probe=lambda: {"context": "host"}
    )
    result = await wizard.run()
    assert result["status"] == "configured_local_testing"
    assert load_config(path).policy.max_visits == 200
    assert wizard.state == "configured"
    before = path.read_bytes()
    wizard = Wizard(path, ask=lambda _q: (_ for _ in ()).throw(EOFError()), tell=output.append)
    assert (await wizard.run(reconfigure=True))["status"] == "cancelled"
    assert path.read_bytes() == before


async def test_wizard_no_confirmation_no_change_and_synthetic_classification(tmp_path):
    path = tmp_path / "node.json"
    responses = iter(["background", "local", "", "no"])
    w = Wizard(path, ask=lambda _q: next(responses), tell=lambda _m: None, probe=lambda: {})
    assert (await w.run())["status"] == "cancelled"
    assert not path.exists()
    responses = iter(["background", "local", "", "yes", "smoke"])
    w = Wizard(
        path,
        ask=lambda _q: next(responses),
        tell=lambda _m: None,
        probe=lambda: {},
        smoke_check=lambda: _synthetic(),
    )
    result = await w.run()
    assert result["check"]["mode"] == "synthetic"
    assert result["real_gpu_verified"] is False


async def _synthetic():
    return {"mode": "synthetic"}


def test_doctor_sanitized_readonly_and_no_benchmark(tmp_path):
    path = tmp_path / "node.json"
    cfg = from_dict(
        {
            "resources": {"max_visits": 17},
            "connection": {
                "mode": "coordinator",
                "endpoint": "wss://private.example.test/node",
                "token_file": str(tmp_path / "private-secret.txt"),
            },
        }
    )
    save_config(cfg, path, confirmed=True)
    before = path.read_bytes()
    result = doctor(path, probe=lambda: {"context": "host", "gpu": {"value": None}})
    raw = json.dumps(result)
    assert "private.example" not in raw
    assert "private-secret" not in raw
    assert "credential_unavailable" in raw
    assert result["configuration"]["max_visits"] == 17
    assert result["real_gpu_verified"] is False
    assert path.read_bytes() == before
