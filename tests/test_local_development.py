import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from variko_katago_node.config import ConfigError, from_dict, load_config
from variko_katago_node.engine import Engine
from variko_katago_node.onboarding.doctor import doctor
from variko_katago_node.onboarding.quick import QuickSetup
from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import PairingError, origin, validate_connection
from variko_katago_node.pairing.http import HTTPS
from variko_katago_node.pairing.service import BindingService
from variko_katago_node.pairing.store import Store
from variko_katago_node.reference.pairing import PairingReference
from variko_katago_node.resources import Policy, Resources


@pytest.mark.parametrize("site", ["http://127.0.0.1:8000", "http://[::1]:8000"])
def test_loopback_http_is_explicit_opt_in(site):
    with pytest.raises(PairingError):
        origin(site)
    assert origin(site, dev_local=True) == site


@pytest.mark.parametrize(
    "site",
    [
        "http://localhost:8000",
        "http://host.docker.internal:8000",
        "http://192.168.1.2:8000",
        "http://127.0.0.1.example.test",
        "http://2130706433",
        "http://127.1",
        "http://user:secret@127.0.0.1:8000",
        "http://127.0.0.1:0",
        "http://127.0.0.1:8000/path",
        "http://127.0.0.1:8000?key=value",
    ],
)
def test_dev_opt_in_never_allows_nonliteral_loopback_or_invalid_origin(site):
    with pytest.raises(PairingError):
        origin(site, dev_local=True)


@pytest.mark.parametrize("endpoint", ["ws://127.0.0.1:8765", "wss://coordinator.example.test/ws"])
def test_dev_http_registration_cannot_grant_remote_compute_or_bypass_production_tls(endpoint):
    connection = {"transport": "direct", "endpoint": endpoint}
    if endpoint.startswith("ws:"):
        with pytest.raises(PairingError, match="wss_required"):
            validate_connection(connection, "https://127.0.0.1:8443", dev_local=True)
    else:
        with pytest.raises(PairingError, match="dev_local_endpoint_required"):
            validate_connection(connection, "http://127.0.0.1:8000", dev_local=True)


async def test_quick_cpu_probe_fits_slow_engine_without_increasing_local_limits(
    tmp_path, fake_command, monkeypatch
):
    from dataclasses import replace

    from variko_katago_node.config import EngineConfig
    from variko_katago_node.onboarding import quick

    seen = []
    original = Resources.admit

    def slow_cpu_admit(self, query, budget, **kwargs):
        seen.append(budget)
        if budget["maxVisits"] > 1:
            raise AssertionError("A first-run liveness probe should not require 30 slow CPU visits")
        return original(self, query, budget, **kwargs)

    monkeypatch.setattr(Resources, "admit", slow_cpu_admit)
    monkeypatch.setattr(quick, "verify_engine_files", lambda _c: None)
    monkeypatch.setattr(quick, "Engine", lambda _command, **_kwargs: Engine(fake_command))
    config = replace(
        from_dict({}), engine=EngineConfig("synthetic", "synthetic", "synthetic", "a" * 64)
    )
    # The real subprocess is deliberately synthetic: the real-check identity guard must still fire.
    with pytest.raises(PairingError, match="synthetic_engine_in_real_mode"):
        await quick.quick_check(config)
    assert seen[0]["maxTime"] <= config.policy.max_time


async def test_http_redirect_cannot_send_request_secret_to_another_url():
    hits = []

    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(302)
            self.send_header("Location", "/credential-trap")
            self.end_headers()

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/request"
    try:
        with pytest.raises(PairingError, match="https_required"):
            await HTTPS()("GET", url, token="synthetic-secret")
        assert hits == []
        with pytest.raises(PairingError, match="redirect_forbidden"):
            await HTTPS(dev_local=True)("GET", url, token="synthetic-secret")
        assert hits == ["/request"]
    finally:
        await asyncio.to_thread(server.shutdown)
        server.server_close()
        thread.join(timeout=2)


async def test_dev_setup_persists_policy_and_read_only_doctor_reports_it(tmp_path):
    async def install():
        return None

    async def check(_config):
        return {"mode": "real-engine", "termination_reason": "completed"}

    path = tmp_path / "node.toml"
    result = await QuickSetup(
        path,
        install=install,
        quick_check=check,
        ask=lambda _q: "",
        tell=lambda _m: None,
        dev_local=True,
    ).run()
    assert result["status"] == "locally_ready_disconnected"
    assert load_config(path).connection["dev_local"] is True
    before = path.read_bytes()
    report = doctor(path, probe=lambda: {})
    assert report["configuration"]["dev_local"] is True
    assert path.read_bytes() == before
    with pytest.raises(ConfigError):
        from_dict({"connection": {"dev_local": "true"}})


async def test_local_http_pairing_receipt_restart_and_work_use_shared_owners(
    tmp_path, fake_command
):
    with pytest.raises(PairingError, match="dev_local_required"):
        PairingReference(None)
    async with PairingReference(None, dev_local=True) as site:
        store = Store(tmp_path / "pairing", dev_local=True)
        client = PairingClient(store, browser=lambda url: site.approve(url.rsplit("/", 1)[-1]))
        paired = await client.enroll(site.url, tell=lambda _m: None)
        assert paired["stage"] == "verification_pending"
        local_id = paired["local_id"]
        engine = Engine(fake_command)
        async with BindingService(store, engine, Resources(Policy())) as service:
            assert (await service.verify(local_id))["stage"] == "verified"
        # A new process/CLI reads the same vault; the explicit configuration policy is reapplied.
        resumed = Store(store.directory, dev_local=True)
        async with BindingService(resumed, Engine(fake_command), Resources(Policy())) as service:
            assert (await service.verify(local_id))["stage"] == "verified"
            binding = next(iter(site.bindings.values()))
            node = binding["node"]
            await node.assign(
                "dev-analysis",
                query={
                    "moves": [],
                    "rules": "chinese",
                    "komi": 7.5,
                    "boardXSize": 9,
                    "boardYSize": 9,
                },
            )
            await node.wait("accepted", "dev-analysis")
            result = await node.wait("result", "dev-analysis")
            terminal = await node.wait("terminated", "dev-analysis")
            assert result["data"]["rootInfo"]["visits"] > 0
            assert terminal["reason"] == "completed"
            assert service.runtime.resources.used == 0
        assert json.loads(store.path.read_text())["bindings"][local_id]["site"] == site.url


async def test_one_command_pairing_check_executes_tasks_and_removes_test_credentials(
    tmp_path, fake_command
):
    from variko_katago_node.reference.local import exercise_pairing

    report = await exercise_pairing(fake_command, Policy(), state_parent=tmp_path, synthetic=True)
    assert report["mode"] == "synthetic-pairing"
    assert report["pairing"] == "verified"
    assert [a["case"] for a in report["analyses"]] == ["ownership", "game-turns", "streaming-pv"]
    assert report["analyses"][0]["ownership_cells"] == 81
    assert report["analyses"][1]["turns"] == [0, 2]
    assert report["analyses"][2]["progress_events"] > 0
    assert report["analyses"][2]["pv_moves"] > 0
    assert report["final_permits"] == 0
    assert list(tmp_path.iterdir()) == []


async def test_real_pairing_check_never_accepts_fake_engine(tmp_path, fake_command):
    from variko_katago_node.reference.local import exercise_pairing

    with pytest.raises(ConfigError, match="synthetic_engine_in_real_mode"):
        await exercise_pairing(fake_command, Policy(), state_parent=tmp_path)
    assert list(tmp_path.iterdir()) == []


def test_dev_installation_cannot_accidentally_connect_to_production():
    with pytest.raises(PairingError):
        origin("https://site.example.test", dev_local=True)
    with pytest.raises(PairingError, match="dev_local_endpoint_required"):
        validate_connection(
            {"transport": "direct", "endpoint": "wss://coordinator.example.test/ws"},
            "https://127.0.0.1:8443",
            dev_local=True,
        )


async def test_local_certificate_trust_verifies_https_and_wss_without_tls_bypass(
    tmp_path, fake_command, monkeypatch
):
    from pathlib import Path

    from test_dev_https import tls_contexts

    server_tls, _client_tls = tls_contexts()
    cert = await asyncio.to_thread(Path("tests/tls/localhost.crt").resolve)
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    async with PairingReference(server_tls) as site:
        store = Store(tmp_path, dev_local=True)
        client = PairingClient(store, browser=lambda url: site.approve(url.rsplit("/", 1)[-1]))
        paired = await client.enroll(site.url, tell=lambda _m: None)
        async with BindingService(store, Engine(fake_command), Resources(Policy())) as service:
            assert (await service.verify(paired["local_id"]))["stage"] == "verified"
