"""Owned process-tree cleanup on POSIX and Windows; no shell invocation."""

import asyncio
import os
import signal

import psutil


def process_tree_memory(pid):
    """Sum sampled RSS for the owner and descendants; shared pages may be counted twice."""
    complete = True
    processes = []
    try:
        parent = psutil.Process(pid)
        processes.append(parent)
        processes.extend(parent.children(recursive=True))
    except psutil.Error:
        complete = False
    total, count = 0, 0
    for process in processes:
        try:
            total += process.memory_info().rss
            count += 1
        except psutil.Error:
            complete = False
    return {
        "rss_bytes": total if count else None,
        "process_count": count,
        "scope": "process_tree_sum",
        "complete": complete,
    }


class ProcessTree:
    """OS ownership survives parent exit: POSIX process group / Windows Job."""

    def __init__(self, pid):
        self.pid, self.job = pid, None
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            class Basic(ctypes.Structure):
                _fields_ = [
                    ("process_time", ctypes.c_int64),
                    ("job_time", ctypes.c_int64),
                    ("flags", wintypes.DWORD),
                    ("min_ws", ctypes.c_size_t),
                    ("max_ws", ctypes.c_size_t),
                    ("active", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t),
                    ("priority", wintypes.DWORD),
                    ("scheduling", wintypes.DWORD),
                ]

            class IO(ctypes.Structure):
                _fields_ = [
                    (name, ctypes.c_uint64)
                    for name in ["read_ops", "write_ops", "other_ops", "read", "write", "other"]
                ]

            class Extended(ctypes.Structure):
                _fields_ = [
                    ("basic", Basic),
                    ("io", IO),
                    ("process_memory", ctypes.c_size_t),
                    ("job_memory", ctypes.c_size_t),
                    ("peak_process", ctypes.c_size_t),
                    ("peak_job", ctypes.c_size_t),
                ]

            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            self.kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            self.kernel.CreateJobObjectW.restype = wintypes.HANDLE
            self.kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            self.kernel.OpenProcess.restype = wintypes.HANDLE
            self.kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            self.kernel.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
            self.kernel.SetInformationJobObject.argtypes = [
                wintypes.HANDLE,
                ctypes.c_int,
                ctypes.c_void_p,
                wintypes.DWORD,
            ]
            self.kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            job = self.kernel.CreateJobObjectW(None, None)
            handle = self.kernel.OpenProcess(0x0101, False, pid)
            info = Extended()
            info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            try:
                if not (
                    job
                    and handle
                    and self.kernel.SetInformationJobObject(
                        job, 9, ctypes.byref(info), ctypes.sizeof(info)
                    )
                    and self.kernel.AssignProcessToJobObject(job, handle)
                ):
                    if job:
                        self.kernel.CloseHandle(job)
                    raise OSError("process_tree_ownership_failed")
                self.job = job
            finally:
                if handle:
                    self.kernel.CloseHandle(handle)

    def kill(self):
        if self.job:
            self.kernel.TerminateJobObject(self.job, 1)
        elif os.name != "nt":
            try:
                os.killpg(self.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def close(self):
        self.kill()
        if self.job:
            self.kernel.CloseHandle(self.job)
            self.job = None


async def kill_tree(process, owner=None):
    if process is None:
        return
    if owner:
        owner.kill()
    try:
        parent = psutil.Process(process.pid)
        descendants = parent.children(recursive=True)
        targets = [*reversed(descendants), parent]
        for target in targets:
            try:
                target.kill()
            except psutil.NoSuchProcess:
                pass
        # asyncio owns/reaps the direct child; psutil must only wait on descendants.
        await asyncio.to_thread(psutil.wait_procs, descendants, timeout=2)
    except psutil.NoSuchProcess:
        pass
    await asyncio.wait_for(process.wait(), 3)
