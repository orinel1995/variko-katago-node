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
    if config.connection["mode"] != "coordinator":
        raise ConfigError("local_mode_use_check_or_configure_coordinator")
    token = credential(config)
    owner = Resources(config.policy)
    agent = Agent(Engine(config.engine.command()), owner, node_id=config.node_id)
    stop = asyncio.Event()
    stop_signals(stop)
    watcher = asyncio.create_task(watch_control(control, agent, stop)) if control else None
    try:
        await agent.run(config.connection["endpoint"], token, stop)
    finally:
        if watcher:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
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
    check.add_argument("--scenario", choices=["basic", "device"], default="basic")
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
    diag = sub.add_parser("doctor")
    diag.add_argument("--config", default="local/node.toml")
    diag.add_argument("--json", action="store_true")
    diag.add_argument("--host-report")
    control = sub.add_parser("control")
    control.add_argument("action", choices=["pause", "resume", "stop"])
    control.add_argument("--config", default="local/node.toml")
    fetch = sub.add_parser("fetch-model")
    fetch.add_argument("--url", required=True)
    fetch.add_argument("--sha256", required=True)
    fetch.add_argument("--destination", required=True)
    fetch.add_argument("--yes", action="store_true")
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "check":
            result = asyncio.run(
                smoke()
                if args.smoke
                else real_check(load_config(args.config), scenario=args.scenario)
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
            if not args.json:
                print("Read-only doctor. No engine/benchmark or connection was started.")
        elif args.command == "setup":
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
                if not sys.stdin.isatty() or not sys.stdout.isatty():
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

                result = asyncio.run(
                    Wizard(args.config, probe=setup_probe).run(reconfigure=args.reconfigure)
                )
        if result is not None:
            print(json.dumps(result, sort_keys=True))
        if isinstance(result, dict) and result.get("status") == "needs_action":
            return 2
        return 0
    except (ConfigError, EngineError, AuthenticationError, ArtifactError) as exc:
        print(
            json.dumps(
                {
                    "status": "needs_action",
                    "error": str(exc),
                    "remedy": "Run variko-katago-node doctor; configure with variko-katago-node setup",
                }
            )
        )
        return 2
    except KeyboardInterrupt:
        print(json.dumps({"status": "stopped"}))
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
