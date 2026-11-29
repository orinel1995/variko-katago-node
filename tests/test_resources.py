import asyncio
import copy

import pytest

from variko_katago_node.engine import Engine
from variko_katago_node.resources import AdmissionError, Policy, Resources

QUERY = {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9}
BUDGET = {"maxVisits": 1000, "maxTime": 5}


@pytest.mark.parametrize(
    "requested_time,accepted_time", [(10, 10), (60, 60), (300, 300), (600, 300)]
)
def test_default_profile_accepts_site_position_times_with_a_five_minute_ceiling(
    requested_time, accepted_time
):
    owner = Resources(Policy())
    budget = {"maxVisits": 1000, "maxTime": requested_time}
    permit = owner.admit(QUERY, budget)
    assert permit.requested == budget
    assert permit.accepted == {"maxVisits": 100, "maxTime": accepted_time}
    permit.release()
    assert owner.available == 2


async def test_site_time_budget_allows_work_beyond_old_five_second_default(fake_command):
    owner = Resources(Policy())
    async with Engine([*fake_command, "--delay", "6"]) as engine:
        permit = owner.admit(QUERY, {"maxVisits": 1, "maxTime": 10})
        handle = await owner.execute(engine, permit)
        outcome = await handle.wait()
        assert outcome.reason == "completed"
        assert permit.accepted == {"maxVisits": 1, "maxTime": 10}
        assert outcome.observed["visits"] == {"0": 1}
        await asyncio.sleep(0)
        assert owner.used == 0


def test_budget_reduction_is_pure_and_no_unrequested_increase():
    owner = Resources(Policy(max_concurrent=2, max_visits=50, max_time=1))
    query = copy.deepcopy(QUERY)
    permit = owner.admit(query, BUDGET)
    assert permit.requested == BUDGET
    assert permit.accepted == {"maxVisits": 50, "maxTime": 1}
    assert permit.query == query == QUERY
    permit.release()
    permit.release()
    assert owner.used == 0
    small = owner.admit(QUERY, {"maxVisits": 3, "maxTime": 0.1})
    assert small.accepted == {"maxVisits": 3, "maxTime": 0.1}
    small.release()


def test_multi_turn_cost_and_busy_admission_no_backlog():
    owner = Resources(Policy(max_concurrent=2))
    permit = owner.admit({**QUERY, "moves": [["B", "C3"]], "analyzeTurns": [0, 1]}, BUDGET)
    assert owner.used == 2
    with pytest.raises(AdmissionError, match="busy"):
        owner.admit(QUERY, BUDGET)
    assert owner.used == 2
    permit.release()
    assert owner.available == 2


@pytest.mark.parametrize(
    "query,outputs,model,reason",
    [
        (
            {**QUERY, "overrideSettings": {"humanSLProfile": "rank_3d"}},
            [],
            None,
            "unsupported_override",
        ),
        (QUERY, ["humanPolicy"], None, "unsupported_output"),
        (QUERY, ["ownership"], None, "missing_output_option"),
        (QUERY, [], "other-model", "model_mismatch"),
    ],
)
def test_unsupported_semantics_outputs_and_model(query, outputs, model, reason):
    owner = Resources(Policy())
    with pytest.raises(AdmissionError, match=reason):
        owner.admit(query, BUDGET, required_outputs=outputs, model=model)
    assert owner.used == 0


async def test_shared_ceiling_pause_and_permit_terminal_cleanup(fake_command):
    owner = Resources(Policy(max_concurrent=2))
    async with Engine([*fake_command, "--delay", "0.3", "--cancel-delay", "0.12"]) as one:
        async with Engine(fake_command) as two:
            a = await owner.execute(one, owner.admit(QUERY, BUDGET))
            b = await owner.execute(two, owner.admit(QUERY, BUDGET))
            with pytest.raises(AdmissionError, match="busy"):
                owner.admit(QUERY, BUDGET)
            await owner.pause()
            assert owner.paused
            assert owner.used == 2
            with pytest.raises(AdmissionError, match="paused"):
                owner.admit(QUERY, BUDGET)
            await asyncio.gather(a.wait(), b.wait())
            await asyncio.sleep(0)
            assert owner.used == 0
            assert (await a.wait()).reason == "paused"
            owner.resume()
            c = await owner.execute(two, owner.admit(QUERY, BUDGET))
            assert (await c.wait()).reason == "completed"


async def test_submit_failure_releases_and_policy_change_only_future(fake_command):
    owner = Resources(Policy(max_visits=20))
    p = owner.admit(QUERY, BUDGET)
    owner.policy = Policy(max_visits=5)
    assert p.accepted["maxVisits"] == 20
    with pytest.raises(Exception, match="engine_not_ready"):
        await owner.execute(Engine(fake_command), p)
    assert owner.used == 0
    assert owner.admit(QUERY, BUDGET).accepted["maxVisits"] == 5
