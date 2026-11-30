import copy

import pytest
from test_pairing_store_client import grant

from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import PairingError, message
from variko_katago_node.pairing.store import Store

SITE = "https://site.example.test"


@pytest.fixture
def denied_store(tmp_path):
    store = Store(tmp_path)
    old = store.new_request(SITE)
    store.add_binding(old["request_id"], grant(old["request_id"]))
    store.revoke(1)
    current = store.new_request(SITE)
    local_id = store.add_binding(
        current["request_id"],
        {**grant(current["request_id"]), "compute_token": "a" * 48, "binding_token": "b" * 48},
    )
    store.set_status(local_id, "authorization_denied")
    other = store.new_request(SITE)
    store.add_binding(other["request_id"], grant(other["request_id"], "other_binding"))
    return store, local_id


def test_retry_retains_current_credentials_identity_and_other_records(denied_store):
    store, local_id = denied_store
    before = store.read()
    snapshot = copy.deepcopy(before["bindings"][local_id])
    assert store.retry_authorization(snapshot) == "paired"
    after = Store(store.directory).read()
    assert after["device_id"] == before["device_id"]
    for identity, row in before["bindings"].items():
        assert after["bindings"][identity] == (
            {**row, "status": "paired"} if identity == local_id else row
        )
    assert after["requests"] == before["requests"]


@pytest.mark.parametrize("race", ["revoke", "supersede", "cancelled", "denied", "expired"])
def test_retry_proof_cannot_reopen_changed_or_terminal_authority(denied_store, race):
    store, local_id = denied_store
    snapshot = store.bindings()[local_id]
    if race == "revoke":
        store.revoke(2)
    elif race == "supersede":
        request = store.new_request(SITE)
        store.add_binding(
            request["request_id"],
            {**grant(request["request_id"]), "compute_token": "c" * 48, "binding_token": "d" * 48},
        )
    else:
        store.update_request(snapshot["request_id"], stage=race)
    before = store.path.read_bytes()
    with pytest.raises(PairingError):
        store.retry_authorization(snapshot)
    assert store.path.read_bytes() == before


async def test_client_proves_current_binding_authority_before_explicit_retry(denied_store):
    store, local_id = denied_store
    row = store.bindings()[local_id]
    calls = []

    async def http(method, url, *, token=None, data=None):
        calls.append((method, url, token, data))
        assert store.bindings()[local_id]["status"] == "authorization_denied"
        return message(
            "binding_state",
            binding_id=row["binding_id"],
            state="active",
            verification={"state": "failed"},
        )

    assert await PairingClient(store, http=http).retry_authorization(row) == "paired"
    assert len(calls) == 1 and calls[0][0] == "GET"
    assert calls[0][2] == row["binding_token"] != row["compute_token"]
    assert store.bindings()[local_id]["status"] == "paired"


@pytest.mark.parametrize("error", ["unauthorized", "api_not_available", "binding_mismatch"])
async def test_failed_proof_never_rearms_denied_authority(denied_store, error):
    store, local_id = denied_store
    before = store.path.read_bytes()

    async def http(*_args, **_kwargs):
        if error == "binding_mismatch":
            return message(
                "binding_state",
                binding_id="wrong_binding",
                state="active",
                verification={"state": "pending"},
            )
        raise PairingError(error)

    client = PairingClient(store, http=http)
    if error == "unauthorized":
        assert (
            await client.retry_authorization(store.bindings()[local_id]) == "authorization_denied"
        )
    else:
        with pytest.raises(PairingError, match=error):
            await client.retry_authorization(store.bindings()[local_id])
    assert store.path.read_bytes() == before


async def test_revoked_local_record_does_not_contact_site_or_restore_credentials(denied_store):
    store, _ = denied_store
    row = next(row for row in store.bindings().values() if row["number"] == 1)
    before = store.path.read_bytes()

    async def http(*_args, **_kwargs):
        pytest.fail("A locally revoked grant must not contact the site for recovery")

    assert await PairingClient(store, http=http).retry_authorization(row) == "revoked"
    assert store.path.read_bytes() == before


async def test_site_revoked_proof_stays_locally_revoked(denied_store):
    store, local_id = denied_store
    row = store.bindings()[local_id]

    async def http(*_args, **_kwargs):
        return message(
            "binding_state",
            binding_id=row["binding_id"],
            state="revoked",
            verification={"state": "failed"},
        )

    assert await PairingClient(store, http=http).retry_authorization(row) == "revoked"
    assert store.bindings()[local_id]["status"] == "revoked"


async def test_local_revoke_during_https_proof_wins(denied_store):
    store, local_id = denied_store
    row = store.bindings()[local_id]

    async def http(*_args, **_kwargs):
        store.revoke(2)
        return message(
            "binding_state",
            binding_id=row["binding_id"],
            state="active",
            verification={"state": "pending"},
        )

    with pytest.raises(PairingError, match="binding_changed"):
        await PairingClient(store, http=http).retry_authorization(row)
    assert store.bindings()[local_id]["status"] == "revoked"
