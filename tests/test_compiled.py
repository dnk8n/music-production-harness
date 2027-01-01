"""librosa's functions are compiled by one process at a time (REQ-CAT-04)."""

from __future__ import annotations

import fcntl
import threading
from pathlib import Path

import pytest
from numba.core import event
from numba.core.compiler_lock import global_compiler_lock

from mph import compiled

HELD_UP_S = 0.1  # long enough to see that nobody got in
SOON_S = 30.0
ASKED = event.Event(compiled.COMPILING, event.EventStatus.START)  # type: ignore[no-untyped-call]


def taken(path: Path) -> bool:
    """Whether someone holds the file's lock: another open file is another process to it."""
    with path.open("rb") as mine:
        try:
            fcntl.flock(mine, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        return False


@pytest.mark.req("REQ-CAT-04")
def test_a_second_process_waits_until_the_first_has_saved_what_it_compiled(tmp_path: Path) -> None:
    install = tmp_path / "__init__.py"
    install.write_text("")
    first, second, inside = compiled.Turns(install), compiled.Turns(install), threading.Event()

    def compiles() -> None:
        second.on_start(ASKED)
        inside.set()

    first.on_start(ASKED)
    first.on_start(ASKED)  # numba takes its lock again inside it
    waiting = threading.Thread(target=compiles)
    waiting.start()
    first.on_end(ASKED)
    assert not inside.wait(HELD_UP_S) and taken(install)
    first.on_end(ASKED)
    assert inside.wait(SOON_S) and taken(install)
    second.on_end(ASKED)
    waiting.join()
    assert not taken(install)


@pytest.mark.req("REQ-CAT-04")
def test_mph_holds_its_installs_lock_whenever_numba_compiles() -> None:
    """What librosa needs compiled is loaded, or compiled and saved, inside numba's lock."""
    with global_compiler_lock:
        assert taken(Path(str(compiled.librosa.__file__)))


def test_an_install_that_cant_be_locked_still_compiles(tmp_path: Path) -> None:
    turns = compiled.Turns(tmp_path / "gone")
    turns.on_start(ASKED)
    turns.on_end(ASKED)
