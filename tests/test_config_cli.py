import json
import subprocess
import sys

import pytest

from variko_katago_node.config import ConfigError, from_dict


def test_existing_short_time_ceiling_survives_config_round_trip(tmp_path):
    from variko_katago_node.config import load_config
    from variko_katago_node.onboarding.storage import save_config
    from variko_katago_node.resources import Resources

    path = tmp_path / "node.toml"
    save_config(from_dict({"resources": {"max_time": 3}}), path, confirmed=True)
    config = load_config(path)
    query = {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9}
    permit = Resources(config.policy).admit(query, {"maxVisits": 1000, "maxTime": 300})
    assert permit.requested["maxTime"] == 300
    assert permit.accepted["maxTime"] == 3
    permit.release()


def test_offline_configuration_and_transport_security():
    c = from_dict({"schema_version": 1, "connection": {"mode": "local"}})
    assert c.engine is None
    assert c.policy.max_concurrent == 2
    with pytest.raises(ConfigError, match="insecure_endpoint"):
        from_dict({"connection": {"mode": "coordinator", "endpoint": "ws://example.test"}})
    with pytest.raises(ConfigError, match="unknown"):
        from_dict({"resources": {"gpu_percent": 50}})


def test_real_check_missing_config_fails_without_fake_fallback():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "variko_katago_node",
            "check",
            "--real-engine",
            "--config",
            "local/does-not-exist.toml",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    out = json.loads(result.stdout)
    assert out["error"] == "configuration_unavailable"
    assert "SYNTHETIC" not in result.stdout
