"""Executable smoke and real-engine loopback checks share the production owners."""

import asyncio
import sys
import time
from pathlib import Path

from variko_katago_node import __version__
from variko_katago_node.agent import Agent, Backoff
from variko_katago_node.config import ConfigError, verify_engine_files
from variko_katago_node.engine import Engine
from variko_katago_node.protocol import VERSION
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.resources import Policy, Resources


async def exercise(command, policy, *, synthetic, configuration=None):
    async with Coordinator() as coordinator:
        agent = Agent(Engine(command, configuration=configuration), Resources(policy))
        stop = asyncio.Event()
        run = asyncio.create_task(
            agent.run(coordinator.url, coordinator.token, stop, backoff=Backoff(0.02, 0.1))
        )
        start = time.monotonic()
        try:
            node = await coordinator.next_node(timeout=15)
            if not synthetic and node.hello["engine"].get("git_hash") == "synthetic":
                raise ConfigError("synthetic_engine_in_real_mode")
            query = {
                "moves": [],
                "rules": "chinese",
                "komi": 7.5,
                "boardXSize": 9,
                "boardYSize": 9,
                "reportDuringSearchEvery": 0.05,
            }
            await node.assign("synthetic-neighbour", query=query)
            accepted = await node.wait("accepted", "synthetic-neighbour")
            first_result = await node.wait("result", "synthetic-neighbour", timeout=15)
            single_seconds = time.monotonic() - start
            single = await node.wait("terminated", "synthetic-neighbour")
            if single["reason"] != "completed" or not first_result["data"].get("rootInfo"):
                raise ConfigError("real_or_synthetic_analysis_failed")
            await node.assign(
                "synthetic-cancel", query=query, budget={"maxVisits": 2_000_000_000, "maxTime": 5}
            )
            await node.wait("accepted", "synthetic-cancel")
            concurrent = policy.max_concurrent >= 2
            if concurrent:
                await node.assign("synthetic-two", query=query)
                await node.wait("accepted", "synthetic-two")
            await node.cancel("synthetic-cancel")
            cancel = await node.wait("terminated", "synthetic-cancel")
            if not concurrent:
                await node.assign("synthetic-two", query=query)
                await node.wait("accepted", "synthetic-two")
            neighbour = await node.wait("terminated", "synthetic-two", timeout=15)
            if (
                cancel["reason"] not in {"cancelled", "completed"}
                or neighbour["reason"] != "completed"
            ):
                raise ConfigError("isolation_check_failed")
            return {
                "mode": "synthetic" if synthetic else "real-engine",
                "node": __version__,
                "protocol": VERSION,
                "engine": "SYNTHETIC" if synthetic else node.hello["engine"],
                "requested": accepted["requested"],
                "accepted": accepted["accepted"],
                "observed": single["observed"],
                "single_seconds": round(single_seconds, 4),
                "termination_reason": single["reason"],
                "cancel_reason": cancel["reason"],
                "neighbour_reason": neighbour["reason"],
                "shared_isolation": "exercised" if concurrent else "not_run_requires_two_slots",
                "real_gpu_verified": False,
            }
        finally:
            stop.set()
            await asyncio.wait_for(run, 8)


async def smoke():
    command = [
        sys._base_executable,
        "-u",
        str(Path(__file__).with_name("fake_engine.py")),
        "--delay",
        "0.12",
    ]
    return await exercise(command, Policy(max_concurrent=2, max_visits=30), synthetic=True)


async def real_check(config, *, scenario="basic"):
    verify_engine_files(config)
    if scenario == "bundle":
        from variko_katago_node.reference.bundle import exercise_bundle

        result = await exercise_bundle(config)
    elif scenario == "pairing":
        from variko_katago_node.reference.local import exercise_pairing

        if not config.connection.get("dev_local", False):
            raise ConfigError("dev_local_required")
        result = await exercise_pairing(
            config.engine.command(),
            config.policy,
            state_parent=Path(config.engine.config).parent,
            configuration=config,
        )
    elif scenario == "device":
        from variko_katago_node.reference.device import exercise_device

        result = await exercise_device(
            config.engine.command(), config.policy, synthetic=False, configuration=config
        )
    else:
        result = await exercise(
            config.engine.command(), config.policy, synthetic=False, configuration=config
        )
    result["model_sha256"] = config.engine.model_sha256
    result["backend_configured"] = config.engine.backend
    # Backend label is operator configuration; GPU/driver/container evidence is separate.
    return result
