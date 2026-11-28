"""Bounded, strict wire decoding, with one packaged JSON Schema owner."""

import json
import math
from importlib.resources import files

from jsonschema import Draft202012Validator

VERSION = "1.0.0"
MAX_MESSAGE_BYTES = 1_048_576
SCHEMA = json.loads(files(__package__).joinpath("schema.json").read_text(encoding="utf-8"))
CATALOGUE = json.loads(files(__package__).joinpath("engine-catalogue.json").read_text("utf-8"))
_validator = Draft202012Validator(SCHEMA)
_query_validator = Draft202012Validator(SCHEMA["$defs"]["query"])


class ProtocolError(ValueError):
    """Safe code only: never include untrusted payloads or credentials in errors."""


def envelope(kind, session, **data):
    return {"version": VERSION, "type": kind, "session": session, **data}


def validate_query(query):
    try:
        json.dumps(query, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise ProtocolError("invalid_query") from None
    if not _query_validator.is_valid(query):
        raise ProtocolError("invalid_query")
    turns = query.get("analyzeTurns", [len(query["moves"])])
    if any(turn > len(query["moves"]) for turn in turns):
        raise ProtocolError("invalid_turn")
    if "priorities" in query and (
        "analyzeTurns" not in query or len(query["priorities"]) != len(turns)
    ):
        raise ProtocolError("invalid_priorities")
    if "allowMoves" in query and "avoidMoves" in query:
        raise ProtocolError("conflicting_move_restrictions")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError("duplicate_key")
        result[key] = value
    return result


def _constant(_value):
    raise ProtocolError("non_finite_number")


def _float(value):
    number = float(value)
    if not math.isfinite(number):
        raise ProtocolError("non_finite_number")
    return number


def decode(raw):
    try:
        if len(raw.encode("utf-8") if isinstance(raw, str) else raw) > MAX_MESSAGE_BYTES:
            raise ProtocolError("message_too_large")
        message = json.loads(
            raw, object_pairs_hook=_unique, parse_constant=_constant, parse_float=_float
        )
        if not _validator.is_valid(message):
            raise ProtocolError("invalid_message")
        if message["type"] == "assign":
            validate_query(message["query"])
        return message
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError("invalid_json") from None


def encode(message):
    try:
        raw = json.dumps(message, separators=(",", ":"), allow_nan=False)
        decode(raw)
        return raw
    except (ValueError, TypeError, RecursionError) as exc:
        if isinstance(exc, ProtocolError):
            raise
        raise ProtocolError("invalid_json") from None
