import asyncio
import hashlib
import json

import pytest

from variko_katago_node.config import ConfigError, from_dict, load_config
from variko_katago_node.engine import Engine, EngineError
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.onboarding.wizard import Wizard
from variko_katago_node.resources import Policy, Resources


def engine_config(tmp_path):
    files = []
    for name in ["katago", "analysis.cfg", "model.bin"]:
        path = tmp_path / name
        path.write_bytes(b"synthetic")
        files.append(str(path))
    return from_dict(
        {
            "engine": {
                "executable": files[0],
                "config": files[1],
                "model": files[2],
                "model_sha256": hashlib.sha256(b"synthetic").hexdigest(),
            }
        }
    )


async def test_reconfigure_defaults_preserve_manual_profile_engine_and_connection(tmp_path):
    path = tmp_path / "node.toml"
    cfg = engine_config(tmp_path).to_dict()
    cfg["resources"]["max_visits"] = 17
    cfg["connection"] = {"mode": "coordinator", "endpoint": "wss://example.test"}
    save_config(from_dict(cfg), path, confirmed=True)
    answers = iter(["", "", "", "yes", "none"])
    result = await Wizard(
        path, ask=lambda _q: next(answers), tell=lambda _m: None, probe=lambda: {}
    ).run(reconfigure=True)
    assert result["status"] == "locally_configured_disconnected"
    saved = load_config(path)
    assert saved.policy.max_visits == 17
    assert saved.engine == from_dict(cfg).engine
    assert saved.connection == cfg["connection"]


async def test_failed_real_checker_reports_stage_and_keeps_valid_saved_config(tmp_path):
    path = tmp_path / "node.json"
    save_config(engine_config(tmp_path), path, confirmed=True)
    before = path.read_bytes()

    async def broken(config):
        raise EngineError("engine_startup_failed")

    answers = iter(["keep", "keep", "", "yes", "real"])
    wizard = Wizard(
        path,
        ask=lambda _q: next(answers),
        tell=lambda _m: None,
        probe=lambda: {},
        real_checker=broken,
    )
    result = await wizard.run(reconfigure=True)
    assert result["status"] == "needs_action"
    assert result["stage"] == "validating"
    assert result["error"] == "engine_startup_failed"
    assert path.read_bytes() == before


async def test_cancel_calibration_cleans_engine_and_permits(tmp_path, fake_command):
    path = tmp_path / "node.json"
    save_config(engine_config(tmp_path), path, confirmed=True)
    entered = asyncio.Event()
    owner = Resources(Policy())
    engine = Engine([*fake_command, "--hang"], stop_timeout=0.05)

    async def calibrate(config):
        assert config.policy.max_visits <= 200
        assert config.policy.max_time <= 3
        async with engine:
            h = await owner.execute(
                engine,
                owner.admit(
                    {
                        "moves": [],
                        "rules": "chinese",
                        "komi": 7.5,
                        "boardXSize": 9,
                        "boardYSize": 9,
                    },
                    {"maxVisits": 10, "maxTime": 1},
                ),
            )
            entered.set()
            await h.wait()

    answers = iter(["keep", "keep", "", "yes", "calibrate"])
    wizard = Wizard(
        path,
        ask=lambda _q: next(answers),
        tell=lambda _m: None,
        probe=lambda: {},
        real_checker=calibrate,
    )
    task = asyncio.create_task(wizard.run(reconfigure=True))
    await asyncio.wait_for(entered.wait(), 3)
    task.cancel()
    assert (await task)["status"] == "cancelled"
    assert owner.used == 0
    assert engine.process.returncode is not None


@pytest.mark.parametrize(
    "data",
    [
        {"schema_version": True},
        {"connection": []},
        {"engine": {"executable": 42}},
        {"ssh": {"host": "-oProxyCommand=bad"}},
        {"resources": {"disabled_fields": "moves"}},
    ],
)
def test_malformed_config_fails_with_safe_code(data):
    with pytest.raises(ConfigError):
        from_dict(json.loads(json.dumps(data)))
