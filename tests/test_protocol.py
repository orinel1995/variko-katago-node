import copy
import json
from pathlib import Path

import pytest

from variko_katago_node.protocol import ProtocolError, decode, encode, envelope, validate_query


def assignment(**changes):
    data = {
        "request_id": "synthetic:one",
        "attempt_id": "opaque-1",
        "lease_seconds": 1,
        "query": {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9},
        "budget": {"maxVisits": 100, "maxTime": 2},
        "required_outputs": [],
    }
    data.update(changes)
    return envelope("assign", "session-one", **data)


def test_roundtrip_and_shared_corpus():
    original = assignment()
    assert decode(encode(original)) == original
    paths = list(Path("protocol/v1/fixtures").glob("*.json"))
    assert len(paths) >= 18
    for path in paths:
        message = json.loads(path.read_text())
        assert decode(encode(message)) == message


@pytest.mark.parametrize(
    "mutate",
    [
        lambda m: m.update(version="2.0.0"),
        lambda m: m.pop("session"),
        lambda m: m.update(attempt_id=""),
        lambda m: m.update(lease_seconds=0),
        lambda m: m.update(command="arbitrary.exe"),
        lambda m: m["budget"].update(maxVisits=True),
        lambda m: m["query"].update(maxVisits=1000),
        lambda m: m["query"].update(overrideSettings={"numAnalysisThreads": 999}),
        lambda m: m["query"].update(overrideSettings={"maxTime": 999}),
        lambda m: m["query"].update(analyzeTurns=[2]),
        lambda m: m["query"].update(priorities=[0, 1]),
        lambda m: m["query"].update(includePolicy="yes"),
        lambda m: m["query"].update(boardXSize=40),
    ],
)
def test_rejects_invalid_input(mutate):
    m = assignment()
    mutate(m)
    with pytest.raises(ProtocolError):
        decode(json.dumps(m))


def test_limits_duplicates_extensions_and_finite_numbers():
    with pytest.raises(ProtocolError):
        decode(" " * (1_048_576 + 1))
    with pytest.raises(ProtocolError):
        decode('{"type":"heartbeat","type":"cancel"}')
    with pytest.raises(ProtocolError):
        decode(encode(assignment()).replace("7.5", "NaN"))
    overflow = assignment()
    overflow["query"]["overrideSettings"] = {"cpuctExploration": 1.5}
    with pytest.raises(ProtocolError):
        decode(json.dumps(overflow).replace("1.5", "1e10000"))
    m = assignment()
    m["extensions"] = {"example.org/trace": "synthetic"}
    assert decode(encode(m)) == m


def test_semantics_and_all_documented_query_options():
    query = assignment()["query"]
    query.update(
        initialStones=[["B", "C3"]],
        initialPlayer="W",
        analyzeTurns=[0],
        includePolicy=True,
        includeOwnership=True,
        avoidMoves=[{"player": "W", "moves": ["D4"], "untilDepth": 1}],
        overrideSettings={"humanSLProfile": "rank_5k", "antiMirror": False},
    )
    before = copy.deepcopy(query)
    validate_query(query)
    assert query == before


def test_catalogue_covers_baseline_commands_and_nested_fields():
    catalogue = json.loads(Path("protocol/v1/engine-catalogue.json").read_text())
    assert set(catalogue["commands"]) == {
        "analysis",
        "query_version",
        "query_models",
        "clear_cache",
        "terminate",
        "terminate_all",
    }
    assert catalogue["commands"]["clear_cache"]["exposure"] == "operator"
    assert "humanPolicy" in catalogue["response_fields"]
    assert "pvEdgeVisits" in catalogue["move_fields"]
    assert "rawVarTimeLeft" in catalogue["root_fields"]
