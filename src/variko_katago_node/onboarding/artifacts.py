"""Explicit operator-initiated artifact fetch with atomic hash-verified promotion."""

import hashlib
import os
import socket
import ssl
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from variko_katago_node import __version__


class ArtifactError(ValueError):
    def __init__(self, code, *, reason=None, http_status=None):
        super().__init__(code)
        self.details = {}
        if reason:
            self.details["reason"] = reason
        if http_status is not None:
            self.details["http_status"] = http_status

    @property
    def remedy(self):
        if str(self) == "artifact_destination_conflict":
            return "Choose an empty destination or locate the pinned HumanSL file; keep the configured RL artifact."
        reason = self.details.get("reason")
        if reason == "http_error":
            return (
                f"Download source returned HTTP {self.details['http_status']}. "
                "Check source availability and proxy/firewall access, then rerun setup. "
                "Existing verified artifacts are reused."
            )
        remedies = {
            "tls_error": "Check the container clock and trusted CA/proxy certificates; keep TLS verification enabled, then rerun setup.",
            "dns_error": "Check DNS and network access inside the container, then rerun setup.",
            "timeout": "Download timed out. Check container network access and rerun setup.",
            "network_error": "Check container network/proxy access and rerun setup.",
            "io_error": "Check network access, local/runtime permissions and free disk space, then rerun setup.",
        }
        return remedies.get(reason, "Check the reported artifact/integrity error and rerun setup.")


def download(url, destination, expected_sha256, *, opener=urlopen, max_bytes=2_000_000_000):
    if urlsplit(url).scheme != "https":
        raise ArtifactError("https_required")
    if len(expected_sha256) != 64 or any(c not in "0123456789abcdef" for c in expected_sha256):
        raise ArtifactError("invalid_integrity_digest")
    destination = Path(destination)
    temporary = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        request = Request(url, headers={"User-Agent": f"variko-katago-node/{__version__}"})
        with opener(request, timeout=30) as source:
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
    except HTTPError as exc:
        raise ArtifactError("download_failed", reason="http_error", http_status=exc.code) from None
    except URLError as exc:
        if isinstance(exc.reason, ssl.SSLError):
            reason = "tls_error"
        elif isinstance(exc.reason, socket.gaierror):
            reason = "dns_error"
        elif isinstance(exc.reason, TimeoutError):
            reason = "timeout"
        else:
            reason = "network_error"
        raise ArtifactError("download_failed", reason=reason) from None
    except OSError as exc:
        reason = "tls_error" if isinstance(exc, ssl.SSLError) else "io_error"
        if isinstance(exc, TimeoutError):
            reason = "timeout"
        raise ArtifactError("download_failed", reason=reason) from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
