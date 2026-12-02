"""One physical engine and resource controller for all independently fenced bindings."""

import asyncio

from variko_katago_node.agent import Agent, AuthenticationError
from variko_katago_node.engine import EngineError


class DeviceRuntime:
    def __init__(self, engine, resources, *, ssl_context=None, node_id=None, diagnostics=None):
        self.engine, self.resources, self.ssl_context = engine, resources, ssl_context
        engine.resources = resources
        self.entries = {}
        self.shutdown = asyncio.Event()
        self.monitor = None
        self.node_id = node_id
        self.diagnostics = diagnostics

    async def __aenter__(self):
        await self.engine.start()
        self.monitor = asyncio.create_task(self._monitor())
        return self

    async def __aexit__(self, *exc):
        self.shutdown.set()
        if self.monitor:
            self.monitor.cancel()
            await asyncio.gather(self.monitor, return_exceptions=True)
        await asyncio.gather(*(self.remove(k) for k in list(self.entries)))
        await self.engine.close()

    async def add(self, local_id, endpoint, token, *, observer=None, guard=None, number=None):
        if local_id in self.entries:
            return self.entries[local_id][0]
        agent = Agent(
            self.engine,
            self.resources,
            node_id=self.node_id or local_id,
            manage_engine=False,
            ssl_context=self.ssl_context,
            event_observer=observer,
            diagnostics=self.diagnostics,
            binding_number=number or 1,
        )
        stop = asyncio.Event()
        agent.admission_guard = guard
        task = asyncio.create_task(agent.run(endpoint, token, stop))
        self.entries[local_id] = (agent, stop, task)
        return agent

    async def remove(self, local_id):
        entry = self.entries.pop(local_id, None)
        if entry:
            agent, stop, task = entry
            stop.set()
            if agent.current:
                await agent.current.lost()
            await asyncio.gather(task, return_exceptions=True)

    async def _monitor(self):
        while not self.shutdown.is_set():
            if not self.engine.ready:
                if self.diagnostics:
                    self.diagnostics.record("engine", "engine_failed", "failed", code="engine_lost")
                previous = self.engine
                # Fence authority synchronously before any startup/replacement await.
                for agent, _stop, _task in list(self.entries.values()):
                    if agent.current:
                        await agent.current.lost()
                await previous.close()
                replacement = previous.replacement()
                try:
                    if self.diagnostics:
                        self.diagnostics.record("engine", "engine_starting", "started")
                    await replacement.start()
                except EngineError:
                    if self.diagnostics:
                        self.diagnostics.record(
                            "engine", "engine_failed", "failed", code="engine_startup_failed"
                        )
                    await asyncio.sleep(1)
                    continue
                self.engine = replacement
                if self.diagnostics:
                    self.diagnostics.record("engine", "engine_ready", "observed")
                for agent, _stop, _task in self.entries.values():
                    agent.engine = replacement
            await asyncio.sleep(0.02)

    def denied(self, local_id):
        entry = self.entries.get(local_id)
        return bool(
            entry
            and entry[2].done()
            and not entry[2].cancelled()
            and isinstance(entry[2].exception(), AuthenticationError)
        )
