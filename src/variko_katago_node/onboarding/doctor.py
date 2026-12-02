"""Allowlisted diagnostics: no config contents, credentials, endpoints or raw logs."""

import json
from pathlib import Path

from variko_katago_node.config import ConfigError, credential, load_config
from variko_katago_node.onboarding.discovery import discover, sanitize_host_report


def doctor(path, *, probe=discover, host_report=None):
    report = {
        "schema_version": 1,
        "command": "doctor",
        "observations": probe(),
        "real_gpu_verified": False,
        "connection": "not_probed",
        "checks": [],
    }
    try:
        config = load_config(path)
        report["configuration"] = {
            "status": "valid",
            "max_concurrent": config.policy.max_concurrent,
            "max_visits": config.policy.max_visits,
            "max_time": config.policy.max_time,
            "mode": config.connection["mode"],
            "dev_local": config.connection.get("dev_local", False),
            "backend": config.engine.backend if config.engine else None,
        }
        report["human_model"] = {
            "configured": bool(config.engine and config.engine.human_model),
            "permitted": config.policy.human_model,
            "status": "unverified",
            "remedy": "Use human-model fetch, then human-model enable for explicit optional setup. "
            "Run check --real-engine --scenario bundle to verify the loaded pair; doctor never starts it.",
        }
        if config.connection["mode"] == "coordinator":
            try:
                credential(config)
                report["checks"].append({"code": "credential_present", "status": "ok"})
            except ConfigError as exc:
                report["checks"].append(
                    {
                        "code": str(exc),
                        "status": "needs_action",
                        "remedy": "Run setup --reconfigure to provide enrollment.",
                    }
                )
        if config.engine is None:
            report["checks"].append(
                {
                    "code": "engine_not_configured",
                    "status": "unverified",
                    "remedy": "Use check --smoke for synthetic testing; configure a "
                    "pinned engine/model with setup --reconfigure for real work.",
                }
            )
        else:
            # Read-only metadata check only. Hash verification and engine launch are explicit checks.
            present = all(
                Path(p).is_file()
                for p in [
                    config.engine.executable,
                    config.engine.config,
                    config.engine.model,
                    config.engine.human_model,
                ]
                if p
            )
            report["checks"].append(
                {
                    "code": "engine_files_present_unverified"
                    if present
                    else "engine_artifact_missing",
                    "status": "unverified" if present else "needs_action",
                    "remedy": "Run check --real-engine --config <config> "
                    "to verify integrity, engine and model; no automatic download.",
                }
            )
    except ConfigError as exc:
        report["configuration"] = {
            "status": "needs_action",
            "code": str(exc),
            "remedy": "Run variko-katago-node setup or setup.cmd.",
        }
    if host_report:
        try:
            if Path(host_report).stat().st_size > 32768:
                raise ValueError
            report["host_observations"] = sanitize_host_report(
                json.loads(Path(host_report).read_text(encoding="utf-8-sig"))
            )
        except (OSError, ValueError, TypeError):
            report["host_observations"] = {"code": "host_report_unavailable"}
    return report
