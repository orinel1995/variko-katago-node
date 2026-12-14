"""Console composition; no site login/session data is ever requested."""

import asyncio
import json
import shutil
import sys
import time
from dataclasses import replace
from pathlib import Path

from variko_katago_node.config import ConfigError, load_config, verify_engine_files
from variko_katago_node.diagnostics import Diagnostics
from variko_katago_node.engine import Engine
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.pairing.client import PairingClient
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.pairing.service import BindingService
from variko_katago_node.pairing.store import Store
from variko_katago_node.pairing.tunnel import Tunnels, ensure_key
from variko_katago_node.resources import Resources


def state_directory(config_path):
    return Path(config_path).resolve().parent / "pairing"


def configured_store(config_path, directory=None):
    try:
        dev_local = load_config(config_path).connection.get("dev_local", False)
    except ConfigError:
        dev_local = False
    return Store(directory or state_directory(config_path), dev_local=dev_local)


async def add_binding(
    config_path,
    *,
    site=None,
    resume=None,
    directory=None,
    browser=True,
    verify_seconds=20,
    tell=print,
):
    if not site and not resume:
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise PairingError("site_required")
        site = input("Site address (https://...): ").strip()  # noqa: ASYNC250 -- explicit TTY-only dialogue
    directory = directory or state_directory(config_path)
    store = configured_store(config_path, directory)
    public = None
    if not resume and shutil.which("ssh-keygen"):
        _key, public = await asyncio.to_thread(ensure_key, Path(directory) / "ssh")
    client = PairingClient(store, **({"browser": lambda _u: False} if not browser else {}))
    result = await client.enroll(site, resume=resume, tell=tell, ssh_public_key=public)
    if "local_id" not in result:
        return result
    local_id = result["local_id"]
    # Enrollment survives missing engine/configuration and can be verified on a later run.
    try:
        config = load_config(config_path)
        config = replace(config, connection={**config.connection, "mode": "bindings"})
        save_config(config, config_path, confirmed=True, reconfigure=True)
        await asyncio.to_thread(verify_engine_files, config)
    except ConfigError as exc:
        return {
            "stage": "local_engine_pending",
            "code": str(exc),
            "binding_number": store.bindings()[local_id]["number"],
        }
    try:
        diagnostics = Diagnostics(directory)
        async with BindingService(
            store,
            Engine(config.engine.command(), configuration=config),
            Resources(config.policy),
            tunnels=Tunnels(
                Path(directory) / "ssh",
                diagnostics=diagnostics,
                number_of=lambda identity: store.bindings()[identity]["number"],
            ),
            diagnostics=diagnostics,
        ) as service:
            verified = await service.verify(local_id, seconds=verify_seconds)
    except Exception as exc:
        from variko_katago_node.engine import EngineError

        if not isinstance(exc, (EngineError, PairingError)):
            raise
        if isinstance(exc, PairingError) and exc.code == "device_already_running":
            verified = await wait_running(store, local_id, verify_seconds)
            return {**verified, "binding_number": store.bindings()[local_id]["number"]}
        verified = {"stage": "local_engine_pending", "code": str(exc)}
    return {**verified, "binding_number": store.bindings()[local_id]["number"]}


async def wait_running(store, local_id, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        status = store.bindings()[local_id]["status"]
        if status in {"verified", "verification_failed", "revoked", "authorization_denied"}:
            return {"stage": status}
        await asyncio.sleep(0.1)
    return {"stage": "verification_pending"}


async def verify_binding(config_path, directory, number):
    config = load_config(config_path)
    store = configured_store(config_path, directory)
    row = next((row for row in store.bindings().values() if row["number"] == number), None)
    if row is None:
        raise PairingError("binding_not_found")
    local_id = row["local_id"]
    if row["status"] == "revoked":
        return {"stage": "revoked"}
    authorization = {}
    if row["status"] == "authorization_denied":
        outcome = await PairingClient(store).retry_authorization(row)
        if outcome != "paired":
            return {"stage": outcome}
        authorization = {"authorization": "rechecked_active"}
    await asyncio.to_thread(verify_engine_files, config)
    try:
        diagnostics = Diagnostics(directory)
        async with BindingService(
            store,
            Engine(config.engine.command(), configuration=config),
            Resources(config.policy),
            tunnels=Tunnels(
                Path(directory) / "ssh",
                diagnostics=diagnostics,
                number_of=lambda identity: store.bindings()[identity]["number"],
            ),
            diagnostics=diagnostics,
        ) as service:
            return {**await service.verify(local_id), **authorization}
    except PairingError as exc:
        if exc.code != "device_already_running":
            raise
        return {**await wait_running(store, local_id, 20), **authorization}


async def revoke_binding(directory, number, *, offline=False, config_path=None):
    store = configured_store(config_path, directory) if config_path else Store(directory)
    local_id = await asyncio.to_thread(store.revoke, number)
    notified = "pending_retry"
    if not offline:
        try:
            notified = await PairingClient(store).notify_revoke(store.bindings()[local_id])
        except PairingError:
            pass
    return {
        "status": "revoked_locally",
        "number": number,
        "site_notification": notified,
        "note": "Persisted local prohibition. Running supervisor cancels only this binding; slots await terminal output.",
    }


async def run_bindings(config, config_path, stop):
    directory = state_directory(config_path)
    store = Store(directory, dev_local=config.connection.get("dev_local", False))
    from variko_katago_node.control import watch_control

    diagnostics = Diagnostics(
        directory,
        emit=lambda event: print(
            json.dumps({"connection_event": event}, sort_keys=True), flush=True
        ),
    )

    async with BindingService(
        store,
        Engine(config.engine.command(), configuration=config, measure_speed_on_start=True),
        Resources(config.policy),
        tunnels=Tunnels(
            directory / "ssh",
            diagnostics=diagnostics,
            number_of=lambda identity: store.bindings()[identity]["number"],
        ),
        diagnostics=diagnostics,
    ) as service:
        # Existing local pause/resume/stop policy stays device-wide.
        control = asyncio.create_task(watch_control(config_path, service.runtime, stop))
        try:
            while not stop.is_set():
                if service.task.done():
                    raise PairingError("binding_supervisor_failed")
                await service.notify_revocations()
                try:
                    await asyncio.wait_for(stop.wait(), 1)
                except TimeoutError:
                    pass
        finally:
            control.cancel()
            await asyncio.gather(control, return_exceptions=True)
    return {"status": "stopped"}
