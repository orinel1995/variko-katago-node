"""One warm JSON analysis subprocess, correlated multi-position query owners."""

import asyncio
import copy
import json
import os
import re
import subprocess
import uuid
from dataclasses import dataclass, field

from variko_katago_node.bundle import BundleError
from variko_katago_node.config import BLACK_REPORTING_ARGS, ConfigError
from variko_katago_node.engine.outputs import result_error
from variko_katago_node.engine.process import ProcessTree, kill_tree
from variko_katago_node.engine.startup_speed import estimate_startup_speed
from variko_katago_node.protocol import MAX_MESSAGE_BYTES, validate_query


class EngineError(RuntimeError):
    def __init__(self, code, *, details=None):
        super().__init__(code)
        self.details = details or {}

    @property
    def remedy(self):
        return {
            "appimage_requires_fuse": "Use the node's AppImage extract-and-run launch mode; update/rebuild the node image. FUSE and privileged container access are unnecessary.",
            "startup_timeout": "Engine startup timed out. Check the startup action and local engine/runtime; capture a direct version/startup diagnostic before changing limits.",
            "engine_spawn_failed": "Check the local executable path, permissions and OS/architecture compatibility.",
        }.get(
            self.details.get("reason"),
            "Engine startup failed. Check the startup action and exit code; run the documented local engine diagnostic. Prior configuration is preserved.",
        )


def _invalid_constant(_value):
    raise ValueError("non_finite_engine_output")


@dataclass
class Outcome:
    reason: str
    positions: dict
    observed: dict
    pid: int


@dataclass
class Query:
    engine: "Engine"
    id: str
    turns: set
    budget: dict
    done: asyncio.Future
    input_query: dict = field(default_factory=dict)
    required_outputs: tuple = ()
    events: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=128))
    positions: dict = field(default_factory=dict)
    reason: str | None = None
    timer: asyncio.Task | None = None
    cancel_timer: asyncio.Task | None = None

    async def wait(self):
        return await asyncio.shield(self.done)

    async def cancel(self, reason="cancelled"):
        if self.done.done() or self.reason is not None:
            return
        self.reason = reason  # Fence result authority before the first await.
        self.cancel_timer = asyncio.create_task(self.engine._cancel_deadline(self))
        try:
            await self.engine._write(
                {"id": uuid.uuid4().hex, "action": "terminate", "terminateId": self.id}
            )
        except EngineError:
            self.engine._fail()

    def emit(self, kind, data):
        if kind in {"progress", "warning"} and self.events.qsize() >= 64:
            return
        self.events.put_nowait({"kind": kind, "data": data})


class Engine:
    def __init__(
        self,
        command,
        *,
        startup_timeout=10,
        stop_timeout=2,
        configuration=None,
        resources=None,
        measure_speed_on_start=False,
    ):
        self.command = list(command)
        if configuration and tuple(self.command[-2:]) != BLACK_REPORTING_ARGS:
            self.command.extend(BLACK_REPORTING_ARGS)
        self.startup_timeout = startup_timeout
        self.stop_timeout = stop_timeout
        self.process = None
        self.tree = None
        self.tasks = []
        self.active = {}
        self.actions = {}
        self._identity = {}
        self.bundle = None
        self.configuration, self.resources = configuration, resources
        self.measure_speed_on_start = measure_speed_on_start
        self._estimated_speed = None
        self.ready = False
        self.closing = False
        self._write_lock = asyncio.Lock()
        self._failure = None
        self._starting = False
        self._startup_action = "spawn"
        self._startup_hint = None
        self._startup_tail = b""

    @property
    def score_perspective(self):
        return "BLACK" if self.ready and self.configuration else None

    @property
    def identity(self):
        return {
            **copy.deepcopy(self._identity),
            **({"bundle": self.bundle.manifest()} if self.bundle and self.ready else {}),
            **(
                {
                    "declared_positions_per_second": self.configuration.engine.declared_positions_per_second
                    or self._estimated_speed
                }
                if self.ready and self.configuration and self.configuration.engine
                else {}
            ),
        }

    def replacement(self):
        return Engine(
            self.command,
            startup_timeout=self.startup_timeout,
            stop_timeout=self.stop_timeout,
            configuration=self.configuration,
            resources=self.resources,
            measure_speed_on_start=self.measure_speed_on_start,
        )

    @property
    def pid(self):
        return self.process.pid if self.process else None

    async def __aenter__(self):
        await self.start()
        return self

    async def __aexit__(self, *exc):
        await self.close()

    async def start(self):
        if self.process is not None:
            raise EngineError("already_started")
        self._starting = True
        kwargs = (
            {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
            if os.name == "nt"
            else {"start_new_session": True}
        )
        try:
            if self.configuration:
                self._startup_action = "bundle_identity"
                from variko_katago_node.config import verify_engine_files

                await asyncio.to_thread(verify_engine_files, self.configuration)
            self.process = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                limit=MAX_MESSAGE_BYTES + 1,
                **kwargs,
            )
            self.tree = ProcessTree(self.process.pid)
            self.tasks = [
                asyncio.create_task(self._read()),
                asyncio.create_task(self._stderr()),
                asyncio.create_task(self._monitor()),
            ]
            self._startup_action = "query_version"
            version = await self._action("query_version")
            self._startup_action = "query_models"
            models = await self._action("query_models")
            if (
                not isinstance(version.get("version"), str)
                or version["version"].lstrip("v") != "1.16.5"
                or not isinstance(models.get("models"), list)
                or not models["models"]
            ):
                raise EngineError("unsupported_engine_or_missing_model")
            from variko_katago_node.bundle import inspect_bundle, safe_models

            self._identity = {
                "version": version["version"],
                "git_hash": version.get("git_hash")
                if isinstance(version.get("git_hash"), str)
                and re.fullmatch(r"(?:[0-9a-f]{40}|synthetic)", version["git_hash"])
                else None,
                "models": safe_models(models["models"]),
            }
            if self.configuration:
                self._startup_action = "bundle_identity"
                candidate = await asyncio.to_thread(
                    inspect_bundle, self.configuration, models["models"]
                )
                if self.resources is None:
                    raise EngineError("resource_owner_required")
                if candidate.profiles:
                    self._startup_action = "human_model_probe"
                    query = {
                        "moves": [],
                        "rules": "chinese",
                        "komi": 7.5,
                        "boardXSize": 9,
                        "boardYSize": 9,
                        "includePolicy": True,
                        "overrideSettings": {"humanSLProfile": "rank_5k"},
                    }
                    permit = self.resources.reserve_startup(
                        query,
                        {"maxVisits": 1, "maxTime": 5},
                        required_outputs=("humanPolicy", "rootInfo", "moveInfos"),
                    )
                    handle = await self.resources.execute(self, permit)
                    outcome = await handle.wait()
                    await asyncio.sleep(0)  # Terminal callbacks release the reserved physical slot.
                    if outcome.reason != "completed" or not outcome.positions:
                        raise EngineError("human_probe_failed")
                    policy = outcome.positions[0]["humanPolicy"]
                    if abs(sum(x for x in policy if x >= 0) - 1) > 0.02:
                        raise EngineError("human_probe_distribution_invalid")
                await asyncio.to_thread(verify_engine_files, self.configuration)
                self.bundle = candidate
                self.resources.bind_engine(self)
                if (
                    self.measure_speed_on_start
                    and self.configuration.engine.declared_positions_per_second is None
                ):
                    self._startup_action = "position_speed_probe"
                    self._estimated_speed = await estimate_startup_speed(self)
                    if self._failure or self.process.returncode is not None:
                        raise EngineError("engine_lost")
            self.ready = True
        except (OSError, ValueError, EngineError, TimeoutError, asyncio.CancelledError) as exc:
            await self.close()
            reason = "engine_startup_failed"
            if isinstance(exc, TimeoutError):
                reason = "startup_timeout"
            elif isinstance(exc, OSError):
                reason = "engine_spawn_failed"
            elif isinstance(exc, (EngineError, BundleError, ConfigError)):
                reason = str(exc)
            details = {
                "reason": self._startup_hint or reason,
                "startup_action": self._startup_action,
            }
            if self.process and self.process.returncode is not None:
                details["exit_code"] = self.process.returncode
            raise EngineError("engine_startup_failed", details=details) from None
        finally:
            self._starting = False
            self._startup_tail = b""

    async def _write(self, data):
        try:
            raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode() + b"\n"
            if len(raw) > MAX_MESSAGE_BYTES:
                raise EngineError("engine_input_too_large")
            async with self._write_lock:
                self.process.stdin.write(raw)
                await asyncio.wait_for(self.process.stdin.drain(), self.startup_timeout)
        except (OSError, AttributeError, TimeoutError):
            raise EngineError("engine_input_lost") from None

    async def _action(self, action):
        identity = uuid.uuid4().hex
        future = asyncio.get_running_loop().create_future()
        self.actions[identity] = future
        try:
            await self._write({"id": identity, "action": action})
            return await asyncio.wait_for(future, self.startup_timeout)
        finally:
            self.actions.pop(identity, None)

    async def submit(self, query, budget, *, required_outputs=(), startup=False):
        validate_query(query)
        if (not self.ready and not (startup and self._starting)) or self.closing:
            raise EngineError("engine_not_ready")
        identity = uuid.uuid4().hex
        handle = Query(
            self,
            identity,
            set(query.get("analyzeTurns", [len(query["moves"])])),
            copy.deepcopy(budget),
            asyncio.get_running_loop().create_future(),
            input_query=copy.deepcopy(query),
            required_outputs=tuple(required_outputs),
        )
        self.active[identity] = handle
        data = copy.deepcopy(query)
        data.update(id=identity, maxVisits=budget["maxVisits"])
        data.setdefault("overrideSettings", {})["maxTime"] = budget["maxTime"]
        write_task = asyncio.create_task(self._write(data))
        try:
            await asyncio.shield(write_task)
            handle.timer = asyncio.create_task(self._deadline(handle))
        except asyncio.CancelledError:
            # A cancelled caller may have already written to the pipe. Complete the
            # bounded write, then stop the target before returning its local permit.
            try:
                await write_task
                await handle.cancel("cancelled")
            except EngineError:
                self._fail()
            await handle.wait()
            raise
        except EngineError:
            self._fail()
        return handle

    async def _deadline(self, handle):
        # KataGo checks maxTime between playouts. Allow a bounded final-inference
        # and serialization grace without increasing the native search budget.
        overhead = 2.0
        await asyncio.sleep(handle.budget["maxTime"] * len(handle.turns) + overhead)
        await handle.cancel("timeout")

    async def _cancel_deadline(self, handle):
        await asyncio.sleep(self.stop_timeout)
        if not handle.done.done():
            self._fail()  # Unresponsive termination is process failure, not ordinary cancel.

    async def _read(self):
        try:
            while line := await self.process.stdout.readline():
                if len(line) > MAX_MESSAGE_BYTES:
                    raise ValueError
                data = json.loads(line, parse_constant=_invalid_constant)
                if not isinstance(data, dict):
                    raise ValueError
                identity = data.get("id")
                if identity is not None and not isinstance(identity, str):
                    raise ValueError("invalid_engine_identity")
                if identity in self.actions:
                    future = self.actions[identity]
                    if not future.done():
                        future.set_result(data)
                    continue
                handle = self.active.get(identity)
                if handle is None:
                    if "error" in data and identity is None:
                        raise ValueError
                    continue  # ACKs, duplicate finals and stale query identities.
                if "error" in data:
                    handle.reason = handle.reason or "engine_error"
                    handle.emit("error", {"code": "engine_query_error"})
                    self._finish(handle)
                elif "warning" in data:
                    handle.emit("warning", {"code": "semantic_warning"})
                    await handle.cancel("semantic_warning")
                else:
                    turn = data.get("turnNumber")
                    if type(turn) is not int or turn not in handle.turns:
                        raise ValueError
                    if not data.get("noResults"):
                        root = data.get("rootInfo")
                        if (
                            not isinstance(root, dict)
                            or type(root.get("visits")) is not int
                            or root["visits"] < 0
                            or not isinstance(data.get("moveInfos"), list)
                            or any(not isinstance(move, dict) for move in data.get("moveInfos", []))
                        ):
                            raise ValueError("invalid_engine_result")
                    if turn in handle.positions:
                        continue
                    failure = result_error(data, handle.input_query, handle.required_outputs)
                    if failure and handle.reason is None:
                        if data.get("isDuringSearch") is False:
                            handle.reason = failure
                        else:
                            await handle.cancel(failure)
                    if data.get("isDuringSearch") is True:
                        if handle.reason is None:
                            handle.emit("progress", data)
                    elif data.get("isDuringSearch") is False:
                        handle.positions[turn] = data
                        if handle.reason is None:
                            handle.emit("result", data)
                        if len(handle.positions) == len(handle.turns):
                            self._finish(handle)
                    else:
                        raise ValueError
            if not self.closing or self.active:
                self._fail()
        except (
            ValueError,
            TypeError,
            UnicodeError,
            RecursionError,
            OSError,
            asyncio.LimitOverrunError,
        ):
            self._fail()

    async def _stderr(self):
        # Drain bounded chunks; do not expose engine paths, request bodies or stderr secrets.
        try:
            while chunk := await self.process.stderr.read(4096):
                if self._starting:
                    text = self._startup_tail + chunk
                    if any(
                        marker in text
                        for marker in (
                            b"Cannot mount AppImage",
                            b"No suitable fusermount",
                            b"AppImages require FUSE",
                        )
                    ):
                        self._startup_hint = "appimage_requires_fuse"
                    self._startup_tail = text[-128:]
        except OSError:
            self._fail()

    async def _monitor(self):
        while self.process.returncode is None:  # noqa: ASYNC110 - wait() can retain inherited pipes
            await asyncio.sleep(0.01)
        if not self.closing or self.active:
            self._fail()

    def _finish(self, handle, reason=None):
        if handle.done.done():
            return
        self.active.pop(handle.id, None)
        for timer in [handle.timer, handle.cancel_timer]:
            if timer is not None and timer is not asyncio.current_task():
                timer.cancel()
        observed = {
            "visits": {
                str(t): p.get("rootInfo", {}).get("visits", 0) for t, p in handle.positions.items()
            }
        }
        final_reason = (
            handle.reason
            or reason
            or (
                "no_results"
                if any(p.get("noResults") for p in handle.positions.values())
                else "completed"
            )
        )
        handle.done.set_result(
            Outcome(final_reason, copy.deepcopy(handle.positions), observed, self.pid)
        )

    def _fail(self):
        self.ready = False
        if self._failure is None:
            self._failure = asyncio.create_task(self._recover_failure())

    async def _recover_failure(self):
        await kill_tree(self.process, self.tree)
        for future in self.actions.values():
            if not future.done():
                future.set_exception(EngineError("engine_lost"))
        for handle in list(self.active.values()):
            self._finish(handle, "engine_lost")

    async def close(self):
        self.closing = True
        self.ready = False
        for handle in list(self.active.values()):
            await handle.cancel("shutdown")
        if self.active:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*(h.wait() for h in list(self.active.values()))),
                    self.stop_timeout,
                )
            except TimeoutError:
                await kill_tree(self.process, self.tree)
                for handle in list(self.active.values()):
                    self._finish(handle, "shutdown")
        if self.process:
            if self.process.stdin:
                self.process.stdin.close()
            try:
                await asyncio.wait_for(self.process.wait(), self.stop_timeout)
            except TimeoutError:
                await kill_tree(self.process, self.tree)
        if self._failure:
            await self._failure
        for task in self.tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
        if self.tree:
            self.tree.close()
