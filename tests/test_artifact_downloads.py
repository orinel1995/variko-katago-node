import hashlib
import io
import json
import socket
import ssl
from urllib.error import HTTPError, URLError

import pytest

from variko_katago_node.onboarding.artifacts import ArtifactError, download


def test_download_identifies_node_to_public_model_server(tmp_path):
    requests = []

    def server(request, *, timeout):
        requests.append((request, timeout))
        agent = request.get_header("User-agent", "") if hasattr(request, "get_header") else ""
        if not agent.startswith("variko-katago-node/"):
            raise HTTPError("https://example.test/model", 403, "blocked generic client", {}, None)
        return io.BytesIO(b"model")

    target = tmp_path / "model.bin.gz"
    result = download(
        "https://example.test/model", target, hashlib.sha256(b"model").hexdigest(), opener=server
    )
    assert result["status"] == "verified"
    assert target.read_bytes() == b"model"
    assert requests[0][0].full_url == "https://example.test/model"


@pytest.mark.parametrize(
    "failure,reason,status",
    [
        (
            HTTPError("https://example.test/private?token=secret", 403, "secret", {}, None),
            "http_error",
            403,
        ),
        (URLError(ssl.SSLCertVerificationError("secret")), "tls_error", None),
        (URLError(socket.gaierror("secret")), "dns_error", None),
        (TimeoutError("secret"), "timeout", None),
    ],
)
def test_download_failure_is_actionable_and_does_not_expose_url(tmp_path, failure, reason, status):
    target = tmp_path / "model"
    target.write_bytes(b"working-model")

    def server(*_args, **_kwargs):
        raise failure

    with pytest.raises(ArtifactError) as caught:
        download("https://example.test/model", target, "a" * 64, opener=server)
    error = caught.value
    assert str(error) == "download_failed"
    assert error.details["reason"] == reason
    if status:
        assert error.details["http_status"] == status
    assert "secret" not in json.dumps(error.details)
    assert target.read_bytes() == b"working-model"
    assert not list(tmp_path.glob("*.part"))
