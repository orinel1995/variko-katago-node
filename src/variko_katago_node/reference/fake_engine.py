"""SYNTHETIC engine, for tests and --smoke only. Never real-engine evidence."""

import argparse
import asyncio
import json
import os
import sys


def emit(value):
    print(json.dumps(value), flush=True)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.06)
    parser.add_argument("--cancel-delay", type=float, default=0.02)
    parser.add_argument("--visits", type=int)
    parser.add_argument("--spawn-child-exit")
    parser.add_argument("--models-json")
    parser.add_argument("--missing-human-turn", type=int)
    parser.add_argument("-override-config", choices=["reportAnalysisWinratesAs=BLACK"])
    for flag in [
        "duplicate",
        "error",
        "warning",
        "no-results",
        "crash",
        "bad-json",
        "bad-shape",
        "bad-result",
        "nonfinite",
        "close-stdout",
        "startup-fail",
        "hang",
        "human-output",
        "missing-human",
        "bad-human",
    ]:
        parser.add_argument("--" + flag, action="store_true")
    args = parser.parse_args()
    if args.startup_fail:
        return
    requests = {}
    tasks = set()

    async def analyze(q):
        identity = q["id"]
        stop = requests[identity] = asyncio.Event()
        turns = q.get("analyzeTurns", [len(q["moves"])])
        if args.spawn_child_exit:
            from pathlib import Path

            child = await asyncio.create_subprocess_exec(
                sys.executable, "-c", "import time; time.sleep(60)"
            )
            await asyncio.to_thread(Path(args.spawn_child_exit).write_text, str(child.pid))
            os._exit(8)
        if args.bad_shape:
            emit({"id": []})
            return
        if args.bad_result or args.nonfinite:
            emit(
                {
                    "id": identity,
                    "isDuringSearch": False,
                    "turnNumber": turns[0],
                    "rootInfo": {"visits": float("nan")} if args.nonfinite else [],
                    "moveInfos": [],
                }
            )
            return
        if args.crash:
            os._exit(7)
        if args.bad_json:
            print("invalid-json", flush=True)
            return
        if args.close_stdout:
            sys.stdout.close()
            if os.name == "nt":
                # Windows may retain the original inherited standard HANDLE in addition
                # to the CRT descriptor. Close it too to simulate true reader EOF.
                import ctypes

                kernel = ctypes.windll.kernel32
                kernel.GetStdHandle.restype = ctypes.c_void_p
                kernel.CloseHandle.argtypes = [ctypes.c_void_p]
                kernel.CloseHandle(kernel.GetStdHandle(-11))
            await asyncio.sleep(60)
            return
        if args.error:
            emit({"id": identity, "error": "synthetic-error", "field": "moves"})
            return
        if args.warning:
            emit({"id": identity, "warning": "synthetic-rules-substitution", "field": "rules"})
        for turn in turns:
            emit(
                {
                    "id": identity,
                    "turnNumber": turn,
                    "isDuringSearch": True,
                    "rootInfo": {"visits": 1},
                    "moveInfos": [],
                }
            )
        if args.hang:
            await asyncio.sleep(60)
            return
        try:
            await asyncio.wait_for(stop.wait(), args.delay)
            await asyncio.sleep(args.cancel_delay)
        except TimeoutError:
            pass
        for turn in reversed(turns):
            out = {"id": identity, "turnNumber": turn, "isDuringSearch": False}
            if stop.is_set() or args.no_results:
                out["noResults"] = True
            else:
                out.update(
                    rootInfo={
                        "visits": q["maxVisits"] if args.visits is None else args.visits,
                        "currentPlayer": "B",
                    },
                    moveInfos=[{"move": "D4", "pv": ["D4"], "pvEdgeVisits": [1]}],
                )
                size = q["boardXSize"] * q["boardYSize"]
                if (
                    args.human_output
                    and q.get("overrideSettings", {}).get("humanSLProfile")
                    and not args.missing_human
                    and turn != args.missing_human_turn
                ):
                    out["humanPolicy"] = [1 / (size + 1)] * (size + 1)
                    if args.bad_human:
                        out["humanPolicy"][0] = True
                for flag, field in [
                    ("includePolicy", "policy"),
                    ("includeOwnership", "ownership"),
                    ("includeOwnershipStdev", "ownershipStdev"),
                ]:
                    if q.get(flag):
                        out[field] = [0] * (size + (field == "policy"))
            emit(out)
            if args.duplicate:
                emit(out)
        requests.pop(identity, None)

    while True:
        line = await asyncio.to_thread(sys.stdin.readline)
        if not line:
            break
        q = json.loads(line)
        action = q.get("action")
        if action == "query_version":
            emit({**q, "version": "1.16.5", "git_hash": "synthetic"})
        elif action == "query_models":
            emit(
                {
                    **q,
                    "models": json.loads(__import__("pathlib").Path(args.models_json).read_text())
                    if args.models_json
                    else [
                        {
                            "name": "SYNTHETIC",
                            "internalName": "synthetic",
                            "usesHumanSLProfile": False,
                            "version": 14,
                        }
                    ],
                }
            )
        elif action == "terminate":
            emit(q)  # ACK intentionally precedes target terminal output.
            if q["terminateId"] in requests:
                requests[q["terminateId"]].set()
        else:
            task = asyncio.create_task(analyze(q))
            tasks.add(task)
            task.add_done_callback(tasks.discard)
    if tasks:
        await asyncio.gather(*tasks)


if __name__ == "__main__":
    asyncio.run(main())
