"""Value-only loaded model identity, independent of transport and application identity."""

import gzip
import hashlib
import json
import re
import zlib
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from variko_katago_node.protocol import CATALOGUE

_human = json.loads(
    files("variko_katago_node.onboarding").joinpath("catalogue.json").read_text("utf-8")
)["human_model"]
PROFILE_MODELS = {_human["sha256"]: _human["id"]}


class BundleError(ValueError):
    """Closed technical codes; no raw introspection or local file names."""


@dataclass(frozen=True)
class Model:
    role: str
    sha256: str
    internal_name: str


@dataclass(frozen=True)
class Bundle:
    models: tuple[Model, ...]
    profiles: tuple[str, ...]

    @property
    def id(self):
        roles = {model.role: model.sha256 for model in self.models}
        return hashlib.sha256(
            json.dumps(roles, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()

    def manifest(self):
        from dataclasses import asdict

        return {
            "manifest_version": 1,
            "bundle_id": self.id,
            "engine_version": "1.16.5",
            "models": [asdict(model) for model in self.models],
            "human_profiles": list(self.profiles),
        }


def header_name(path):
    try:
        with Path(path).open("rb") as raw:
            compressed = raw.read(2) == b"\x1f\x8b"
        with gzip.open(path, "rb") if compressed else Path(path).open("rb") as stream:
            value = stream.readline(130).decode("ascii").strip()
        if not re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", value):
            raise ValueError
        return value
    except (OSError, EOFError, ValueError, UnicodeError, zlib.error):
        raise BundleError("invalid_model_header") from None


def inspect_bundle(config, records):
    """Files were hash-verified before launch; correlate exact roles, paths and headers."""
    expected = [("rl", config.engine.model, config.engine.model_sha256)]
    if config.engine.human_model:
        expected.append(("human", config.engine.human_model, config.engine.human_model_sha256))
    if not isinstance(records, list) or len(records) != len(expected):
        raise BundleError("model_role_mismatch")
    models = []
    for (role, path, digest), record in zip(expected, records, strict=True):
        name = header_name(path)
        if role == "human" and PROFILE_MODELS.get(digest) != name:
            raise BundleError("unsupported_human_artifact")
        if (
            not isinstance(record, dict)
            or record.get("usesHumanSLProfile") is not (role == "human")
            or record.get("internalName") != name
            or not isinstance(record.get("name"), str)
            or Path(record["name"]).resolve() != Path(path).resolve()
        ):
            raise BundleError("model_identity_mismatch")
        models.append(Model(role, digest, name))
    return Bundle(tuple(models), tuple(CATALOGUE["human_profiles"]) if len(models) == 2 else ())


def safe_models(records):
    """Projection for legacy engine metadata; never publish raw query_models.name."""
    result = []
    for row in records:
        name = row.get("internalName") if isinstance(row, dict) else None
        if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", name):
            safe = {
                "name": name,
                "internalName": name,
                "usesHumanSLProfile": row.get("usesHumanSLProfile") is True,
            }
            for key in ["version", "maxBatchSize"]:
                if type(row.get(key)) is int and 0 < row[key] <= 1_000_000:
                    safe[key] = row[key]
            if row.get("usingFP16") in ("auto", "true", "false"):
                safe["usingFP16"] = row["usingFP16"]
            result.append(safe)
    return result
