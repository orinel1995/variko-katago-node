"""Local operator control mailbox; never rewrites configuration or opens a port."""

import asyncio
import json
import os
import tempfile
import uuid
from pathlib import Path

from variko_katago_node.config import ConfigError, load_config


def write_control(config_path, action):
    load_config(config_path)
    if action not in {"pause", "resume", "stop"}:
        raise ConfigError("invalid_control_action")
    path = Path(config_path).with_suffix(Path(config_path).suffix + ".control")
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(json.dumps({"id": uuid.uuid4().hex, "action": action}).encode())
        os.replace(temporary, path)
    except OSError:
        raise ConfigError("control_write_failed") from None
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)
    return {
        "status": "control_requested",
        "action": action,
        "note": "Applied when the running agent reads this local mailbox; not a stop acknowledgement.",
    }


async def watch_control(config_path, agent, stop):
    path = Path(config_path).with_suffix(Path(config_path).suffix + ".control")
    seen = None
    while not stop.is_set():
        try:
            if path.stat().st_size <= 512:
                data = json.loads(path.read_text())
                if isinstance(data.get("id"), str) and data["id"] != seen:
                    seen = data["id"]
                    if data.get("action") == "pause":
                        await agent.resources.pause()
                    elif data.get("action") == "resume":
                        agent.resources.resume()
                    elif data.get("action") == "stop":
                        stop.set()
                    if getattr(agent, "current", None):
                        await agent.current.availability()
                    elif hasattr(agent, "entries"):
                        for binding_agent, _stop, _task in list(agent.entries.values()):
                            if binding_agent.current:
                                await binding_agent.current.availability()
        except (OSError, ValueError, AttributeError):
            pass
        await asyncio.sleep(0.1)
