import json
import subprocess
import sys

from test_pairing_store_client import grant

from variko_katago_node.diagnostics import Diagnostics
from variko_katago_node.pairing.store import Store


def command(*args):
    return subprocess.run(
        [sys.executable, "-m", "variko_katago_node", *args],
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_read_only_connection_status_preserves_vault_and_identifies_idle_mode(tmp_path):
    directory = tmp_path / "pairing"
    store = Store(directory)
    request = store.new_request("https://site.example.test")
    store.add_binding(request["request_id"], grant(request["request_id"]))
    before = store.path.read_bytes()
    diagnostics = Diagnostics(directory)
    diagnostics.start("coordinator")
    diagnostics.select(1, "paired")
    diagnostics.close()

    result = command("connection-status", "--state-dir", str(directory))
    assert result.returncode == 0
    body = json.loads(result.stdout)
    assert body["supervisor"]["state"] == "stopped"
    assert body["supervisor"]["mode"] == "coordinator"
    assert body["bindings"]["1"]["transport"]["phase"] == "not_observed"
    assert body["bindings"]["1"]["local_state"] == "paired"
    assert body["runtime"]["status"] in {"native_unstamped", "match", "mismatch"}
    assert store.path.read_bytes() == before
    assert "x" * 48 not in result.stdout


def test_list_and_doctor_show_same_current_projection_without_creating_state(tmp_path):
    directory = tmp_path / "pairing"
    status = json.loads(command("connection-status", "--state-dir", str(directory)).stdout)
    listing = json.loads(command("bindings", "list", "--state-dir", str(directory)).stdout)
    doctor = json.loads(
        command(
            "doctor",
            "--json",
            "--state-dir",
            str(directory),
            "--config",
            str(tmp_path / "none.toml"),
        ).stdout
    )
    assert listing["connection"] == doctor["connection_diagnostics"] == status
    assert not directory.exists()
