"""One-shot loopback pairing and real work, with temporary synthetic site credentials."""

import asyncio
from tempfile import TemporaryDirectory

from variko_katago_node.config import ConfigError
from variko_katago_node.engine import Engine
from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.service import BindingService
from variko_katago_node.pairing.store import Store
from variko_katago_node.reference.pairing import PairingReference
from variko_katago_node.resources import Resources


async def analysis(node, name, query, *, visits, synthetic):
    await node.assign(name, query=query, budget={"maxVisits": visits, "maxTime": 5})
    accepted = await node.wait("accepted", name)
    results, progress = [], 0
    async with asyncio.timeout(20):
        while True:
            event = await node.wait(("progress", "result", "terminated"), name, timeout=20)
            if event["type"] == "progress":
                progress += 1
            elif event["type"] == "result":
                results.append(event["data"])
            else:
                terminal = event
                break
    turns = sorted(result["turnNumber"] for result in results)
    expected = sorted(query.get("analyzeTurns", [len(query["moves"])]))
    if terminal["reason"] != "completed" or turns != expected:
        raise ConfigError("local_analysis_failed")
    summary = {
        "case": name,
        "turns": turns,
        "progress_events": progress,
        "ownership_cells": sum(len(result.get("ownership", [])) for result in results),
        "pv_moves": max(
            (len(move.get("pv", [])) for result in results for move in result.get("moveInfos", [])),
            default=0,
        ),
        "winrates": {
            str(result["turnNumber"]): result["rootInfo"]["winrate"]
            for result in results
            if "winrate" in result.get("rootInfo", {})
        },
        "requested": accepted["requested"],
        "accepted": accepted["accepted"],
        "observed": terminal["observed"],
        "termination_reason": terminal["reason"],
    }
    if query.get("includeOwnership") and summary["ownership_cells"] != 81:
        raise ConfigError("ownership_not_observed")
    if not synthetic and len(summary["winrates"]) != len(expected):
        raise ConfigError("winrate_not_observed")
    if name == "streaming-pv" and (not progress or not summary["pv_moves"]):
        raise ConfigError("streaming_pv_not_observed")
    return summary


async def exercise_pairing(command, policy, *, state_parent, synthetic=False, configuration=None):
    if policy.max_concurrent < 2:
        raise ConfigError("pairing_check_requires_two_slots")
    # The CLI holds the normal installation's ExecutionLease around the whole check.
    # Test credentials never replace its real binding vault or saved configuration.
    with TemporaryDirectory(dir=state_parent, prefix="pairing-check-") as directory:
        async with PairingReference(None, dev_local=True) as site:
            store = Store(directory, dev_local=True)
            engine, resources = Engine(command, configuration=configuration), Resources(policy)
            async with BindingService(store, engine, resources) as service:
                if not synthetic and engine.identity.get("git_hash") == "synthetic":
                    raise ConfigError("synthetic_engine_in_real_mode")
                client = PairingClient(
                    store, browser=lambda url: site.approve(url.rsplit("/", 1)[-1])
                )
                paired = await client.enroll(site.url, tell=lambda _m: None)
                if "local_id" not in paired:
                    raise ConfigError("reference_pairing_failed")
                verified = await service.verify(paired["local_id"])
                if verified["stage"] != "verified":
                    raise ConfigError("reference_verification_failed")
                node = next(iter(site.bindings.values()))["node"]
                base = {
                    "moves": [],
                    "rules": "chinese",
                    "komi": 7.5,
                    "boardXSize": 9,
                    "boardYSize": 9,
                }
                cases = [
                    ("ownership", {**base, "includeOwnership": True}, 1),
                    (
                        "game-turns",
                        {**base, "moves": [["B", "D4"], ["W", "F6"]], "analyzeTurns": [0, 2]},
                        1,
                    ),
                    (
                        "streaming-pv",
                        {**base, "moves": [["B", "E5"]], "reportDuringSearchEvery": 0.1},
                        3,
                    ),
                ]
                reports = [
                    await analysis(node, name, query, visits=visits, synthetic=synthetic)
                    for name, query, visits in cases
                ]
                await asyncio.sleep(0)  # Terminal cleanup callbacks own permit release.
                if resources.used:
                    raise ConfigError("local_permits_not_released")
                report = {
                    "mode": "synthetic-pairing" if synthetic else "real-engine-local-pairing",
                    "site": "synthetic-loopback-reference",
                    "browser_approval": "simulated",
                    "pairing": "verified",
                    "engine": "SYNTHETIC" if synthetic else engine.identity,
                    "analyses": reports,
                    "final_permits": resources.used,
                    "application_integration": "pending",
                    "real_gpu_verified": False,
                }
            if engine.process.returncode is None:
                raise ConfigError("local_engine_not_stopped")
            report["engine_stopped"] = True
            return report
