"""Opt-in actual CPU distribution image/package check; no GPU or site needed."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("KATAGO_RUN_CONTAINER") != "1",
    reason="Opt in with KATAGO_RUN_CONTAINER=1 and a prepared Linux wheelhouse",
)


def docker(*args):
    return subprocess.run(
        ["docker.exe" if os.name == "nt" else "docker", *args],
        capture_output=True,
        text=True,
        timeout=180,
    )


def test_cpu_image_installs_current_package_and_detects_checkout_drift_without_vault_change(
    tmp_path,
):
    wheels = Path("artifacts/ssh-wheelhouse").resolve()
    if not wheels.is_dir():
        pytest.skip("Prepare Linux wheels with the documented opt-in wheel download")
    image = "variko-katago-node:cpu-connect-test"
    build = docker(
        "build",
        "--build-context",
        f"wheelhouse={wheels}",
        "--target",
        "offline",
        "-f",
        "deploy/Dockerfile",
        "-t",
        image,
        ".",
    )
    assert build.returncode == 0, "offline_cpu_build_failed"
    checkout = tmp_path / "checkout"
    shutil.copytree(
        "src/variko_katago_node",
        checkout / "src/variko_katago_node",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    local = checkout / "local"
    local.mkdir()
    (local / "node.toml").write_bytes(b"synthetic-config-marker")
    pairing = local / "pairing"
    pairing.mkdir()
    (pairing / "device.json").write_bytes(b"synthetic-vault-marker")
    before = {
        path.name: path.read_bytes() for path in (local / "node.toml", pairing / "device.json")
    }

    def run():
        return docker(
            "run",
            "--rm",
            "--mount",
            f"type=bind,source={checkout},target=/workspace",
            image,
            "runtime-status",
        )

    status = run()
    assert status.returncode == 0, "installed_runtime_check_failed"
    current = json.loads(status.stdout)
    assert current["status"] == "match"
    assert current["installed_package_digest"] == current["checkout_package_digest"]
    assert set(current["contracts"]) == {"compute", "pairing"}
    (checkout / "src/variko_katago_node/__init__.py").write_text("VERSION='stale'\n")
    stale = run()
    assert stale.returncode == 3
    assert json.loads(stale.stdout)["status"] == "mismatch"
    assert {
        path.name: path.read_bytes() for path in (local / "node.toml", pairing / "device.json")
    } == before
