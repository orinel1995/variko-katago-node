"""Configured estimates belong to the current engine, never inferred search throughput."""

import asyncio
import json
import tomllib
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
