import asyncio
import hashlib
import json

import pytest

from variko_katago_node.config import ConfigError, from_dict, load_config
from variko_katago_node.engine import Engine, EngineError
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.onboarding.wizard import Wizard
from variko_katago_node.resources import Policy, Resources


def test_private_directory_acl_can_be_reapplied_without_admin_privileges(tmp_path):
    import os
    import subprocess

    from variko_katago_node.onboarding.storage import protect

    directory = tmp_path / "ssh"
    directory.mkdir()
    child = directory / "synthetic-key"
    child.write_text("synthetic")
    protect(directory)
    protect(directory)
    protect(child)
    protect(child)
    assert child.read_text() == "synthetic"
    if os.name == "nt":
        script = (
            "$a=Get-Acl -LiteralPath $env:NODE_ACL_TEST_PATH; "
            "$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User; "
            "$rules=$a.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier]); "
            "if(-not $a.AreAccessRulesProtected -or $rules.Count -ne 1){exit 1}; "
            "if($rules[0].IdentityReference -ne $sid -or $rules[0].IsInherited){exit 2}; "
            "if($rules[0].FileSystemRights -ne 'FullControl'){exit 3}; "
            "if($rules[0].InheritanceFlags -ne 'ContainerInherit, ObjectInherit'){exit 4}"
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ, "NODE_ACL_TEST_PATH": str(directory)},
            capture_output=True,
            timeout=10,
        )
        assert result.returncode == 0, (
            "Directory ACL must remain owner-only and inherited by children"
        )
    else:
        assert directory.stat().st_mode & 0o777 == 0o700
        assert child.stat().st_mode & 0o777 == 0o600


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
