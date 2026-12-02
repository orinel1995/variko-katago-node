"""Opt-in dual-model reference acceptance; synthetic mode only tests the harness."""

import asyncio
import hashlib
import json
import time

from variko_katago_node.config import ConfigError
from variko_katago_node.engine import Engine
from variko_katago_node.engine.process import process_tree_memory
from variko_katago_node.pairing.runtime import DeviceRuntime
from variko_katago_node.protocol import encode, envelope
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.resources import Resources

POSITION = {
    "moves": [["B", "D4"], ["W", "E5"]],
    "rules": "chinese",
    "komi": 7.5,
    "boardXSize": 9,
    "boardYSize": 9,
    "includePolicy": True,
    "includeOwnership": True,
}


async def result(node, name, query, *, visits=1, required=("rootInfo", "moveInfos")):
    start = time.monotonic()
    await node.assign(
        name, query=query, budget={"maxVisits": visits, "maxTime": 10}, required_outputs=required
    )
    accepted = await node.wait("accepted", name)
    data = None
    while True:
        event = await node.wait(("result", "terminated"), name, timeout=15)
        if event["type"] == "result":
            data = event["data"]
        else:
            if event["reason"] != "completed" or data is None:
                raise ConfigError("bundle_scenario_analysis_failed")
            return data, {
                "seconds": round(time.monotonic() - start, 4),
                "requested": accepted["requested"],
                "accepted": accepted["accepted"],
                "observed": event["observed"],
            }


async def conservative_pass(node):
    observations = []
    for index, value in enumerate([False, True, False]):
        query = {
            **POSITION,
            "moves": [["B", "D4"], ["W", "pass"]],
            "rules": "tromp-taylor",
            "allowMoves": [{"player": "B", "moves": ["pass"], "untilDepth": 1}],
            "overrideSettings": {"conservativePass": value, "ignorePreRootHistory": False},
        }
        data, work = await result(node, f"pass-{index}", query, visits=2)
        move = next((move for move in data["moveInfos"] if move["move"] == "pass"), None)
        if move is None:
            raise ConfigError("conservative_pass_probe_failed")
        observations.append(
            {
                "conservativePass": value,
                "pass_winrate": move["winrate"],
                "pass_scoreLead": move["scoreLead"],
                **work,
            }
        )
    if not (
        observations[0]["pass_winrate"] == observations[2]["pass_winrate"] == 1
        and observations[0]["pass_scoreLead"] == observations[2]["pass_scoreLead"] == 73.5
        and observations[1]["pass_winrate"] < 0.99
    ):
        raise ConfigError("conservative_pass_effect_not_observed")
    return {
        "status": "observed",
        "rules": "tromp-taylor",
        "ignorePreRootHistory": False,
        "observations": observations,
    }


async def exercise_bundle(config, *, command=None, synthetic=False):
    if config.policy.max_concurrent < 2 or not config.policy.human_model:
        raise ConfigError("bundle_scenario_requires_human_and_two_slots")
    owner = Resources(config.policy)
    engine = Engine(command or config.engine.command(), configuration=config, resources=owner)
    start = time.monotonic()
    report = {
        "mode": "synthetic-bundle-scenario" if synthetic else "real-bundle-scenario",
        "backend_configured": config.engine.backend,
        "real_gpu_verified": False,
        "gpu_memory": "not_measured",
        "profiles": [],
    }
    async with Coordinator() as first, Coordinator() as second:
        async with DeviceRuntime(engine, owner) as runtime:
            report["startup_seconds"] = round(time.monotonic() - start, 4)
            if not synthetic and engine.identity.get("git_hash") == "synthetic":
                raise ConfigError("synthetic_engine_in_real_mode")
            await runtime.add("synthetic-one", first.url, first.token)
            await runtime.add("synthetic-two", second.url, second.token)
            a, b = await asyncio.gather(first.next_node(), second.next_node())
            report["engine"] = a.hello["engine"]
            report["capabilities"] = a.hello["capabilities"]
            peak = process_tree_memory(engine.pid)
            rl, _ = await result(a, "rl", POSITION)
            for index, profile in enumerate(a.hello["capabilities"]["human_profiles"]):
                query = {**POSITION, "overrideSettings": {"humanSLProfile": profile}}
                data, work = await result(
                    a, f"profile-{index}", query, required=("humanPolicy", "rootInfo", "moveInfos")
                )
                policy = data["humanPolicy"]
                if not synthetic:
                    # The occupied D4 index must be illegal; final slot remains pass.
                    if policy[(9 - 4) * 9 + 3] != -1 or len(data.get("ownership", [])) != 81:
                        raise ConfigError("human_policy_index_check_failed")
                    for field in ["rawWinrate", "rawLead"]:
                        if data["rootInfo"][field] != rl["rootInfo"][field]:
                            raise ConfigError("rl_prediction_changed_without_blending")
                    if data["ownership"] != rl["ownership"]:
                        raise ConfigError("rl_ownership_changed_without_blending")
                report["profiles"].append(
                    {
                        "profile": profile,
                        **work,
                        "human_policy_sha256": hashlib.sha256(
                            json.dumps(policy).encode()
                        ).hexdigest(),
                        "nonnegative_sum": round(sum(x for x in policy if x >= 0), 7),
                        "pass": policy[-1],
                    }
                )
                memory = process_tree_memory(engine.pid)
                if (memory["rss_bytes"] or 0) > (peak["rss_bytes"] or 0):
                    peak = memory
            report["board19_profiles"] = []
            for profile in ["rank_20k", "rank_5k", "rank_9d"]:
                q19 = {
                    **POSITION,
                    "boardXSize": 19,
                    "boardYSize": 19,
                    "overrideSettings": {"humanSLProfile": profile},
                }
                data, work = await result(
                    a, "board19-" + profile, q19, required=("humanPolicy", "ownership")
                )
                report["board19_profiles"].append(
                    {"profile": profile, "human_policy_length": len(data["humanPolicy"]), **work}
                )
                memory = process_tree_memory(engine.pid)
                if (memory["rss_bytes"] or 0) > (peak["rss_bytes"] or 0):
                    peak = memory
            query = {**POSITION, "overrideSettings": {"humanSLProfile": "rank_5k"}}
            await a.assign(
                "same",
                query=query,
                budget={"maxVisits": 100, "maxTime": 10},
                required_outputs=["humanPolicy"],
            )
            await b.assign(
                "same",
                query=query,
                budget={"maxVisits": 1, "maxTime": 10},
                required_outputs=["humanPolicy"],
            )
            await a.wait("accepted", "same")
            await b.wait("accepted", "same")
            await a.cancel("same")
            await a.wait("cancelling", "same")
            report["cancel_reason"] = (await a.wait("terminated", "same", timeout=15))["reason"]
            report["neighbour_reason"] = (await b.wait("terminated", "same", timeout=15))["reason"]
            await a.assign(
                "lease", query=query, budget={"maxVisits": 100, "maxTime": 10}, lease=0.001
            )
            await a.wait("accepted", "lease")
            report["lease_reason"] = (await a.wait("terminated", "lease", timeout=15))["reason"]
            if (report["cancel_reason"], report["neighbour_reason"], report["lease_reason"]) != (
                "cancelled",
                "completed",
                "lease_expired",
            ):
                raise ConfigError("bundle_lifecycle_check_failed")
            if not synthetic and {"conservativePass", "ignorePreRootHistory"} <= set(
                config.policy.overrides
            ):
                report["conservative_pass"] = await conservative_pass(b)
            else:
                report["conservative_pass"] = {
                    "status": "synthetic_not_evidence"
                    if synthetic
                    else "operator_overrides_required"
                }
            old_session = b.session
            old_pid = engine.pid
            engine.process.kill()
            fresh_a, fresh_b = await asyncio.gather(
                first.next_node(timeout=30), second.next_node(timeout=30)
            )
            if (
                fresh_b.session == old_session
                or runtime.engine.pid == old_pid
                or fresh_b.hello["engine"]["bundle"] != report["engine"]["bundle"]
            ):
                raise ConfigError("bundle_restart_check_failed")
            report["restart_session_changed"] = True
            # A queued old-generation assignment sent on the new transport is fenced.
            await fresh_b.socket.send(
                encode(
                    envelope(
                        "assign",
                        old_session,
                        request_id="stale",
                        attempt_id="stale",
                        query=query,
                        budget={"maxVisits": 1, "maxTime": 5},
                        lease_seconds=1,
                        required_outputs=["humanPolicy"],
                    )
                )
            )
            await result(fresh_b, "successor", query, required=("humanPolicy",))
            if any(m.get("attempt_id") == "stale" for m in fresh_b.messages):
                raise ConfigError("stale_bundle_assignment_accepted")
            await runtime.remove("synthetic-one")
            await result(fresh_b, "after-neighbour-revoke", query, required=("humanPolicy",))
            report["memory"] = peak
        report["final_permits"] = owner.used
    if owner.used:
        raise ConfigError("bundle_permit_leak")
    return report
