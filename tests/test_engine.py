import asyncio

import pytest

from variko_katago_node.engine import Engine, EngineError

QUERY = {
    "moves": [["B", "C3"]],
    "rules": "chinese",
    "komi": 7.5,
    "boardXSize": 9,
    "boardYSize": 9,
    "analyzeTurns": [0, 1],
}
BUDGET = {"maxVisits": 20, "maxTime": 1}


async def test_interleaved_multi_turn_and_duplicate_terminal(fake_command):
    async with Engine([*fake_command, "--duplicate"]) as engine:
        one = await engine.submit(QUERY, BUDGET)
        two = await engine.submit(QUERY, BUDGET)
        a, b = await asyncio.gather(one.wait(), two.wait())
        assert a.reason == b.reason == "completed"
        assert set(a.positions) == {0, 1}
        assert a.observed == {"visits": {"0": 20, "1": 20}}
        assert one.id != two.id
        assert engine.pid == a.pid == b.pid
        assert len([e for e in list(one.events._queue) if e["kind"] == "result"]) == 2
        assert any(e["kind"] == "progress" for e in list(one.events._queue))


async def test_cancel_ack_does_not_finish_or_interrupt_neighbour(fake_command):
    async with Engine([*fake_command, "--cancel-delay", "0.15", "--delay", "0.3"]) as engine:
        one = await engine.submit(QUERY, BUDGET)
        two = await engine.submit(QUERY, BUDGET)
        pid = engine.pid
        await one.cancel("cancelled")
        await asyncio.sleep(0.05)
        assert not one.done.done()
        assert one.id in engine.active
        assert (await one.wait()).reason == "cancelled"
        assert (await two.wait()).reason == "completed"
        assert engine.pid == pid


@pytest.mark.parametrize(
    "mode,reason",
    [
        ("--error", "engine_error"),
        ("--warning", "semantic_warning"),
        ("--no-results", "no_results"),
    ],
)
async def test_error_warning_and_no_results(fake_command, mode, reason):
    async with Engine([*fake_command, mode]) as engine:
        result = await (await engine.submit(QUERY, BUDGET)).wait()
        assert result.reason == reason
        assert not engine.active


@pytest.mark.parametrize(
    "mode",
    ["--crash", "--bad-json", "--close-stdout", "--bad-shape", "--bad-result", "--nonfinite"],
)
async def test_process_reader_loss_cleanup(fake_command, mode):
    engine = Engine([*fake_command, mode])
    await engine.start()
    handle = await engine.submit(QUERY, BUDGET)
    result = await asyncio.wait_for(handle.wait(), 3)
    assert result.reason == "engine_lost"
    await engine.close()
    assert not engine.active
    assert engine.process.returncode is not None
    assert all(task.done() for task in engine.tasks)


async def test_timeout_is_targeted_and_engine_reusable(fake_command):
    async with Engine([*fake_command, "--delay", "2.4"]) as engine:
        pid = engine.pid
        one = await engine.submit(QUERY, {**BUDGET, "maxTime": 0.03})
        two = await engine.submit(QUERY, BUDGET)
        assert (await asyncio.wait_for(one.wait(), 3)).reason == "timeout"
        assert not any(e["kind"] == "result" for e in list(one.events._queue))
        assert (await two.wait()).reason == "completed"
        assert (await (await engine.submit(QUERY, BUDGET)).wait()).reason == "completed"
        assert engine.pid == pid
        assert not engine.active


async def test_startup_failure_and_shutdown_hung_process(fake_command):
    engine = Engine([*fake_command, "--startup-fail"], startup_timeout=0.1)
    with pytest.raises(EngineError):
        await engine.start()
    await engine.close()
    assert engine.process.returncode is not None
    engine = Engine([*fake_command, "--hang"], stop_timeout=0.1)
    await engine.start()
    handle = await engine.submit(QUERY, BUDGET)
    await engine.close()
    assert (await handle.wait()).reason == "shutdown"
    assert engine.process.returncode is not None


async def test_late_final_cannot_change_cancellation_reason(fake_command):
    async with Engine(fake_command) as engine:
        handle = await engine.submit(QUERY, BUDGET)
        await handle.cancel("lease_expired")
        result = await handle.wait()
        await handle.cancel("cancelled")
        assert result.reason == "lease_expired"


async def test_engine_budget_allows_terminal_serialization_overhead(fake_command):
    async with Engine([*fake_command, "--delay", "0.05"]) as engine:
        query = {**QUERY, "analyzeTurns": [0]}
        result = await (await engine.submit(query, {"maxVisits": 30, "maxTime": 0.05})).wait()
        assert result.reason == "completed"


@pytest.mark.parametrize("turns", [[1], [0, 1]])
async def test_time_limited_final_keeps_actual_visits_and_native_budget(fake_command, turns):
    # A final inference can finish after maxTime; it must still be a normal result.
    async with Engine([*fake_command, "--delay", "0.45", "--visits", "3"]) as engine:
        written = []
        original_write = engine._write

        async def record_write(data):
            written.append(data)
            await original_write(data)

        engine._write = record_write
        budget = {"maxVisits": 64, "maxTime": 0.05}
        handle = await engine.submit({**QUERY, "analyzeTurns": turns}, budget)
        result = await asyncio.wait_for(handle.wait(), 3)
        assert result.reason == "completed"
        assert result.observed == {"visits": {str(turn): 3 for turn in turns}}
        assert set(result.positions) == set(turns)
        assert written[0]["overrideSettings"]["maxTime"] == budget["maxTime"]
        assert written[0]["maxVisits"] == budget["maxVisits"]
        assert not any(data.get("action") == "terminate" for data in written)
        assert not engine.active
