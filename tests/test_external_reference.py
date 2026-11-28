import asyncio

from variko_katago_node.agent import Agent
from variko_katago_node.engine import Engine
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.reference.external import external_scenario
from variko_katago_node.resources import Policy, Resources


async def test_external_scenario_uses_outbound_peer_and_drives_reconnect(fake_command):
    async with Coordinator(heartbeat=0.05) as c:
        agent = Agent(Engine([*fake_command, "--delay", "0.15"]), Resources(Policy()))
        stop = asyncio.Event()
        task = asyncio.create_task(agent.run(c.url, c.token, stop))
        try:
            result = await external_scenario(c)
            assert result["lease_reason"] == "lease_expired"
            assert result["cancel_reason"] == "cancelled"
            assert result["neighbour_reason"] == result["replacement_reason"] == "completed"
            assert result["session_replaced"]
        finally:
            stop.set()
            await task
