import json
import subprocess
import sys

from test_pairing_store_client import grant

from variko_katago_node.pairing.store import Store


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "variko_katago_node", *args],
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_bindings_list_revoke_offline_and_doctor_are_sanitized(tmp_path):
    directory = tmp_path / "pairing"
    store = Store(directory)
    request = store.new_request("https://site.example.test")
    store.add_binding(request["request_id"], grant(request["request_id"]))
    result = cli("bindings", "list", "--state-dir", str(directory))
    assert result.returncode == 0, result.stdout
    assert "x" * 48 not in result.stdout and "binding_one" not in result.stdout
    assert json.loads(result.stdout)["bindings"][0]["number"] == 1
    result = cli("bindings", "revoke", "1", "--state-dir", str(directory), "--offline")
    assert result.returncode == 0, result.stdout
    assert Store(directory).list_bindings()[0]["status"] == "revoked"
    before = store.path.read_bytes()
    result = cli(
        "doctor", "--json", "--state-dir", str(directory), "--config", str(tmp_path / "none.toml")
    )
    assert result.returncode == 0
    assert store.path.read_bytes() == before
    assert "x" * 48 not in result.stdout


def test_pairing_headless_requires_site_and_help_exposes_commands(tmp_path):
    result = cli("bindings", "add", "--state-dir", str(tmp_path), "--no-browser")
    assert result.returncode == 2
    assert "site_required" in result.stdout
    for command in ["bindings", "calibrate"]:
        assert cli(command, "--help").returncode == 0
