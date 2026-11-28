"""Explicit operator-initiated artifact fetch with atomic hash-verified promotion."""

import hashlib
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import urlopen


class ArtifactError(ValueError):
    pass


def download(url, destination, expected_sha256, *, opener=urlopen, max_bytes=2_000_000_000):
    if urlsplit(url).scheme != "https":
        raise ArtifactError("https_required")
    if len(expected_sha256) != 64 or any(c not in "0123456789abcdef" for c in expected_sha256):
        raise ArtifactError("invalid_integrity_digest")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with opener(url, timeout=10) as source:
            final_url = source.geturl() if hasattr(source, "geturl") else url
            if urlsplit(final_url).scheme != "https":
                raise ArtifactError("https_required")
            with tempfile.NamedTemporaryFile(
                dir=destination.parent, suffix=".part", delete=False
            ) as out:
                temporary = Path(out.name)
                digest, total = hashlib.sha256(), 0
                while chunk := source.read(1024 * 1024):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ArtifactError("artifact_too_large")
                    digest.update(chunk)
                    out.write(chunk)
                out.flush()
                os.fsync(out.fileno())
        if digest.hexdigest() != expected_sha256:
            raise ArtifactError("artifact_integrity_failed")
        os.replace(temporary, destination)
        return {
            "status": "verified",
            "sha256": expected_sha256,
            "bytes": total,
            "redistribution": "operator-local-only",
        }
    except OSError:
        raise ArtifactError("download_failed") from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
