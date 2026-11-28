import asyncio

import pytest

from variko_katago_node.agent import Agent, AuthenticationError, Backoff
from variko_katago_node.engine import Engine
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.reference.scenarios import smoke
from variko_katago_node.resources import Policy, Resources


async def test_loopback_two_callers_budget_cancel_lease_reconnect(fake_command):
    async with Coordinator(heartbeat=0.05, lease=0.1) as coordinator:
        agent = Agent(
            Engine([*fake_command, "--delay", "0.4"]),
            Resources(Policy(max_concurrent=2, max_visits=10)),
        )
        stop = asyncio.Event()
        task = asyncio.create_task(
            agent.run(coordinator.url, coordinator.token, stop, backoff=Backoff(0.01, 0.02))
        )
        try:
            first = await coordinator.next_node()
            await first.assign("caller-one", lease=1)
            await first.assign("caller-two", lease=1)
            accepted = await first.wait("accepted", "caller-one")
            assert accepted["requested"]["maxVisits"] == 100
            assert accepted["accepted"]["maxVisits"] == 10
            await first.cancel("caller-one")
            assert (await first.wait("cancelling", "caller-one"))["reason"] == "cancelled"
            assert (await first.wait("terminated", "caller-one"))["reason"] == "cancelled"
            assert (await first.wait("terminated", "caller-two"))["reason"] == "lease_expired"
            await first.assign("orphan", lease=1)
            await first.wait("accepted", "orphan")
            await first.socket.close()
            second = await coordinator.next_node()
            assert second.session != first.session
            assert (await second.wait("reconcile"))["active"] == []
            async with asyncio.timeout(3):
                while agent.resources.used:
                    await asyncio.sleep(0.005)
            await second.assign("replacement", lease=1)
            await second.wait("accepted", "replacement")
            await second.renew("replacement", seq=1, lease=1)
            await second.cancel("replacement")
            assert (await second.wait("terminated", "replacement"))["reason"] == "cancelled"
        finally:
            stop.set()
            await asyncio.wait_for(task, 5)
        assert agent.resources.used == 0
        assert not agent.owned_tasks


async def test_authentication_failure_is_explicit_and_cleans_engine(fake_command):
    async with Coordinator() as c:
        a = Agent(Engine(fake_command), Resources(Policy()))
        with pytest.raises(AuthenticationError):
            await a.run(c.url, "wrong-synthetic", asyncio.Event())
        assert a.engine.process.returncode is not None
        assert a.connections == 0


async def test_synthetic_smoke_has_truthful_identity():
    result = await smoke()
    assert result["mode"] == "synthetic"
    assert result["engine"] == "SYNTHETIC"
    assert result["neighbour_reason"] == "completed"
    assert result["cancel_reason"] == "cancelled"


def test_reference_refuses_public_binding():
    with pytest.raises(ValueError, match="loopback"):
        Coordinator(host="0.0.0.0")
