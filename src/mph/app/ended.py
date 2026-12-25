"""What long work ended, kept for the header and the Inbox (spec/components/companion-app.md,
REQ-APP-26, REQ-UX-01; issue #112).

When a job beside the app ends (``mph.app.jobs``), what it was, whether it failed and why
go to ``data_dir/booth/ended.jsonl``, a line each, so the Inbox still has them after the
app starts again. Opening one from the header or the Inbox, or taking it off, adds a line
that says so, and it is shown no more. Booth alone writes the file, one line at a time.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph.app.jobs import About, Ending, Key, Step

LOG = logging.getLogger("mph.app")
FILE = Path("booth") / "ended.jsonl"
KEPT = 500  # the newest lines read back: what is older was opened long ago, or never will be
NONE_SAID = "it stopped without saying why"


def _now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class Ended:
    """A job that ended."""

    n: int  # its number, for the buttons beside it
    key: Key
    about: About
    steps: tuple[Step, ...]  # what it ran, to try again
    failed: bool
    why: str  # its command's last words, when it failed
    at: str  # when it ended, in UTC

    @property
    def said(self) -> str:
        return f"{self.about.failed}: {self.why}" if self.failed else self.about.done


class Log:
    """The work that ended, oldest first, and which of it has been seen."""

    def __init__(self, data_dir: Path, clock: Callable[[], datetime] = _now) -> None:
        self._file = data_dir / FILE
        self._clock = clock
        self._lock = threading.Lock()
        self._ended: dict[int, Ended] = {}
        self._seen: set[int] = set()
        self._read()

    def add(self, ending: Ending) -> Ended:
        """Notes that a job ended (``Jobs``' ``on_end``)."""
        why = (ending.last or NONE_SAID) if ending.failed else ""
        with self._lock:
            n = max(self._ended, default=0) + 1
            at = self._clock().isoformat(timespec="seconds").replace("+00:00", "Z")
            ended = Ended(n, ending.key, ending.about, ending.steps, ending.failed, why, at)
            self._ended[n] = ended
            self._write(_as_line(ended))
        return ended

    def seen(self, n: int) -> bool:
        """Notes that one was opened, or taken off; False when there is no such one."""
        with self._lock:
            if n not in self._ended or n in self._seen:
                return n in self._seen
            self._seen.add(n)
            self._write({"seen": n, "at": self._clock().isoformat(timespec="seconds")})
            return True

    def unseen(self) -> tuple[Ended, ...]:
        """What hasn't been opened or taken off, newest first."""
        with self._lock:
            return tuple(e for n, e in reversed(self._ended.items()) if n not in self._seen)

    def get(self, n: int) -> Ended | None:
        with self._lock:
            return self._ended.get(n)

    def newest(self) -> tuple[Ended, ...]:
        """Each job's last end, seen or not, newest first: what a job's own view shows."""
        with self._lock:
            last: dict[tuple[str, str], Ended] = {}
            for ended in self._ended.values():
                last.pop(ended.key, None)
                last[ended.key] = ended
            return tuple(reversed(last.values()))

    def _write(self, line: Mapping[str, Any]) -> None:
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            with self._file.open("a", encoding="utf-8") as out:
                out.write(json.dumps(line, ensure_ascii=False) + "\n")
        except OSError:  # it is still shown until the app stops
            LOG.exception("couldn't keep what ended in %s", self._file)

    def _read(self) -> None:
        try:
            lines = self._file.read_text("utf-8").splitlines()[-KEPT:]
        except OSError:  # none yet
            return
        for text in lines:
            try:
                line = json.loads(text)
                if "seen" in line:
                    self._seen.add(int(line["seen"]))
                else:
                    ended = _from_line(line)
                    self._ended[ended.n] = ended
            except (ValueError, KeyError, TypeError):  # a line cut short, or from elsewhere
                LOG.warning("skipped a line of %s", self._file)


def _as_line(ended: Ended) -> dict[str, Any]:
    return {
        "n": ended.n,
        "key": list(ended.key),
        "about": asdict(ended.about),
        "steps": [asdict(step) for step in ended.steps],
        "failed": ended.failed,
        "why": ended.why,
        "at": ended.at,
    }


def _from_line(line: Mapping[str, Any]) -> Ended:
    kind, subject = (str(part) for part in line["key"])
    about = About(**{name: str(value) for name, value in line["about"].items()})
    return Ended(
        int(line["n"]),
        (kind, subject),
        about,
        tuple(_step(step) for step in line["steps"]),
        bool(line["failed"]),
        str(line["why"]),
        str(line["at"]),
    )


def _step(step: Mapping[str, Any]) -> Step:
    words: Sequence[Any] = step["words"]
    fine: Sequence[Any] = step["fine"]
    return Step(
        tuple(str(w) for w in words),
        str(step["doing"]),
        bool(step["needed"]),
        tuple(int(code) for code in fine),
    )
