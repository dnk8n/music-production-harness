"""Health (spec/components/companion-app.md, REQ-UX-15): the doctor's findings, each problem
with its fix to copy; the config in use and the data folder; and the disk renders use,
with what ``mph prune`` would free (REQ-RET-07).

The doctor starts each tool to see that it works, which takes seconds, and a view must
be ready within one (REQ-APP-15). So it checks beside the page (``Checkup``): from when
the app starts, and again when asked. The page shows the last check, and says while it
checks. Like ``mph doctor``, nothing here changes anything.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from pathlib import Path

from mph import doctor, retention
from mph.app import views
from mph.app.views import Badge, Frame
from mph.components import Context
from mph.config import Config
from mph.secrets import SecretStore

LOG = logging.getLogger("mph.app")
SECTION = "health"
HEALTH = "/health"
PROGRESS = "/health/progress"
DOCTOR = "mph doctor"
PRUNE = "mph prune"
STATES = {  # how each finding is shown: its badge, and whether it is a problem
    doctor.Status.FAIL: (Badge("bad", "failed"), True),
    doctor.Status.WARN: (Badge("mid", "warning"), True),
    doctor.Status.OK: (Badge("ok", "ok"), False),
    doctor.Status.SKIP: (Badge("none", "not checked"), False),
}


@dataclass(frozen=True, slots=True)
class Checked:
    """One check: the doctor's report, and the disk renders use."""

    report: doctor.Report
    renders: int  # bytes under renders/
    freed: int  # bytes `mph prune` would free
    at: str  # when it was made, in UTC


Check = Callable[[], tuple[doctor.Report, int, int]]


def _now() -> datetime:
    return datetime.now(UTC)


class Checkup:
    """The doctor, beside the app: one check at a time, the last one kept."""

    def __init__(self, check: Check, clock: Callable[[], datetime] = _now) -> None:
        self._check = check
        self._clock = clock
        self._lock = threading.Lock()
        self._last: Checked | None = None
        self._checking = False
        self._broke = ""

    def start(self) -> bool:
        """Starts a check, unless one goes on."""
        with self._lock:
            if self._checking:
                return False
            self._checking = True
        threading.Thread(target=self._run, name="booth-doctor", daemon=True).start()
        return True

    def look(self) -> tuple[Checked | None, bool, str]:
        """The last check, whether one goes on now, and why the last one broke, if it did."""
        with self._lock:
            return self._last, self._checking, self._broke

    def _run(self) -> None:
        try:
            report, renders, freed = self._check()
            at = self._clock().isoformat(timespec="seconds").replace("+00:00", "Z")
            with self._lock:
                self._last, self._broke = Checked(report, renders, freed, at), ""
        except Exception as exc:  # the page says so, and the log has the rest
            LOG.exception("the doctor broke")
            with self._lock:
                self._broke = f"The check broke: {exc}. The details are in data_dir/logs/app.log."
        finally:
            with self._lock:
                self._checking = False


def unchecked() -> tuple[doctor.Report, int, int]:
    """No findings and no disk: for a Booth that was given no check, as in a test."""
    return doctor.Report(()), 0, 0


def checking(cfg: Config, ctx: Context, store: SecretStore | None) -> Check:
    """What a check does: ``mph doctor``, and the disk that ``mph status`` reports."""

    def check() -> tuple[doctor.Report, int, int]:
        report = doctor.run(cfg, ctx, store)
        tidy = retention.plan(cfg.data_dir, cfg.retention)
        return report, tidy.renders_size, tidy.size

    return check


# --- the view ---------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FindingRow:
    check: str  # what was checked: "component:renoise"
    badge: Badge  # "failed", "warning", "ok", "not checked"
    detail: str
    fix: str  # what puts it right, to copy; "" when nothing needs to
    problem: bool


@dataclass(frozen=True, slots=True)
class HealthView:
    frame: Frame
    checked: str  # when the last check was made, in words; "" before the first
    checked_iso: str
    checking: bool  # a check goes on now: the page asks every second until it ends
    broke: str  # why the last check broke, if it did
    problems: tuple[FindingRow, ...]
    fine: tuple[FindingRow, ...]
    counts: str  # "8 ok, 2 warnings, 1 failure"
    config: tuple[str, ...]  # the config files in use, first to last
    data_dir: str
    renders: str  # "Renders use 1.2 GB, and mph prune would free 300.0 MB."
    progress: str = PROGRESS
    doctor: str = DOCTOR
    prune: str = PRUNE

    @property
    def status(self) -> str:
        return "Checking…" if self.checking else ""


def health_view(cfg: Config, checkup: Checkup, home: Path, tz: tzinfo | None = None) -> HealthView:
    """Health as the last check left it."""
    last, going, broke = checkup.look()
    rows = tuple(_row(f) for f in last.report.findings) if last else ()
    problems = tuple(row for row in rows if row.problem)
    config = tuple(_tilde(home, path) for path in cfg.loaded_from)
    return HealthView(
        Frame("Health", SECTION),
        views.when(last.at, tz) if last else "",
        last.at if last else "",
        going,
        broke,
        problems,
        tuple(row for row in rows if not row.problem),
        counts(last.report) if last else "",
        config,
        _tilde(home, cfg.data_dir),
        _disk(last) if last else "",
    )


def counts(report: doctor.Report) -> str:
    """How the findings stand: "8 ok, 2 warnings, 1 failure"."""
    said = [
        f"{report.count(doctor.Status.OK)} ok",
        _plural(report.count(doctor.Status.WARN), "warning"),
        _plural(report.count(doctor.Status.FAIL), "failure"),
    ]
    return ", ".join(said)


def problems(report: doctor.Report) -> int:
    """The findings that need something done: failures and warnings."""
    return report.count(doctor.Status.FAIL) + report.count(doctor.Status.WARN)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def _row(found: doctor.Finding) -> FindingRow:
    badge, problem = STATES[found.status]
    return FindingRow(found.check, badge, found.detail, found.fix if problem else "", problem)


def _disk(last: Checked) -> str:
    renders, freed = retention.human(last.renders), retention.human(last.freed)
    if not last.freed:
        return f"Renders use {renders}, and {PRUNE} has nothing to free."
    return f"Renders use {renders}, and {PRUNE} would free {freed}."


def _tilde(home: Path, path: Path) -> str:
    if not path.is_relative_to(home):
        return str(path)
    return "/".join(("~", *path.relative_to(home).parts))
