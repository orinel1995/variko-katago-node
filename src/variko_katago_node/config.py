"""Single validated settings owner for run, setup, doctor and real checks."""

import hashlib
import json
import math
import os
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlsplit

from variko_katago_node.resources import Policy

BLACK_REPORTING_ARGS = ("-override-config", "reportAnalysisWinratesAs=BLACK")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class EngineConfig:
    executable: str
    config: str
    model: str
    model_sha256: str
    backend: str = "cpu"
    human_model: str = ""
    human_model_sha256: str = ""
    declared_positions_per_second: float | None = None

    def command(self):
        result = [self.executable]
        try:
            with Path(self.executable).open("rb") as source:
                header = source.read(11)
        except OSError:
            header = b""
        if header.startswith(b"\x7fELF") and header[8:11] == b"AI\x02":
            # Some upstream Linux assets are type-2 AppImages. This runtime flag
            # launches their contents without FUSE or extra container privileges.
            result.append("--appimage-extract-and-run")
        result += [
            "analysis",
            "-config",
            self.config,
            "-model",
            self.model,
            "-quit-without-waiting",
        ]
        if self.human_model:
            result += ["-human-model", self.human_model]
        result.extend(BLACK_REPORTING_ARGS)
        return result


@dataclass(frozen=True)
class Config:
    node_id: str
    policy: Policy
    engine: EngineConfig | None
    connection: dict
    ssh: dict

    def to_dict(self):
        return {
            "schema_version": 1,
            "node": {"id": self.node_id},
            "resources": asdict(self.policy),
            "connection": self.connection,
            **({"engine": asdict(self.engine)} if self.engine else {}),
            **({"ssh": self.ssh} if self.ssh else {}),
        }


def _keys(value, allowed):
    if not isinstance(value, dict) or set(value) - set(allowed):
        raise ConfigError("unknown_configuration_field")


def validate_endpoint(endpoint):
    parts = urlsplit(endpoint)
    if (
        parts.scheme not in {"ws", "wss"}
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ConfigError("invalid_endpoint")
    if parts.scheme == "ws" and parts.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ConfigError("insecure_endpoint")


def from_dict(data):
    _keys(data, ["schema_version", "node", "resources", "engine", "connection", "ssh"])
    if type(data.get("schema_version", 1)) is not int or data.get("schema_version", 1) != 1:
        raise ConfigError("unsupported_config_version")
    node = data.get("node", {})
    _keys(node, ["id"])
    node_id = node.get("id", "local-node")
    if (
        not isinstance(node_id, str)
        or not 1 <= len(node_id) <= 128
        or not all(33 <= ord(c) <= 126 for c in node_id)
    ):
        raise ConfigError("invalid_node_identity")
    _keys(data.get("resources", {}), Policy.__dataclass_fields__)
    resources = dict(data.get("resources", {}))
    try:
        for field in ["overrides", "disabled_fields"]:
            if field in resources:
                if not isinstance(resources[field], (list, tuple)):
                    raise ConfigError("invalid_local_limits")
                resources[field] = tuple(resources[field])
        policy = Policy(**resources)
    except (ValueError, TypeError):
        raise ConfigError("invalid_local_limits") from None
    engine = None
    if "engine" in data:
        _keys(data["engine"], EngineConfig.__dataclass_fields__)
        try:
            engine = EngineConfig(**data["engine"])
            speed = engine.declared_positions_per_second
            if speed is not None:
                try:
                    valid_speed = type(speed) in (int, float) and speed > 0 and math.isfinite(speed)
                except OverflowError:
                    valid_speed = False
                if not valid_speed:
                    raise ConfigError("invalid_declared_positions_per_second")
            if engine.backend not in {"cpu", "cuda"}:
                raise ConfigError("unsupported_backend")
            for path in [engine.executable, engine.config, engine.model, engine.human_model]:
                if path and (not isinstance(path, str) or not Path(path).is_absolute()):
                    raise ConfigError("absolute_engine_paths_required")
            for digest in [engine.model_sha256, engine.human_model_sha256]:
                if digest and (
                    len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
                ):
                    raise ConfigError("invalid_model_digest")
            if not engine.model_sha256 or bool(engine.human_model) != bool(
                engine.human_model_sha256
            ):
                raise ConfigError("model_digest_required")
        except TypeError:
            raise ConfigError("invalid_engine_configuration") from None
    if policy.human_model and (engine is None or not engine.human_model):
        raise ConfigError("human_model_not_configured")
    _keys(data.get("connection", {}), ["mode", "endpoint", "token_file", "dev_local"])
    connection = {"mode": "local", **data.get("connection", {})}
    if "dev_local" in connection and type(connection["dev_local"]) is not bool:
        raise ConfigError("invalid_dev_local")
    if connection["mode"] not in {"local", "coordinator", "bindings"}:
        raise ConfigError("invalid_connection_mode")
    if connection["mode"] == "coordinator":
        if "endpoint" not in connection:
            raise ConfigError("coordinator_endpoint_required")
        validate_endpoint(connection["endpoint"])
    if "token_file" in connection and not Path(connection["token_file"]).is_absolute():
        raise ConfigError("absolute_credential_path_required")
    _keys(
        data.get("ssh", {}),
        ["host", "user", "port", "identity_file", "known_hosts", "local_port", "remote_port"],
    )
    ssh = dict(data.get("ssh", {}))
    for field in ["host", "user"]:
        if field in ssh and (
            not isinstance(ssh[field], str)
            or not ssh[field]
            or any(
                c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_"
                for c in ssh[field]
            )
        ):
            raise ConfigError("invalid_ssh_identity")
    for field in ["port", "local_port", "remote_port"]:
        if field in ssh and (type(ssh[field]) is not int or not 1 <= ssh[field] <= 65535):
            raise ConfigError("invalid_ssh_port")
    return Config(node_id, policy, engine, connection, ssh)


def load_config(path):
    try:
        with Path(path).open("rb") as stream:
            # JSON is a supported noninteractive input and a valid atomic saved representation.
            data = json.load(stream) if Path(path).suffix == ".json" else tomllib.load(stream)
        return from_dict(data)
    except (OSError, ValueError, TypeError) as exc:
        if isinstance(exc, ConfigError):
            raise
        raise ConfigError("configuration_unavailable") from None


def verify_engine_files(config):
    if config.engine is None:
        raise ConfigError("engine_not_configured")
    engine = config.engine
    for name in [engine.executable, engine.config, engine.model, engine.human_model]:
        if name and not Path(name).is_file():
            raise ConfigError("engine_artifact_missing")
    for path, expected in [
        (engine.model, engine.model_sha256),
        (engine.human_model, engine.human_model_sha256),
    ]:
        if not path:
            continue
        with Path(path).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != expected:
            raise ConfigError("model_integrity_failed")


def credential(config):
    try:
        path = config.connection.get("token_file")
        if not path:
            raise ConfigError("credential_required")
        value = Path(path).read_text(encoding="utf-8").strip()
        if not value or len(value) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in value):
            raise ConfigError("invalid_credential")
        if os.name != "nt" and Path(path).stat().st_mode & 0o077:
            raise ConfigError("credential_permissions")
        return value
    except OSError:
        raise ConfigError("credential_unavailable") from None
