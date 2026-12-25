"""The one place that spawns external processes.

Everything else depends on the ``Runner`` protocol so tests can substitute a
fake and never touch the real system (REQ-ENG-03).
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class Result:
    code: int
    stdout: str = ""
    stderr: str = ""
    data: bytes = b""  # raw stdout, filled only by ``capture``

    @property
    def ok(self) -> bool:
        return self.code == 0


class Runner(Protocol):
    def run(
        self, argv: Sequence[str], *, interactive: bool = False, stdin: str | None = None
    ) -> Result: ...

    def capture(self, argv: Sequence[str]) -> Result:
        """Run and keep stdout as raw bytes in ``Result.data`` (e.g. decoded audio)."""
        ...

    def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        """Run and hand on each line of its output as it comes, its errors among them.
        ``Result.stdout`` is all of it."""
        ...

    def which(self, name: str) -> str | None: ...


# What git tells the programs it starts, such as a hook, of its own repository
# (`git rev-parse --local-env-vars`). It outweighs `git -C`, so a git of mph's would work in
# that repository in place of the one it names (REQ-ENG-03).
OF_ONE_REPOSITORY = frozenset(
    {"GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"}
    | {"GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NO_REPLACE_OBJECTS"}
    | {"GIT_REPLACE_REF_BASE", "GIT_GRAFT_FILE", "GIT_SHALLOW_FILE", "GIT_PREFIX", "GIT_CONFIG"}
    | {"GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT"}
)


def _environment() -> dict[str, str]:
    """What the programs that mph starts are told: all that mph was, but for that."""
    return {name: said for name, said in os.environ.items() if name not in OF_ONE_REPOSITORY}


class SubprocessRunner:
    """Runs argv lists (never shell strings) with a hard timeout."""

    def __init__(self, timeout_s: float = 30.0) -> None:
        self._timeout_s = timeout_s

    def run(
        self, argv: Sequence[str], *, interactive: bool = False, stdin: str | None = None
    ) -> Result:
        """``interactive`` inherits the terminal (installers); ``stdin`` feeds input
        privately, e.g. secrets to ``security -i``, never via argv."""
        if interactive:
            return Result(subprocess.run(list(argv), check=False, env=_environment()).returncode)
        try:
            completed = subprocess.run(
                list(argv),
                check=False,
                capture_output=True,
                text=True,
                input=stdin,
                timeout=self._timeout_s,
                env=_environment(),
            )
        except FileNotFoundError:
            return Result(127, stderr=f"not found: {argv[0]}")
        except subprocess.TimeoutExpired:
            return Result(124, stderr=f"timed out after {self._timeout_s}s: {argv[0]}")
        return Result(completed.returncode, completed.stdout, completed.stderr)

    def capture(self, argv: Sequence[str]) -> Result:
        try:
            completed = subprocess.run(
                list(argv),
                check=False,
                capture_output=True,
                timeout=self._timeout_s,
                env=_environment(),
            )
        except FileNotFoundError:
            return Result(127, stderr=f"not found: {argv[0]}")
        except subprocess.TimeoutExpired:
            return Result(124, stderr=f"timed out after {self._timeout_s}s: {argv[0]}")
        stderr = completed.stderr.decode("utf-8", "replace")
        return Result(completed.returncode, stderr=stderr, data=completed.stdout)

    def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        try:
            process = subprocess.Popen(
                list(argv),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=_environment(),
            )
        except FileNotFoundError:
            return Result(127, stderr=f"not found: {argv[0]}")
        late = threading.Event()

        def stop() -> None:
            late.set()
            process.kill()

        timer = threading.Timer(self._timeout_s, stop)
        timer.start()
        lines = []
        with process:
            try:
                for line in process.stdout or ():
                    lines.append(line)
                    said(line.rstrip("\n"))
                code = process.wait()
            except BaseException:  # ``said`` failed, or somebody pressed Ctrl-C
                process.kill()
                raise
            finally:
                timer.cancel()
        if late.is_set():
            return Result(124, "".join(lines), f"timed out after {self._timeout_s}s: {argv[0]}")
        return Result(code, "".join(lines))

    def which(self, name: str) -> str | None:
        return shutil.which(name)
