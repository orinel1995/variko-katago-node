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


async def test_http_denial_detaches_old_session_and_clears_cached_verification(
    tmp_path, fake_command
):
    from test_pairing_store_client import grant

    from variko_katago_node.reference.coordinator import Coordinator

    store = Store(tmp_path)
    request = store.new_request("https://site.example.test")
    local_id = store.add_binding(request["request_id"], grant(request["request_id"]))
    allowed = False

    async def http(*_args, **_kwargs):
        if not allowed:
            raise PairingError("unauthorized")
        from variko_katago_node.pairing.contract import message

        return message(
            "binding_state",
            binding_id="binding_one",
            state="active",
            verification={"state": "pending"},
        )

    client = PairingClient(store, http=http)
    service = BindingService(store, Engine(fake_command), Resources(Policy()), client=client)
    async with Coordinator() as peer, service.runtime:
        await service.runtime.add(local_id, peer.url, peer.token)
        node = await peer.next_node()
        await node.wait("availability")
        pid = service.runtime.engine.process.pid
        service.stages[local_id] = "verified"
        await service._poll(local_id)
        assert store.bindings()[local_id]["status"] == "authorization_denied"
        assert local_id not in service.runtime.entries
        await node.socket.wait_closed()
        assert service.runtime.engine.process.pid == pid
        allowed = True
        assert await client.retry_authorization(store.bindings()[local_id]) == "paired"
        assert (await service.verify(local_id, seconds=0.05))["stage"] != "verified"


async def test_explicit_verify_recovers_denied_current_binding_with_existing_owner(
    tmp_path, fake_command, tls, monkeypatch
):
    from types import SimpleNamespace

    from test_pairing_store_client import grant

    from variko_katago_node.pairing import commands

    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        reference.coordinator.heartbeat = 2
        store = Store(tmp_path / "pairing")
        old = store.new_request(reference.url)
        old_id = store.add_binding(old["request_id"], grant(old["request_id"], "retired_binding"))
        store.revoke(1)
        client = PairingClient(
            store,
            http=HTTPS(client_tls),
            browser=lambda url: reference.approve(url.rsplit("/", 1)[-1]),
        )
        current = await client.enroll(reference.url, tell=lambda _m: None)
        local_id = current["local_id"]
        neighbour = await client.enroll(reference.url, tell=lambda _m: None)
        neighbour_id = neighbour["local_id"]
        before = store.read()
        rejected = True
        authorize = reference.coordinator.authorize
        token = before["bindings"][local_id]["compute_token"]
        reference.coordinator.authorize = lambda authorization: (
            authorize(authorization) and not (rejected and authorization == "Bearer " + token)
        )
        config = SimpleNamespace(
            engine=SimpleNamespace(command=lambda: fake_command), policy=Policy()
        )
        monkeypatch.setattr(commands, "load_config", lambda _path: config)
        monkeypatch.setattr(commands, "configured_store", lambda *_args: store)
        monkeypatch.setattr(commands, "verify_engine_files", lambda _config: None)
        monkeypatch.setattr(commands, "PairingClient", lambda _store: client)

        async with BindingService(
            store,
            Engine(fake_command),
            Resources(Policy()),
            client=client,
            ssl_context=client_tls,
        ) as service:
            assert (await service.verify(neighbour_id))["stage"] == "verified"
            await wait_for(lambda: store.bindings()[local_id]["status"] == "authorization_denied")
            pid = service.runtime.engine.process.pid
            rejected = False
            outcome = await commands.verify_binding(tmp_path / "node.toml", store.directory, 2)
            assert outcome["stage"] == "verified"
            assert outcome["authorization"] == "rechecked_active"
            assert store.read()["device_id"] == before["device_id"]
            assert store.bindings()[old_id] == before["bindings"][old_id]
            assert store.bindings()[local_id]["compute_token"] == token
            assert service.runtime.engine.process.pid == pid
            other = reference.bindings[store.bindings()[neighbour_id]["binding_id"]]["node"]
            await other.assign("after-recovery", budget={"maxVisits": 1, "maxTime": 5})
            await other.wait("accepted", "after-recovery")
            assert (await other.wait("terminated", "after-recovery"))["reason"] == "completed"
            assert service.runtime.resources.used == 0
            assert (await commands.verify_binding(tmp_path / "node.toml", store.directory, 1)) == {
                "stage": "revoked"
            }


@pytest.mark.parametrize("closed", ["revoked", "authorization_denied"])
@pytest.mark.parametrize("cached", ["verified", "verification_failed"])
async def test_closed_authority_wins_over_cached_verification_stage(
    tmp_path, fake_command, closed, cached
):
    from test_pairing_store_client import grant

    store = Store(tmp_path)
    request = store.new_request("https://site.example.test")
    local_id = store.add_binding(request["request_id"], grant(request["request_id"]))
    store.set_status(local_id, closed)
    service = BindingService(store, Engine(fake_command), Resources(Policy()))
    service.stages[local_id] = cached
    assert (await service.verify(local_id, seconds=0.1))["stage"] == closed


async def test_active_id_reauthorization_preserves_other_work_engine_and_result_fences(
    tmp_path, fake_command, tls, monkeypatch
):
    from variko_katago_node.agent import Session

    original_session_init = Session.__init__

    def colliding_sessions(self, owner, transport):
        original_session_init(self, owner, transport)
        self.id = "synthetic-shared-session"

    monkeypatch.setattr(Session, "__init__", colliding_sessions)
    server_tls, client_tls = tls
    async with PairingReference(server_tls) as reference:
        reference.coordinator.heartbeat = 2  # Filesystem ACL updates can block this test's loop.
        store = Store(tmp_path)
        device_id = store.read()["device_id"]
        http = HTTPS(client_tls)
        enroller = PairingClient(
            store, http=http, browser=lambda url: reference.approve(url.rsplit("/", 1)[-1])
        )
        first = await enroller.enroll(reference.url, tell=lambda _message: None)
        second = await enroller.enroll(reference.url, tell=lambda _message: None)
        old_id, other_id = first["local_id"], second["local_id"]
        old = store.bindings()[old_id]
        other_bid = store.bindings()[other_id]["binding_id"]
        owner = Resources(Policy(max_concurrent=2))
        async with BindingService(
            store,
            Engine([*fake_command, "--delay", "0.4"]),
            owner,
            client=PairingClient(store, http=http),
            ssl_context=client_tls,
        ) as service:
            assert (await service.verify(old_id))["stage"] == "verified"
            assert (await service.verify(other_id))["stage"] == "verified"
            pid = service.runtime.engine.pid
            other_before = store.bindings()[other_id]
            other_node = reference.bindings[other_bid]["node"]
            # Hold back the old status observer, like a delayed revoke notification.
            poller = service.pollers.pop(old_id)
            poller.cancel()
            await asyncio.gather(poller, return_exceptions=True)
            original_verify = reference._verify_node
            release_check = asyncio.Event()
            replacement = []

            async def delay_fresh_check(node, binding):
                if replacement and binding is replacement[0]:
                    await release_check.wait()
                await original_verify(node, binding)

            reference._verify_node = delay_fresh_check

            def approve_same_id(url):
                rid = url.rsplit("/", 1)[-1]
                prior = reference.bindings[old["binding_id"]]
                prior["revoked"] = True  # Delay socket closure to expose stale local authority.
                reference.approve(rid)
                result = reference.requests[rid]["result"]
                allocated = reference.bindings.pop(result["binding_id"])
                result.update(binding_id=old["binding_id"], created_at=old["created_at"])
                allocated.update(binding_id=old["binding_id"], created_at=old["created_at"])
                allocated["verification"] = dict(prior["verification"])
                reference.bindings[old["binding_id"]] = allocated
                replacement.append(allocated)

            proof_seen = []

            async def begin_other_work(method, url, token=None, data=None):
                response = await http(method, url, token=token, data=data)
                if method == "GET" and "/bindings/" in url and not proof_seen:
                    assert token != old["binding_token"]
                    assert store.bindings()[old_id]["status"] == "verified"
                    proof_seen.append(True)
                    await other_node.assign(
                        "other-inflight", budget={"maxVisits": 1, "maxTime": 10}
                    )
                    await other_node.wait("accepted", "other-inflight")
                    assert owner.used == 1
                return response

            enroller.browser, enroller.http = approve_same_id, begin_other_work
            renewed = await enroller.enroll(reference.url, tell=lambda _message: None)
            new_id = renewed["local_id"]
            assert proof_seen and new_id != old_id
            assert (await service.verify(old_id))["stage"] == "revoked"

            def fresh_session_unverified():
                entry = service.runtime.entries.get(new_id)
                current = entry[0].current if entry else None
                return (
                    current
                    and current.negotiated
                    and store.bindings()[new_id]["status"] == "verification_pending"
                )

            await wait_for(fresh_session_unverified)
            assert store.bindings()[new_id]["status"] == "verification_pending"
            release_check.set()
            assert (await service.verify(new_id))["stage"] == "verified"
            assert (await other_node.wait("terminated", "other-inflight"))["reason"] == "completed"
            assert store.read()["device_id"] == device_id
            assert store.bindings()[other_id] == other_before
            assert service.runtime.engine.pid == pid
            assert service.runtime.resources is owner
            await wait_for(lambda: old_id not in service.runtime.entries and owner.used == 0)
            assert len(service.runtime.entries) == 2

            # A packet already sent with the retired token must not revoke the new grant.
            with pytest.raises(PairingError, match="unauthorized"):
                await http(
                    "DELETE",
                    reference.url + PREFIX + "/bindings/" + old["binding_id"],
                    token=old["binding_token"],
                )
            await enroller.notify_revoke(old)
            await enroller.cancel(old["request_id"])
            assert reference.bindings[old["binding_id"]]["revoked"] is False

            new_node = reference.bindings[old["binding_id"]]["node"]
            assert new_node.session == other_node.session
            for node, visits in [(other_node, 1), (new_node, 2)]:
                await node.assign("same-ids", budget={"maxVisits": visits, "maxTime": 10})
                await node.wait("accepted", "same-ids")
            assert owner.used == 2
            await new_node.assign("overflow")
            assert (await new_node.wait("rejected", "overflow"))["reason"] == "busy"
            for node, visits in [(other_node, 1), (new_node, 2)]:
                assert (await node.wait("result", "same-ids"))["data"]["rootInfo"][
                    "visits"
                ] == visits
                assert (await node.wait("terminated", "same-ids"))["reason"] == "completed"
            await wait_for(lambda: owner.used == 0)
            assert service.runtime.engine.pid == pid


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
