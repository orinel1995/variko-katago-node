import asyncio
import time

import pytest
from test_pairing_renewal import SITE, rotated
from test_pairing_store_client import grant

from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import PairingError, message
from variko_katago_node.pairing.store import Store


class RenewalAPI:
    def __init__(self, store, state="active"):
        self.store, self.state = store, state
        self.calls = []
        self.result = None
        self.on_proof = None

    async def __call__(self, method, url, token=None, data=None):
        self.calls.append((method, url, token))
        creating = method == "POST" and url.endswith("/requests")
        if creating:
            self.result = rotated(data["request_id"])
        if creating or (
            method == "GET"
            and self.result
            and url.endswith("/requests/" + self.result["request_id"])
        ):
            return message(
                "request",
                request_id=self.result["request_id"],
                state="approved",
                interval=1,
                expires_at=time.time() + 120,
                confirmation_url=SITE + "/confirm/ABCDEF",
                code="ABCDEF",
            )
        if url.endswith("/result"):
            return self.result
        if method == "GET" and "/bindings/" in url:
            if self.on_proof:
                await self.on_proof()
            if self.state == "unauthorized":
                raise PairingError("unauthorized")
            if self.state == "unavailable":
                raise PairingError("api_not_available")
            return message(
                "binding_state",
                binding_id=self.result["binding_id"],
                state=self.state,
                verification={"state": "pending"},
            )
        if method == "POST" and url.endswith("/ack"):
            return message("ack", request_id=self.result["request_id"])
        raise AssertionError("Unexpected synthetic API operation")


def previous_grant(tmp_path):
    store = Store(tmp_path)
    request = store.new_request(SITE)
    local_id = store.add_binding(request["request_id"], grant(request["request_id"]))
    return store, request, local_id


async def test_reused_id_requires_current_new_binding_token_before_replacement(tmp_path):
    store, _old, old_id = previous_grant(tmp_path)
    api = RenewalAPI(store)
    client = PairingClient(store, http=api, browser=lambda _url: False)
    result = await client.enroll(SITE, tell=lambda _message: None)
    proof_calls = [row for row in api.calls if "/bindings/" in row[1]]
    assert len(proof_calls) == 1 and proof_calls[0][2] == api.result["binding_token"]
    assert result["local_id"] != old_id
    assert store.bindings()[old_id]["status"] == "revoked"


@pytest.mark.parametrize("state", ["unauthorized", "revoked"])
async def test_stale_new_result_cannot_close_existing_authority(tmp_path, state):
    store, _old, _old_id = previous_grant(tmp_path)
    before = store.bindings()
    client = PairingClient(store, http=RenewalAPI(store, state), browser=lambda _url: False)
    with pytest.raises(PairingError, match="authorization_denied"):
        await client.enroll(SITE, tell=lambda _message: None)
    assert store.bindings() == before


async def test_unavailable_new_grant_check_preserves_existing_authority_and_resume(tmp_path):
    store, _old, _old_id = previous_grant(tmp_path)
    before = store.bindings()
    client = PairingClient(store, http=RenewalAPI(store, "unavailable"), browser=lambda _url: False)
    result = await client.enroll(SITE, tell=lambda _message: None)
    assert result["stage"] == "registration_api_pending"
    assert result["resume_request"] in store.read()["requests"]
    assert store.bindings() == before


async def test_delayed_current_proof_is_rechecked_after_concurrent_grant_wins(tmp_path):
    store, _old, _old_id = previous_grant(tmp_path)
    api = RenewalAPI(store)
    winner = []

    async def race():
        if winner:
            api.state = "unauthorized"
            return
        request = store.new_request(SITE)
        winner.append(store.add_binding(request["request_id"], rotated(request["request_id"], "b")))

    api.on_proof = race
    client = PairingClient(
        store, http=api, browser=lambda _url: False, sleep=lambda _delay: asyncio.sleep(0)
    )
    with pytest.raises(PairingError, match="authorization_denied"):
        await client.enroll(SITE, tell=lambda _message: None)
    assert store.bindings()[winner[0]]["status"] == "paired"
    assert sum(row["status"] == "paired" for row in store.bindings().values()) == 1


@pytest.mark.parametrize("operation", ["resume", "cancel", "notify", "revoke"])
async def test_superseded_local_operations_never_target_the_fresh_grant(tmp_path, operation):
    store, old, old_id = previous_grant(tmp_path)
    old_snapshot = store.bindings()[old_id]
    request = store.new_request(SITE)
    new_id = store.add_binding(request["request_id"], rotated(request["request_id"]))
    before = store.bindings()[new_id]

    async def no_remote_operation(*_args, **_kwargs):
        raise AssertionError("Superseded authority must not send a remote mutation")

    client = PairingClient(store, http=no_remote_operation)
    if operation == "resume":
        assert (await client.enroll(resume=old["request_id"]))["stage"] == "revoked"
    elif operation == "cancel":
        await client.cancel(old["request_id"])
        assert store.read()["requests"][old["request_id"]]["stage"] == "cancelled"
    elif operation == "notify":
        assert await client.notify_revoke(old_snapshot) == "superseded"
    else:
        store.revoke(1)
    assert store.bindings()[new_id] == before
    assert not store.bindings()[old_id]["notify_revoke"]


async def test_cancel_of_durable_grant_uses_its_binding_token_not_request_secret(tmp_path):
    store, request, local_id = previous_grant(tmp_path)
    row = store.bindings()[local_id]
    calls = []

    async def http(method, url, token=None, data=None):
        calls.append((method, url, token))

    await PairingClient(store, http=http).cancel(request["request_id"])
    assert calls == [
        ("DELETE", SITE + "/api/node-pairing/v1/bindings/binding_one", row["binding_token"])
    ]
    assert store.bindings()[local_id]["status"] == "revoked"
    assert not store.bindings()[local_id]["notify_revoke"]


async def test_revoke_already_in_flight_keeps_old_token_and_only_updates_old_record(tmp_path):
    store, _old, old_id = previous_grant(tmp_path)
    store.revoke(1)
    snapshot = store.bindings()[old_id]
    entered, finish = asyncio.Event(), asyncio.Event()

    async def http(_method, _url, token=None, data=None):
        assert token == snapshot["binding_token"]
        entered.set()
        await finish.wait()
        raise PairingError("unauthorized")

    task = asyncio.create_task(PairingClient(store, http=http).notify_revoke(snapshot))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        request = store.new_request(SITE)
        new_id = store.add_binding(request["request_id"], rotated(request["request_id"]))
        finish.set()
        assert await task == "authorization_denied"
        assert store.bindings()[new_id]["status"] == "paired"
        assert not store.bindings()[old_id]["notify_revoke"]
    finally:
        finish.set()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.parametrize("replacement_at", ["result", "ack"])
async def test_old_result_or_ack_arriving_after_renewal_reports_closed_authority(
    tmp_path, replacement_at
):
    store, request, old_id = previous_grant(tmp_path)
    original = grant(request["request_id"])
    api = RenewalAPI(store)
    winner = []

    async def http(method, url, token=None, data=None):
        response = await api(method, url, token=token, data=data)
        if url.endswith("/result"):
            response = original
        if url.endswith("/" + replacement_at):
            newer = store.new_request(SITE)
            winner.append(store.add_binding(newer["request_id"], rotated(newer["request_id"], "b")))
        return response

    client = PairingClient(store, http=http, browser=lambda _url: False)
    result = await client.enroll(resume=request["request_id"], tell=lambda _message: None)
    assert result["stage"] == "revoked"
    assert store.bindings()[old_id]["status"] == "revoked"
    assert store.bindings()[winner[0]]["status"] == "paired"
    if replacement_at == "result":
        assert not any(url.endswith("/ack") for _method, url, _token in api.calls)


async def test_cancellation_during_ack_stays_cancelled_in_local_request(tmp_path):
    store = Store(tmp_path)
    api = RenewalAPI(store)
    client = PairingClient(store, browser=lambda _url: False)

    async def http(method, url, token=None, data=None):
        if method == "DELETE" and "/bindings/" in url:
            return None
        response = await api(method, url, token=token, data=data)
        if url.endswith("/ack"):
            await client.cancel(api.result["request_id"])
        return response

    client.http = http
    result = await client.enroll(SITE, tell=lambda _message: None)
    assert result["stage"] == "cancelled"
    assert store.read()["requests"][api.result["request_id"]]["stage"] == "cancelled"
