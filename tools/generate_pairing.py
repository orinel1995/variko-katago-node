"""Single owner of pairing 1.0.0 schema, synthetic fixtures and integrity pins."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def obj(props, required=None):
    return {
        "type": "object",
        "properties": props,
        "required": list(props if required is None else required),
        "additionalProperties": False,
    }


def artifacts():
    ident = {"type": "string", "pattern": "^[a-zA-Z0-9_-]{1,128}$"}
    uuid = {"type": "string", "pattern": "^[a-f0-9]{32}$"}
    digest = {"type": "string", "pattern": "^[a-f0-9]{64}$"}
    secret = {"type": "string", "pattern": "^[a-zA-Z0-9_-]{32,256}$"}
    url = {"type": "string", "minLength": 8, "maxLength": 2048}
    epoch = {"type": "number", "exclusiveMinimum": 0, "maximum": 4102444800}
    ssh = obj(
        {
            "transport": {"const": "ssh"},
            "host": {"type": "string", "pattern": "^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$"},
            "port": {"type": "integer", "minimum": 1, "maximum": 65535},
            "user": ident,
            "remote_port": {"type": "integer", "minimum": 1, "maximum": 65535},
            "host_key": {"type": "string", "pattern": "^ssh-ed25519 [A-Za-z0-9+/=]{40,100}$"},
        }
    )
    connection = {"oneOf": [obj({"transport": {"const": "direct"}, "endpoint": url}), ssh]}
    proof = obj(
        {
            "state": {"enum": ["pending", "verified", "failed"]},
            "request_id": ident,
            "attempt_id": ident,
            "session": ident,
            "evidence_id": ident,
        },
        ["state"],
    )
    definitions = {
        "create": obj(
            {
                "request_id": uuid,
                "device_id": uuid,
                "poll_secret_sha256": digest,
                "ssh_public_key": {
                    "type": "string",
                    "pattern": "^ssh-ed25519 [A-Za-z0-9+/=]{40,100}$",
                },
            },
            ["request_id", "device_id", "poll_secret_sha256"],
        ),
        "request": obj(
            {
                "request_id": uuid,
                "state": {
                    "enum": ["pending", "approved", "denied", "expired", "cancelled", "slow_down"]
                },
                "expires_at": epoch,
                "interval": {"type": "number", "minimum": 0.05, "maximum": 30},
                "confirmation_url": url,
                "code": {"type": "string", "pattern": "^[A-Z0-9-]{6,32}$"},
            }
        ),
        "result": obj(
            {
                "request_id": uuid,
                "binding_id": ident,
                "connection": connection,
                "compute_token": secret,
                "binding_token": secret,
                "created_at": epoch,
                "verification": proof,
            }
        ),
        "binding_state": obj(
            {"binding_id": ident, "state": {"enum": ["active", "revoked"]}, "verification": proof}
        ),
        "ack": obj({"request_id": uuid}),
        "revoke": obj({"binding_id": ident}),
        "error": obj(
            {
                "code": {
                    "enum": [
                        "not_found",
                        "not_supported",
                        "invalid_request",
                        "unauthorized",
                        "expired",
                        "denied",
                        "cancelled",
                        "slow_down",
                        "temporary_unavailable",
                        "conflict",
                    ]
                }
            }
        ),
    }
    choices = []
    for kind, definition in definitions.items():
        choices.append(
            obj(
                {
                    "version": {"const": "1.0.0"},
                    "kind": {"const": kind},
                    **definition["properties"],
                },
                ["version", "kind", *definition["required"]],
            )
        )
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:variko-katago-node:pairing:1.0.0",
        "oneOf": choices,
    }
    rid = "a" * 32
    request = {
        "request_id": rid,
        "state": "pending",
        "expires_at": 2_000_000_000,
        "interval": 2,
        "confirmation_url": "https://site.example.test/confirm/EXAMPLE1",
        "code": "EXAMPLE1",
    }
    samples = {
        "create": {"request_id": rid, "device_id": "b" * 32, "poll_secret_sha256": "c" * 64},
        "request": request,
        "result": {
            "request_id": rid,
            "binding_id": "binding_synthetic",
            "connection": {"transport": "direct", "endpoint": "wss://site.example.test/node"},
            "compute_token": "synthetic_compute_" + "x" * 32,
            "binding_token": "synthetic_binding_" + "y" * 32,
            "created_at": 1_800_000_000,
            "verification": {"state": "pending"},
        },
        "binding_state": {
            "binding_id": "binding_synthetic",
            "state": "active",
            "verification": {
                "state": "verified",
                "request_id": "check",
                "attempt_id": "check",
                "session": "synthetic-session",
                "evidence_id": "receipt",
            },
        },
        "ack": {"request_id": rid},
        "revoke": {"binding_id": "binding_synthetic"},
        "error": {"code": "unauthorized"},
    }
    files = {"schema.json": schema}
    for name, value in samples.items():
        files["fixtures/" + name + ".json"] = {"version": "1.0.0", "kind": name, **value}
    for state in ["approved", "denied", "expired", "cancelled", "slow_down"]:
        files["fixtures/request-" + state + ".json"] = {
            "version": "1.0.0",
            "kind": "request",
            **request,
            "state": state,
        }
    files["fixtures/result-ssh.json"] = {
        "version": "1.0.0",
        "kind": "result",
        **samples["result"],
        "connection": {
            "transport": "ssh",
            "host": "ssh.example.test",
            "port": 22,
            "user": "node",
            "remote_port": 8765,
            "host_key": "ssh-ed25519 " + "A" * 60,
        },
    }
    blobs = {
        name: (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
        for name, value in files.items()
    }
    blobs["pins.json"] = (
        json.dumps(
            {
                "version": "1.0.0",
                "sha256": {name: hashlib.sha256(b).hexdigest() for name, b in blobs.items()},
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    ).encode()
    return blobs


def main():
    for directory in [ROOT / "protocol/pairing/v1", ROOT / "src/variko_katago_node/pairing/data"]:
        for name, content in artifacts().items():
            path = directory / name
            if "--check" in sys.argv:
                if not path.exists() or path.read_bytes() != content:
                    raise SystemExit("Pairing contract drift: " + str(path.relative_to(ROOT)))
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)


if __name__ == "__main__":
    main()
