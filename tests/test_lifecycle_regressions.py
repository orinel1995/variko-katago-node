import asyncio
import os
import subprocess
import sys

import psutil
import pytest

from variko_katago_node.engine import Engine
from variko_katago_node.engine.process import kill_tree
from variko_katago_node.resources import Policy, Resources

Q = {"moves": [], "rules": "chinese", "komi": 7.5, "boardXSize": 9, "boardYSize": 9}
B = {"maxVisits": 30, "maxTime": 1}


def stopped(pid):
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


async def test_cancel_during_submit_retains_permit_until_target_terminal(fake_command, monkeypatch):
    async with Engine([*fake_command, "--delay", "0.5", "--cancel-delay", "0.12"]) as engine:
        owner = Resources(Policy(max_concurrent=2))
        write = engine._write
        submitted = asyncio.Event()

        async def delayed(data):
            await write(data)
            if "moves" in data:
                submitted.set()
                await asyncio.sleep(0.05)

        monkeypatch.setattr(engine, "_write", delayed)
        task = asyncio.create_task(owner.execute(engine, owner.admit(Q, B)))
        await submitted.wait()
        task.cancel()
        await asyncio.sleep(0.02)
        assert owner.used == 1
        with pytest.raises(asyncio.CancelledError):
            await task
        assert owner.used == 0
        assert not engine.active


async def test_process_tree_kills_descendants(tmp_path):
    child_pid = tmp_path / "child.pid"
    code = (
        "import subprocess,sys,time,pathlib; "
        "p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
        "pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(60)"
    )
    kwargs = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt"
        else {"start_new_session": True}
    )
    process = await asyncio.create_subprocess_exec(
        sys._base_executable, "-c", code, str(child_pid), **kwargs
    )
    try:
        async with asyncio.timeout(3):
            while not child_pid.exists():
                await asyncio.sleep(0.01)
        pid = int(child_pid.read_text())
        await kill_tree(process)
        assert process.returncode is not None
        assert stopped(pid)
    finally:
        await kill_tree(process)


async def test_permit_cannot_be_executed_twice(fake_command):
    owner = Resources(Policy())
    async with Engine([*fake_command, "--delay", "0.2"]) as engine:
        permit = owner.admit(Q, B)
        first = await owner.execute(engine, permit)
        with pytest.raises(ValueError, match="invalid_permit"):
            await owner.execute(engine, permit)
        assert (await first.wait()).reason == "completed"


async def test_parent_exit_cannot_leave_pipe_holding_descendant(fake_command, tmp_path):
    child_file = tmp_path / "engine-child.pid"
    engine = Engine([*fake_command, "--spawn-child-exit", str(child_file)], stop_timeout=0.1)
    await engine.start()
    try:
        handle = await engine.submit(Q, B)
        outcome = await asyncio.wait_for(handle.wait(), 3)
        assert outcome.reason == "engine_lost"
        child = int(child_file.read_text())
        assert stopped(child)
    finally:
        await engine.close()
        if child_file.exists() and psutil.pid_exists(int(child_file.read_text())):
            psutil.Process(int(child_file.read_text())).kill()
