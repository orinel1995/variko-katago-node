import pytest


async def test_bundle_reference_runs_real_pipes_sockets_and_requalification(bundle_configured):
    from variko_katago_node.reference.bundle import exercise_bundle

    engine, _, config = bundle_configured()
    report = await exercise_bundle(config, command=engine.command, synthetic=True)
    assert report["mode"] == "synthetic-bundle-scenario"
    assert report["final_permits"] == 0
    assert report["restart_session_changed"]
    assert report["cancel_reason"] == "cancelled"
    assert report["neighbour_reason"] == "completed"
    assert report["lease_reason"] == "lease_expired"
    assert len(report["profiles"]) == 29
    assert len(report["board19_profiles"]) == 3
    assert not report["real_gpu_verified"]


async def test_real_scenario_rejects_synthetic_engine(bundle_configured):
    from variko_katago_node.config import ConfigError
    from variko_katago_node.reference.bundle import exercise_bundle

    engine, _, config = bundle_configured()
    with pytest.raises(ConfigError, match="synthetic_engine_in_real_mode"):
        await exercise_bundle(config, command=engine.command)
