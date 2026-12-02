"""Normal first-run path: pinned base, one short real check, optional later tuning."""

import asyncio
from pathlib import Path

from variko_katago_node.config import ConfigError, from_dict, load_config, verify_engine_files
from variko_katago_node.engine import Engine, EngineError
from variko_katago_node.onboarding.artifacts import ArtifactError
from variko_katago_node.onboarding.baseline import Baseline
from variko_katago_node.onboarding.discovery import discover
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.resources import Resources


async def quick_check(config):
    await asyncio.to_thread(verify_engine_files, config)
    resources = Resources(config.policy)
    async with Engine(config.engine.command(), configuration=config, resources=resources) as engine:
        q = {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9}
        visits = 1 if config.engine.backend == "cpu" else 30
        handle = await resources.execute(
            engine,
            resources.admit(q, {"maxVisits": visits, "maxTime": min(3, config.policy.max_time)}),
        )
        outcome = await handle.wait()
        if outcome.reason != "completed" or not any(outcome.observed["visits"].values()):
            raise PairingError("quick_analysis_failed")
        if engine.identity.get("git_hash") == "synthetic":
            raise PairingError("synthetic_engine_in_real_mode")
        return {
            "mode": "real-engine",
            "termination_reason": outcome.reason,
            "observed": outcome.observed,
            "engine": engine.identity,
            "real_gpu_verified": False,
        }


class QuickSetup:
    def __init__(
        self,
        path,
        *,
        install=None,
        quick_check=quick_check,
        tell=print,
        ask=input,
        container=False,
        backend="cpu",
        dev_local=False,
    ):
        self.path, self.tell, self.ask = Path(path), tell, ask
        self.container, self.backend = container, backend
        self.dev_local = dev_local

        async def default_install():
            return await asyncio.to_thread(
                Baseline(self.path.resolve().parent / "runtime", tell=self.tell).install,
                backend=backend,
            )

        self.install = install or default_install

        async def locked_check(config):
            from variko_katago_node.pairing.ownership import ExecutionLease

            with ExecutionLease(self.path.resolve().parent / "pairing"):
                return await quick_check(config)

        self.check = locked_check

    async def run(self, *, reconfigure=False, site=None):
        stage = "inspecting"
        try:
            exists = self.path.exists()
            if exists and not reconfigure:
                raise ConfigError("reconfigure_required")
            self.tell(
                {
                    "stage": stage,
                    "observations": discover(),
                    "baseline_download": "KataGo 1.16.5 and pinned b18 model",
                }
            )
            stage = "installing_baseline"
            engine = await self.install()
            candidate = load_config(self.path).to_dict() if exists else from_dict({}).to_dict()
            if self.dev_local:
                candidate["connection"]["dev_local"] = True
            from dataclasses import asdict

            if engine:
                previous_engine = candidate.get("engine", {})
                candidate["engine"] = asdict(engine)
                for key in ["human_model", "human_model_sha256"]:
                    if previous_engine.get(key):
                        candidate["engine"][key] = previous_engine[key]
                candidate["resources"]["model"] = engine.model_sha256
            candidate = from_dict(candidate)
            from dataclasses import replace

            from variko_katago_node.pairing.store import Store

            directory = self.path.resolve().parent / "pairing"
            if (directory / "device.json").exists() and any(
                row["status"] not in {"revoked", "authorization_denied"}
                for row in Store(directory).bindings().values()
            ):
                candidate = replace(
                    candidate, connection={**candidate.connection, "mode": "bindings"}
                )
            stage = "quick_real_check"
            report = await self.check(candidate)
            if (
                report.get("mode") != "real-engine"
                or report.get("termination_reason") != "completed"
            ):
                raise PairingError("quick_analysis_failed")
            save_config(candidate, self.path, confirmed=True, reconfigure=reconfigure)
            result = {
                "status": "locally_ready_disconnected",
                "quick_check": report,
                "full_tuning": "not_required",
                "real_gpu_verified": False,
            }
            chosen_site = (
                site
                or self.ask(
                    "Connect to a site now? Enter site URL or leave blank: "
                    if candidate.connection.get("dev_local")
                    else "Connect to a site now? Enter https://site or leave blank: "
                ).strip()
            )
            if chosen_site:
                from variko_katago_node.pairing.commands import add_binding

                stage = "site_registration"
                result["pairing"] = await add_binding(self.path, site=chosen_site, tell=self.tell)
                result["status"] = (
                    "connection_and_analysis_verified"
                    if result["pairing"]["stage"] == "verified"
                    else "site_setup_pending"
                )
            self.completion(ready=True)
            return result
        except (EOFError, KeyboardInterrupt, asyncio.CancelledError):
            self.completion()
            return {"status": "cancelled", "stage": stage}
        except (ConfigError, EngineError, PairingError, ArtifactError) as exc:
            self.completion()
            return {
                "status": "needs_action",
                "stage": stage,
                "error": str(exc),
                "details": getattr(exc, "details", {}),
                "remedy": exc.remedy
                if isinstance(exc, (ArtifactError, EngineError))
                else "Run doctor; complete the reported stage. Prior configuration is preserved.",
            }

    def completion(self, *, ready=False):
        method = (
            "setup.cmd -Calibrate"
            if self.container
            else f"variko-katago-node calibrate --config {self.path}"
        )
        self.tell(
            {
                "full_tuning": "Optional; the checked base profile works without it."
                if ready
                else "Optional later; finish setup and its real check before tuning.",
                "run_later": method,
                "menu": "manage -> Full performance tuning",
                "start": "setup.cmd -Run"
                if self.container
                else f"variko-katago-node run --config {self.path}",
                "note": "Setup checks finish their owned process; start normal run after enrollment to stay connected.",
            }
        )
