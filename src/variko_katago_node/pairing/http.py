"""Bounded HTTPS JSON; explicit numeric-loopback HTTP development exception."""

import asyncio
import json
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from variko_katago_node.pairing.contract import MAX_BYTES, PairingError, origin, validate
from variko_katago_node.protocol import _constant, _float, _unique


def http_error(error):
    details = {"http_status": error.code}
    reason = None
    try:
        with error:
            if error.headers and error.headers.get_content_type() == "application/json":
                raw = error.read(MAX_BYTES + 1)
                if len(raw) <= MAX_BYTES:
                    data = json.loads(
                        raw, object_pairs_hook=_unique, parse_constant=_constant, parse_float=_float
                    )
                    if isinstance(data, dict):
                        value = data.get("error_code", data.get("code"))
                        if isinstance(value, str) and value in {
                            "pairing_unavailable",
                            "https_required",
                        }:
                            reason = value
                            details["server_error_code"] = reason
    except (ValueError, UnicodeError, OSError):
        pass  # Error pages and arbitrary server text are never diagnostics.
    codes = {
        401: "unauthorized",
        403: "unauthorized",
        404: "api_not_available",
        405: "api_not_available",
        409: "conflict",
        410: "expired",
        429: "slow_down",
        501: "api_not_available",
    }
    code = codes.get(error.code, "network_unavailable")
    if error.code == 403:
        code = {"pairing_unavailable": "api_not_available", "https_required": "https_required"}.get(
            reason, code
        )
    remedy = None
    if code == "api_not_available":
        remedy = (
            "The site's pairing API is unavailable. Ask the site operator to check pairing and "
            "provisioning availability, then retry or resume enrollment. Keep the local configuration."
        )
    elif code == "https_required":
        remedy = (
            "Use HTTPS. If the site address already uses HTTPS, ask its operator to check "
            "reverse-proxy HTTPS recognition. Keep the local configuration."
        )
    return PairingError(code, details=details, remedy=remedy)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        raise PairingError("redirect_forbidden")


class HTTPS:
    def __init__(self, context=None, *, dev_local=False):
        self.context = context or ssl.create_default_context()
        self.dev_local = dev_local

    async def __call__(self, method, url, token=None, data=None):
        return await asyncio.to_thread(self.request, method, url, token, data)

    def request(self, method, url, token=None, data=None):
        try:
            parts = urlsplit(url)
            origin(f"{parts.scheme}://{parts.netloc}", dev_local=self.dev_local)
            if parts.query or parts.fragment:
                raise ValueError
        except (ValueError, PairingError):
            raise PairingError("https_required") from None
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        payload = json.dumps(data, allow_nan=False).encode() if data is not None else None
        try:
            handlers = [NoRedirect(), HTTPSHandler(context=self.context)]
            if url.startswith("http:"):
                handlers.append(ProxyHandler({}))  # Never send local credentials to an env proxy.
            opener = build_opener(*handlers)
            with opener.open(Request(url, payload, headers, method=method), timeout=5) as response:
                if response.headers.get_content_type() != "application/json":
                    raise PairingError("api_not_available")
                raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise PairingError("response_too_large")
                return validate(
                    json.loads(
                        raw, object_pairs_hook=_unique, parse_constant=_constant, parse_float=_float
                    )
                )
        except HTTPError as exc:
            raise http_error(exc) from None
        except (URLError, OSError, TimeoutError):
            raise PairingError("network_unavailable") from None
        except PairingError:
            raise
        except (ValueError, UnicodeError):
            raise PairingError("invalid_pairing_message") from None
