import json
from importlib.resources import files
from urllib.parse import urlsplit

from jsonschema import Draft202012Validator

VERSION = "1.0.0"
MAX_BYTES = 65536


class PairingError(ValueError):
    def __init__(self, code, stage="pairing"):
        super().__init__(code)
        self.code, self.stage = code, stage


def origin(site):
    try:
        p = urlsplit(site)
        if (
            p.scheme != "https"
            or not p.hostname
            or p.username
            or p.password
            or p.query
            or p.fragment
            or p.path not in ("", "/")
            or not 1 <= (p.port or 443) <= 65535
        ):
            raise ValueError
        return f"https://{p.netloc.lower()}"
    except ValueError:
        raise PairingError("invalid_https_site") from None


def validate(message, kind=None):
    from variko_katago_node.protocol import _constant, _float, _unique

    try:
        raw = json.dumps(message, allow_nan=False)
        if len(raw.encode()) > MAX_BYTES:
            raise ValueError
        clean = json.loads(
            raw, object_pairs_hook=_unique, parse_constant=_constant, parse_float=_float
        )
        schema = json.loads(
            files("variko_katago_node.pairing").joinpath("data/schema.json").read_text("utf-8")
        )
        if not Draft202012Validator(schema).is_valid(clean) or kind and clean["kind"] != kind:
            raise ValueError
        if clean["kind"] == "binding_state" and clean["verification"]["state"] == "verified":
            if set(clean["verification"]) != {
                "state",
                "request_id",
                "attempt_id",
                "session",
                "evidence_id",
            }:
                raise ValueError
        return clean
    except (ValueError, TypeError, RecursionError):
        raise PairingError("invalid_pairing_message") from None


def message(kind, **data):
    return validate({"version": VERSION, "kind": kind, **data})
