import asyncio

import pytest

from variko_katago_node.config import EngineConfig, from_dict, load_config
from variko_katago_node.onboarding.calibration import calibrate
from variko_katago_node.onboarding.storage import save_config


def configured(tmp_path):
    data = from_dict({}).to_dict()
    from dataclasses import asdict

    cfg = tmp_path / "engine.cfg"
    cfg.write_text(
        "numAnalysisThreads = 2\nnumSearchThreadsPerAnalysisThread = 1\nnnMaxBatchSize = 8\n"
    )
    data["engine"] = asdict(
        EngineConfig(str(tmp_path / "katago"), str(cfg), str(tmp_path / "model"), "a" * 64)
    )
    data["resources"]["max_concurrent"] = 1
    p = tmp_path / "node.toml"
    save_config(from_dict(data), p, confirmed=True)
    return p


async def test_comparative_calibration_explicit_apply_preserves_bindings_limits(tmp_path):
    path = configured(tmp_path)
    before = path.read_bytes()
    calls = []

    async def measure(config):
        assert config.policy.max_concurrent == 1
        calls.append(config)
        return {"visits_per_second": len(calls) * 10, "seconds": 0.1, "rss_bytes": 100}

    report = await calibrate(path, measure=measure)
    assert len(calls) >= 2 and report["applied"] is False
    assert path.read_bytes() == before
    report = await calibrate(path, measure=measure, apply=True)
    assert report["applied"]
    saved = load_config(path)
    assert saved.policy.max_concurrent == 1
    assert saved.engine.model_sha256 == "a" * 64
    assert path.with_suffix(".toml.bak").read_bytes() == before


async def test_calibration_cancel_preserves_previous_config_and_cleans_candidates(tmp_path):
    path = configured(tmp_path)
    before = path.read_bytes()
    entered = asyncio.Event()

    async def measure(_config):
        entered.set()
        await asyncio.sleep(60)

    task = asyncio.create_task(calibrate(path, measure=measure, apply=True))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert path.read_bytes() == before
    assert not list(tmp_path.glob("calibration-*.tmp"))
