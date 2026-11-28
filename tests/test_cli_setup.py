import json
import subprocess
import sys

from variko_katago_node.config import from_dict
from variko_katago_node.onboarding.storage import save_config


def call(*args, stdin=""):
    return subprocess.run(
        [sys.executable, "-m", "variko_katago_node", *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_headless_setup_and_run_never_prompt(tmp_path):
    target = str(tmp_path / "missing.toml")
    r = call("setup", "--config", target)
    assert r.returncode == 2
    assert json.loads(r.stdout)["error"] == "setup_requires_tty"
    r = call("run", "--config", target)
    assert r.returncode == 2
    assert json.loads(r.stdout)["remedy"].endswith("setup")


def test_noninteractive_shared_writer_doctor_and_explicit_reconfigure(tmp_path):
    draft, target = tmp_path / "draft.json", tmp_path / "node.toml"
    save_config(from_dict({"resources": {"max_visits": 23}}), draft, confirmed=True)
    r = call("setup", "--from-config", str(draft), "--config", str(target), "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    before = target.read_bytes()
    d = call("doctor", "--config", str(target), "--json")
    assert d.returncode == 0
    report = json.loads(d.stdout)
    assert report["configuration"]["max_visits"] == 23
    assert target.read_bytes() == before
    r = call("setup", "--from-config", str(draft), "--config", str(target), "--yes")
    assert r.returncode == 2
    assert json.loads(r.stdout)["error"] == "reconfigure_required"


def test_control_preserves_config_and_normal_run_has_no_dialogue(tmp_path):
    target = tmp_path / "node.toml"
    save_config(from_dict({}), target, confirmed=True)
    before = target.read_bytes()
    r = call("control", "pause", "--config", str(target))
    assert r.returncode == 0
    assert target.read_bytes() == before
    assert json.loads(target.with_suffix(".toml.control").read_text())["action"] == "pause"
    assert call("run", "--config", str(target)).returncode == 2
