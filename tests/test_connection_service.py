import asyncio

from test_pairing_store_client import grant

from variko_katago_node.diagnostics import Diagnostics
from variko_katago_node.engine import Engine
from variko_katago_node.pairing.contract import message
from variko_katago_node.pairing.service import BindingService
from variko_katago_node.pairing.store import Store
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.resources import Policy, Resources


async def test_old_site_failed_receipt_does_not_replace_current_transport(tmp_path, fake_command):
    async with Coordinator(token="x" * 48) as peer:

        class Client:
            async def status(self, row):
                return message(
                    "binding_state",
                    binding_id=row["binding_id"],
                    state="active",
                    verification={"state": "failed"},
                )

        # Use the synthetic coordinator with no application business rules.
        # Stored endpoint is immutable in normal operation; test inserts a synthetic grant afresh.
        store2 = Store(tmp_path / "other", dev_local=True)
        request2 = store2.new_request("http://127.0.0.1")
        result = {
            **grant(request2["request_id"]),
            "connection": {"transport": "direct", "endpoint": peer.url},
        }
        local_id2 = store2.add_binding(request2["request_id"], result)
        diagnostics = Diagnostics(tmp_path / "other")
        async with BindingService(
            store2,
            Engine(fake_command),
            Resources(Policy()),
            client=Client(),
            diagnostics=diagnostics,
        ) as service:
            node = await peer.next_node()
            await node.wait("availability")
            deadline = asyncio.get_running_loop().time() + 12
            while store2.bindings()[local_id2]["status"] != "verification_failed":
                assert asyncio.get_running_loop().time() < deadline, (
                    store2.bindings()[local_id2]["status"],
                    service.stages,
                    service.task.exception() if service.task.done() else None,
                    {key: task.exception() for key, task in service.pollers.items() if task.done()},
                )
                await asyncio.sleep(0.02)
            view = diagnostics.snapshot()["bindings"]["1"]
            assert view["verification"]["phase"] == "site_failed"
            assert view["transport"]["last_confirmed_phase"] == "availability_reported"
            assert view["admission"]["ready"]
        assert store2.bindings()[local_id2]["status"] == "verification_failed"


async def test_engine_start_failure_still_persists_diagnostic(tmp_path):
    store = Store(tmp_path / "pairing")
    diagnostics = Diagnostics(store.directory)
    try:
        async with BindingService(
            store,
            Engine(["nonexistent-engine-fixture"]),
            Resources(Policy()),
            diagnostics=diagnostics,
        ):
            pass
    except Exception:
        pass
    assert diagnostics.snapshot()["engine"]["phase"] == "engine_failed"
    assert diagnostics.snapshot()["supervisor"]["state"] == "stopped"


async def test_shared_engine_restart_reports_loss_and_new_readiness(tmp_path, fake_command):
    store = Store(tmp_path / "pairing")
    diagnostics = Diagnostics(store.directory)
    async with BindingService(
        store, Engine(fake_command), Resources(Policy()), diagnostics=diagnostics
    ) as service:
        first_pid = service.runtime.engine.pid
        service.runtime.engine.process.kill()
        deadline = asyncio.get_running_loop().time() + 6
        while service.runtime.engine.pid == first_pid or not service.runtime.engine.ready:
            assert asyncio.get_running_loop().time() < deadline
            await asyncio.sleep(0.02)
        phases = [event["phase"] for event in diagnostics.snapshot()["events"]]
        assert "engine_failed" in phases
        assert phases.count("engine_ready") >= 2
    assert diagnostics.snapshot()["engine"]["phase"] == "engine_stopped"


async def test_diagnostic_start_failure_does_not_leave_execution_lock_held(tmp_path, fake_command):
    import pytest

    from variko_katago_node.pairing.ownership import ExecutionLease

    class BrokenDiagnostics:
        def start(self, _mode):
            raise OSError("synthetic-diagnostics-failure")

    store = Store(tmp_path / "pairing")
    service = BindingService(
        store, Engine(fake_command), Resources(Policy()), diagnostics=BrokenDiagnostics()
    )
    with pytest.raises(OSError):
        await service.__aenter__()
    with ExecutionLease(store.directory):
        pass


async def test_runtime_close_failure_still_releases_owned_tunnel_and_lease(tmp_path, fake_command):
    import pytest

    from variko_katago_node.pairing.ownership import ExecutionLease

    class Tunnel:
        closed = False

        async def close(self):
            self.closed = True

    store = Store(tmp_path / "pairing")
    tunnel = Tunnel()
    service = BindingService(
        store,
        Engine(fake_command),
        Resources(Policy()),
        tunnels=tunnel,
        diagnostics=Diagnostics(store.directory),
    )
    await service.__aenter__()
    original = service.runtime.__aexit__

    async def fail_after_cleanup(*exc):
        await original(*exc)
        raise RuntimeError("synthetic-close-failure")

    service.runtime.__aexit__ = fail_after_cleanup
    with pytest.raises(RuntimeError, match="synthetic-close-failure"):
        await service.__aexit__(None, None, None)
    assert tunnel.closed
    with ExecutionLease(store.directory):
        pass


async def test_diagnostic_ready_write_failure_closes_engine_and_releases_lock(
    tmp_path, fake_command
):
    import pytest

    from variko_katago_node.pairing.ownership import ExecutionLease

    class BrokenReady(Diagnostics):
        def record(self, component, phase, state, **fields):
            if phase == "engine_ready":
                raise OSError("synthetic-ready-write-failure")
            return super().record(component, phase, state, **fields)

    store = Store(tmp_path / "pairing")
    service = BindingService(
        store, Engine(fake_command), Resources(Policy()), diagnostics=BrokenReady(store.directory)
    )
    with pytest.raises(OSError):
        await service.__aenter__()
    assert not service.runtime.engine.ready
    with ExecutionLease(store.directory):
        pass
