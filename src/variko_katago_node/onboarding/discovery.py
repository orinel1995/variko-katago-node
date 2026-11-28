"""Read-only bounded probes. Unknown telemetry is None, never an invented zero."""

import csv
import io
import json
import os
import platform
import re
import subprocess
from pathlib import Path

import psutil


def observation(status, code, value=None, remedy=""):
    return {"status": status, "code": code, "value": value, "remedy": remedy}


def run_probe(command):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=4,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return result.returncode, result.stdout[:32768]
    except FileNotFoundError:
        return None
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def _safe_text(value):
    return re.sub(r"[^a-zA-Z0-9 ._()+/-]", "?", str(value))[:128]


def discover(*, runner=run_probe, system=None, context=None):
    system = system or platform.system()
    context = context or (
        "container"
        if Path("/.dockerenv").exists() or os.environ.get("KATAGO_NODE_CONTEXT") == "container"
        else "host"
    )
    report = {
        "schema_version": 1,
        "context": context,
        "os": _safe_text(system),
        "architecture": _safe_text(platform.machine()),
        "cpu_count": os.cpu_count(),
        "ram_bytes": psutil.virtual_memory().total,
        "backend_support": observation(
            "unverified",
            "backend_not_executed",
            remedy="CPU and NVIDIA CUDA are configured paths. Run the explicit real-engine check; "
            "other GPU backends are unsupported in this distribution.",
        ),
    }
    gpu = runner(
        [
            "nvidia-smi",
            "--query-gpu=name,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ]
    )
    devices = []
    if gpu and gpu[0] == 0:
        for row in csv.reader(io.StringIO(gpu[1])):
            if len(row) != 3:
                continue
            name, memory, driver = (part.strip() for part in row)
            try:
                vram = int(float(memory))
            except ValueError:
                vram = None
            devices.append(
                {
                    "name": _safe_text(name),
                    "vram_mib": vram,
                    "driver": _safe_text(driver) if re.fullmatch(r"[\d.]+", driver) else None,
                }
            )
    report["gpu"] = (
        observation("ok", "nvidia_visible", devices)
        if devices
        else observation(
            "unknown",
            "gpu_unknown",
            remedy="Install/check the NVIDIA Windows driver on the target; "
            "missing nvidia-smi is not proof that the machine has no GPU.",
        )
    )
    if context == "container":
        report["container_gpu"] = (
            observation("ok", "container_gpu_visible", devices)
            if devices
            else observation(
                "missing",
                "container_gpu_unavailable",
                remedy="Restart the GPU service with --gpus all; verify host "
                "driver, WSL 2 and Docker GPU access.",
            )
        )
    else:
        report["container_gpu"] = observation(
            "unverified",
            "container_gpu_not_probed",
            remedy="Run doctor inside the explicitly started GPU container. Host visibility alone is insufficient.",
        )
    docker = runner(["docker", "info", "--format", "{{json .}}"])
    if docker is None:
        report["docker"] = observation(
            "missing",
            "docker_missing",
            remedy="Install Docker Desktop manually, select Linux containers and WSL 2, reboot if requested, "
            "then rerun setup.cmd. Native Python/CPU mode remains available.",
        )
    elif docker[0] != 0:
        report["docker"] = observation(
            "missing",
            "docker_daemon_unavailable",
            remedy="Start Docker Desktop and wait for its daemon, then rerun setup.cmd.",
        )
    else:
        try:
            info = json.loads(docker[1])
            linux = info.get("OSType") == "linux"
            report["docker"] = observation(
                "ok" if linux else "unsupported",
                "docker_linux" if linux else "linux_containers_required",
                {
                    "server_version": _safe_text(info.get("ServerVersion", "unknown")),
                    "os_type": "linux" if linux else "other",
                    "wsl2_kernel": "wsl2" in str(info.get("KernelVersion", "")).lower(),
                },
                "" if linux else "Switch Docker Desktop to Linux containers and its WSL 2 backend.",
            )
        except (ValueError, AttributeError):
            report["docker"] = observation(
                "unknown",
                "docker_info_unreadable",
                remedy="Run docker info locally and check daemon compatibility.",
            )
    wsl = runner(["wsl.exe", "--version"]) if system == "Windows" else None
    versions = re.findall(r"\d+\.\d+(?:\.\d+){0,2}", wsl[1].replace("\x00", "")) if wsl else []
    report["wsl"] = (
        observation("ok", "wsl_versions", versions[:4])
        if wsl and wsl[0] == 0
        else (
            observation(
                "unknown",
                "wsl_unverified",
                remedy="Check wsl --version and wsl --status; "
                "enable WSL 2 for Docker GPU use, then restart and rerun setup.",
            )
            if system == "Windows"
            else observation(
                "unverified",
                "not_windows",
                remedy="Windows/NVIDIA is the first device target; "
                "this host/backend combination requires separate real acceptance.",
            )
        )
    )
    return report


def sanitize_host_report(raw):
    """Allowlist externally supplied bootstrap facts; never copy arbitrary report keys."""
    clean = {"context": "host", "schema_version": 1}
    for key in ["os", "architecture"]:
        if isinstance(raw.get(key), str):
            clean[key] = _safe_text(raw[key])
    for key in ["cpu_count", "ram_bytes"]:
        if type(raw.get(key)) is int:
            clean[key] = raw[key]
    # Bootstrap fact values have a narrow shape, re-validate before including them.
    for key in ["docker_linux", "docker_wsl2", "wsl_available", "nvidia_visible"]:
        if type(raw.get(key)) is bool:
            clean[key] = raw[key]
    if isinstance(raw.get("gpus"), list):
        clean["gpus"] = [
            {
                "name": _safe_text(gpu.get("name", "unknown")),
                "driver": _safe_text(gpu.get("driver", "unknown")),
                "vram_mib": gpu.get("vram_mib") if type(gpu.get("vram_mib")) is int else None,
            }
            for gpu in raw["gpus"][:8]
            if isinstance(gpu, dict)
        ]
    if isinstance(raw.get("wsl_versions"), list):
        clean["wsl_versions"] = [
            v
            for v in raw["wsl_versions"][:4]
            if isinstance(v, str) and re.fullmatch(r"[\d.]{1,32}", v)
        ]
    if isinstance(raw.get("docker_version"), str):
        clean["docker_version"] = _safe_text(raw["docker_version"])
    return clean
