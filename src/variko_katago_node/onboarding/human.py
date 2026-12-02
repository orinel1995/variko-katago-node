"""Explicit optional HumanSL fetch and checked, idle-only local activation."""

import asyncio
import hashlib
import json
from importlib.resources import files
from pathlib import Path

from variko_katago_node.config import ConfigError, from_dict, load_config, verify_engine_files
from variko_katago_node.onboarding.artifacts import ArtifactError, download
from variko_katago_node.onboarding.quick import quick_check
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.pairing.ownership import ExecutionLease

PIN = json.loads(files(__package__).joinpath("catalogue.json").read_text("utf-8"))["human_model"]


def destination(config_path):
    return Path(config_path).resolve().parent / "runtime" / (PIN["sha256"] + ".bin.gz")


def fetch(path):
    path = Path(path)
    if path.is_file():
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == PIN["sha256"]:
                return {"status": "verified", "sha256": PIN["sha256"], "activation": "not_changed"}
        raise ArtifactError("artifact_destination_conflict")
    result = download(PIN["url"], path, PIN["sha256"], max_bytes=PIN["bytes"])
    return {**result, "activation": "not_changed"}


async def activate(config_path, *, model=None, disable=False, check=quick_check):
    path = await asyncio.to_thread(Path(config_path).resolve)
    with ExecutionLease(path.parent / "pairing"):
        config = load_config(path)
        if config.engine is None:
            raise ConfigError("engine_not_configured")
        candidate = config.to_dict()
        resolved_model = (
            ""
            if disable
            else str(await asyncio.to_thread(Path(model or destination(path)).resolve))
        )
        candidate["engine"].update(
            human_model=resolved_model,
            human_model_sha256="" if disable else PIN["sha256"],
        )
        candidate["resources"]["human_model"] = not disable
        overrides = [key for key in config.policy.overrides if not key.startswith("human")]
        if not disable:
            overrides += list(
                dict.fromkeys(
                    [key for key in config.policy.overrides if key.startswith("human")]
                    + ["humanSLProfile"]
                )
            )
        candidate["resources"]["overrides"] = overrides
        candidate = from_dict(candidate)
        await asyncio.to_thread(verify_engine_files, candidate)
        report = await check(candidate)
        if (
            report.get("mode") != "real-engine"
            or report.get("termination_reason") != "completed"
            or bool(report.get("engine", {}).get("bundle", {}).get("human_profiles"))
            != (not disable)
        ):
            raise ConfigError("human_activation_check_failed")
        save_config(candidate, path, confirmed=True, reconfigure=True)
        return {
            "status": "human_disabled" if disable else "human_enabled",
            "check": report,
            "next": "Start the node normally; every engine start requalifies the bundle.",
        }


def status(config_path):
    config = load_config(config_path)
    return {
        "configured": bool(config.engine and config.engine.human_model),
        "permitted": config.policy.human_model,
        "readiness": "unverified",
        "next": "check --real-engine --scenario bundle --config <config>",
    }
