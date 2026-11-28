import asyncio

from variko_katago_node.engine import Engine
from variko_katago_node.pairing.runtime import DeviceRuntime
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.resources import Policy, Resources


async def test_two_bindings_same_ids_one_engine_atomic_limit_and_revoke(fake_command, monkeypatch):
    from variko_katago_node.agent import Session

    original = Session.__init__

    def same_generation(self, owner, transport):
        original(self, owner, transport)
        self.id = "colliding-session"

    monkeypatch.setattr(Session, "__init__", same_generation)
    async with Coordinator() as first, Coordinator() as second:
        engine = Engine([*fake_command, "--delay", "0.4", "--cancel-delay", "0.1"])
        resources = Resources(Policy(max_concurrent=2))
        async with DeviceRuntime(engine, resources) as runtime:
            a = await runtime.add("local_a", first.url, first.token)
            b = await runtime.add("local_b", second.url, second.token)
            one, two = await asyncio.gather(first.next_node(), second.next_node())
            assert one.session == two.session
            # Equal external request/attempt IDs are scoped to independent binding Agents.
            await one.assign("collision")
            await two.assign("collision")
            await one.wait("accepted", "collision")
            await two.wait("accepted", "collision")
            assert resources.used == 2
            assert a.engine is b.engine is engine
            await one.assign("overflow")
            assert (await one.wait("rejected", "overflow"))["reason"] == "busy"
            pid = engine.pid
            stopping = asyncio.create_task(runtime.remove("local_a"))
            await asyncio.sleep(0.03)
            assert resources.used == 2  # Cancellation intent cannot release a physical slot.
            await stopping
            assert (await two.wait("terminated", "collision"))["reason"] == "completed"
            assert engine.pid == pid and engine.ready
            await two.assign("still-alive")
            assert (await two.wait("terminated", "still-alive"))["reason"] == "completed"
        assert resources.used == 0
        assert engine.process.returncode is not None
