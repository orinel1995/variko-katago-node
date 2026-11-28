import pytest

from variko_katago_node.reference.device import exercise_device
from variko_katago_node.resources import Policy


async def test_device_fault_scenario_is_reproducible_without_hardware(fake_command):
    report = await exercise_device(
        [*fake_command, "--delay", "0.15"], Policy(max_concurrent=2, max_visits=30), synthetic=True
    )
    assert report["mode"] == "synthetic-device-scenario"
    assert report["real_gpu_verified"] is False
    assert report["lease_reason"] == "lease_expired"
    assert report["lease_check"] == "passed"
    assert report["engine_rss_bytes"] > 0
    assert report["engine_process_count"] >= 1
    assert report["engine_rss_complete"] is True
    assert report["pause_rejection"] == "paused"
    assert report["connections"] >= 3
    assert report["restart_reason"] == "completed"
    assert report["final_permits"] == 0


async def test_device_scenario_never_raises_local_concurrency(fake_command):
    with pytest.raises(ValueError, match="two_slots"):
        await exercise_device(fake_command, Policy(max_concurrent=1), synthetic=True)
