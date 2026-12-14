"""Noninteractive commands by default; setup explicitly owns console interaction."""

import argparse
import asyncio
import json
import signal
import sys

from variko_katago_node.agent import Agent, AuthenticationError
from variko_katago_node.config import ConfigError, credential, load_config, verify_engine_files
from variko_katago_node.control import watch_control, write_control
from variko_katago_node.engine import Engine, EngineError
from variko_katago_node.onboarding.artifacts import ArtifactError, download
from variko_katago_node.onboarding.discovery import discover
from variko_katago_node.onboarding.doctor import doctor
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.onboarding.wizard import Wizard
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.reference.coordinator import Coordinator
from variko_katago_node.reference.scenarios import real_check, smoke
from variko_katago_node.resources import Resources


def stop_signals(stop):
    loop = asyncio.get_running_loop()
    for sig in [signal.SIGINT, signal.SIGTERM]:
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            signal.signal(sig, lambda *_args: loop.call_soon_threadsafe(stop.set))


async def run_agent(config, control=None):
    verify_engine_files(config)
    if config.connection["mode"] == "bindings":
        from variko_katago_node.pairing.commands import run_bindings

        stop = asyncio.Event()
        stop_signals(stop)
        return await run_bindings(config, control, stop)
    if config.connection["mode"] != "coordinator":
        raise ConfigError("local_mode_use_check_or_configure_coordinator")
    token = credential(config)
    owner = Resources(config.policy)
    stop = asyncio.Event()
    stop_signals(stop)
    from variko_katago_node.diagnostics import Diagnostics
    from variko_katago_node.pairing.commands import state_directory
    from variko_katago_node.pairing.ownership import ExecutionLease

    directory = state_directory(control or "local/node.toml")
    diagnostics = Diagnostics(
        directory,
        emit=lambda event: print(
            json.dumps({"connection_event": event}, sort_keys=True), flush=True
        ),
    )
    agent = Agent(
        Engine(config.engine.command(), configuration=config, measure_speed_on_start=True),
        owner,
        node_id=config.node_id,
        diagnostics=diagnostics,
        binding_number=None,
    )
    lease = ExecutionLease(directory)
    lease.__enter__()
    try:
        diagnostics.start("coordinator")
    except BaseException:
        lease.__exit__()
        raise
    watcher = asyncio.create_task(watch_control(control, agent, stop)) if control else None
    try:
        await agent.run(config.connection["endpoint"], token, stop)
    finally:
        if watcher:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
        try:
            diagnostics.close()
        finally:
            lease.__exit__()
    return {"status": "stopped"}


async def reference(port, scenario="idle"):
    stop = asyncio.Event()
    stop_signals(stop)
    async with Coordinator(port=port) as server:
        print(json.dumps({"mode": "synthetic-reference", "endpoint": server.url}), flush=True)
        if scenario == "acceptance":
            from variko_katago_node.reference.external import external_scenario

            return await external_scenario(server)
        await stop.wait()


def parser():
    p = argparse.ArgumentParser(prog="variko-katago-node")
    sub = p.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check")
    mode = check.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--real-engine", action="store_true")
    check.add_argument("--config", default="local/node.toml")
    check.add_argument(
        "--scenario",
        choices=["basic", "device", "pairing", "bundle"],
        default="basic",
        help="bundle: loaded RL/HumanSL, profiles, cancellation/restart and optional pass probe; "
        "pairing: temporary local site, simulated approval and real analysis; requires setup --dev-local",
    )
    run = sub.add_parser("run")
    run.add_argument("--config", default="local/node.toml")
    ref = sub.add_parser("reference")
    ref.add_argument("--port", type=int, default=8765)
    ref.add_argument("--scenario", choices=["idle", "acceptance"], default="idle")
    setup = sub.add_parser("setup")
    setup.add_argument("--config", default="local/node.toml")
    setup.add_argument("--from-config")
    setup.add_argument("--yes", action="store_true")
    setup.add_argument("--reconfigure", action="store_true")
    setup.add_argument("--credential-stdin", action="store_true")
    setup.add_argument("--host-report")
    setup.add_argument("--site", help="HTTPS site for browser-confirmed device enrollment")
    setup.add_argument(
        "--manual",
        action="store_true",
        help="Advanced existing engine/model paths instead of pinned base installation",
    )
    setup.add_argument("--backend", choices=["cpu", "cuda"], default="cpu")
    setup.add_argument(
        "--dev-local",
        action="store_true",
        help="Persist native-host development mode: HTTP/WS only on numeric loopback; quick setup only",
    )
    diag = sub.add_parser("doctor")
    diag.add_argument("--config", default="local/node.toml")
    diag.add_argument("--json", action="store_true")
    connection = sub.add_parser(
        "connection-status", help="Read-only installed runtime and connection phases"
    )
    connection.add_argument("--state-dir")
    connection.add_argument("--config", default="local/node.toml")
    sub.add_parser("runtime-status", help="Read-only installed package/checkout contract match")
    diag.add_argument("--host-report")
    diag.add_argument("--state-dir")
    bindings = sub.add_parser(
        "bindings", help="Browser enrollment and independent account bindings"
    )
    actions = bindings.add_subparsers(dest="binding_action", required=True)
    for name in ["add", "list", "revoke", "cancel", "verify"]:
        description = (
            "Verify an existing grant; explicitly retry authorization_denied only after "
            "HTTPS binding-token proof. Locally revoked grants stay revoked."
            if name == "verify"
            else None
        )
        action = actions.add_parser(name, help=description, description=description)
        action.add_argument("--config", default="local/node.toml")
        action.add_argument("--state-dir")
        if name == "add":
            action.add_argument("--site")
            action.add_argument("--resume")
            action.add_argument("--no-browser", action="store_true")
        elif name in {"revoke", "verify"}:
            action.add_argument("number", type=int)
            action.add_argument("--offline", action="store_true")
        elif name == "cancel":
            action.add_argument("request_id")
    calibrate = sub.add_parser("calibrate", help="Explicit comparative local configuration tuning")
    calibrate.add_argument("--config", default="local/node.toml")
    calibrate.add_argument("--apply", action="store_true")
    manage = sub.add_parser("manage", help="Console device management")
    manage.add_argument("--config", default="local/node.toml")
    human = sub.add_parser(
        "human-model",
        help="Optional pinned HumanSL: fetch separately, then checked enable/disable while stopped",
    )
    human.add_argument("action", choices=["fetch", "enable", "disable", "status"])
    human.add_argument("--config", default="local/node.toml")
    human.add_argument(
        "--model", help="Local path for the pinned HumanSL file; never replaces main RL"
    )
    control = sub.add_parser("control")
    control.add_argument("action", choices=["pause", "resume", "stop"])
    control.add_argument("--config", default="local/node.toml")
    fetch = sub.add_parser("fetch-model")
    fetch.add_argument("--url", required=True)
    fetch.add_argument("--sha256", required=True)
    fetch.add_argument("--destination", required=True)
    fetch.add_argument("--yes", action="store_true")
    return p


def management_menu(config_path):
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ConfigError("setup_requires_tty")
    actions = {
        "1": ["bindings", "add"],
        "2": ["bindings", "list"],
        "3": ["calibrate"],
        "4": ["doctor"],
        "5": ["bindings", "revoke"],
        "6": ["human-model", "fetch"],
        "7": ["human-model", "enable"],
        "8": ["human-model", "disable"],
    }
    while True:
        print(
            "1 Connect site / add account binding\n2 List bindings\n3 Full performance tuning\n4 Doctor\n5 Revoke binding\n6 Download optional HumanSL\n7 Check and enable HumanSL\n8 Check and disable HumanSL\n0 Exit"
        )
        try:
            action = input("Choose: ").strip()
            if action == "0":
                return {"status": "menu_closed"}
            if action not in actions:
                continue
            command = list(actions[action])
            if action == "5":
                command.append(input("Binding number: ").strip())
            main([*command, "--config", str(config_path)])
        except EOFError:
            return {"status": "menu_closed"}


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "check":
            if args.smoke:
                if args.scenario != "basic":
                    raise ConfigError("scenario_requires_real_engine")
                result = asyncio.run(smoke())
            else:
                from variko_katago_node.pairing.commands import state_directory
                from variko_katago_node.pairing.ownership import ExecutionLease

                with ExecutionLease(state_directory(args.config)):
                    result = asyncio.run(
                        real_check(load_config(args.config), scenario=args.scenario)
                    )
        elif args.command == "run":
            result = asyncio.run(run_agent(load_config(args.config), args.config))
        elif args.command == "reference":
            result = asyncio.run(reference(args.port, args.scenario))
        elif args.command == "control":
            result = write_control(args.config, args.action)
        elif args.command == "fetch-model":
            if not args.yes:
                raise ConfigError("confirmation_required")
            result = download(args.url, args.destination, args.sha256)
        elif args.command == "doctor":
            result = doctor(args.config, host_report=args.host_report)
            from pathlib import Path

            from variko_katago_node.pairing.commands import state_directory
            from variko_katago_node.pairing.store import Store

            directory = Path(args.state_dir or state_directory(args.config))
            if (directory / "device.json").exists():
                # Do not instantiate Store: doctor never writes or creates files.
                store = object.__new__(Store)
                store.directory, store.path = directory, directory / "device.json"
                result["bindings"] = store.list_bindings()
            if not args.json:
                print("Read-only doctor. No engine/benchmark or connection was started.")
            from variko_katago_node.diagnostics import connection_status

            result["connection_diagnostics"] = connection_status(directory, config_path=args.config)
        elif args.command == "connection-status":
            from variko_katago_node.diagnostics import connection_status
            from variko_katago_node.pairing.commands import state_directory

            result = connection_status(
                args.state_dir or state_directory(args.config), config_path=args.config
            )
        elif args.command == "runtime-status":
            import os
            from pathlib import Path

            from variko_katago_node.runtime_stamp import inspect_runtime

            checkout = Path("/workspace/src/variko_katago_node")
            result = inspect_runtime(
                checkout=checkout if checkout.is_dir() else None,
                stamp=os.environ.get("KATAGO_NODE_BUILD_STAMP"),
            )
        elif args.command == "setup":
            if args.dev_local and (args.manual or args.from_config):
                raise ConfigError("dev_local_requires_quick_setup")
            if args.from_config:
                candidate = load_config(args.from_config)
                facts = discover()
                secret = sys.stdin.readline().strip() if args.credential_stdin else None
                save_config(
                    candidate,
                    args.config,
                    confirmed=args.yes,
                    reconfigure=args.reconfigure,
                    secret=secret,
                )
                result = {"status": "configured", "real_gpu_verified": False, "observations": facts}
            else:
                if (not sys.stdin.isatty() or not sys.stdout.isatty()) and not args.yes:
                    raise ConfigError("setup_requires_tty")

                def setup_probe():
                    report = doctor(args.config, host_report=args.host_report)
                    return {
                        "runtime": report["observations"],
                        **(
                            {"host": report["host_observations"]}
                            if "host_observations" in report
                            else {}
                        ),
                    }

                if args.manual:
                    result = asyncio.run(
                        Wizard(args.config, probe=setup_probe).run(reconfigure=args.reconfigure)
                    )
                else:
                    import os

                    from variko_katago_node.onboarding.quick import QuickSetup

                    result = asyncio.run(
                        QuickSetup(
                            args.config,
                            backend=args.backend,
                            dev_local=args.dev_local,
                            ask=(lambda _q: "") if args.yes else input,
                            container=os.environ.get("KATAGO_NODE_CONTEXT") == "container",
                        ).run(reconfigure=args.reconfigure, site=args.site)
                    )
                if (
                    args.manual
                    and args.site
                    and result.get("status") not in {"needs_action", "cancelled"}
                ):
                    from variko_katago_node.pairing.commands import add_binding

                    result["pairing"] = asyncio.run(add_binding(args.config, site=args.site))
        elif args.command == "calibrate":
            from variko_katago_node.onboarding.calibration import calibrate
            from variko_katago_node.pairing.commands import state_directory
            from variko_katago_node.pairing.ownership import ExecutionLease

            with ExecutionLease(state_directory(args.config)):

                def confirm_recommendation(choice):
                    print(json.dumps({"recommendation": choice}, sort_keys=True))
                    return (
                        input("Apply the measured recommendation? yes/no [no]: ").strip().lower()
                        == "yes"
                    )

                confirm = (
                    confirm_recommendation if sys.stdin.isatty() and sys.stdout.isatty() else None
                )
                result = asyncio.run(calibrate(args.config, apply=args.apply, confirm=confirm))
        elif args.command == "human-model":
            from variko_katago_node.onboarding import human

            if args.action == "fetch":
                result = human.fetch(args.model or human.destination(args.config))
            elif args.action == "status":
                result = human.status(args.config)
            else:
                result = asyncio.run(
                    human.activate(args.config, model=args.model, disable=args.action == "disable")
                )
        elif args.command == "manage":
            result = management_menu(args.config)
        elif args.command == "bindings":
            from variko_katago_node.pairing.client import PairingClient
            from variko_katago_node.pairing.commands import (
                add_binding,
                configured_store,
                revoke_binding,
                state_directory,
            )
            from variko_katago_node.pairing.store import Store

            directory = args.state_dir or state_directory(args.config)
            if args.binding_action == "add":
                result = asyncio.run(
                    add_binding(
                        args.config,
                        site=args.site,
                        resume=args.resume,
                        directory=directory,
                        browser=not args.no_browser,
                    )
                )
            elif args.binding_action == "list":
                from pathlib import Path

                from variko_katago_node.diagnostics import connection_status

                path = Path(directory) / "device.json"
                if path.exists():
                    store = object.__new__(Store)
                    store.directory, store.path = Path(directory), path
                    listed = store.list_bindings()
                else:
                    listed = []
                result = {
                    "bindings": listed,
                    "connection": connection_status(directory, config_path=args.config),
                }
            elif args.binding_action == "revoke":
                result = asyncio.run(
                    revoke_binding(
                        directory,
                        args.number,
                        offline=args.offline,
                        config_path=args.config,
                    )
                )
            elif args.binding_action == "cancel":
                asyncio.run(
                    PairingClient(configured_store(args.config, directory)).cancel(args.request_id)
                )
                result = {"stage": "cancelled"}
            else:
                from variko_katago_node.pairing.commands import verify_binding

                result = asyncio.run(verify_binding(args.config, directory, args.number))
        if result is not None:
            print(json.dumps(result, sort_keys=True))
        if isinstance(result, dict) and result.get("status") == "needs_action":
            return 2
        if isinstance(result, dict) and result.get("status") == "site_setup_pending":
            return 3
        if args.command == "runtime-status" and result.get("status") == "mismatch":
            return 3
        if (
            args.command == "bindings"
            and args.binding_action in {"add", "verify"}
            and result.get("stage") != "verified"
        ):
            return (
                2
                if result.get("stage")
                in {"denied", "expired", "cancelled", "revoked", "authorization_denied"}
                else 3
            )
        return 0
    except (ConfigError, EngineError, AuthenticationError, ArtifactError, PairingError) as exc:
        print(
            json.dumps(
                {
                    "status": "needs_action",
                    "error": str(exc),
                    "stage": getattr(exc, "stage", "configuration"),
                    "details": getattr(exc, "details", {}),
                    "remedy": getattr(exc, "remedy", None)
                    or "Run variko-katago-node doctor; configure with variko-katago-node setup",
                }
            )
        )
        return 2
    except KeyboardInterrupt:
        print(json.dumps({"status": "stopped"}))
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
