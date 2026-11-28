import json
import os
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows host launcher requires Windows")


@pytest.mark.parametrize("terminal", ["cmd", "powershell"])
def test_launcher_missing_prerequisites_with_spaced_unicode_path(tmp_path, terminal):
    root = tmp_path / "node с пробелами"
    script_dir = root / "deploy/windows"
    script_dir.mkdir(parents=True)
    shutil.copyfile("setup.cmd", root / "setup.cmd")
    shutil.copyfile("deploy/windows/bootstrap.ps1", script_dir / "bootstrap.ps1")
    fixture = root / "fixture.json"
    fixture.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "context": "host",
                "os": "Windows",
                "docker_linux": False,
                "docker_wsl2": False,
                "wsl_available": False,
                "nvidia_visible": False,
            }
        ),
        encoding="utf-8",
    )
    launcher = root / "setup.cmd"
    if terminal == "cmd":
        # cmd /s /c takes one raw command string, not CRT backslash-escaped argv.
        command = f'cmd.exe /d /s /c ""{launcher}" -Doctor -Json -ProbeFixture "{fixture}""'
    else:
        command = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "& $env:NODE_TEST_LAUNCHER -Doctor -Json -ProbeFixture $env:NODE_TEST_FIXTURE; exit $LASTEXITCODE",
        ]
    env = {**os.environ, "NODE_TEST_LAUNCHER": str(launcher), "NODE_TEST_FIXTURE": str(fixture)}
    r = subprocess.run(command, env=env, capture_output=True, timeout=15)
    assert r.returncode == 2, r.stderr.decode(errors="replace")
    data = json.loads(r.stdout.decode("utf-8-sig"))
    assert data["status"] == "needs_prerequisites"
    assert data["context"] == "host"
    assert "Docker" in " ".join(data["recommendations"])
    assert not (root / "local").exists()


def test_bootstrap_ready_is_still_unverified_without_launch(tmp_path):
    fixture = tmp_path / "facts.json"
    fixture.write_text(
        json.dumps(
            {
                "docker_linux": True,
                "docker_wsl2": True,
                "wsl_available": True,
                "nvidia_visible": True,
            }
        )
    )
    r = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            "deploy/windows/bootstrap.ps1",
            "-Doctor",
            "-Json",
            "-ProbeFixture",
            str(fixture),
        ],
        capture_output=True,
        timeout=15,
    )
    assert r.returncode == 0, r.stderr.decode(errors="replace")
    report = json.loads(r.stdout.decode("utf-8-sig"))
    assert report["real_gpu_verified"] is False
    assert report["container_gpu"] == "unverified"
