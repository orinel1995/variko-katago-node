import hashlib
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from variko_katago_node.protocol import CATALOGUE, ProtocolError, decode, encode, validate_query


def test_generated_bundle_corpus_and_legacy_consumer():
    manifest_schema = json.loads(Path("protocol/v1/bundle-manifest.schema.json").read_text())
    capability_schema = json.loads(Path("protocol/v1/capabilities.schema.json").read_text())
    legacy = json.loads(Path("tests/fixtures/legacy-compute-1.0.0.json").read_text())
    for name in ["hello-human", "assign-human", "result-human"]:
        message = json.loads(Path(f"protocol/v1/fixtures/{name}.json").read_text())
        Draft202012Validator(legacy).validate(message)
        assert decode(encode(message)) == message
    hello = json.loads(Path("protocol/v1/fixtures/hello-human.json").read_text())
    Draft202012Validator(manifest_schema).validate(hello["engine"]["bundle"])
    Draft202012Validator(capability_schema).validate(hello["capabilities"])
    assert hello["capabilities"]["model"] == hello["engine"]["bundle"]["models"][0]["sha256"]
    assert len(hello["capabilities"]["human_profiles"]) == 29
    assert "preaz_5k" not in hello["capabilities"]["human_profiles"]
    assert [row["name"] for row in hello["engine"]["models"]] == ["SYNTHETIC-rl", "SYNTHETIC-human"]
    roles = {m["role"]: m["sha256"] for m in hello["engine"]["bundle"]["models"]}
    assert (
        hello["engine"]["bundle"]["bundle_id"]
        == hashlib.sha256(
            json.dumps(roles, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    )
    override = json.loads(Path("protocol/v1/fixtures/assign-conservative-pass.json").read_text())
    assert not Draft202012Validator(legacy).is_valid(override)
    assert decode(encode(override)) == override


@pytest.mark.parametrize("value", [True, False])
def test_conservative_pass_is_boolean_opt_in_semantic_override(value):
    query = dict(
        moves=[],
        rules="chinese",
        komi=7.5,
        boardXSize=9,
        boardYSize=9,
        overrideSettings={"conservativePass": value},
    )
    validate_query(query)
    assert CATALOGUE["override_fields"]["conservativePass"] == {"type": "boolean"}
    for invalid in [0, 1, "true", None]:
        query["overrideSettings"]["conservativePass"] = invalid
        with pytest.raises(ProtocolError):
            validate_query(query)


def test_manifest_roles_and_capabilities_cannot_contradict_themselves():
    import copy

    hello = json.loads(Path("protocol/v1/fixtures/hello-human.json").read_text())
    schema = Draft202012Validator(
        json.loads(Path("protocol/v1/bundle-manifest.schema.json").read_text())
    )
    bad = copy.deepcopy(hello["engine"]["bundle"])
    bad["models"].reverse()
    assert not schema.is_valid(bad)
    bad = copy.deepcopy(hello["engine"]["bundle"])
    bad["models"].pop()
    assert not schema.is_valid(bad)
    caps = Draft202012Validator(
        json.loads(Path("protocol/v1/capabilities.schema.json").read_text())
    )
    bad = {**hello["capabilities"], "human_model": False}
    assert not caps.is_valid(bad)


@pytest.mark.parametrize("perspective", ["WHITE", "SIDETOMOVE", "black", None, True])
def test_score_perspective_claim_has_only_one_defined_meaning(perspective):
    caps = Draft202012Validator(
        json.loads(Path("protocol/v1/capabilities.schema.json").read_text())
    )
    hello = json.loads(Path("protocol/v1/fixtures/hello-human.json").read_text())
    assert caps.is_valid(hello["capabilities"])
    assert not caps.is_valid({**hello["capabilities"], "score_perspective": perspective})
    legacy = {
        key: value for key, value in hello["capabilities"].items() if key != "score_perspective"
    }
    assert caps.is_valid(legacy)


@pytest.mark.parametrize(
    "change",
    [
        {"reportAnalysisWinratesAs": "WHITE"},
        {"overrideSettings": {"reportAnalysisWinratesAs": "WHITE"}},
    ],
)
def test_request_cannot_change_managed_reporting_perspective(change):
    with pytest.raises(ProtocolError):
        validate_query(
            dict(moves=[], rules="chinese", komi=7.5, boardXSize=9, boardYSize=9, **change)
        )
