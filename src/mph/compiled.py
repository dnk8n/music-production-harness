"""librosa, whose functions one process at a time compiles (REQ-CAT-04).

librosa leaves its slow functions to numba, which compiles each at its first
call and saves it in the install for every later run. Some take two files: the
function, and a wrapper that calls it by a name numbered by the process that
compiled it. Two processes that compile one of those at once can leave one's
function beside the other's wrapper, and from then on every run in that
install dies where it calls it. numba makes each step whole with a lock, but
only among one process's threads. So while numba holds that lock, mph holds a
file's too: a second process waits, finds the function saved, and loads it.
The rest of mph takes librosa from this module alone.
"""

from __future__ import annotations

import fcntl
import threading
from contextlib import suppress
from pathlib import Path
from typing import BinaryIO

import librosa
from numba.core import event

__all__ = ["librosa"]

COMPILING = "numba:compiler_lock"  # numba says when it is about to take its lock, and has let go


class Turns(event.Listener):
    """Holds a file's lock while this process has numba's: its first thread in takes it,
    and the last one out lets it go, as the system does when a process dies."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._door = threading.Lock()
        self._inside = 0
        self._held: BinaryIO | None = None

    def on_start(self, _: event.Event) -> None:
        with self._door:
            self._inside += 1
            if self._inside == 1:
                with suppress(OSError):  # a disk that has no locks doesn't stop mph
                    self._held = self._path.open("rb")
                    fcntl.flock(self._held, fcntl.LOCK_EX)

    def on_end(self, _: event.Event) -> None:
        with self._door:
            self._inside -= 1
            if self._inside == 0 and self._held:
                self._held.close()
                self._held = None


# A file of the install that the functions are saved in, only read, stands for it.
event.register(COMPILING, Turns(Path(str(librosa.__file__))))  # type: ignore[no-untyped-call]
