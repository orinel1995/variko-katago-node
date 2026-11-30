import io
import json
from email.message import Message
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

from variko_katago_node.cli import main
from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import MAX_BYTES, PairingError
from variko_katago_node.pairing.http import HTTPS
from variko_katago_node.pairing.store import Store


@pytest.fixture
def refuse(monkeypatch):
    def configure(body=None, *, status=403, raw=None, content_type="application/json"):
        streams = []

        def open_request(request, **_kwargs):
            headers = Message()
            headers["Content-Type"] = content_type
            stream = io.BytesIO(raw if raw is not None else json.dumps(body).encode())
            streams.append(stream)
            raise HTTPError(request.full_url, status, "synthetic refusal", headers, stream)

        monkeypatch.setattr(
            "variko_katago_node.pairing.http.build_opener",
            lambda *_handlers: SimpleNamespace(open=open_request),
        )
        return streams

    return configure


@pytest.mark.parametrize(
    "body,status,expected,reason",
    [
        ({"error_code": "pairing_unavailable"}, 403, "api_not_available", "pairing_unavailable"),
        ({"code": "pairing_unavailable"}, 403, "api_not_available", "pairing_unavailable"),
        ({"error_code": "https_required"}, 403, "https_required", "https_required"),
        ({"error_code": "pairing_unavailable"}, 401, "unauthorized", "pairing_unavailable"),
    ],
)
def test_http_refusal_preserves_safe_reason_without_hiding_auth_denial(
    refuse, body, status, expected, reason
):
    streams = refuse({**body, "error": "synthetic-secret-do-not-log"}, status=status)
    with pytest.raises(PairingError) as caught:
        HTTPS().request("POST", "https://site.example.test/api/node-pairing/v1/requests", data={})
    assert caught.value.code == expected
    assert caught.value.details == {"http_status": status, "server_error_code": reason}
    assert "synthetic-secret" not in str(caught.value) + json.dumps(caught.value.details)
    assert all(stream.closed for stream in streams)


@pytest.mark.parametrize(
    "raw,content_type",
    [
        (
            b'{"error_code":"synthetic_secret","error":"synthetic-secret-do-not-log"}',
            "application/json",
        ),
        (b'{"error_code":', "application/json"),
        (b"<html>synthetic-secret-do-not-log</html>", "text/html"),
        (
            b'{"error_code":"unknown","error_code":"pairing_unavailable"}',
            "application/json",
        ),
        (
            json.dumps({"error_code": "pairing_unavailable", "error": "x" * MAX_BYTES}).encode(),
            "application/json",
        ),
    ],
)
def test_unknown_malformed_or_oversized_errors_never_override_auth_or_echo_body(
    refuse, raw, content_type
):
    streams = refuse(raw=raw, content_type=content_type)
    with pytest.raises(PairingError) as caught:
        HTTPS().request("POST", "https://site.example.test/api/node-pairing/v1/requests", data={})
    assert caught.value.code == "unauthorized"
    assert caught.value.details == {"http_status": 403}
    assert all(stream.closed for stream in streams)


async def test_unavailable_pairing_keeps_request_resumable_without_opening_browser(
    tmp_path, refuse
):
    refuse({"error_code": "pairing_unavailable"})
    store = Store(tmp_path / "pairing")
    opened = []
    client = PairingClient(store, browser=opened.append)
    result = await client.enroll("https://site.example.test", tell=lambda _message: None)
    assert result["stage"] == "registration_api_pending"
    assert result["operation"] == "registration_create"
    assert result["details"] == {
        "http_status": 403,
        "server_error_code": "pairing_unavailable",
    }
    assert not opened and not store.bindings()
    request = store.read()["requests"][result["resume_request"]]
    assert request["stage"] not in {"denied", "expired", "cancelled"}
    assert request["secret"] not in json.dumps(result)
    assert "site" in result["remedy"].lower()


@pytest.mark.parametrize(
    "body,status,exit_code,stage,remedy_word",
    [
        ({"error_code": "pairing_unavailable"}, 403, 3, "registration_api_pending", "operator"),
        ({"error_code": "https_required"}, 403, 2, "registration_create", "proxy"),
        ({"error": "synthetic-secret-do-not-log"}, 401, 2, "registration_create", "browser"),
    ],
)
def test_cli_registration_refusal_directs_to_site_and_does_not_suggest_local_reconfigure(
    tmp_path, refuse, monkeypatch, capsys, body, status, exit_code, stage, remedy_word
):
    refuse(body, status=status)
    monkeypatch.setattr("variko_katago_node.pairing.commands.shutil.which", lambda _name: None)
    result = main(
        [
            "bindings",
            "add",
            "--site",
            "https://site.example.test",
            "--config",
            str(tmp_path / "node.toml"),
            "--no-browser",
        ]
    )
    output = capsys.readouterr().out
    report = json.loads(output)
    assert result == exit_code
    assert report["stage"] == stage
    assert report["details"]["http_status"] == status
    assert remedy_word in report["remedy"].lower()
    assert "doctor" not in report["remedy"].lower()
    assert "synthetic-secret" not in output
