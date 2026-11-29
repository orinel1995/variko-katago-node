import asyncio
import ssl
from pathlib import Path

import pytest

from variko_katago_node.engine import Engine
from variko_katago_node.pairing.client import PREFIX, PairingClient
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.http import HTTPS
from variko_katago_node.pairing.service import BindingService
from variko_katago_node.pairing.store import Store
from variko_katago_node.reference.pairing import PairingReference
from variko_katago_node.resources import Policy, Resources


@pytest.fixture
def tls():
    base = Path(__file__).with_name("tls")
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(base / "localhost.crt", base / "localhost.key")
    client = ssl.create_default_context(cafile=str(base / "localhost.crt"))
    return server, client


async def wait_for(predicate, seconds=8):
    async with asyncio.timeout(seconds):
        while not predicate():
            await asyncio.sleep(0.02)


async def test_site_can_retry_failed_verification_on_the_same_connection(
    tmp_path, fake_command, tls
):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        store = Store(tmp_path)
        client = PairingClient(
            store,
            http=HTTPS(client_tls),
            browser=lambda url: reference.approve(url.rsplit("/", 1)[-1]),
        )
        enrolled = await client.enroll(reference.url, tell=lambda _m: None)
        local_id = enrolled["local_id"]
        async with BindingService(
            store,
            Engine(fake_command),
            Resources(Policy()),
            client=client,
            ssl_context=client_tls,
        ) as service:
            assert (await service.verify(local_id))["stage"] == "verified"
            binding = next(iter(reference.bindings.values()))
            binding["verification"] = {"state": "failed"}
            await wait_for(lambda: store.bindings()[local_id]["status"] == "verification_failed")
            node = binding["node"]
            await node.assign("retry-check", budget={"maxVisits": 1, "maxTime": 5})
            await node.wait("accepted", "retry-check")
            await node.wait("result", "retry-check")
            assert (await node.wait("terminated", "retry-check"))["reason"] == "completed"
            binding["verification"] = {
                "state": "verified",
                "request_id": "retry-check",
                "attempt_id": "retry-check",
                "session": node.session,
                "evidence_id": "synthetic-retry-evidence",
            }
            await wait_for(lambda: store.bindings()[local_id]["status"] == "verified")
            assert service.runtime.resources.used == 0


async def test_reenrollment_reuses_remote_id_but_not_closed_local_authority(
    tmp_path, fake_command, tls
):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        store = Store(tmp_path)
        client = PairingClient(
            store,
            http=HTTPS(client_tls),
            browser=lambda url: reference.approve(url.rsplit("/", 1)[-1]),
        )
        first = await client.enroll(reference.url, tell=lambda _m: None)
        old_id = first["local_id"]
        old_bid = store.bindings()[old_id]["binding_id"]
        async with BindingService(
            store,
            Engine(fake_command),
            Resources(Policy()),
            client=client,
            ssl_context=client_tls,
        ) as service:
            assert (await service.verify(old_id))["stage"] == "verified"
            pid = service.runtime.engine.process.pid
            await reference.revoke(old_bid)
            store.revoke(1)
            await wait_for(lambda: old_id not in service.runtime.entries)

            def approve_reusing_id(url):
                rid = url.rsplit("/", 1)[-1]
                reference.approve(rid)
                result = reference.requests[rid]["result"]
                allocated = reference.bindings.pop(result["binding_id"])
                result["binding_id"] = old_bid
                reference.bindings[old_bid] = {**allocated, "binding_id": old_bid}

            client.browser = approve_reusing_id
            renewed = await client.enroll(reference.url, tell=lambda _m: None)
            new_id = renewed["local_id"]
            assert new_id != old_id
            assert (await service.verify(new_id))["stage"] == "verified"
            assert store.bindings()[old_id]["status"] == "revoked"
            assert len(service.runtime.entries) == 1
            assert service.runtime.engine.process.pid == pid
            assert service.runtime.resources.used == 0
            # Pending offline notification with the old token must not revoke the new grant.
            await service.notify_revocations()
            assert reference.bindings[old_bid]["revoked"] is False
            assert store.bindings()[old_id]["notify_revoke"] is False


async def test_tls_browser_approval_secret_binding_and_site_verification(
    tmp_path, fake_command, tls
):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        store = Store(tmp_path / "pairing")
        client = PairingClient(store, http=HTTPS(client_tls), browser=lambda _u: False)
        shown = []
        task = asyncio.create_task(client.enroll(reference.url, tell=shown.append))
        await wait_for(lambda: bool(shown))
        rid = shown[0]["resume_request"]
        # Public code and even the request identity cannot fetch credentials.
        with pytest.raises(PairingError, match="unauthorized"):
            await client.http(
                "GET", reference.url + PREFIX + "/requests/" + rid, token=shown[0]["code"]
            )
        reference.approve(rid)  # Synthetic authenticated browser action, separate from node API.
        result = await task
        assert result["stage"] == "verification_pending"
        engine = Engine(fake_command)
        async with BindingService(
            store, engine, Resources(Policy()), client=client, ssl_context=client_tls
        ) as service:
            assert (await service.verify(result["local_id"]))["stage"] == "verified"
            assert service.runtime.engine.identity["git_hash"] == "synthetic"
        assert store.list_bindings()[0]["status"] == "verified"


async def test_two_accounts_offline_local_revoke_server_revoke_and_restart(
    tmp_path, fake_command, tls
):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        store = Store(tmp_path / "pairing")
        c = PairingClient(store, http=HTTPS(client_tls), browser=lambda _u: False)
        ids = []
        for _ in range(2):
            shown = []
            task = asyncio.create_task(c.enroll(reference.url, tell=shown.append))
            await wait_for(lambda items=shown: bool(items))
            reference.approve(shown[0]["resume_request"])
            ids.append((await task)["local_id"])
        async with BindingService(
            store,
            Engine([*fake_command, "--delay", ".2"]),
            Resources(Policy()),
            client=c,
            ssl_context=client_tls,
        ) as service:
            for identity in ids:
                assert (await service.verify(identity))["stage"] == "verified"
            pid = service.runtime.engine.pid
            # Local prohibition is independent of notification HTTP availability.
            store.revoke(1)
            await wait_for(lambda: ids[0] not in service.runtime.entries)
            assert ids[1] in service.runtime.entries
            assert service.runtime.engine.pid == pid
            shown = []
            adding = asyncio.create_task(c.enroll(reference.url, tell=shown.append))
            await wait_for(lambda: bool(shown))
            reference.approve(shown[0]["resume_request"])
            third = (await adding)["local_id"]
            assert (await service.verify(third))["stage"] == "verified"
            await reference.revoke(store.bindings()[ids[1]]["binding_id"])
            await wait_for(
                lambda: store.bindings()[ids[1]]["status"] in {"revoked", "authorization_denied"}
            )
            assert service.runtime.engine.ready
            assert third in service.runtime.entries and service.runtime.engine.pid == pid
            survivor = reference.bindings[store.bindings()[third]["binding_id"]]["node"]
            assert survivor.hello["node_id"] == store.read()["device_id"]
            await survivor.assign("after-other-site-revoke")
            assert (await survivor.wait("terminated", "after-other-site-revoke"))[
                "reason"
            ] == "completed"
        assert Store(tmp_path / "pairing").list_bindings()[0]["status"] == "revoked"


async def test_registration_restart_uses_same_request_and_denial_expiry_cancel(tmp_path, tls):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as r:
        store = Store(tmp_path / "pairing")
        client = PairingClient(store, http=HTTPS(client_tls), browser=lambda _u: False)
        row = store.new_request(r.url)
        shown = []
        task = asyncio.create_task(client.enroll(resume=row["request_id"], tell=shown.append))
        await wait_for(lambda: bool(shown))
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        r.approve(row["request_id"])
        resumed = await client.enroll(resume=row["request_id"], tell=lambda _m: None)
        assert resumed["stage"] == "verification_pending"
        assert len(r.requests) == 1 and len(store.bindings()) == 1


async def test_second_service_cannot_load_second_engine_on_same_device(tmp_path, fake_command):
    store = Store(tmp_path / "pairing")
    second = Engine(fake_command)
    async with BindingService(store, Engine(fake_command), Resources(Policy())):
        with pytest.raises(PairingError, match="device_already_running"):
            async with BindingService(store, second, Resources(Policy())):
                pass
        assert second.process is None


@pytest.mark.parametrize("terminal", ["denied", "expired", "cancelled"])
async def test_tls_terminal_registration_states(tmp_path, tls, terminal):
    import time

    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        store = Store(tmp_path / "pairing")
        client = PairingClient(
            store, http=HTTPS(client_tls), browser=lambda _u: False, poll_floor=0.05
        )
        shown = []
        task = asyncio.create_task(client.enroll(reference.url, tell=shown.append))
        await wait_for(lambda: bool(shown))
        rid = shown[0]["resume_request"]
        if terminal == "denied":
            reference.deny(rid)
        elif terminal == "expired":
            reference.requests[rid]["expires_at"] = time.time() - 1
        else:
            await client.cancel(rid)
        assert (await task)["stage"] == terminal
        assert not store.bindings()


async def test_tls_lost_create_result_ack_responses_are_idempotent(tmp_path, tls):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        store = Store(tmp_path / "pairing")
        transport = HTTPS(client_tls)
        lost = {"create", "result", "ack"}

        async def flaky(method, url, token=None, data=None):
            value = await transport(method, url, token=token, data=data)
            category = (
                "create"
                if method == "POST" and url.endswith("/requests")
                else url.rsplit("/", 1)[-1]
            )
            if category in lost:
                lost.remove(category)
                raise PairingError("network_unavailable")
            return value

        client = PairingClient(store, http=flaky, browser=lambda _u: False, poll_floor=0.05)
        result = await client.enroll(
            reference.url, tell=lambda m: reference.approve(m["resume_request"])
        )
        assert result["stage"] == "verification_pending"
        assert len(reference.requests) == len(reference.bindings) == len(store.bindings()) == 1
        assert not lost


async def test_site_failed_verification_is_explicit_and_never_ready(
    tmp_path, fake_command, tls, monkeypatch
):
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:

        async def failed(_node, binding):
            binding["verification"] = {"state": "failed"}

        monkeypatch.setattr(reference, "_verify_node", failed)
        store = Store(tmp_path / "pairing")
        client = PairingClient(store, http=HTTPS(client_tls), browser=lambda _u: False)
        enrolled = await client.enroll(
            reference.url, tell=lambda m: reference.approve(m["resume_request"])
        )
        async with BindingService(
            store, Engine(fake_command), Resources(Policy()), client=client, ssl_context=client_tls
        ) as service:
            assert (await service.verify(enrolled["local_id"], seconds=5))[
                "stage"
            ] == "verification_failed"
        assert store.list_bindings()[0]["status"] != "verified"
