"""Validation shared by startup probes and every result, without rewriting engine data."""

import math


def finite_number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def result_error(data, query, required=()):
    for row in [data.get("rootInfo", {}), *data.get("moveInfos", [])]:
        for key in [
            "humanWinrate",
            "humanScoreMean",
            "humanScoreStdev",
            "humanStWrError",
            "humanStScoreError",
            "humanPrior",
        ]:
            if key not in row:
                continue
            value = row[key]
            if (
                not finite_number(value)
                or key in {"humanWinrate", "humanPrior"}
                and not 0 <= value <= 1
                or key in {"humanScoreStdev", "humanStWrError", "humanStScoreError"}
                and value < 0
            ):
                return "invalid_human_output"
    if "humanPolicy" in data:
        policy = data["humanPolicy"]
        if (
            not isinstance(policy, list)
            or len(policy) != query["boardXSize"] * query["boardYSize"] + 1
            or any(
                type(value) not in (int, float)
                or (value != -1 and not 0 <= value <= 1)
                or not math.isfinite(value)
                for value in policy
            )
        ):
            return "invalid_human_policy"
    if data.get("isDuringSearch") is not False:
        return None
    if data.get("noResults"):
        return (
            "missing_required_output"
            if any(name.startswith("human") for name in required)
            else None
        )
    for name in required:
        if (
            name not in data
            and name not in data.get("rootInfo", {})
            and not (data.get("moveInfos") and all(name in move for move in data["moveInfos"]))
        ):
            return "missing_required_output"
    return None
