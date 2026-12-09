"""Atomic configuration transaction with separate owner-protected credentials."""

import json
import os
import subprocess
import tempfile
import uuid
from dataclasses import replace
from pathlib import Path

from variko_katago_node.config import ConfigError, from_dict


def protect(path):
    if os.name == "nt":
        directory = path.is_dir()
        security_type = "DirectorySecurity" if directory else "FileSecurity"
        io_type = "Directory" if directory else "File"
        rule = (
            "($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow')"
            if directory
            else "($sid,'FullControl','Allow')"
        )
        # Apply a private DACL, even under a permissive parent directory. No secret in argv.
        script = (
            "$p=$args[0]; $acl=New-Object System.Security.AccessControl.FileSecurity; "
            "$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User; "
            "$acl.SetOwner($sid); $acl.SetAccessRuleProtection($true,$false); "
            "$rule=New-Object System.Security.AccessControl.FileSystemAccessRule"
            "($sid,'FullControl','Allow'); $acl.AddAccessRule($rule); "
            f"[System.IO.{io_type}]::SetAccessControl($p,$acl)"
        )
        # Persist only the modified owner/DACL. Set-Acl may request audit privileges
        # when reapplied to an already protected directory (SeSecurityPrivilege).
        # PowerShell -Command argument parsing differs from -File; pass the path via an env var.
        env = {**os.environ, "KATAGO_PROTECT_PATH": str(path.resolve())}
        script = script.replace("$p=$args[0]", "$p=$env:KATAGO_PROTECT_PATH")
        script = script.replace("FileSecurity", security_type).replace(
            "($sid,'FullControl','Allow')", rule
        )
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            timeout=10,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise ConfigError("credential_protection_failed")
    else:
        path.chmod(0o700 if path.is_dir() else 0o600)


def serialize(config, suffix):
    data = config.to_dict()
    if suffix == ".json":
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    if suffix != ".toml":
        raise ConfigError("configuration_extension_required")
    lines = ["schema_version = 1", ""]
    for section, values in data.items():
        if section == "schema_version":
            continue
        lines.append(f"[{section}]")
        for key, value in values.items():
            if value is None:
                continue  # TOML has no null scalar; omit optional declarations.
            # Our settings contain only scalar values and scalar lists; JSON string escaping
            # is compatible with TOML basic strings for validated configuration values.
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")
        lines.append("")
    return "\n".join(lines)


def _temporary(directory, content):
    with tempfile.NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as stream:
        path = Path(stream.name)
        try:
            stream.write(content.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
    return path


def save_config(config, path, *, confirmed, reconfigure=False, secret=None):
    if not confirmed:
        raise ConfigError("confirmation_required")
    config = from_dict(config.to_dict())
    path = Path(path).resolve()
    if path.exists() and not reconfigure:
        raise ConfigError("reconfigure_required")
    if secret is not None and (
        not secret or len(secret) > 4096 or any(ord(c) < 33 or ord(c) > 126 for c in secret)
    ):
        raise ConfigError("invalid_credential")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = backup = token = None
    committed = False
    try:
        if secret is not None:
            token = path.parent / ("credential-" + uuid.uuid4().hex + ".txt")
            # Create empty, protect first, then write. It is never world-readable with contents.
            token.touch(mode=0o600, exist_ok=False)
            protect(token)
            token.write_text(secret, encoding="utf-8")
            config = replace(config, connection={**config.connection, "token_file": str(token)})
        temporary = _temporary(path.parent, serialize(config, path.suffix))
        if path.exists():
            backup = _temporary(path.parent, path.read_text(encoding="utf-8"))
            os.replace(backup, path.with_suffix(path.suffix + ".bak"))
        os.replace(temporary, path)
        committed = True
        return config
    except OSError:
        raise ConfigError("configuration_write_failed") from None
    finally:
        for file in [temporary, backup]:
            if file is not None:
                file.unlink(missing_ok=True)
        if token is not None and not committed:
            token.unlink(missing_ok=True)
