import json
import os
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows host launcher requires Windows")


@pytest.mark.parametrize("terminal", ["cmd", "powershell", "gitbash"])
def test_launcher_missing_prerequisites_with_spaced_unicode_path(tmp_path, terminal):
    root = tmp_path / "node с пробелами"
    script_dir = root / "deploy/windows"
    script_dir.mkdir(parents=True)
    shutil.copyfile("setup.cmd", root / "setup.cmd")
    if terminal == "gitbash":
        shutil.copyfile("setup.sh", root / "setup.sh")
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
    elif terminal == "powershell":
        command = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "& $env:NODE_TEST_LAUNCHER -Doctor -Json -ProbeFixture $env:NODE_TEST_FIXTURE; exit $LASTEXITCODE",
        ]
    else:
        bash = shutil.which("bash.exe")
        if not bash or "git" not in bash.lower():
            pytest.skip("Git Bash is not installed")
        command = [
            bash,
            "--noprofile",
            "--norc",
            "-c",
            './setup.sh -Doctor -Json -ProbeFixture "$NODE_TEST_FIXTURE"',
        ]
    env = {**os.environ, "NODE_TEST_LAUNCHER": str(launcher), "NODE_TEST_FIXTURE": str(fixture)}
    r = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=15)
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


def host_report(tmp_path, **changes):
    facts = {
        "docker_cli_available": False,
        "winget_available": True,
        "docker_linux": False,
        "docker_os_type": None,
        "docker_wsl2": False,
        "wsl_available": False,
        "nvidia_visible": False,
    }
    facts.update(changes)
    fixture = tmp_path / "facts.json"
    fixture.write_text(json.dumps(facts), encoding="utf-8")
    command = [
        "powershell.exe",
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        "deploy/windows/bootstrap.ps1",
        "-Doctor",
        "-ProbeFixture",
        str(fixture),
    ]
    result = subprocess.run([*command, "-Json"], capture_output=True, timeout=15)
    assert result.returncode == 2, result.stderr.decode(errors="replace")
    return json.loads(result.stdout.decode("utf-8-sig")), command


def test_missing_dependencies_offer_both_shells_without_installing(tmp_path):
    report, _ = host_report(tmp_path)
    remedies = {item["code"]: item for item in report["remedies"]}
    assert set(remedies) == {"docker_missing", "wsl_missing", "nvidia_unavailable"}
    for shell in ("powershell", "git_bash"):
        assert any("winget.exe install" in cmd for cmd in remedies["docker_missing"][shell])
        assert "wsl.exe --install --no-distribution" in remedies["wsl_missing"][shell]
        assert "nvidia-smi.exe" in remedies["nvidia_unavailable"][shell]
    assert remedies["wsl_missing"]["requires_admin"] is True
    assert "restart" in remedies["wsl_missing"]["notes"].lower()
    assert report["rerun"]["powershell"] == r".\setup.cmd -Doctor"
    assert report["rerun"]["git_bash"] == "./setup.sh -Doctor"
    assert not (tmp_path / "local").exists()


@pytest.mark.parametrize(
    "facts,expected",
    [
        ({"docker_cli_available": True}, "docker_unavailable"),
        ({"docker_cli_available": True, "docker_os_type": "windows"}, "docker_windows_mode"),
    ],
)
def test_existing_docker_is_not_reinstalled(tmp_path, facts, expected):
    report, _ = host_report(tmp_path, **facts)
    docker = report["remedies"][0]
    assert docker["code"] == expected
    for shell in ("powershell", "git_bash"):
        assert not any("install" in cmd for cmd in docker[shell])
    if expected == "docker_unavailable":
        assert "docker.exe desktop start" in docker["powershell"]
    else:
        assert "Linux containers" in docker["notes"]


def test_missing_winget_offers_official_installer_in_both_shells(tmp_path):
    report, _ = host_report(tmp_path, winget_available=False)
    docker = report["remedies"][0]
    for shell in ("powershell", "git_bash"):
        assert not any("winget.exe install" in cmd for cmd in docker[shell])
        assert any(
            "https://docs.docker.com/desktop/setup/install/windows-install/" in cmd
            for cmd in docker[shell]
        )


def test_doctor_human_output_displays_copyable_shell_commands(tmp_path):
    _, command = host_report(tmp_path)
    result = subprocess.run(command, capture_output=True, timeout=15)
    output = result.stdout.decode("utf-8-sig")
    assert result.returncode == 2
    assert "PowerShell:" in output and "Git Bash:" in output
    assert "winget.exe install" in output
    assert "wsl.exe --install --no-distribution" in output
    assert "administrator" in output.lower()
    assert "./setup.sh -Doctor" in output
