"""Explicit onboarding state owner. Drafts never mutate saved or running settings."""

import asyncio
import getpass
from pathlib import Path

from variko_katago_node.config import ConfigError, from_dict, load_config, verify_engine_files
from variko_katago_node.engine import EngineError
from variko_katago_node.onboarding.discovery import discover
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.reference.scenarios import real_check, smoke
from variko_katago_node.resources import Policy

PROFILES = {
    "background": Policy(max_concurrent=1, max_visits=50, max_time=1),
    "normal": Policy(max_concurrent=2, max_visits=200, max_time=3),
    "full": Policy(max_concurrent=2, max_visits=1000, max_time=10),
}


def effective(config):
    return {
        "max_concurrent": config.policy.max_concurrent,
        "max_visits": config.policy.max_visits,
        "max_time": config.policy.max_time,
        "connection_mode": config.connection["mode"],
        "backend": config.engine.backend if config.engine else "synthetic-only",
        "model_sha256": config.engine.model_sha256 if config.engine else None,
    }


class Wizard:
    def __init__(
        self,
        path,
        *,
        ask=input,
        tell=print,
        secret=getpass.getpass,
        probe=discover,
        smoke_check=smoke,
        real_checker=real_check,
    ):
        self.path = Path(path)
        self.ask, self.tell, self.secret = ask, tell, secret
        self.probe, self.smoke_check, self.real_checker = probe, smoke_check, real_checker
        self.state = "inspecting"

    async def run(self, *, reconfigure=False):
        secret = None
        try:
            exists = self.path.exists()
            if exists and not reconfigure:
                raise ConfigError("reconfigure_required")
            facts = self.probe()
            self.tell({"stage": "inspecting", "observations": facts})
            self.state = "choosing"
            self.tell(
                "Profiles cap local visits, time and active positions. They are uncalibrated "
                "starting values and do not promise any GPU percentage. Keep preserves manual settings."
            )
            default_profile = "keep" if exists else "normal"
            profile = (
                self.ask(f"Profile background/normal/full/keep [{default_profile}]: ").strip()
                or default_profile
            )
            data = load_config(self.path).to_dict() if exists else from_dict({}).to_dict()
            if profile == "keep":
                data = load_config(self.path).to_dict()
            elif profile in PROFILES:
                policy = PROFILES[profile]
                data["resources"].update(
                    max_concurrent=policy.max_concurrent,
                    max_visits=policy.max_visits,
                    max_time=policy.max_time,
                )
            else:
                raise ConfigError("unknown_profile")
            default_mode = "keep" if exists else "local"
            mode = (
                self.ask(f"Connection local/coordinator/keep [{default_mode}]: ").strip()
                or default_mode
            )
            if mode == "coordinator":
                endpoint = self.ask("Coordinator endpoint (wss or loopback ws): ").strip()
                secret = self.secret("Enrollment credential (hidden): ")
                data["connection"] = {"mode": mode, "endpoint": endpoint}
                if self.ask("Configure host-owned SSH forwarding? [no]: ").lower() == "yes":
                    data["ssh"] = {
                        "host": self.ask("SSH host: "),
                        "user": self.ask("SSH user: "),
                        "port": 22,
                        "local_port": int(self.ask("Local port: ")),
                        "remote_port": int(self.ask("Remote loopback coordinator port: ")),
                        "identity_file": self.ask("Local SSH identity file: "),
                        "known_hosts": self.ask("Verified known_hosts file: "),
                    }
            elif mode == "local":
                data["connection"] = {"mode": "local"}
                data.pop("ssh", None)
            elif mode != "keep":
                raise ConfigError("invalid_connection_mode")
            executable = self.ask(
                "KataGo v1.16.5 executable path (blank: local synthetic testing/keep): "
            ).strip()
            if executable:
                self.tell(
                    "CPU is the portable backend; NVIDIA CUDA needs measured driver/container "
                    "compatibility. Models are operator-supplied and never redistributed. "
                    "Use fetch-model explicitly with an HTTPS source and published SHA-256 if needed."
                )
                backend = self.ask("Backend cpu/cuda [cpu]: ").strip() or "cpu"
                engine_config = self.ask("Analysis engine .cfg path: ").strip()
                model = self.ask("Model file path: ").strip()
                digest = self.ask("Expected model SHA-256 from trusted source: ").strip().lower()
                data["engine"] = {
                    "executable": str(Path(executable).resolve()),
                    "config": str(Path(engine_config).resolve()),
                    "model": str(Path(model).resolve()),
                    "model_sha256": digest,
                    "backend": backend,
                }
            self.state = "validating"
            candidate = from_dict(data)
            self.tell({"stage": "validating", "effective": effective(candidate)})
            self.state = "awaiting_confirmation"
            if self.ask("Save these settings? yes/no [no]: ").strip().lower() != "yes":
                self.state = "cancelled"
                return {"status": "cancelled"}
            self.state = "saving"
            candidate = save_config(
                candidate, self.path, confirmed=True, reconfigure=reconfigure, secret=secret
            )
            secret = None
            self.state = "configured"
            result = {
                "status": "configured_local_testing"
                if candidate.engine is None
                else "locally_configured_disconnected",
                "real_gpu_verified": False,
            }
            check = self.ask("Run none/smoke/real/calibrate [none]: ").strip() or "none"
            if check == "smoke":
                result["check"] = await self.smoke_check()
            elif check in {"real", "calibrate"}:
                self.state = "calibrating" if check == "calibrate" else "validating"
                await asyncio.to_thread(verify_engine_files, candidate)
                # Same checker and policy owner. Bounded to <=200 visits and <=3s/position.
                bounded = candidate.to_dict()
                bounded["resources"].update(
                    max_visits=min(candidate.policy.max_visits, 200),
                    max_time=min(candidate.policy.max_time, 3),
                )
                async with asyncio.timeout(45):
                    result["check"] = await self.real_checker(from_dict(bounded))
                self.state = "configured"
                result["status"] = "locally_ready_disconnected"
            elif check != "none":
                raise ConfigError("unknown_check")
            self.tell(
                "Start: variko-katago-node run --config <saved-config>. Stop: Ctrl+C or service stop. "
                "Pause/resume: variko-katago-node control pause/resume. Reconfigure: setup "
                "--reconfigure. Diagnose: doctor --json. Verify: check --smoke or "
                "check --real-engine --config <saved-config>."
            )
            return result
        except (EOFError, KeyboardInterrupt, asyncio.CancelledError):
            self.state = "cancelled"
            return {"status": "cancelled", "real_gpu_verified": False}
        except (ConfigError, EngineError, ValueError, TimeoutError) as exc:
            failed_stage = self.state
            self.state = "needs_action"
            # Values from local prompts are not allowed into output via exception strings.
            code = (
                str(exc)
                if isinstance(exc, (ConfigError, EngineError))
                else "setup_input_or_check_failed"
            )
            return {
                "status": "needs_action",
                "stage": failed_stage,
                "error": code,
                "remedy": "Run doctor; correct local prerequisites/settings, then setup --reconfigure.",
                "real_gpu_verified": False,
            }
        finally:
            secret = None
