"""Pinned first-install artifacts only. General model pool/update is a separate feature."""

import hashlib
import json
import os
import platform
import stat
import tempfile
import zipfile
from importlib.resources import files
from pathlib import Path, PurePosixPath

from variko_katago_node.config import EngineConfig
from variko_katago_node.onboarding.artifacts import ArtifactError, download
from variko_katago_node.pairing.contract import PairingError


def extract_safe(archive, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        members = source.infolist()
        if len(members) > 1000 or sum(m.file_size for m in members) > 512_000_000:
            raise PairingError("unsafe_engine_archive")
        for member in members:
            name = member.filename.replace("\\", "/")
            if (
                PurePosixPath(name).is_absolute()
                or ".." in PurePosixPath(name).parts
                or ":" in name
                or stat.S_ISLNK(member.external_attr >> 16)
            ):
                raise PairingError("unsafe_engine_archive")
        source.extractall(destination)


def engine_config_text(backend, threads=1, batch=8, concurrent=2):
    return (
        f"numAnalysisThreads = {concurrent}\nnumSearchThreadsPerAnalysisThread = {threads}\n"
        f"nnMaxBatchSize = {batch}\nnnCacheSizePowerOfTwo = 16\nnnMutexPoolSizePowerOfTwo = 12\n"
        "maxVisits = 100\nreportAnalysisWinratesAs = BLACK\nlogToStderr = true\n"
        "logSearchInfo = false\nlogAllRequests = false\nlogAllResponses = false\n"
    )


class Baseline:
    def __init__(self, directory, *, catalogue=None, fetch=download, tell=lambda _message: None):
        self.directory = Path(directory).resolve()
        self.catalogue = catalogue or json.loads(
            files("variko_katago_node.onboarding").joinpath("catalogue.json").read_text("utf-8")
        )
        self.fetch = fetch
        self.tell = tell

    def _download(self, artifact, url, destination, digest):
        self.tell({"stage": "installing_baseline", "artifact": artifact, "status": "downloading"})
        try:
            return self.fetch(url, destination, digest)
        except ArtifactError as exc:
            exc.details["artifact"] = artifact
            raise

    def install(self, *, platform_key=None, backend="cpu"):
        platform_key = platform_key or (platform.system().lower() + "-" + backend)
        if platform.machine().lower() not in {"amd64", "x86_64"}:
            raise PairingError("unsupported_runtime_architecture")
        if platform_key not in self.catalogue["assets"]:
            raise PairingError("unsupported_runtime_platform")
        asset = self.catalogue["assets"][platform_key]
        backend = "cuda" if platform_key.endswith("cuda") else "cpu"
        self.directory.mkdir(parents=True, exist_ok=True)
        target = self.directory / ("engine-" + platform_key + "-" + asset["sha256"][:16])
        record = target / "installed.json"
        executable = target / asset["executable"]
        valid = False
        if executable.is_file() and record.is_file():
            valid = (
                json.loads(record.read_text())["executable_sha256"]
                == hashlib.sha256(executable.read_bytes()).hexdigest()
            )
        if not valid:
            if target.exists():
                raise PairingError("installed_baseline_integrity_failed")
            with tempfile.TemporaryDirectory(dir=self.directory, prefix="install-") as temporary:
                temporary = Path(temporary)
                archive = temporary / "engine.zip"
                self._download("engine", asset["url"], archive, asset["sha256"])
                expanded = temporary / "expanded"
                extract_safe(archive, expanded)
                source = expanded / asset["executable"]
                if not source.is_file():
                    raise PairingError("engine_archive_missing_executable")
                if os.name != "nt":
                    source.chmod(0o700)
                (expanded / "installed.json").write_text(
                    json.dumps(
                        {
                            "executable_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                            "archive_sha256": asset["sha256"],
                        }
                    )
                )
                os.replace(expanded, target)
        model = self.catalogue["model"]
        model_path = self.directory / (model["sha256"] + ".bin.gz")
        if (
            not model_path.is_file()
            or hashlib.sha256(model_path.read_bytes()).hexdigest() != model["sha256"]
        ):
            self._download("model", model["url"], model_path, model["sha256"])
        cfg = self.directory / ("baseline-" + backend + ".cfg")
        if not cfg.exists():
            cfg.write_text(engine_config_text(backend), encoding="utf-8")
        return EngineConfig(
            str(executable), str(cfg), str(model_path), model["sha256"], backend=backend
        )
