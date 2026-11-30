import hashlib
import json

import pytest

from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import PairingError, message
from variko_katago_node.pairing.store import Store


def grant(rid, bid="binding_one"):
    return message(
        "result",
        request_id=rid,
        binding_id=bid,
        created_at=1_800_000_000,
        connection={"transport": "direct", "endpoint": "wss://site.example.test/node"},
        compute_token="x" * 48,
        binding_token="y" * 48,
        verification={"state": "pending"},
    )


def test_store_multiple_bindings_replay_offline_revoke_and_redaction(tmp_path):
    store = Store(tmp_path / "pairing")
    a = store.new_request("https://site.example.test")
    b = store.new_request("https://site.example.test")
    one = store.add_binding(a["request_id"], grant(a["request_id"]))
    assert store.add_binding(a["request_id"], grant(a["request_id"])) == one
    two = store.add_binding(b["request_id"], grant(b["request_id"], "binding_two"))
    assert one != two
    store.revoke(1)
    reopened = Store(tmp_path / "pairing")
    assert reopened.bindings()[one]["status"] == "revoked"
    assert reopened.bindings()[two]["status"] == "paired"
    public = json.dumps(reopened.list_bindings())
    assert "x" * 48 not in public and "binding_one" not in public
    assert set(reopened.list_bindings()[0]) == {"number", "site", "created_at", "status"}


@pytest.mark.parametrize("closed_status", ["revoked", "authorization_denied"])
def test_new_request_can_reenroll_closed_binding_without_reviving_old_authority(
    tmp_path, closed_status
):
    store = Store(tmp_path)
    old_request = store.new_request("https://site.example.test")
    old_result = grant(old_request["request_id"])
    old_id = store.add_binding(old_request["request_id"], old_result)
    if closed_status == "revoked":
        store.revoke(1)
    else:
        store.set_status(old_id, closed_status)
    before = store.bindings()[old_id]
    request = store.new_request("https://site.example.test")
    result = {**grant(request["request_id"]), "compute_token": "a" * 48, "binding_token": "b" * 48}
    new_id = store.add_binding(request["request_id"], result)
    assert new_id != old_id
    assert store.bindings()[old_id] == {**before, "notify_revoke": False}
    assert store.bindings()[new_id]["number"] == 2
    assert store.bindings()[new_id]["status"] == "paired"
    assert store.add_binding(request["request_id"], result) == new_id
    assert store.add_binding(old_request["request_id"], old_result) == old_id
    assert store.bindings()[old_id]["status"] == closed_status


@pytest.mark.parametrize("reuse", ["compute_token", "binding_token"])
def test_reenrollment_needs_both_new_credentials_for_active_or_closed_authority(tmp_path, reuse):
    store = Store(tmp_path)
    old = store.new_request("https://site.example.test")
    old_result = grant(old["request_id"])
    old_id = store.add_binding(old["request_id"], old_result)
    new = store.new_request("https://site.example.test")
    fresh = {**grant(new["request_id"]), "compute_token": "a" * 48, "binding_token": "b" * 48}
    reused = {**fresh, reuse: old_result[reuse]}
    before = store.bindings()[old_id]
    with pytest.raises(PairingError, match="revoked_credentials_reused"):
        store.add_binding(new["request_id"], reused)
    assert store.bindings()[old_id] == before
    store.revoke(1)
    before = store.bindings()[old_id]
    with pytest.raises(PairingError, match="revoked_credentials_reused"):
        store.add_binding(new["request_id"], reused)
    assert store.bindings()[old_id] == before
    assert len(store.bindings()) == 1


async def test_client_persists_before_create_and_recovers_lost_response(tmp_path):
    store = Store(tmp_path / "pairing")
    requests = []
    lost = [True]

    async def http(method, url, token=None, data=None):
        if method == "POST" and url.endswith("/requests"):
            assert data["request_id"] in store.read()["requests"]
            requests.append(data)
            if lost.pop() if lost else False:
                raise PairingError("network_unavailable")
            return message(
                "request",
                request_id=data["request_id"],
                state="pending",
                interval=0.05,
                expires_at=1000,
                confirmation_url="https://site.example.test/confirm/ABCDEF",
                code="ABCDEF",
            )
        if url.endswith("/result"):
            return grant(requests[0]["request_id"])
        if url.endswith("/ack"):
            return message("ack", request_id=requests[0]["request_id"])
        assert hashlib.sha256(token.encode()).hexdigest() == requests[0]["poll_secret_sha256"]
        return message(
            "request",
            request_id=requests[0]["request_id"],
            state="approved",
            interval=0.05,
            expires_at=1000,
            confirmation_url="https://site.example.test/confirm/ABCDEF",
            code="ABCDEF",
        )

    client = PairingClient(store, http=http, clock=lambda: 1, browser=lambda _u: False)
    result = await client.enroll("https://site.example.test", tell=lambda _m: None)
    assert result["stage"] == "verification_pending"
    assert requests[0] == requests[1]
    assert len(store.bindings()) == 1


@pytest.mark.parametrize("state", ["denied", "expired", "cancelled"])
async def test_client_terminal_states_and_resume(tmp_path, state):
    store = Store(tmp_path / "pairing")
    request = store.new_request("https://site.example.test")

    async def http(method, url, token=None, data=None):
        return message(
            "request",
            request_id=request["request_id"],
            state=state,
            expires_at=100,
            interval=0.05,
            confirmation_url="https://site.example.test/confirm/ABCDEF",
            code="ABCDEF",
        )

    c = PairingClient(store, http=http, clock=lambda: 1)
    result = await c.enroll(resume=request["request_id"], tell=lambda _m: None)
    assert result["stage"] == state
    assert not store.bindings()


async def test_missing_api_exact_pending_stage(tmp_path):
    async def missing(*_a, **_kw):
        raise PairingError("api_not_available")

    c = PairingClient(Store(tmp_path / "pairing"), http=missing)
    result = await c.enroll("https://site.example.test", tell=lambda _m: None)
    assert result["stage"] == "registration_api_pending"


def test_atomic_store_retries_transient_windows_sharing_violation(tmp_path, monkeypatch):
    import variko_katago_node.pairing.store as module

    store = Store(tmp_path / "pairing")
    original = module.os.replace
    attempts = []

    def replace(source, target):
        attempts.append(1)
        if len(attempts) < 3:
            raise PermissionError("synthetic sharing violation")
        return original(source, target)

    monkeypatch.setattr(module.os, "replace", replace)
    request = store.new_request("https://site.example.test")
    assert len(attempts) == 3
    assert request["request_id"] in store.read()["requests"]


async def test_local_cancel_during_result_delivery_cannot_create_binding(tmp_path):
    store = Store(tmp_path / "pairing")
    request = store.new_request("https://site.example.test")

    async def http(method, url, token=None, data=None):
        if url.endswith("/result"):
            store.update_request(request["request_id"], stage="cancelled")
            return grant(request["request_id"])
        return message(
            "request",
            request_id=request["request_id"],
            state="approved",
            expires_at=2_000_000_000,
            interval=0.05,
            confirmation_url="https://site.example.test/confirm/ABCDEF",
            code="ABCDEF",
        )

    client = PairingClient(store, http=http, browser=lambda _u: False)
    assert (await client.enroll(resume=request["request_id"], tell=lambda _m: None))[
        "stage"
    ] == "cancelled"
    assert not store.bindings()


async def test_permanent_revoke_notification_denial_stops_retries(tmp_path):
    store = Store(tmp_path / "pairing")
    request = store.new_request("https://site.example.test")
    local_id = store.add_binding(request["request_id"], grant(request["request_id"]))
    store.revoke(1)

    async def denied(*_a, **_kw):
        raise PairingError("unauthorized")

    client = PairingClient(store, http=denied)
    assert await client.notify_revoke(store.bindings()[local_id]) == "authorization_denied"
    assert not store.bindings()[local_id]["notify_revoke"]
