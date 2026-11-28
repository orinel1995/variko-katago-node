"""Explicit bounded candidate comparison; no profile/config changes before confirmation."""

import asyncio
import os
import re
import tempfile
import time
import uuid
from dataclasses import replace
from pathlib import Path

import psutil

from variko_katago_node.config import load_config, verify_engine_files
from variko_katago_node.engine import Engine, EngineError
from variko_katago_node.onboarding.storage import save_config
from variko_katago_node.pairing.contract import PairingError
from variko_katago_node.resources import Resources


async def measure_candidate(config):
    await asyncio.to_thread(verify_engine_files, config)
    async with Engine(config.engine.command()) as engine:
        if engine.identity.get("git_hash") == "synthetic":
            raise PairingError("synthetic_engine_in_real_mode")
        owner = Resources(config.policy)
        query = {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 19, "boardYSize": 19}
        budget = {
            "maxVisits": min(50, config.policy.max_visits),
            "maxTime": min(3, config.policy.max_time),
        }
        start = time.monotonic()
        handles = [
            await owner.execute(engine, owner.admit(query, budget))
            for _ in range(config.policy.max_concurrent)
        ]
        outcomes = await asyncio.gather(*(handle.wait() for handle in handles))
        seconds = time.monotonic() - start
        if any(outcome.reason != "completed" for outcome in outcomes):
            raise PairingError("calibration_candidate_incomplete")
        visits = sum(sum(outcome.observed["visits"].values()) for outcome in outcomes)
        return {
            "visits_per_second": visits / max(0.001, seconds),
            "seconds": seconds,
            "rss_bytes": psutil.Process(engine.pid).memory_info().rss,
            "observed_visits": visits,
            "real_gpu_verified": False,
        }


def candidate_text(text, values):
    for key, value in values.items():
        pattern = rf"(?m)^\s*{key}\s*=.*$"
        if re.search(pattern, text):
            text = re.sub(pattern, f"{key} = {value}", text)
        else:
            text += f"\n{key} = {value}\n"
    return text


async def calibrate(path, *, measure=measure_candidate, apply=False, confirm=None):
    path = await asyncio.to_thread(Path(path).resolve)
    original = load_config(path)
    if original.engine is None:
        raise PairingError("engine_not_configured", "calibration")
    source = await asyncio.to_thread(Path(original.engine.config).read_text, "utf-8")
    trials = []
    best = None
    async with asyncio.timeout(120):
        for threads, batch in [(1, 8), (2, 8), (2, 16)]:
            values = {
                "numAnalysisThreads": original.policy.max_concurrent,
                "numSearchThreadsPerAnalysisThread": threads,
                "nnMaxBatchSize": batch,
            }
            text = candidate_text(source, values)
            fd, name = tempfile.mkstemp(dir=path.parent, prefix="calibration-", suffix=".tmp")
            os.close(fd)
            temporary = Path(name)
            try:
                await asyncio.to_thread(temporary.write_text, text, encoding="utf-8")
                candidate = replace(
                    original, engine=replace(original.engine, config=str(temporary))
                )
                try:
                    measurement = await measure(candidate)
                    row = {"settings": values, "measurement": measurement, "status": "measured"}
                    if (
                        best is None
                        or measurement["visits_per_second"]
                        > best["measurement"]["visits_per_second"]
                    ):
                        best = {**row, "text": text}
                except (EngineError, PairingError) as exc:
                    row = {"settings": values, "status": "failed", "code": str(exc)}
                trials.append(row)
            finally:
                await asyncio.to_thread(temporary.unlink, missing_ok=True)
    if best is None:
        raise PairingError("calibration_no_working_candidate")
    if not apply and confirm:
        apply = bool(confirm({"settings": best["settings"], "measurement": best["measurement"]}))
    if apply:
        # Distinct cfg preserves the baseline cfg and the saved config .bak for rollback.
        target = path.parent / ("calibrated-" + uuid.uuid4().hex + ".cfg")
        await asyncio.to_thread(target.write_text, best["text"], encoding="utf-8")
        try:
            save_config(
                replace(original, engine=replace(original.engine, config=str(target))),
                path,
                confirmed=True,
                reconfigure=True,
            )
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    return {
        "status": "calibrated",
        "applied": apply,
        "trials": trials,
        "recommended": best["settings"],
        "objective": "throughput within configured local limits",
        "note": "Desktop responsiveness requires operator assessment; no GPU percentage is promised.",
    }
