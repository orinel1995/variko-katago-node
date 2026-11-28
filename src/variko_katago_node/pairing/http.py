"""Bounded HTTPS JSON only: verified TLS, no redirects, browser cookies or raw errors."""

import asyncio
import json
import ssl
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from variko_katago_node.pairing.contract import MAX_BYTES, PairingError, validate


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        raise PairingError("redirect_forbidden")


class HTTPS:
    def __init__(self, context=None):
        self.context = context or ssl.create_default_context()

    async def __call__(self, method, url, token=None, data=None):
        return await asyncio.to_thread(self.request, method, url, token, data)

    def request(self, method, url, token=None, data=None):
        if not url.startswith("https://"):
            raise PairingError("https_required")
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if token:
            headers["Authorization"] = "Bearer " + token
        payload = json.dumps(data, allow_nan=False).encode() if data is not None else None
        try:
            opener = build_opener(NoRedirect(), HTTPSHandler(context=self.context))
            with opener.open(Request(url, payload, headers, method=method), timeout=5) as response:
                if response.headers.get_content_type() != "application/json":
                    raise PairingError("api_not_available")
                raw = response.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise PairingError("response_too_large")
                from variko_katago_node.protocol import _constant, _float, _unique

                return validate(
                    json.loads(
                        raw, object_pairs_hook=_unique, parse_constant=_constant, parse_float=_float
                    )
                )
        except HTTPError as exc:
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
            raise PairingError(codes.get(exc.code, "network_unavailable")) from None
        except (URLError, OSError, TimeoutError):
            raise PairingError("network_unavailable") from None
        except (ValueError, UnicodeError):
            raise PairingError("invalid_pairing_message") from None
