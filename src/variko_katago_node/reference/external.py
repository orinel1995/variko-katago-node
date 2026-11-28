"""Synthetic workload for an externally enrolled node, e.g. an isolated SSH test."""

from variko_katago_node.config import ConfigError


async def external_scenario(coordinator):
    try:
        node = await coordinator.next_node(timeout=120)
        original_session = node.session
        for identity in ["external-cancel", "external-neighbour"]:
            await node.assign(identity)
            await node.wait("accepted", identity)
        await node.cancel("external-cancel")
        cancelled = await node.wait("terminated", "external-cancel", timeout=30)
        neighbour = await node.wait("terminated", "external-neighbour", timeout=30)
        await node.assign("external-lease", lease=0.01)
        await node.wait("accepted", "external-lease")
        lease = await node.wait("terminated", "external-lease", timeout=30)
        await node.assign("external-orphan")
        await node.wait("accepted", "external-orphan")
        await node.socket.close()
        replacement = await coordinator.next_node(timeout=30)
        # Physical cancellation can temporarily occupy slots; observe admission readiness.
        while not (await replacement.wait("availability", timeout=30))["ready"]:
            pass
        await replacement.assign("external-replacement")
        await replacement.wait("accepted", "external-replacement")
        result = await replacement.wait("terminated", "external-replacement", timeout=30)
        return {
            "mode": "external-synthetic-workload",
            "real_gpu_verified": False,
            "engine": node.hello["engine"],
            "cancel_reason": cancelled["reason"],
            "neighbour_reason": neighbour["reason"],
            "lease_reason": lease["reason"],
            "session_replaced": replacement.session != original_session,
            "replacement_reason": result["reason"],
        }
    except TimeoutError:
        raise ConfigError("external_scenario_timeout") from None
