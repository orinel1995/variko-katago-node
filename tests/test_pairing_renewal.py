import copy

import pytest
from test_pairing_store_client import grant

from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.store import Store

SITE = "https://site.example.test"


def rotated(rid, token="a"):
    return {**grant(rid), "compute_token": token * 48, "binding_token": token.upper() * 48}


def test_fresh_authorization_atomically_retires_stale_active_record_without_reset(tmp_path):
    store = Store(tmp_path)
    device_id = store.read()["device_id"]
    old = store.new_request(SITE)
    old_result = grant(old["request_id"])
    old_id = store.add_binding(old["request_id"], old_result)
    store.set_status(old_id, "verified")
    other = store.new_request(SITE)
    other_id = store.add_binding(other["request_id"], grant(other["request_id"], "other_binding"))
    before_other = store.bindings()[other_id]

    renewal = store.new_request(SITE)
    result = rotated(renewal["request_id"])
    new_id = store.add_binding(renewal["request_id"], result)
    rows = Store(tmp_path).bindings()
    assert new_id != old_id and rows[new_id]["number"] == 3
    assert rows[old_id]["status"] == "revoked" and not rows[old_id]["notify_revoke"]
    assert rows[old_id]["compute_token"] == old_result["compute_token"]
    assert rows[other_id] == before_other
    assert Store(tmp_path).read()["device_id"] == device_id
    assert store.add_binding(old["request_id"], old_result) == old_id
    assert store.bindings()[old_id]["status"] == "revoked"
    assert store.add_binding(renewal["request_id"], result) == new_id
    assert len(store.bindings()) == 3


@pytest.mark.parametrize("closed", [False, True])
@pytest.mark.parametrize("field", ["binding_id", "compute_token", "binding_token", "connection"])
def test_known_request_cannot_replace_its_authority_with_a_changed_result(tmp_path, closed, field):
    store = Store(tmp_path)
    request = store.new_request(SITE)
    result = grant(request["request_id"])
    store.add_binding(request["request_id"], result)
    if closed:
        store.revoke(1)
    changed = copy.deepcopy(result)
    changed[field] = (
        {"transport": "direct", "endpoint": "wss://site.example.test/other"}
        if field == "connection"
        else "changed" * 8
    )
    before = store.path.read_bytes()
    with pytest.raises(PairingError, match="result_changed"):
        store.add_binding(request["request_id"], changed)
    assert store.path.read_bytes() == before


def test_grant_checked_before_concurrent_renewal_cannot_overwrite_the_new_winner(tmp_path):
    store = Store(tmp_path)
    old = store.new_request(SITE)
    old_id = store.add_binding(old["request_id"], grant(old["request_id"]))
    delayed = store.new_request(SITE)
    winner = store.new_request(SITE)
    store.revoke(1)
    winner_id = store.add_binding(winner["request_id"], rotated(winner["request_id"], "b"))
    before = store.path.read_bytes()
    with pytest.raises(PairingError, match="binding_changed"):
        store.add_binding(
            delayed["request_id"],
            rotated(delayed["request_id"]),
            expected_binding_ids=(old_id,),
        )
    assert store.path.read_bytes() == before
    assert store.bindings()[winner_id]["status"] == "paired"


@pytest.mark.parametrize("field", ["compute_token", "binding_token"])
def test_reenrollment_rejects_credentials_from_any_retired_generation(tmp_path, field):
    store = Store(tmp_path)
    first = store.new_request(SITE)
    original = grant(first["request_id"])
    store.add_binding(first["request_id"], original)
    store.revoke(1)
    second = store.new_request(SITE)
    store.add_binding(second["request_id"], rotated(second["request_id"]))
    third = store.new_request(SITE)
    stale = rotated(third["request_id"], "b")
    stale[field] = original[field]
    before = store.path.read_bytes()
    with pytest.raises(PairingError, match="revoked_credentials_reused"):
        store.add_binding(third["request_id"], stale)
    assert store.path.read_bytes() == before


@pytest.mark.parametrize(
    "field,old_field", [("compute_token", "binding_token"), ("binding_token", "compute_token")]
)
def test_retired_credentials_cannot_be_reused_in_the_other_token_role(tmp_path, field, old_field):
    store = Store(tmp_path)
    old = store.new_request(SITE)
    original = grant(old["request_id"])
    store.add_binding(old["request_id"], original)
    store.revoke(1)
    request = store.new_request(SITE)
    result = rotated(request["request_id"])
    result[field] = original[old_field]
    before = store.path.read_bytes()
    with pytest.raises(PairingError, match="revoked_credentials_reused"):
        store.add_binding(request["request_id"], result)
    assert store.path.read_bytes() == before


@pytest.mark.parametrize("terminal", ["cancelled", "denied", "expired"])
@pytest.mark.parametrize("late", ["pending", "paired"])
def test_terminal_request_cannot_be_reopened_by_a_late_response(tmp_path, terminal, late):
    store = Store(tmp_path)
    request = store.new_request(SITE)
    store.update_request(request["request_id"], stage=terminal)
    store.update_request(request["request_id"], stage=late)
    assert store.read()["requests"][request["request_id"]]["stage"] == terminal
