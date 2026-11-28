import json
import subprocess
import sys

import pytest

from variko_katago_node.config import ConfigError, from_dict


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
