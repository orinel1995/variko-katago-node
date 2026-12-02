import json
from pathlib import Path

import pytest

from variko_katago_node.config import ConfigError, load_config
from variko_katago_node.onboarding.storage import save_config


async def test_enable_disable_are_checked_atomic_and_preserve_installation(
    bundle_configured, tmp_path, monkeypatch
):
    from variko_katago_node.onboarding import human

    _, _, dual = bundle_configured()
    _, _, rl = bundle_configured(human=False)
    monkeypatch.setattr(
        human, "PIN", {"sha256": dual.engine.human_model_sha256, "id": "SYNTHETIC-human"}
    )
    path = tmp_path / "node.toml"
    save_config(rl, path, confirmed=True)
    pairing = tmp_path / "pairing"
    pairing.mkdir(exist_ok=True)
    vault = pairing / "device.json"
    vault.write_text("opaque-existing-vault-and-revocation-history")
    original = path.read_bytes()
    seen = []

    async def check(candidate):
        seen.append(candidate)
        if candidate.engine.human_model:
            assert candidate.engine.model == rl.engine.model
            assert candidate.policy.human_model
        return {
            "mode": "real-engine",
            "termination_reason": "completed",
            "engine": {
                "bundle": {"human_profiles": ["rank_5k"] if candidate.engine.human_model else []}
            },
        }

    async def fail(candidate):
        raise ConfigError("probe_failed")

    with pytest.raises(ConfigError, match="probe_failed"):
        await human.activate(path, model=dual.engine.human_model, check=fail)
    assert path.read_bytes() == original
    await human.activate(path, model=dual.engine.human_model, check=check)
    active = load_config(path)
    assert active.engine.human_model == dual.engine.human_model
    assert active.node_id == rl.node_id and active.policy.max_visits == rl.policy.max_visits
    assert "humanSLProfile" in active.policy.overrides
    await human.activate(path, disable=True, check=check)
    assert not load_config(path).engine.human_model
    assert not load_config(path).policy.human_model
    assert vault.read_text() == "opaque-existing-vault-and-revocation-history"
    assert len(seen) == 2


async def test_active_runtime_prevents_switch_and_doctor_stays_read_only(
    bundle_configured, tmp_path
):
    from variko_katago_node.onboarding.doctor import doctor
    from variko_katago_node.onboarding.human import activate
    from variko_katago_node.pairing.contract import PairingError
    from variko_katago_node.pairing.ownership import ExecutionLease

    _, _, cfg = bundle_configured()
    path = tmp_path / "node.toml"
    save_config(cfg, path, confirmed=True)
    before = path.read_bytes()
    with ExecutionLease(tmp_path / "pairing"):
        with pytest.raises(PairingError, match="device_already_running"):
            await activate(path, disable=True)
    report = doctor(path, probe=lambda: {})
    assert report["human_model"]["status"] == "unverified"
    assert cfg.engine.human_model not in json.dumps(report)
    assert path.read_bytes() == before


def test_fetch_reuses_verified_file_and_download_does_not_activate(
    bundle_configured, tmp_path, monkeypatch
):
    from variko_katago_node.onboarding import human

    _, _, cfg = bundle_configured()
    monkeypatch.setattr(
        human, "PIN", {"sha256": cfg.engine.human_model_sha256, "id": "SYNTHETIC-human"}
    )
    path = Path(cfg.engine.human_model)
    before = path.read_bytes()
    assert human.fetch(path)["status"] == "verified"
    assert path.read_bytes() == before


def test_bool_without_configured_model_is_explicit_error():
    from variko_katago_node.config import from_dict

    with pytest.raises(ConfigError, match="human_model_not_configured"):
        from_dict({"resources": {"human_model": True}})


async def test_quick_reconfigure_keeps_enabled_additional_model(bundle_configured, tmp_path):
    from dataclasses import replace

    from variko_katago_node.onboarding.quick import QuickSetup

    _, _, config = bundle_configured()
    path = tmp_path / "node.toml"
    save_config(config, path, confirmed=True)

    async def install():
        return replace(config.engine, human_model="", human_model_sha256="")

    async def check(candidate):
        assert candidate.engine.human_model == config.engine.human_model
        return {"mode": "real-engine", "termination_reason": "completed"}

    result = await QuickSetup(
        path, install=install, quick_check=check, ask=lambda _: "", tell=lambda _: None
    ).run(reconfigure=True)
    assert result["status"] == "locally_ready_disconnected"
    assert load_config(path).engine.human_model == config.engine.human_model
