import json
import os
import shutil
import subprocess

import pytest

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows host launcher requires Windows")


@pytest.fixture(scope="module")
def fake_host_tools(tmp_path_factory):
    """Native stderr reproduces Windows PowerShell's NativeCommandError without Docker."""
    directory = tmp_path_factory.mktemp("host-tools")
    source = directory / "tools.cs"
    source.write_text(
        r"""
using System;
using System.IO;
class HostTools {
    static int Main(string[] args) {
        string name = Path.GetFileNameWithoutExtension(Environment.GetCommandLineArgs()[0]);
        if (name == "wsl") { Console.WriteLine("WSL version: 2.0.0"); return 0; }
        if (name == "nvidia-smi") { Console.WriteLine("Fixture GPU, 12288, 999.0"); return 0; }
        File.AppendAllText(Environment.GetEnvironmentVariable("NODE_TEST_DOCKER_LOG"),
                           String.Join(" ", args) + Environment.NewLine);
        if (args[0] == "info") {
            Console.WriteLine("{\"OSType\":\"linux\",\"KernelVersion\":\"fixture-WSL2\"}");
            return 0;
        }
        if (args[0] == "image") {
            if (Environment.GetEnvironmentVariable("NODE_TEST_IMAGE_EXISTS") == "1") {
                Console.WriteLine("{\"Id\":\"fixture-existing-image\"}"); return 0;
            }
            Console.Error.WriteLine("Error response from daemon: No such image: fixture");
            return 1;
        }
        if (args[0] == "run" && Array.Exists(args, x => x == "runtime-status")) {
            var status = Environment.GetEnvironmentVariable("NODE_TEST_RUNTIME_STATUS");
            if (String.IsNullOrEmpty(status)) status = "match";
            Console.WriteLine("{\"status\":\"" + status + "\"}");
            return 0;
        }
        return 0;
    }
}
""",
        encoding="utf-8",
    )
    env = {
        **os.environ,
        "NODE_TEST_SOURCE": str(source),
        "NODE_TEST_EXE": str(directory / "docker.exe"),
    }
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Add-Type -Path $env:NODE_TEST_SOURCE -OutputAssembly $env:NODE_TEST_EXE -OutputType ConsoleApplication",
        ],
        env=env,
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    for name in ("wsl.exe", "nvidia-smi.exe"):
        shutil.copyfile(directory / "docker.exe", directory / name)
    return directory


@pytest.mark.parametrize("rebuild,expected_exit", [(False, 2), (True, 0)])
def test_existing_image_mismatch_requires_explicit_state_preserving_rebuild(
    tmp_path, fake_host_tools, rebuild, expected_exit
):
    root = tmp_path / "node"
    scripts = root / "deploy/windows"
    scripts.mkdir(parents=True)
    shutil.copyfile("deploy/windows/bootstrap.ps1", scripts / "bootstrap.ps1")
    local = root / "local"
    local.mkdir()
    vault = local / "device.fixture"
    vault.write_bytes(b"synthetic-private-state-marker")
    before = vault.read_bytes()
    log = tmp_path / "docker-calls.txt"
    env = {
        **os.environ,
        "PATH": str(fake_host_tools) + os.pathsep + os.environ["PATH"],
        "NODE_TEST_DOCKER_LOG": str(log),
        "NODE_TEST_IMAGE_EXISTS": "1",
        "NODE_TEST_RUNTIME_STATUS": "mismatch" if not rebuild else "match",
    }
    args = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(scripts / "bootstrap.ps1"),
        "-Cpu",
        "-ConnectionStatus",
    ]
    if rebuild:
        args.append("-Rebuild")
    result = subprocess.run(args, env=env, capture_output=True, timeout=30)
    assert result.returncode == expected_exit, result.stderr.decode(errors="replace")
    calls = log.read_text().splitlines()
    assert any("runtime-status" in call for call in calls)
    assert any(call.startswith("build ") for call in calls) == rebuild
    assert vault.read_bytes() == before


def test_missing_image_read_only_connection_status_never_builds_or_creates_vault(
    tmp_path, fake_host_tools
):
    root = tmp_path / "node"
    scripts = root / "deploy/windows"
    scripts.mkdir(parents=True)
    shutil.copyfile("deploy/windows/bootstrap.ps1", scripts / "bootstrap.ps1")
    log = tmp_path / "docker-calls.txt"
    env = {
        **os.environ,
        "PATH": str(fake_host_tools) + os.pathsep + os.environ["PATH"],
        "NODE_TEST_DOCKER_LOG": str(log),
    }
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(scripts / "bootstrap.ps1"),
            "-Cpu",
            "-ConnectionStatus",
        ],
        env=env,
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 2
    assert b"image is missing" in result.stdout
    assert not any(line.startswith(("build ", "run ")) for line in log.read_text().splitlines())
    assert not (root / "local").exists()


@pytest.mark.parametrize("answer,exit_code", [("no", 2), ("yes", 0)])
def test_missing_image_stderr_reaches_build_choice(tmp_path, fake_host_tools, answer, exit_code):
    root = tmp_path / "node"
    scripts = root / "deploy/windows"
    scripts.mkdir(parents=True)
    shutil.copyfile("deploy/windows/bootstrap.ps1", scripts / "bootstrap.ps1")
    log = tmp_path / "docker-calls.txt"
    env = {
        **os.environ,
        "PATH": str(fake_host_tools) + os.pathsep + os.environ["PATH"],
        "NODE_TEST_DOCKER_LOG": str(log),
    }
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(scripts / "bootstrap.ps1"),
            "-Cpu",
        ],
        input=(answer + "\n").encode(),
        env=env,
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == exit_code, result.stderr.decode(errors="replace")
    assert b"NativeCommandError" not in result.stderr
    calls = log.read_text().splitlines()
    assert "image inspect variko-katago-node:cpu" in calls
    if answer == "yes":
        assert "build -f deploy/Dockerfile -t variko-katago-node:cpu ." in calls
        assert any(line.startswith("run ") for line in calls)
    else:
        assert not any(line.startswith(("build ", "run ")) for line in calls)
        assert not (root / "local").exists()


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


@pytest.mark.parametrize("cpu", [False, True])
def test_bootstrap_ready_offers_build_and_setup_without_claiming_gpu(tmp_path, cpu):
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
            *(["-Cpu"] if cpu else []),
        ],
        capture_output=True,
        timeout=15,
    )
    assert r.returncode == 0, r.stderr.decode(errors="replace")
    report = json.loads(r.stdout.decode("utf-8-sig"))
    assert report["real_gpu_verified"] is False
    assert report["container_gpu"] == "unverified"
    image = "variko-katago-node:cpu" if cpu else "variko-katago-node:gpu"
    dockerfile = "deploy/Dockerfile" if cpu else "deploy/Dockerfile.gpu"
    build, setup = report["next_steps"]
    assert build["action"] == "build_container"
    for shell in ("powershell", "git_bash"):
        assert build[shell] == f"docker.exe build -f {dockerfile} -t {image} ."
    assert setup["powershell"] == r".\setup.cmd" + (" -Cpu" if cpu else "")
    assert setup["git_bash"] == "./setup.sh" + (" -Cpu" if cpu else "")
    human = subprocess.run(
        [arg for arg in r.args if arg != "-Json"], capture_output=True, timeout=15
    )
    text = human.stdout.decode("utf-8-sig")
    assert human.returncode == 0
    assert "check passed" in text.lower()
    assert build["git_bash"] in text and setup["git_bash"] in text
    assert "Rerun in" not in text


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
    assert report["next_steps"] == []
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
