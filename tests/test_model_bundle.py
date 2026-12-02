import asyncio
import copy
import hashlib
import json

import pytest

from variko_katago_node.engine import Engine, EngineError
from variko_katago_node.resources import AdmissionError, Policy, Resources

Q = dict(moves=[], rules="chinese", komi=7.5, boardXSize=9, boardYSize=9)
H = {**Q, "includePolicy": True, "overrideSettings": {"humanSLProfile": "rank_5k"}}
B = {"maxVisits": 1, "maxTime": 5}


async def test_unqualified_human_artifact_never_advertises_profiles(bundle_configured, monkeypatch):
    from variko_katago_node.bundle import PROFILE_MODELS

    engine, owner, config = bundle_configured()
    monkeypatch.delitem(PROFILE_MODELS, config.engine.human_model_sha256)
    with pytest.raises(EngineError):
        await engine.start()
    assert not owner.capabilities["human_model"]


async def test_dual_bundle_qualified_without_path_leaks_and_immutable(bundle_configured):
    engine, resources, config = bundle_configured()
    async with engine:
        assert resources.used == 0
        manifest = engine.identity["bundle"]
        roles = {m["role"]: m["sha256"] for m in manifest["models"]}
        assert (
            manifest["bundle_id"]
            == hashlib.sha256(
                json.dumps(roles, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
        )
        assert resources.capabilities["human_model"] is True
        assert len(resources.capabilities["human_profiles"]) == 29
        assert config.engine.model not in json.dumps(engine.identity)
        assert engine.identity["models"][0]["name"] == engine.identity["models"][0]["internalName"]
        manifest["models"].clear()
        assert len(engine.identity["bundle"]["models"]) == 2
        handle = await resources.execute(
            engine, resources.admit(H, B, required_outputs=["humanPolicy"])
        )
        assert (await handle.wait()).reason == "completed"
    assert resources.capabilities["human_model"] is False


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.pop(),
        lambda r: r.append(r[-1]),
        lambda r: r.reverse(),
        lambda r: r[0].update(usesHumanSLProfile=True),
        lambda r: r[1].update(usesHumanSLProfile=False),
        lambda r: r[1].update(internalName="OTHER"),
        lambda r: r[1].update(name="/private/wrong-file"),
        lambda r: r[1].update(internalName="/private/model"),
    ],
)
async def test_wrong_roles_identity_and_missing_extra_model_fail_closed(bundle_configured, mutate):
    engine, owner, _ = bundle_configured(mutate=mutate)
    with pytest.raises(EngineError, match="engine_startup_failed"):
        await engine.start()
    assert not engine.ready and owner.used == 0
    assert not owner.capabilities["human_model"]
    assert engine.process.returncode is not None


@pytest.mark.parametrize(
    "flags",
    [("--missing-human",), ("--bad-human",), ("--no-results",), ("--warning",), ("--error",)],
)
async def test_bad_probe_cannot_publish_human_readiness(bundle_configured, flags):
    engine, owner, _ = bundle_configured(flags=flags)
    with pytest.raises(EngineError, match="engine_startup_failed"):
        await engine.start()
    await asyncio.sleep(0)
    assert not engine.ready and owner.used == 0


def test_manual_policy_flag_does_not_create_capability():
    owner = Resources(Policy(human_model=True, overrides=("humanSLProfile",)))
    assert not owner.capabilities["human_model"]
    with pytest.raises(AdmissionError, match="human_model_unavailable"):
        owner.admit(H, B)
    assert owner.used == 0


@pytest.mark.parametrize("human,permitted", [(False, False), (True, False), (True, True)])
async def test_effective_policy_profile_and_conservative_pass(bundle_configured, human, permitted):
    engine, owner, _ = bundle_configured(human=human, permitted=permitted)
    async with engine:
        assert owner.capabilities["human_model"] == (human and permitted)
        assert ("humanSLProfile" in owner.capabilities["overrides"]) == (human and permitted)
        for profile in ["rank_20k", "rank_1k", "rank_1d", "rank_9d", "rank_30k", "preaz_5k", ""]:
            q = copy.deepcopy(H)
            q["overrideSettings"]["humanSLProfile"] = profile
            if human and permitted and profile in owner.capabilities["human_profiles"]:
                owner.admit(q, B).release()
            else:
                with pytest.raises(AdmissionError):
                    owner.admit(q, B)
        for value in [True, False]:
            query = {**Q, "overrideSettings": {"conservativePass": value}}
            permit = owner.admit(query, B)
            assert permit.query == query
            permit.release()
        if human and permitted:
            with pytest.raises(AdmissionError, match="human_profile_required"):
                owner.admit({**Q, "includePolicy": True}, B, required_outputs=["humanPolicy"])
        assert owner.used == 0


@pytest.mark.parametrize(
    "bad",
    [
        [0.1] * 81,
        [True] * 82,
        [float("nan")] * 82,
        [float("inf")] * 82,
        [10**400] * 82,
        [-0.5] * 82,
        [1.01] * 82,
        "policy",
    ],
)
def test_human_policy_shape_range_and_finite_values(bad):
    from variko_katago_node.engine.outputs import result_error

    assert result_error({"humanPolicy": bad}, Q) == "invalid_human_policy"
    valid = {"humanPolicy": [-1] + [0.0] * 80 + [1.0]}
    assert result_error(valid, Q) is None
    assert valid["humanPolicy"][-1] == 1  # pass is not dropped or renormalized


async def test_required_human_final_no_results_fails_even_outside_agent(fake_command):
    async with Engine([*fake_command, "--no-results"]) as engine:
        handle = await engine.submit(H, B, required_outputs=["humanPolicy"])
        assert (await handle.wait()).reason == "missing_required_output"


async def test_old_session_cannot_submit_after_ready_engine_replacement(fake_command):
    from test_agent import MemoryTransport, work

    from variko_katago_node.agent import Agent
    from variko_katago_node.protocol import encode, envelope

    async with Engine(fake_command) as first, Engine(fake_command) as second:
        owner = Resources(Policy())
        agent = Agent(first, owner, manage_engine=False)
        transport = MemoryTransport()
        old = await agent.attach(transport)
        await old.receive(
            encode(envelope("welcome", old.id, heartbeat_seconds=10, lease_seconds=30))
        )
        agent.engine = second
        await old.receive(encode(work(old.id)))
        assert not second.active and owner.used == 0
        await agent.tick()
        assert transport.closed
        new = await agent.attach(MemoryTransport())
        assert new.id != old.id
        await new.receive(encode(work(old.id)))
        assert not second.active
        await agent.close()


async def test_same_profile_shared_limit_cancel_only_one_binding(bundle_configured):
    from variko_katago_node.pairing.runtime import DeviceRuntime
    from variko_katago_node.reference.coordinator import Coordinator

    engine, resources, _ = bundle_configured(flags=("--delay", "0.5", "--cancel-delay", "0.15"))
    async with Coordinator() as first, Coordinator() as second:
        async with DeviceRuntime(engine, resources) as runtime:
            await runtime.add("one", first.url, first.token)
            await runtime.add("two", second.url, second.token)
            a, b = await asyncio.gather(first.next_node(), second.next_node())
            await a.assign("same", query=H, budget=B, required_outputs=["humanPolicy"])
            await b.assign("same", query=H, budget=B, required_outputs=["humanPolicy"])
            await a.wait("accepted", "same")
            await b.wait("accepted", "same")
            assert resources.used == 2
            await a.assign("overflow", query=H, budget=B)
            assert (await a.wait("rejected", "overflow"))["reason"] == "busy"
            await a.cancel("same")
            await a.wait("cancelling", "same")
            assert resources.used == 2
            assert (await a.wait("terminated", "same"))["reason"] == "cancelled"
            result = await b.wait("result", "same")
            assert len(result["data"]["humanPolicy"]) == 82
            assert (await b.wait("terminated", "same"))["reason"] == "completed"
            await runtime.remove("one")
            assert engine.ready
            assert resources.used == 0


async def test_profile_permission_intersects_qualification(bundle_configured):
    from dataclasses import replace

    engine, owner, _ = bundle_configured()
    async with engine:
        owner.policy = replace(owner.policy, overrides=("conservativePass",))
        assert not owner.capabilities["human_model"]
        assert not owner.capabilities["human_profiles"]


async def test_new_human_same_rl_requires_new_session_and_manifest(bundle_configured, monkeypatch):
    import gzip
    import hashlib
    from dataclasses import replace
    from pathlib import Path

    from variko_katago_node.bundle import PROFILE_MODELS
    from variko_katago_node.pairing.runtime import DeviceRuntime
    from variko_katago_node.protocol import encode, envelope
    from variko_katago_node.reference.coordinator import Coordinator

    engine, owner, config = bundle_configured()
    async with Coordinator() as site:
        async with DeviceRuntime(engine, owner) as runtime:
            await runtime.add("one", site.url, site.token)
            old = await site.next_node()
            before = old.hello["engine"]["bundle"]
            path = Path(config.engine.human_model)
            await asyncio.to_thread(
                path.write_bytes,
                gzip.compress(b"SYNTHETIC-human\n14\nnew-training-artifact\n", mtime=0),
            )
            digest = hashlib.sha256(await asyncio.to_thread(path.read_bytes)).hexdigest()
            monkeypatch.setitem(PROFILE_MODELS, digest, "SYNTHETIC-human")
            candidate = replace(config, engine=replace(config.engine, human_model_sha256=digest))
            # Test the next explicitly configured generation, not a hot-swap API.
            monkeypatch.setattr(
                engine,
                "replacement",
                lambda: Engine(engine.command, configuration=candidate, resources=owner),
            )
            engine.process.kill()
            fresh = await site.next_node(timeout=10)
            after = fresh.hello["engine"]["bundle"]
            assert before["bundle_id"] != after["bundle_id"]
            assert before["models"][0] == after["models"][0]
            assert fresh.session != old.session
            await fresh.socket.send(
                encode(
                    envelope(
                        "assign",
                        old.session,
                        request_id="old",
                        attempt_id="old",
                        query=H,
                        budget=B,
                        required_outputs=["humanPolicy"],
                        lease_seconds=1,
                    )
                )
            )
            await fresh.assign("current", query=H, budget=B, required_outputs=["humanPolicy"])
            assert (await fresh.wait("terminated", "current"))["reason"] == "completed"
            assert not any(m.get("attempt_id") == "old" for m in fresh.messages)
        assert owner.used == 0


async def test_permit_cannot_cross_engine_generation(bundle_configured):
    engine, owner, _ = bundle_configured()
    async with engine:
        permit = owner.admit(H, B)
        with pytest.raises(AdmissionError, match="engine_generation_mismatch"):
            await owner.execute(engine.replacement(), permit)
        assert owner.used == 0


def test_conservative_pass_rejected_without_operator_permission():
    owner = Resources(Policy())
    with pytest.raises(AdmissionError, match="unsupported_override"):
        owner.admit({**Q, "overrideSettings": {"conservativePass": False}}, B)
    assert owner.used == 0


async def test_malformed_introspection_always_closes_process(bundle_configured):
    from pathlib import Path

    engine, owner, _ = bundle_configured(human=False)
    models = Path(engine.command[engine.command.index("--models-json") + 1])
    await asyncio.to_thread(models.write_text, "42")
    try:
        with pytest.raises(EngineError, match="engine_startup_failed"):
            await engine.start()
        assert engine.process.returncode is not None
        assert owner.used == 0
    finally:
        await engine.close()


async def test_required_human_output_checked_on_every_final_position(bundle_configured):
    engine, owner, _ = bundle_configured(flags=("--missing-human-turn", "1"))
    async with engine:
        q = {**H, "moves": [["B", "D4"]], "analyzeTurns": [0, 1]}
        handle = await owner.execute(engine, owner.admit(q, B, required_outputs=["humanPolicy"]))
        outcome = await handle.wait()
        assert outcome.reason == "missing_required_output"
        assert set(outcome.positions) == {0, 1}
        await asyncio.sleep(0)
        assert owner.used == 0 and engine.ready


@pytest.mark.parametrize(
    "bad",
    [
        {"rootInfo": {"humanWinrate": True}},
        {"rootInfo": {"humanScoreMean": "secret"}},
        {"rootInfo": {"humanScoreStdev": -1}},
        {"rootInfo": {"humanStWrError": float("inf")}},
        {"rootInfo": {"humanStScoreError": 10**400}},
        {"moveInfos": [{"humanPrior": 1.1}]},
    ],
)
def test_nested_human_values_are_validated_without_rewriting(bad):
    from variko_katago_node.engine.outputs import result_error

    assert result_error(bad, Q) == "invalid_human_output"
    good = {
        "rootInfo": {"humanWinrate": 0.5, "humanScoreMean": -3.5, "humanScoreStdev": 0.1},
        "moveInfos": [{"humanPrior": 0.3, "pv": ["pass"]}],
    }
    before = json.dumps(good)
    assert result_error(good, Q) is None
    assert json.dumps(good) == before
