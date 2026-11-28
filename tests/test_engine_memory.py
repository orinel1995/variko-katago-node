import asyncio
import os
import sys

import psutil


async def test_memory_snapshot_includes_engine_children():
    from variko_katago_node.engine.process import process_tree_memory

    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        "import sys; allocation=bytearray(b'x' * (64*1024*1024)); print('ready',flush=True); sys.stdin.read()",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        assert (await asyncio.wait_for(child.stdout.readline(), 5)).strip() == b"ready"
        minimum = (
            psutil.Process(os.getpid()).memory_info().rss
            + psutil.Process(child.pid).memory_info().rss
        )
        snapshot = process_tree_memory(os.getpid())
        assert snapshot["rss_bytes"] >= minimum - 1024 * 1024
        assert snapshot["process_count"] >= 2
        assert snapshot["scope"] == "process_tree_sum"
        assert snapshot["complete"] is True
    finally:
        child.stdin.close()
        await asyncio.wait_for(child.wait(), 5)
