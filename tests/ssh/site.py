"""Synthetic coordinator inside an isolated sshd container, never a site dependency."""

import asyncio
import json
import os
from http import HTTPStatus
from pathlib import Path

from variko_katago_node.reference.coordinator import Coordinator


class PathOnly(Coordinator):
    async def _auth(self, connection, request):
        if request.path != "/agent/v1":
            return connection.respond(HTTPStatus.FORBIDDEN, "route_required")
        return await super()._auth(connection, request)


async def main():
    async with PathOnly(port=8765, token=os.environ["KATAGO_SSH_TEST_TOKEN"]) as peer:
        node = await peer.next_node(timeout=90)
        await node.wait("availability", timeout=10)
        await node.assign("ssh-isolated", budget={"maxVisits": 1, "maxTime": 5})
        await node.wait("accepted", "ssh-isolated", timeout=10)
        result = await node.wait("result", "ssh-isolated", timeout=10)
        terminal = await node.wait("terminated", "ssh-isolated", timeout=10)
        await asyncio.to_thread(
            Path("/workspace/result.json").write_text,
            json.dumps(
                {
                    "hello": node.hello["type"] == "hello",
                    "path": node.socket.request.path,
                    "result": result["type"] == "result",
                    "terminal": terminal["reason"],
                }
            ),
            encoding="utf-8",
        )
        await asyncio.sleep(30)


asyncio.run(main())
