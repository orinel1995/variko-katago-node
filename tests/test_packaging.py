import hashlib
import json
import subprocess
import sys
from importlib.resources import files
from pathlib import Path


def test_protocol_snapshots_and_release_pins_do_not_drift():
    result = subprocess.run(
        [sys.executable, "tools/generate_protocol.py", "--check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    pins = json.loads(Path("protocol/v1/pins.json").read_text())
    assert pins["protocol"] == "1.0.0"
    for name, digest in pins["sha256"].items():
        assert hashlib.sha256(Path("protocol/v1", name).read_bytes()).hexdigest() == digest
        packaged = files("variko_katago_node.protocol").joinpath(name).read_bytes()
        assert hashlib.sha256(packaged).hexdigest() == digest
    assert len(pins["sha256"]) >= 20


def test_source_distribution_has_explicit_public_surface():
    manifest = Path("MANIFEST.in").read_text()
    assert "setup.cmd" in manifest
    assert "recursive-include protocol" in manifest
    assert "recursive-include deploy" in manifest
    assert Path(".github/workflows/tests.yml").is_file()
    assert Path("requirements.lock").is_file()


def test_pairing_public_package_pins_and_fixtures_match():
    result = subprocess.run(
        [sys.executable, "tools/generate_pairing.py", "--check"], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr
    root = Path("protocol/pairing/v1")
    pins = json.loads((root / "pins.json").read_text())
    assert pins["version"] == "1.0.0"
    for name, digest in pins["sha256"].items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
        assert (
            hashlib.sha256(
                files("variko_katago_node.pairing").joinpath("data", name).read_bytes()
            ).hexdigest()
            == digest
        )


def test_isolated_ssh_fixture_is_part_of_source_distribution_manifest():
    manifest = Path("MANIFEST.in").read_text(encoding="utf-8")
    assert "recursive-include tests/ssh Dockerfile sshd_config" in manifest
