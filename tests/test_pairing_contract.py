import json
from pathlib import Path

import pytest

from variko_katago_node.pairing.contract import PairingError, validate


def test_pairing_corpus_and_separate_version():
    fixtures = list(Path("protocol/pairing/v1/fixtures").glob("*.json"))
    assert len(fixtures) >= 10
    for path in fixtures:
        validate(json.loads(path.read_text()))
    assert json.loads(Path("protocol/v1/pins.json").read_text())["protocol"] == "1.0.0"


@pytest.mark.parametrize(
    "change",
    [
        {"version": "2.0.0"},
        {"email": "synthetic@example.test"},
        {"poll_secret_sha256": "short"},
        {"request_id": "../other"},
    ],
)
def test_invalid_pairing_and_pii_rejected(change):
    m = {
        "version": "1.0.0",
        "kind": "create",
        "request_id": "a" * 32,
        "device_id": "b" * 32,
        "poll_secret_sha256": "c" * 64,
    }
    m.update(change)
    with pytest.raises(PairingError):
        validate(m)


def test_ssh_transport_allows_domain_and_pin_but_never_private_key():
    m = json.loads(Path("protocol/pairing/v1/fixtures/result.json").read_text())
    m["connection"] = {
        "transport": "ssh",
        "host": "ssh.example.test",
        "port": 22,
        "user": "node",
        "remote_port": 8765,
        "host_key": "ssh-ed25519 " + "A" * 60,
    }
    validate(m)
    m["connection"]["private_key"] = "synthetic-not-a-private-key"
    with pytest.raises(PairingError):
        validate(m)
