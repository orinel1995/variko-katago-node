"""Opt-in device faults; a fake run validates only this harness, never hardware."""

import asyncio
import time

from variko_katago_node.agent import Agent, Backoff
from variko_katago_node.config import ConfigError
from variko_katago_node.engine import Engine
from variko_katago_node.engine.process import kill_tree, process_tree_memory
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.resources import Resources


async def idle(resources):
    async with asyncio.timeout(5):
        while resources.used:
            await asyncio.sleep(0.01)


async def exercise_device(command, policy, *, synthetic=False, configuration=None):
    if policy.max_concurrent < 2:
        raise ConfigError("device_scenario_requires_two_slots")
    async with Coordinator(heartbeat=0.1) as coordinator:
        agent = Agent(Engine(command, configuration=configuration), Resources(policy))
        stop = asyncio.Event()
        run = asyncio.create_task(
            agent.run(coordinator.url, coordinator.token, stop, backoff=Backoff(0.02, 0.1))
        )
        try:
            node = await coordinator.next_node(timeout=15)
            identity = node.hello["engine"]
            if not synthetic and identity.get("git_hash") == "synthetic":
                raise ConfigError("synthetic_engine_in_real_mode")
            start = time.monotonic()
            await node.assign("single")
            accepted = await node.wait("accepted", "single")
            await node.wait(("progress", "result"), "single", timeout=15)
            first_latency = time.monotonic() - start
            single = await node.wait("terminated", "single", timeout=15)
            single_elapsed = time.monotonic() - start
            if single["reason"] != "completed":
                raise ConfigError("single_analysis_failed")
            start = time.monotonic()
            for identity_id in ["cancel-target", "neighbour"]:
                await node.assign(identity_id)
                await node.wait("accepted", identity_id)
            await node.wait(("progress", "result"), "cancel-target")
            await node.cancel("cancel-target")
            cancelled = await node.wait("terminated", "cancel-target", timeout=15)
            neighbour = await node.wait("terminated", "neighbour", timeout=15)
            pair_elapsed = time.monotonic() - start
            if neighbour["reason"] != "completed":
                raise ConfigError("neighbour_analysis_failed")
            memory = process_tree_memory(agent.engine.pid)
            # Previous probes warmed the 9x9 position/cache. Use a fresh supported
            # board size so expiry is less likely to race an already-cached result.
            await node.assign(
                "short-lease",
                lease=0.01,
                query={
                    "moves": [],
                    "rules": "chinese",
                    "komi": 7.5,
                    "boardXSize": 19,
                    "boardYSize": 19,
                },
            )
            await node.wait("accepted", "short-lease")
            lease = await node.wait("terminated", "short-lease")
            await agent.resources.pause()
            await node.assign("paused")
            rejected = await node.wait("rejected", "paused")
            agent.resources.resume()
            await node.assign("network-orphan")
            await node.wait("accepted", "network-orphan")
            await node.socket.close()
            node = await coordinator.next_node()
            await idle(agent.resources)
            await node.assign("process-orphan")
            await node.wait("accepted", "process-orphan")
            await kill_tree(agent.engine.process)
            replacement = await coordinator.next_node(timeout=15)
            await idle(agent.resources)
            await replacement.assign("after-restart")
            await replacement.wait("accepted", "after-restart")
            recovered = await replacement.wait("terminated", "after-restart", timeout=15)
            await idle(agent.resources)
            return {
                "mode": "synthetic-device-scenario" if synthetic else "real-device-scenario",
                "real_gpu_verified": False,
                "engine": identity,
                "requested": accepted["requested"],
                "accepted": accepted["accepted"],
                "single_observed": single["observed"],
                "single_first_seconds": round(first_latency, 4),
                "single_total_seconds": round(single_elapsed, 4),
                "pair_total_seconds": round(pair_elapsed, 4),
                "engine_rss_bytes": memory["rss_bytes"],
                "engine_rss_scope": memory["scope"],
                "engine_rss_complete": memory["complete"],
                "engine_process_count": memory["process_count"],
                "cancel_reason": cancelled["reason"],
                "neighbour_reason": neighbour["reason"],
                "lease_reason": lease["reason"],
                "lease_check": "passed" if lease["reason"] == "lease_expired" else "not_exercised",
                "pause_rejection": rejected["reason"],
                "connections": agent.connections,
                "restart_reason": recovered["reason"],
                "final_permits": agent.resources.used,
                "desktop_responsiveness": "operator_measurement_required",
                "gpu_memory": "operator_nvidia_smi_required",
            }
        except TimeoutError:
            raise ConfigError("device_scenario_timeout") from None
        finally:
            stop.set()
            await asyncio.wait_for(run, 8)
