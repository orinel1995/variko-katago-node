"""Inspect built source/wheel boundaries and emit hashes without artifact contents."""

import hashlib
import tarfile
import zipfile
from pathlib import Path

FORBIDDEN = {".git", ".venv", ".cache", "local", "secrets", "models", "downloads", "__pycache__"}


def main():
    artifacts = sorted(Path("dist").glob("*"))
    if not artifacts:
        raise SystemExit("No built artifacts to review")
    for path in artifacts:
        if path.suffix == ".whl":
            with zipfile.ZipFile(path) as archive:
                names = archive.namelist()
                if not any(name.endswith("protocol/fixtures/assign.json") for name in names):
                    raise SystemExit("Missing packaged protocol corpus")
        elif path.name.endswith(".tar.gz"):
            with tarfile.open(path) as archive:
                names = archive.getnames()
                if not any(name.endswith("/setup.cmd") for name in names):
                    raise SystemExit("Missing host bootstrap")
        else:
            raise SystemExit("Unexpected artifact type")
        for name in names:
            parts = Path(name).parts
            if (
                set(parts) & FORBIDDEN
                or name.endswith((".pyc", ".bin", ".bin.gz", ".log"))
                or any(p.startswith("credential-") or p.startswith(".env") for p in parts)
            ):
                raise SystemExit("Forbidden artifact path")
        print(
            f"{path.name}: {len(names)} entries, sha256={hashlib.sha256(path.read_bytes()).hexdigest()}"
        )


if __name__ == "__main__":
    main()
