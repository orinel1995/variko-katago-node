"""Lifetime lock: separate CLI processes may not each load the device model."""

import os
from pathlib import Path

from variko_katago_node.pairing.contract import PairingError


class ExecutionLease:
    def __init__(self, directory):
        self.path = Path(directory) / "execution.lock"
        self.file = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        handle = self.path.open("a+b")
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            raise PairingError("device_already_running") from None
        self.file = handle
        return self

    def __exit__(self, *exc):
        if self.file:
            self.file.close()
            self.file = None
