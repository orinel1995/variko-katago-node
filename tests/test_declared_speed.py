"""Configured estimates belong to the current engine, never inferred search throughput."""

import asyncio
import json
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from variko_katago_node.config import ConfigError, from_dict
from variko_katago_node.engine import Engine
from variko_katago_node.protocol import ProtocolError, decode, envelope


def configured(speed):
    root = Path.cwd() / "synthetic"
    return from_dict(
        {
            "engine": {
                "executable": str(root / "katago"),
                "config": str(root / "engine.cfg"),
                "model": str(root / "model.bin"),
                "model_sha256": "a" * 64,
                "declared_positions_per_second": speed,
            }
        }
    )


@pytest.mark.parametrize("speed", [None, 1200, 0.25])
def test_configured_speed_roundtrips_and_only_ready_engine_advertises(speed):
    config = configured(speed)
    assert config.to_dict()["engine"]["declared_positions_per_second"] == speed
    engine = Engine(config.engine.command(), configuration=config)
    assert "declared_positions_per_second" not in engine.identity
    engine.ready = True
    assert engine.identity["declared_positions_per_second"] == speed


@pytest.mark.parametrize("speed", [True, False, 0, -1, "1200", float("inf"), float("nan"), 10**400])
def test_invalid_configured_speed_is_rejected(speed):
    with pytest.raises(ConfigError, match="invalid_declared_positions_per_second"):
        configured(speed)


@pytest.mark.parametrize("speed", [None, 1200.5])
def test_protocol_preserves_declared_speed_and_legacy_missing(speed):
    hello = envelope(
        "hello",
        "synthetic-session",
        node_id="synthetic",
        capabilities={},
        engine={"declared_positions_per_second": speed},
    )
    assert decode(json.dumps(hello)) == hello
    del hello["engine"]["declared_positions_per_second"]
    assert decode(json.dumps(hello)) == hello


@pytest.mark.parametrize("speed", [True, 0, -1, "1200", float("inf")])
def test_protocol_rejects_invalid_speed(speed):
    with pytest.raises(ProtocolError):
        decode(
            json.dumps(
                envelope(
                    "hello",
                    "synthetic-session",
                    node_id="synthetic",
                    capabilities={},
                    engine={"declared_positions_per_second": speed},
                )
            )
        )


@pytest.mark.parametrize("speed", [None, 1200.5])
def test_optional_speed_writes_valid_toml_that_onboarding_can_reload(speed):
    from variko_katago_node.onboarding.storage import serialize

    config = configured(speed)
    restored = from_dict(tomllib.loads(serialize(config, ".toml")))
    assert restored.engine.declared_positions_per_second == speed


async def test_connected_synthetic_node_transmits_current_configured_speed(fake_command):
    from variko_katago_node.agent import Agent
    from variko_katago_node.reference.coordinator import Coordinator
    from variko_katago_node.resources import Policy, Resources

    async with Coordinator() as peer, Engine(fake_command) as engine:
        # Synthetic process stands in for engine startup; config declaration still uses real owner.
        engine.configuration = configured(1200)
        agent = Agent(engine, Resources(Policy()), node_id="declared-speed-synthetic")
        stop = asyncio.Event()
        task = asyncio.create_task(agent.run(peer.url, peer.token, stop))
        try:
            node = await peer.next_node(timeout=5)
            assert node.hello["engine"]["declared_positions_per_second"] == 1200
            assert node.hello["node_id"] == "declared-speed-synthetic"
        finally:
            stop.set()
            await task


async def test_run_estimates_distinct_single_visit_positions_before_hello(
    bundle_configured, monkeypatch
):
    from variko_katago_node.agent import Agent
    from variko_katago_node.reference.coordinator import Coordinator

    engine, resources, _ = bundle_configured(human=False)
    engine.measure_speed_on_start = True
    reserve = resources.reserve_startup
    probes = []

    def observe(query, budget, **options):
        probes.append((query, budget))
        return reserve(query, budget, **options)

    monkeypatch.setattr(resources, "reserve_startup", observe)
    async with Coordinator() as peer, engine:
        assert len(probes) == 4
        assert len({json.dumps(query["moves"]) for query, _ in probes}) == 4
        assert all(
            query["boardXSize"] == 19 and budget["maxVisits"] == 1 for query, budget in probes
        )
        assert resources.used == 0
        assert engine.configuration.engine.declared_positions_per_second is None
        agent = Agent(engine, resources, node_id="startup-estimate-synthetic")
        stop = asyncio.Event()
        task = asyncio.create_task(agent.run(peer.url, peer.token, stop))
        try:
            node = await peer.next_node(timeout=5)
            speed = node.hello["engine"]["declared_positions_per_second"]
            assert speed > 0 and speed == engine.identity["declared_positions_per_second"]
            assert engine.replacement().measure_speed_on_start
        finally:
            stop.set()
            await task


async def test_run_prefers_manual_declaration_and_avoids_probe(bundle_configured, monkeypatch):
    engine, resources, config = bundle_configured(human=False)
    engine.configuration = replace(
        config, engine=replace(config.engine, declared_positions_per_second=1200)
    )
    engine.measure_speed_on_start = True
    monkeypatch.setattr(
        resources, "reserve_startup", lambda *_args, **_kw: pytest.fail("must not probe")
    )
    async with engine:
        assert engine.identity["declared_positions_per_second"] == 1200


@pytest.mark.parametrize("mode", ["timeout", "no-results"])
async def test_optional_probe_failure_keeps_a_healthy_engine_and_releases_capacity(
    bundle_configured, monkeypatch, mode
):
    from variko_katago_node.engine import startup_speed

    flags = ("--no-results",) if mode == "no-results" else ("--delay", "0.3")
    engine, resources, _ = bundle_configured(human=False, flags=flags)
    engine.measure_speed_on_start = True
    if mode == "timeout":
        monkeypatch.setattr(startup_speed, "SAMPLE_DEADLINE_SECONDS", 0.05)
    async with engine:
        assert engine.ready
        assert engine.identity["declared_positions_per_second"] is None
        assert resources.used == 0
        assert not engine.active
        assert (await engine._action("query_version"))["version"] == "1.16.5"


async def test_human_bundle_estimate_requests_qualified_human_policy(
    bundle_configured, monkeypatch
):
    engine, resources, _ = bundle_configured()
    engine.measure_speed_on_start = True
    reserve = resources.reserve_startup
    estimate_queries = []

    def observe(query, budget, **options):
        if query["boardXSize"] == 19:
            estimate_queries.append((query, options["required_outputs"]))
        return reserve(query, budget, **options)

    monkeypatch.setattr(resources, "reserve_startup", observe)
    async with engine:
        assert engine.identity["declared_positions_per_second"] > 0
        assert len(estimate_queries) == 4
        assert all(
            query["overrideSettings"] == {"humanSLProfile": "rank_5k"}
            and query["includePolicy"]
            and "humanPolicy" in outputs
            for query, outputs in estimate_queries
        )
