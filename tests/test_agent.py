import asyncio
from types import SimpleNamespace

from variko_katago_node.agent import Agent, Attempt, Backoff, Session
from variko_katago_node.engine import Engine, Outcome, Query
from variko_katago_node.protocol import decode, encode, envelope
from variko_katago_node.resources import Policy, Resources


async def test_eof_during_websocket_handshake_retries_without_restarting_engine(fake_command):
    from variko_katago_node.reference.coordinator import Coordinator

    peer = Coordinator()
    authorize = peer._auth
    attempts = 0

    async def restart_gap(connection, request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            connection.transport.abort()
            return None
        return await authorize(connection, request)

    peer._auth = restart_gap
    async with peer:
        engine = Engine(fake_command)
        await engine.start()
        pid = engine.process.pid
        agent = Agent(engine, Resources(Policy()))
        stop = asyncio.Event()
        task = asyncio.create_task(
            agent.run(peer.url, peer.token, stop, backoff=Backoff(0.01, 0.05))
        )
        waiting = asyncio.create_task(peer.next_node(timeout=3))
        try:
            done, _pending = await asyncio.wait(
                {task, waiting}, return_when=asyncio.FIRST_COMPLETED
            )
            if task in done:
                await task
            node = await waiting
            assert attempts >= 2
            assert agent.engine.process.pid == pid
            await node.assign("after-restart", budget={"maxVisits": 1, "maxTime": 5})
            await node.wait("accepted", "after-restart")
            assert (await node.wait("terminated", "after-restart"))["reason"] == "completed"
        finally:
            stop.set()
            await asyncio.gather(task, waiting, return_exceptions=True)
        assert agent.resources.used == 0


class MemoryTransport:
    def __init__(self):
        self.messages = []
        self.closed = False

    async def send(self, raw):
        if self.closed:
            raise ConnectionError
        self.messages.append(decode(raw))

    async def close(self):
        self.closed = True


def work(session, attempt="one", lease=1):
    return envelope(
        "assign",
        session,
        request_id="synthetic",
        attempt_id=attempt,
        lease_seconds=lease,
        query={"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9},
        budget={"maxVisits": 30, "maxTime": 2},
        required_outputs=[],
    )


async def until(predicate):
    async with asyncio.timeout(3):
        while not predicate():
            await asyncio.sleep(0.005)


async def test_completed_attempt_announces_the_released_slot_before_heartbeat():
    reading = asyncio.Event()

    class ObservedQueue(asyncio.Queue):
        async def get(self):
            reading.set()
            return await super().get()

    budget = {"maxVisits": 40, "maxTime": 2}
    handle = Query(
        None,
        "engine-query",
        {0},
        budget,
        asyncio.get_running_loop().create_future(),
        events=ObservedQueue(),
    )

    async def submit(*args, **kwargs):
        return handle

    engine = SimpleNamespace(ready=True, submit=submit)
    resources = Resources(Policy(max_concurrent=1))
    agent = Agent(engine, resources)
    transport = MemoryTransport()
    session = agent.current = Session(agent, transport)
    session.negotiated = True
    permit = resources.reserve_startup({}, budget, required_outputs=())
    await resources.execute(engine, permit)
    attempt = Attempt("request", "attempt", permit, handle, agent.clock() + 30)
    session.attempts[(attempt.request_id, attempt.attempt_id)] = attempt
    forwarding = asyncio.create_task(session.forward(attempt, ()))
    async with asyncio.timeout(3):
        await reading.wait()
        assert resources.available == 0
        handle.emit(
            "result", {"turnNumber": 0, "isDuringSearch": False, "rootInfo": {"visits": 40}}
        )
        handle.done.set_result(Outcome("completed", {}, {"visits": {"0": 40}}, 1))
        await forwarding

    assert [message["type"] for message in transport.messages] == [
        "result",
        "terminated",
        "availability",
    ]
    assert transport.messages[-1]["slots"] == resources.available == 1
    assert resources.used == 0 and not resources.handles


async def test_readiness_accept_reject_and_replay(fake_command):
    async with Engine([*fake_command, "--delay", "0.15"]) as engine:
        agent = Agent(engine, Resources(Policy(max_concurrent=1)), clock=lambda: 0)
        transport = MemoryTransport()
        session = await agent.attach(transport)
        assert transport.messages[0]["type"] == "hello"
        await session.receive(
            encode(envelope("welcome", session.id, heartbeat_seconds=10, lease_seconds=30))
        )
        assert transport.messages[-1]["ready"]
        await session.receive(encode(work(session.id)))
        await session.receive(encode(work(session.id, "two")))
        assert any(m.get("reason") == "busy" for m in transport.messages)
        await session.receive(encode(work(session.id)))
        assert len(engine.active) == 1
        await until(lambda: any(m["type"] == "terminated" for m in transport.messages))
        assert agent.resources.used == 0
        assert any(
            m["type"] == "terminated" and m["reason"] == "completed" for m in transport.messages
        )
        seq = [m["seq"] for m in transport.messages if m.get("attempt_id") == "one" and "seq" in m]
        assert seq == sorted(set(seq))
        await agent.close()


async def test_fake_clock_heartbeat_not_lease_and_stale_renewal(fake_command):
    now = [10.0]
    async with Engine([*fake_command, "--delay", "0.8"]) as engine:
        agent = Agent(engine, Resources(Policy()), clock=lambda: now[0])
        session = await agent.attach(MemoryTransport())
        await session.receive(
            encode(envelope("welcome", session.id, heartbeat_seconds=10, lease_seconds=1))
        )
        await session.receive(encode(work(session.id)))
        now[0] = 10.5
        await session.receive(
            encode(
                envelope(
                    "renew",
                    session.id,
                    request_id="synthetic",
                    attempt_id="one",
                    seq=2,
                    lease_seconds=1,
                )
            )
        )
        now[0] = 11.0
        await session.receive(
            encode(
                envelope(
                    "renew",
                    session.id,
                    request_id="synthetic",
                    attempt_id="one",
                    seq=1,
                    lease_seconds=30,
                )
            )
        )
        await session.receive(encode(envelope("heartbeat", session.id, ready=True, active=1)))
        now[0] = 11.51
        await agent.tick()
        await until(lambda: any(m["type"] == "terminated" for m in session.transport.messages))
        assert agent.resources.used == 0
        terminals = [m for m in session.transport.messages if m["type"] == "terminated"]
        assert terminals[-1]["reason"] == "lease_expired"
        await session.receive(
            encode(
                envelope(
                    "renew",
                    session.id,
                    request_id="synthetic",
                    attempt_id="one",
                    seq=3,
                    lease_seconds=30,
                )
            )
        )
        assert not engine.active
        await agent.close()


async def test_replacement_old_reader_and_cancel_cannot_mutate_current(fake_command):
    async with Engine([*fake_command, "--delay", "0.2"]) as engine:
        agent = Agent(engine, Resources(Policy()), clock=lambda: 0)
        old = await agent.attach(MemoryTransport())
        await old.receive(
            encode(envelope("welcome", old.id, heartbeat_seconds=10, lease_seconds=1))
        )
        await old.receive(encode(work(old.id)))
        current = await agent.attach(MemoryTransport())
        await current.receive(
            encode(envelope("welcome", current.id, heartbeat_seconds=10, lease_seconds=1))
        )
        await current.receive(encode(work(current.id, "new")))
        await old.lost()
        await old.receive(
            encode(envelope("cancel", old.id, request_id="synthetic", attempt_id="new"))
        )
        await current.receive(
            encode(envelope("cancel", old.id, request_id="synthetic", attempt_id="new"))
        )
        assert agent.current is current
        await until(lambda: any(m["type"] == "terminated" for m in current.transport.messages))
        assert (
            next(m for m in current.transport.messages if m["type"] == "terminated")["reason"]
            == "completed"
        )
        assert not any(m["type"] == "terminated" for m in old.transport.messages)
        await agent.close()


async def test_cancel_and_lease_cannot_resurrect_attempt(fake_command):
    async with Engine([*fake_command, "--delay", "0.3"]) as engine:
        agent = Agent(engine, Resources(Policy()), clock=lambda: 0)
        s = await agent.attach(MemoryTransport())
        await s.receive(encode(envelope("welcome", s.id, heartbeat_seconds=10, lease_seconds=1)))
        await s.receive(encode(work(s.id)))
        await s.receive(encode(envelope("cancel", s.id, request_id="synthetic", attempt_id="one")))
        await s.receive(
            encode(
                envelope(
                    "renew", s.id, request_id="synthetic", attempt_id="one", lease_seconds=30, seq=1
                )
            )
        )
        await until(lambda: any(m["type"] == "terminated" for m in s.transport.messages))
        assert agent.resources.used == 0
        assert (
            next(m for m in s.transport.messages if m["type"] == "terminated")["reason"]
            == "cancelled"
        )
        await agent.close()


def test_bounded_backoff():
    b = Backoff(initial=0.1, maximum=1)
    assert [b.next() for _ in range(6)] == [0.1, 0.2, 0.4, 0.8, 1, 1]
    b.reset()
    assert b.next() == 0.1


async def test_cancel_after_engine_final_before_delivery_revokes_attempt(fake_command, monkeypatch):
    async with Engine(fake_command) as engine:
        agent = Agent(engine, Resources(Policy()), clock=lambda: 0)
        session = await agent.attach(MemoryTransport())
        await session.receive(
            encode(envelope("welcome", session.id, heartbeat_seconds=10, lease_seconds=1))
        )
        gate = asyncio.Event()
        forward = session.forward

        async def delayed(attempt, required):
            await gate.wait()
            await forward(attempt, required)

        monkeypatch.setattr(session, "forward", delayed)
        await session.receive(encode(work(session.id)))
        attempt = next(iter(session.attempts.values()))
        assert (await attempt.handle.wait()).reason == "completed"
        await session.receive(
            encode(envelope("cancel", session.id, request_id="synthetic", attempt_id="one"))
        )
        gate.set()
        await until(lambda: any(m["type"] == "terminated" for m in session.transport.messages))
        assert (
            next(m for m in session.transport.messages if m["type"] == "terminated")["reason"]
            == "cancelled"
        )
        assert not any(m["type"] == "result" for m in session.transport.messages)
        await agent.close()
