import json
import sys

import pytest

from variko_katago_node.config import EngineConfig
from variko_katago_node.engine import Engine, EngineError


@pytest.mark.parametrize("appimage", [True, False])
def test_engine_command_uses_extract_and_run_only_for_appimage(tmp_path, appimage):
    executable = tmp_path / "katago"
    executable.write_bytes(b"\x7fELF\x02\x01\x01\x00AI\x02" if appimage else b"MZordinary-exe")
    config = EngineConfig(str(executable), "analysis.cfg", "model.bin.gz", "a" * 64)
    command = config.command()
    assert command[0] == str(executable)
    if appimage:
        assert command[1:3] == ["--appimage-extract-and-run", "analysis"]
    else:
        assert command[1] == "analysis"
        assert "--appimage-extract-and-run" not in command
    assert command[command.index("-model") + 1] == "model.bin.gz"


def test_managed_command_forces_black_after_operator_configuration(tmp_path):
    config_path = tmp_path / "analysis.cfg"
    config_path.write_text("reportAnalysisWinratesAs = WHITE\n")
    config = EngineConfig("katago", str(config_path), "model.bin.gz", "a" * 64)
    assert config.command()[-2:] == ["-override-config", "reportAnalysisWinratesAs=BLACK"]


async def test_only_ready_managed_engine_advertises_black_reporting(bundle_configured):
    engine, resources, _ = bundle_configured(human=False)
    assert "score_perspective" not in resources.capabilities
    async with engine:
        assert engine.command[-2:] == ["-override-config", "reportAnalysisWinratesAs=BLACK"]
        assert resources.capabilities["score_perspective"] == "BLACK"
    assert "score_perspective" not in resources.capabilities


async def test_unmanaged_ready_engine_does_not_claim_black_reporting(fake_command):
    from variko_katago_node.resources import Policy, Resources

    resources = Resources(Policy())
    async with Engine(fake_command) as engine:
        resources.bind_engine(engine)
        assert "score_perspective" not in resources.capabilities


async def test_startup_failure_classifies_fuse_without_logging_stderr():
    engine = Engine(
        [
            sys.executable,
            "-c",
            "import sys; sys.stderr.write('private-token Cannot mount AppImage https://private.test/?secret=1'); sys.exit(127)",
        ]
    )
    with pytest.raises(EngineError) as caught:
        await engine.start()
    error = caught.value
    assert str(error) == "engine_startup_failed"
    assert error.details["reason"] == "appimage_requires_fuse"
    assert error.details["exit_code"] == 127
    assert "extract-and-run" in error.remedy
    assert "private" not in json.dumps(error.details)
    assert all(task.done() for task in engine.tasks)


async def test_startup_timeout_has_a_distinct_safe_reason():
    engine = Engine([sys.executable, "-c", "import time; time.sleep(60)"], startup_timeout=0.05)
    with pytest.raises(EngineError) as caught:
        await engine.start()
    assert caught.value.details["reason"] == "startup_timeout"
    assert caught.value.details["startup_action"] == "query_version"
    assert engine.process.returncode is not None


async def test_missing_executable_does_not_disclose_path(tmp_path):
    engine = Engine([str(tmp_path / "private-engine-missing")])
    with pytest.raises(EngineError) as caught:
        await engine.start()
    assert caught.value.details["reason"] == "engine_spawn_failed"
    assert "private" not in json.dumps(caught.value.details)
