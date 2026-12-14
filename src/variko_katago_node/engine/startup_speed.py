"""Bounded one-visit startup estimate on an exclusively held warm engine."""

import asyncio
import math

SAMPLE_DEADLINE_SECONDS = 6.0
_MOVES = (("B", "D4"), ("W", "Q16"), ("B", "C11"), ("W", "Q5"))


async def estimate_startup_speed(engine):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + SAMPLE_DEADLINE_SECONDS
    resources = engine.resources
    policy = resources.policy
    human = (
        bool(engine.bundle.profiles)
        and policy.human_model
        and "humanSLProfile" in policy.overrides
        and not {"overrideSettings", "includePolicy"}.intersection(policy.disabled_fields)
    )
    required = ("rootInfo", "moveInfos") + (("humanPolicy",) if human else ())
    measured_seconds = 0.0
    measured_positions = 0
    for turn in range(1, len(_MOVES) + 1):
        remaining = deadline - loop.time()
        if remaining <= 0:
            break
        query = {
            "moves": [list(move) for move in _MOVES[:turn]],
            "rules": "chinese",
            "komi": 7.5,
            "boardXSize": 19,
            "boardYSize": 19,
        }
        if human:
            query.update(includePolicy=True, overrideSettings={"humanSLProfile": "rank_5k"})
        permit = resources.reserve_startup(
            query, {"maxVisits": 1, "maxTime": min(1.0, remaining)}, required_outputs=required
        )
        start = loop.time()
        handle = await resources.execute(engine, permit)
        try:
            outcome = await asyncio.wait_for(handle.wait(), max(0, deadline - loop.time()))
        except TimeoutError:
            await handle.cancel("timeout")
            await handle.wait()
            break
        seconds = loop.time() - start
        await asyncio.sleep(0)  # Release the physical permit on terminal completion.
        if (
            outcome.reason != "completed"
            or set(outcome.positions) != {turn}
            or outcome.observed["visits"].get(str(turn)) != 1
        ):
            return None
        if turn > 1:
            measured_seconds += seconds
            measured_positions += 1
    if measured_positions < 2 or measured_seconds <= 0:
        return None
    rate = measured_positions / measured_seconds
    return rate if math.isfinite(rate) and rate > 0 else None
