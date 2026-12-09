"""Generate distributable contract copies; --check detects source/package drift."""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HUMAN_PROFILES = [f"rank_{rank}k" for rank in range(20, 0, -1)] + [
    f"rank_{rank}d" for rank in range(1, 10)
]


def obj(properties, required=()):
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


def array(items, maximum=4096):
    return {"type": "array", "items": items, "maxItems": maximum}


def build():
    ident = {"type": "string", "minLength": 1, "maxLength": 128, "pattern": r"^[!-~]+$"}
    string = {"type": "string", "maxLength": 4096}
    number = {"type": "number"}
    positive = {"type": "number", "exclusiveMinimum": 0, "maximum": 3600}
    integer = {"type": "integer", "minimum": 1, "maximum": 2_000_000_000}
    boolean = {"type": "boolean"}
    player = {"enum": ["B", "W"]}
    point = {
        "type": "string",
        "minLength": 1,
        "maxLength": 16,
        "pattern": r"^(pass|[A-HJ-Z][A-HJ-Z]?[1-9][0-9]?|\([0-9]+,[0-9]+\))$",
    }
    move = {
        "type": "array",
        "prefixItems": [player, point],
        "items": False,
        "minItems": 2,
        "maxItems": 2,
    }
    restrict = array(
        obj(
            {"player": player, "moves": array(point), "untilDepth": integer},
            ["player", "moves", "untilDepth"],
        )
    )
    overrides = {
        k: number
        for k in [
            "cpuctExploration",
            "winLossUtilityFactor",
            "staticScoreUtilityFactor",
            "dynamicScoreUtilityFactor",
            "playoutDoublingAdvantage",
            "wideRootNoise",
            "humanSLRootExploreProbWeightless",
            "humanSLRootExploreProbWeightful",
            "humanSLPlaExploreProbWeightless",
            "humanSLPlaExploreProbWeightful",
            "humanSLOppExploreProbWeightless",
            "humanSLOppExploreProbWeightful",
            "humanSLCpuctPermanent",
            "humanSLCpuctExploration",
            "subtreeValueBiasFactor",
        ]
    }
    overrides.update(
        {
            k: boolean
            for k in [
                "ignorePreRootHistory",
                "antiMirror",
                "useUncertainty",
                "useNoisePruning",
                "conservativePass",
            ]
        }
    )
    overrides.update(
        humanSLProfile=string,
        rootNumSymmetriesToSample={"type": "integer", "minimum": 1, "maximum": 8},
    )
    query = {
        "moves": array(move),
        "initialStones": array(move, 361),
        "initialPlayer": player,
        "rules": {"oneOf": [string, {"type": "object", "maxProperties": 32}]},
        "komi": {"type": "number", "minimum": -150, "maximum": 150, "multipleOf": 0.5},
        "whiteHandicapBonus": {"enum": ["0", "N", "N-1", 0]},
        "boardXSize": {"type": "integer", "minimum": 2, "maximum": 19},
        "boardYSize": {"type": "integer", "minimum": 2, "maximum": 19},
        "analyzeTurns": {
            **array({"type": "integer", "minimum": 0}, 64),
            "minItems": 1,
            "uniqueItems": True,
        },
        "rootPolicyTemperature": {"type": "number", "exclusiveMinimum": 0},
        "rootFpuReductionMax": {"type": "number", "minimum": 0},
        "analysisPVLen": {"type": "integer", "minimum": 0, "maximum": 1000},
        "reportDuringSearchEvery": {"type": "number", "minimum": 0.05, "maximum": 3600},
        "avoidMoves": restrict,
        "allowMoves": {**restrict, "maxItems": 1},
        "overrideSettings": obj(overrides),
        "priority": {"type": "integer"},
        "priorities": array({"type": "integer"}, 64),
    }
    for key in [
        "includeOwnership",
        "includeOwnershipStdev",
        "includeMovesOwnership",
        "includeMovesOwnershipStdev",
        "includePolicy",
        "includePVVisits",
        "includeNoResultValue",
    ]:
        query[key] = boolean
    query_schema = obj(query, ["moves", "rules", "komi", "boardXSize", "boardYSize"])
    budget = obj({"maxVisits": integer, "maxTime": positive}, ["maxVisits", "maxTime"])
    opaque = {"type": "object"}
    common = {
        "version": {"const": "1.0.0"},
        "type": string,
        "session": ident,
        "extensions": {"type": "object", "maxProperties": 16},
    }
    attempt = {"request_id": ident, "attempt_id": ident}
    specs = {
        "hello": (
            {
                "node_id": ident,
                "capabilities": opaque,
                "engine": {
                    **opaque,
                    "properties": {
                        "declared_positions_per_second": {
                            "type": ["number", "null"],
                            "exclusiveMinimum": 0,
                        }
                    },
                },
            },
            ["node_id", "capabilities", "engine"],
        ),
        "welcome": (
            {"heartbeat_seconds": positive, "lease_seconds": positive},
            ["heartbeat_seconds", "lease_seconds"],
        ),
        "heartbeat": (
            {"ready": boolean, "active": {"type": "integer", "minimum": 0}},
            ["ready", "active"],
        ),
        "availability": (
            {"ready": boolean, "slots": {"type": "integer", "minimum": 0}},
            ["ready", "slots"],
        ),
        "assign": (
            {
                **attempt,
                "query": query_schema,
                "budget": budget,
                "lease_seconds": positive,
                "required_outputs": array(string, 64),
                "model": ident,
            },
            [*attempt, "query", "budget", "lease_seconds", "required_outputs"],
        ),
        "accepted": (
            {**attempt, "requested": budget, "accepted": budget},
            [*attempt, "requested", "accepted"],
        ),
        "rejected": ({**attempt, "reason": string}, [*attempt, "reason"]),
        "cancel": (attempt, list(attempt)),
        "cancelling": ({**attempt, "reason": string}, [*attempt, "reason"]),
        "renew": (
            {**attempt, "lease_seconds": positive, "seq": integer},
            [*attempt, "lease_seconds", "seq"],
        ),
        "progress": ({**attempt, "seq": integer, "data": opaque}, [*attempt, "seq", "data"]),
        "warning": ({**attempt, "seq": integer, "code": string}, [*attempt, "seq", "code"]),
        "result": ({**attempt, "seq": integer, "data": opaque}, [*attempt, "seq", "data"]),
        "terminated": (
            {
                **attempt,
                "seq": integer,
                "reason": string,
                "observed": opaque,
                "requested": budget,
                "accepted": budget,
            },
            [*attempt, "seq", "reason", "observed", "requested", "accepted"],
        ),
        "error": ({**attempt, "seq": integer, "code": string}, [*attempt, "seq", "code"]),
        "reconcile": ({"active": array(obj(attempt, attempt), 64)}, ["active"]),
    }
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "urn:variko-katago-node:1.0.0",
        "$defs": {"query": query_schema},
        "oneOf": [
            obj(
                {**common, **props, "type": {"const": kind}},
                ["version", "type", "session", *required],
            )
            for kind, (props, required) in specs.items()
        ],
    }
    commands = {
        "analysis": {"exposure": "request", "note": "Validated semantics; budget injected locally"},
        "query_version": {
            "exposure": "introspection",
            "fields": ["id", "action"],
            "outputs": ["version", "git_hash"],
        },
        "query_models": {
            "exposure": "introspection",
            "fields": ["id", "action"],
            "outputs": ["models"],
        },
        "terminate": {
            "exposure": "bridge",
            "fields": ["id", "action", "terminateId", "turnNumbers"],
        },
        "clear_cache": {
            "exposure": "operator",
            "fields": ["id", "action"],
            "note": "Global cache operation; never request scoped",
        },
        "terminate_all": {
            "exposure": "operator",
            "fields": ["id", "action", "turnNumbers"],
            "note": "Global operation; never ordinary request cancellation",
        },
    }
    catalogue = {
        "baseline": "1.16.5",
        "source": "https://github.com/lightvector/KataGo/blob/v1.16.5/docs/Analysis_Engine.md",
        "commands": commands,
        "query_fields": {
            **{k: "semantic (requires matching operator/model capability)" for k in query},
            "id": "bridge-owned correlation",
            "maxVisits": "separate desired budget; locally capped",
        },
        "override_fields": overrides,
        "override_policy": "Documented search overrides are opt-in operator capabilities. "
        "Other config keys are rejected; resource keys never pass through. GTP-only "
        "chosenMoveTemperature*, humanSLChosenMovePiklLambda are not analysis options.",
        "response_fields": "id isDuringSearch turnNumber moveInfos rootInfo ownership "
        "ownershipStdev policy humanPolicy warning error field noResults".split(),
        "move_fields": "move visits edgeVisits winrate scoreMean scoreStdev scoreLead "
        "scoreSelfplay prior noResultValue humanPrior utility lcb utilityLcb weight edgeWeight "
        "order playSelectionValue isSymmetryOf pv pvVisits pvEdgeVisits ownership ownershipStdev".split(),
        "root_fields": "winrate scoreLead scoreSelfplay scoreStdev lcb utility visits thisHash symHash "
        "currentPlayer rawWinrate rawLead rawScoreSelfplay rawScoreSelfplayStdev rawNoResultProb "
        "rawStWrError rawStScoreError rawVarTimeLeft humanWinrate humanScoreMean humanScoreStdev "
        "humanStWrError humanStScoreError".split(),
        "model_fields": "name internalName maxBatchSize usesHumanSLProfile version usingFP16".split(),
        "response_policy": "Preserve all output fields, including unknown future fields. "
        "Model/rules warnings fail the attempt to prevent semantic substitution.",
    }
    digest = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
    model = obj(
        {
            "role": {"enum": ["rl", "human"]},
            "sha256": digest,
            "internal_name": {"type": "string", "pattern": "^[A-Za-z0-9_.-]{1,128}$"},
        },
        ["role", "sha256", "internal_name"],
    )
    manifest = obj(
        {
            "manifest_version": {"const": 1},
            "bundle_id": digest,
            "engine_version": {"const": "1.16.5"},
            "models": {**array(model, 2), "minItems": 1},
            "human_profiles": {**array({"enum": HUMAN_PROFILES}, 29), "uniqueItems": True},
        },
        ["manifest_version", "bundle_id", "engine_version", "models", "human_profiles"],
    )
    capabilities = {
        "type": "object",
        "properties": {
            "operation": {"const": "analysis"},
            "baseline": {"const": "1.16.5"},
            "model": ident,
            "human_model": boolean,
            "score_perspective": {"const": "BLACK"},
            "bundle_id": digest,
            "human_profiles": {**array({"enum": HUMAN_PROFILES}, 29), "uniqueItems": True},
            "overrides": array({"enum": list(overrides)}, 64),
            "query_fields": array(string, 128),
            "max_turns": {"type": "integer", "minimum": 1},
        },
        "required": ["operation", "model", "human_model", "human_profiles"],
        "additionalProperties": True,
    }
    manifest["properties"]["models"]["prefixItems"] = [
        {"allOf": [model, {"properties": {"role": {"const": role}}}]} for role in ["rl", "human"]
    ]
    manifest["allOf"] = [
        {
            "if": {"properties": {"models": {"maxItems": 1}}},
            "then": {"properties": {"human_profiles": {"maxItems": 0}}},
            "else": {"properties": {"human_profiles": {"minItems": 1}}},
        }
    ]
    capabilities["allOf"] = [
        {
            "if": {"properties": {"human_model": {"const": True}}},
            "then": {"required": ["bundle_id"], "properties": {"human_profiles": {"minItems": 1}}},
            "else": {"properties": {"human_profiles": {"maxItems": 0}}},
        }
    ]
    catalogue["human_profiles"] = HUMAN_PROFILES
    catalogue["bundle_contract"] = {
        "manifest_version": 1,
        "schema": "bundle-manifest.schema.json",
        "selector": "model remains the main RL slot; choose bundle from hello and pin to session",
        "restart": "new engine requires a fresh session and manifest selection before readmission",
        "conservativePass": "optional request-scoped boolean; requires advertised operator override",
        "score_perspective": "BLACK is advertised only by a ready managed engine launched with a fixed reporting override; absence provides no perspective guarantee",
    }
    for name, value in [("bundle-manifest", manifest), ("capabilities", capabilities)]:
        value.update({"$schema": schema["$schema"], "$id": f"urn:variko-katago-node:{name}:1"})
    return {
        "schema.json": schema,
        "engine-catalogue.json": catalogue,
        "bundle-manifest.schema.json": manifest,
        "capabilities.schema.json": capabilities,
    }


def main():
    check = "--check" in sys.argv
    files = build()
    blobs = {
        name: (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
        for name, value in files.items()
    }
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in blobs.items()}
    for directory in [ROOT / "protocol/v1", ROOT / "src/variko_katago_node/protocol"]:
        directory.mkdir(parents=True, exist_ok=True)
        for name, data in blobs.items():
            path = directory / name
            if check:
                if not path.exists() or path.read_bytes() != data:
                    raise SystemExit(f"Protocol drift: {path.relative_to(ROOT)}")
            else:
                path.write_bytes(data)
    sample_budget = {"maxVisits": 30, "maxTime": 2}
    identity = {"request_id": "synthetic-one", "attempt_id": "attempt-one"}
    samples = {
        "hello": {
            "node_id": "synthetic-node",
            "capabilities": {"operation": "analysis"},
            "engine": {"version": "1.16.5", "models": [{"name": "SYNTHETIC"}]},
        },
        "welcome": {"heartbeat_seconds": 10, "lease_seconds": 30},
        "heartbeat": {"ready": True, "active": 0},
        "availability": {"ready": True, "slots": 2},
        "assign": {
            **identity,
            "query": {
                "moves": [],
                "rules": "chinese",
                "komi": 7.5,
                "boardXSize": 9,
                "boardYSize": 9,
            },
            "budget": sample_budget,
            "lease_seconds": 30,
            "required_outputs": [],
        },
        "accepted": {**identity, "requested": sample_budget, "accepted": sample_budget},
        "rejected": {**identity, "reason": "busy"},
        "cancel": identity,
        "cancelling": {**identity, "reason": "cancelled"},
        "renew": {**identity, "seq": 1, "lease_seconds": 30},
        "progress": {**identity, "seq": 1, "data": {"turnNumber": 0, "isDuringSearch": True}},
        "result": {
            **identity,
            "seq": 2,
            "data": {"turnNumber": 0, "isDuringSearch": False, "rootInfo": {"visits": 30}},
        },
        "warning": {**identity, "seq": 3, "code": "semantic_warning"},
        "error": {**identity, "seq": 4, "code": "engine_error"},
        "terminated": {
            **identity,
            "seq": 5,
            "reason": "cancelled",
            "requested": sample_budget,
            "accepted": sample_budget,
            "observed": {"visits": {"0": 0}},
        },
        "reconcile": {"active": []},
        "assign-extension": {
            **identity,
            "query": {
                "moves": [["B", "C3"]],
                "rules": "chinese",
                "komi": 7.5,
                "boardXSize": 9,
                "boardYSize": 9,
                "analyzeTurns": [0, 1],
                "includePolicy": True,
            },
            "budget": sample_budget,
            "lease_seconds": 30,
            "required_outputs": ["policy"],
            "extensions": {"example.org/trace": "synthetic"},
        },
        "result-no-results": {
            **identity,
            "seq": 6,
            "data": {"turnNumber": 0, "isDuringSearch": False, "noResults": True},
        },
    }
    roles = {"rl": "1" * 64, "human": "2" * 64}
    bundle_id = hashlib.sha256(
        json.dumps(roles, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    manifest = {
        "manifest_version": 1,
        "bundle_id": bundle_id,
        "engine_version": "1.16.5",
        "models": [
            {"role": role, "sha256": roles[role], "internal_name": f"SYNTHETIC-{role}"}
            for role in ["rl", "human"]
        ],
        "human_profiles": HUMAN_PROFILES,
    }
    samples["hello-human"] = {
        "node_id": "synthetic-node",
        "engine": {
            "version": "1.16.5",
            "declared_positions_per_second": 1200,
            "bundle": manifest,
            "models": [
                {
                    "name": f"SYNTHETIC-{role}",
                    "internalName": f"SYNTHETIC-{role}",
                    "usesHumanSLProfile": role == "human",
                }
                for role in ["rl", "human"]
            ],
        },
        "capabilities": {
            "operation": "analysis",
            "baseline": "1.16.5",
            "model": roles["rl"],
            "bundle_id": bundle_id,
            "human_model": True,
            "score_perspective": "BLACK",
            "human_profiles": HUMAN_PROFILES,
            "overrides": ["humanSLProfile", "conservativePass"],
        },
    }
    samples["assign-human"] = {
        **samples["assign"],
        "model": roles["rl"],
        "query": {
            **samples["assign"]["query"],
            "includePolicy": True,
            "overrideSettings": {"humanSLProfile": "rank_5k"},
        },
        "required_outputs": ["humanPolicy", "rootInfo", "moveInfos"],
    }
    samples["assign-conservative-pass"] = {
        **samples["assign"],
        "query": {**samples["assign"]["query"], "overrideSettings": {"conservativePass": False}},
    }
    samples["result-human"] = {
        **identity,
        "seq": 1,
        "data": {
            "turnNumber": 0,
            "isDuringSearch": False,
            "rootInfo": {
                "visits": 1,
                "winrate": 0.6,
                "currentPlayer": "B",
                "humanWinrate": 0.55,
                "humanScoreMean": 1.5,
                "humanScoreStdev": 4.0,
                "humanStWrError": 0.03,
                "humanStScoreError": 0.5,
            },
            "moveInfos": [{"move": "D4", "visits": 1, "pv": ["D4", "E5"]}],
            "policy": [-1] + [1 / 81] * 81,
            "humanPolicy": [-1] + [1 / 81] * 81,
        },
    }
    fixture_dir = ROOT / "protocol/v1/fixtures"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    for name, value in samples.items():
        kind = name.split("-")[0]
        content = (
            json.dumps(
                {"version": "1.0.0", "session": "synthetic-session", "type": kind, **value},
                indent=2,
                sort_keys=True,
            )
            + "\n"
        ).encode()
        pins["fixtures/" + name + ".json"] = hashlib.sha256(content).hexdigest()
        for directory in [fixture_dir, ROOT / "src/variko_katago_node/protocol/fixtures"]:
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / (name + ".json")
            if check:
                if not path.exists() or path.read_bytes() != content:
                    raise SystemExit("Protocol fixture drift: " + name)
            else:
                path.write_bytes(content)
    pin_bytes = (
        json.dumps({"protocol": "1.0.0", "node": "0.2.0", "sha256": pins}, indent=2, sort_keys=True)
        + "\n"
    ).encode()
    for directory in [ROOT / "protocol/v1", ROOT / "src/variko_katago_node/protocol"]:
        path = directory / "pins.json"
        if check:
            if not path.exists() or path.read_bytes() != pin_bytes:
                raise SystemExit("Protocol pin drift")
        else:
            path.write_bytes(pin_bytes)


if __name__ == "__main__":
    main()
