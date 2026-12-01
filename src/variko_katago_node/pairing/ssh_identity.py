"""Validate the existing device identity; repairs and rotation remain operator actions."""

import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

from variko_katago_node.onboarding.storage import protect
from variko_katago_node.pairing.contract import PairingError


def _permissions(path):
    if os.name != "nt":
        info = path.stat()
        return info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) & 0o077 == 0
    script = (
        "$ErrorActionPreference='Stop'; $p=$env:KATAGO_IDENTITY_PATH; "
        "$acl=Get-Acl -LiteralPath $p; "
        "$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value; "
        "$owner=([System.Security.Principal.NTAccount]$acl.Owner).Translate([System.Security.Principal.SecurityIdentifier]).Value; "
        "$safe=($owner -eq $sid); foreach($rule in $acl.Access) { "
        "$who=$rule.IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value; "
        "if($rule.AccessControlType -eq 'Allow' -and $who -notin @($sid,'S-1-5-18','S-1-5-32-544')) {$safe=$false} }; "
        "if($safe){exit 0}else{exit 1}"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, "KATAGO_IDENTITY_PATH": str(path.resolve())},
        capture_output=True,
        timeout=10,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return result.returncode == 0


def validate_key(path):
    path = Path(path)
    try:
        if path.is_symlink() or path.with_suffix(".pub").is_symlink() or not path.is_file():
            raise PairingError("ssh_identity_unusable")
        if not _permissions(path):
            raise PairingError("ssh_identity_permissions")
        tool = shutil.which("ssh-keygen")
        if not tool:
            raise PairingError("ssh_client_missing")
        result = subprocess.run(
            [tool, "-y", "-P", "", "-f", str(path)],
            input=b"",
            capture_output=True,
            timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise PairingError("ssh_identity_unusable")
        derived = " ".join(result.stdout.decode("ascii").split()[:2])
        public = " ".join(path.with_suffix(".pub").read_text(encoding="ascii").split()[:2])
        if not re.fullmatch(r"ssh-ed25519 [A-Za-z0-9+/=]{40,100}", derived):
            raise PairingError("ssh_identity_unusable")
        if derived != public:
            raise PairingError("ssh_identity_mismatch")
        return path, public
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise PairingError("ssh_identity_unusable") from None


def ensure_key(directory):
    directory = Path(directory)
    path = directory / "device_ed25519"
    if path.exists() or path.with_suffix(".pub").exists():
        return validate_key(path)
    tool = shutil.which("ssh-keygen")
    if not tool:
        raise PairingError("ssh_client_missing")
    directory.mkdir(parents=True, exist_ok=True)
    protect(directory)
    try:
        result = subprocess.run(
            [tool, "-q", "-t", "ed25519", "-N", "", "-C", "node-device", "-f", str(path)],
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            raise PairingError("ssh_identity_unusable")
        protect(path)
        return validate_key(path)
    except (OSError, subprocess.SubprocessError):
        raise PairingError("ssh_identity_unusable") from None
