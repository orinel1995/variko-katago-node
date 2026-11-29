import hashlib
import io
import zipfile

import pytest

from variko_katago_node.config import load_config
from variko_katago_node.onboarding.baseline import Baseline, extract_safe
from variko_katago_node.onboarding.quick import QuickSetup
from variko_katago_node.pairing.contract import PairingError


def test_baseline_install_pins_artifacts_and_reuses_them(tmp_path):
    engine = io.BytesIO()
    with zipfile.ZipFile(engine, "w") as archive:
        archive.writestr("katago", b"synthetic-engine")
    blobs = {
        "https://example.test/engine.zip": engine.getvalue(),
        "https://example.test/model.bin.gz": b"synthetic-model",
    }
    catalogue = {
        "engine_version": "1.16.5",
        "model": {
            "id": "synthetic-model",
            "url": "https://example.test/model.bin.gz",
            "sha256": hashlib.sha256(b"synthetic-model").hexdigest(),
        },
        "assets": {
            "linux-cpu": {
                "url": "https://example.test/engine.zip",
                "sha256": hashlib.sha256(engine.getvalue()).hexdigest(),
                "executable": "katago",
            }
        },
    }
    calls = []

    def fetch(url, dest, digest):
        calls.append(url)
        assert hashlib.sha256(blobs[url]).hexdigest() == digest
        dest.write_bytes(blobs[url])

    messages = []
    installer = Baseline(tmp_path, catalogue=catalogue, fetch=fetch, tell=messages.append)
    config = installer.install(platform_key="linux-cpu")
    assert config.model_sha256 == catalogue["model"]["sha256"]
    assert config.backend == "cpu"
    assert installer.install(platform_key="linux-cpu") == config
    assert len(calls) == 2
    assert [message["artifact"] for message in messages] == ["engine", "model"]
    assert all(message["status"] == "downloading" for message in messages)


@pytest.mark.parametrize("name", ["../escape", "/absolute", "C:/host/path"])
def test_archive_cannot_write_outside_owned_directory(tmp_path, name):
    path = tmp_path / "bad.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(name, "synthetic")
    with pytest.raises(PairingError, match="unsafe_engine_archive"):
        extract_safe(path, tmp_path / "out")


async def test_quick_first_run_no_calibration_and_completion_instruction(tmp_path):
    seen, calls = [], []

    async def install():
        from variko_katago_node.config import EngineConfig

        return EngineConfig(
            str(tmp_path / "katago"),
            str(tmp_path / "analysis.cfg"),
            str(tmp_path / "model"),
            "a" * 64,
        )

    async def check(config):
        calls.append(config)
        return {"mode": "real-engine", "termination_reason": "completed"}

    setup = QuickSetup(
        tmp_path / "node.toml",
        install=install,
        quick_check=check,
        tell=seen.append,
        ask=lambda _q: "",
        container=True,
    )
    result = await setup.run()
    assert result["status"] == "locally_ready_disconnected"
    assert len(calls) == 1
    assert load_config(tmp_path / "node.toml").policy.max_concurrent == 2
    assert load_config(tmp_path / "node.toml").policy.max_time == 300
    assert any("setup.cmd -Calibrate" in str(x) for x in seen)


async def test_failed_quick_check_does_not_report_ready_or_replace_previous(tmp_path):
    from variko_katago_node.config import from_dict
    from variko_katago_node.onboarding.storage import save_config

    p = tmp_path / "node.toml"
    save_config(from_dict({}), p, confirmed=True)
    before = p.read_bytes()

    async def install():
        return None

    async def fail(_config):
        raise PairingError("engine_startup_failed")

    result = await QuickSetup(
        p, install=install, quick_check=fail, tell=lambda _m: None, ask=lambda _q: ""
    ).run(reconfigure=True)
    assert result["status"] == "needs_action"
    assert p.read_bytes() == before


async def test_setup_download_failure_names_artifact_and_does_not_claim_checked_profile(tmp_path):
    from variko_katago_node.onboarding.artifacts import ArtifactError

    messages = []

    async def install():
        error = ArtifactError("download_failed", reason="http_error", http_status=403)
        error.details["artifact"] = "model"
        raise error

    result = await QuickSetup(tmp_path / "node.toml", install=install, tell=messages.append).run()
    assert result["status"] == "needs_action"
    assert result["stage"] == "installing_baseline"
    assert result["details"] == {"reason": "http_error", "http_status": 403, "artifact": "model"}
    assert "403" in result["remedy"]
    assert "checked base profile works" not in str(messages)
    assert any("calibrate" in str(message) for message in messages)
    assert not (tmp_path / "node.toml").exists()
