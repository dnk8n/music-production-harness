"""`mph brief ...` and `mph assemble` (spec/components/briefs.md). Rendering
only: a brief is ``brief.py``, its gaps ``check.py``, the parts
``mph.parts.registry`` and what they make ``assemble.py``.

- ``brief new``: a new project's folder with its brief (REQ-BRF-01).
- ``brief check``: what a brief asks of mph that the parts can't supply
  (REQ-BRF-03).
- ``brief log``: the runs made for briefs (REQ-BRF-05).
- ``assemble``: the project a brief asks for, written beside it (REQ-ASM-01),
  or with ``--explain`` why it is what it is, writing nothing (REQ-ASM-04). It
  keeps the parts it had, unless ``--fresh`` (REQ-ASM-16).

Exit 1 only when a brief can't be assembled at all; 2 for a brief that can't
be read or a project that isn't there (REQ-CLI-03).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from mph.bench import projects, ratings, sc
from mph.brief import assemble, brief, check, choose, explain, project, runs
from mph.brief.assembly import Assembly
from mph.brief.brief import BriefError
from mph.catalogue import db
from mph.components import Context
from mph.config import Config
from mph.parts import registry
from mph.query import Unanswerable, readonly
from mph.renoise import bridge


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    found = sub.add_parser(
        "brief",
        help="briefs: what to make, assembled from parts (spec/components/briefs.md)",
    )
    found_sub = found.add_subparsers(dest="action", required=True)
    made = found_sub.add_parser("new", help="a new project with its brief, in your first folder")
    made.add_argument("id", help="the project's id: lower-case words joined by hyphens")
    made.add_argument("--level", type=int, choices=(1, 2, 3), default=1)
    made.add_argument(
        "--style",
        action="append",
        default=[],
        metavar="NAME=WEIGHT",
        help="a style in the blend, such as detroit-techno=0.6 (repeat for each)",
    )
    made.add_argument("--source", default="", help="a song to remix, by its catalogue hash")
    checked = found_sub.add_parser(
        "check", help="what a brief asks for that mph's parts can't supply yet"
    )
    checked.add_argument("project", nargs="?", help="a project's id or name (default: every brief)")
    checked.add_argument("--json", action="store_true", help="machine-readable output")
    logged = found_sub.add_parser("log", help="the runs made for briefs, newest last")
    logged.add_argument("project", nargs="?", help="a project's id (default: every project)")
    made = sub.add_parser(
        "assemble", help="make a project from its brief and the parts, with no AI model"
    )
    made.add_argument(
        "project", nargs="?", help="a project's id or name (default: every brief of your own)"
    )
    made.add_argument(
        "--explain", action="store_true", help="say why each part was chosen, and write nothing"
    )
    made.add_argument(
        "--force", action="store_true", help="overwrite files someone changed since it wrote them"
    )
    made.add_argument(
        "--fresh", action="store_true", help="draw every part again, not keeping those it had"
    )


def dispatch(args: argparse.Namespace, cfg: Config, ctx: Context) -> int:
    projects.use(projects.settings_of(cfg))
    try:
        if args.command == "assemble":
            how = How(why=args.explain, force=args.force, fresh=args.fresh)
            return cmd_assemble(cfg, ctx, args.project, how)
        if args.action == "new":
            return cmd_new(cfg, args.id, args.level, args.style, args.source)
        if args.action == "log":
            return cmd_log(cfg, args.project)
        return cmd_check(cfg, ctx, args.project, as_json=args.json)
    except (BriefError, projects.ProjectError) as exc:
        print(exc, file=sys.stderr)
        return 2


def cmd_new(cfg: Config, project_id: str, level: int, styles: list[str], source: str) -> int:
    if not cfg.projects.folders:
        raise BriefError(
            "a new project goes in a folder of your own: add one to [projects].folders"
        )
    blend = {}
    for entry in styles:
        name, _, weight = entry.partition("=")
        try:
            blend[name.strip()] = float(weight) if weight else 1.0
        except ValueError as exc:
            raise BriefError(f"--style {entry}: give a weight such as {name}=0.6") from exc
    folder = brief.new(
        cfg.projects.folders[0], project_id, level=level, styles=blend, source=source
    )
    print(f"wrote {brief.path_of(folder)}")
    print(f"next: `mph brief check {project_id}` says what mph can't supply for it yet")
    return 0


def _folders(ref: str | None, *, examples: bool = True) -> list[Path]:
    chosen = projects.current()
    if ref is not None:
        return [chosen.find(ref).folder]
    on = [p for p in chosen.on() if examples or not p.example]
    return [p.folder for p in on if brief.path_of(p.folder).is_file()]


def cmd_check(cfg: Config, ctx: Context, ref: str | None, *, as_json: bool) -> int:
    folders = _folders(ref)
    parts = registry.discover(cfg.parts.folders)
    found = [_checked(cfg, ctx, folder, parts) for folder in folders]
    if as_json:
        print(json.dumps({"briefs": [c.to_dict() for c in found], "parts": list(parts.problems)}))
    else:
        _show(found, parts, ref)
    return 1 if any(c.blocked for c in found) else 0


def _checked(cfg: Config, ctx: Context, folder: Path, parts: registry.Registry) -> check.Checked:
    return check.check(
        brief.load(folder),
        parts,
        has_sound=_catalogue(cfg),
        installed=lambda engine: _installed(ctx, engine),
        stars_of=_stars(cfg),
    )


def cmd_log(cfg: Config, ref: str | None) -> int:
    project_id = projects.current().find(ref).id if ref else ""
    found = list(runs.read(cfg.data_dir, project_id))
    if not found:
        print(f"no runs yet{f' for {ref}' if ref else ''}: `mph assemble` adds one each time")
    for run in found:
        when = datetime.fromisoformat(run["time"]).astimezone().strftime("%Y-%m-%d %H:%M")
        gaps = run.get("gaps", [])
        said = f", {len(gaps)} gap{'' if len(gaps) == 1 else 's'}" if gaps else ""
        made = f"level {run['level']}, seed {run['seed']}, {len(run.get('parts', []))} parts{said}"
        print(f"{when}  {run['project']}: {run['by']}, {made}")
    return 0


@dataclass(frozen=True, slots=True)
class How:
    """How `mph assemble` was asked to assemble."""

    why: bool  # say why it is what it is, and write nothing
    force: bool  # overwrite what someone changed
    fresh: bool  # draw every part again


def cmd_assemble(cfg: Config, ctx: Context, ref: str | None, how: How) -> int:
    parts = registry.discover(cfg.parts.folders)
    folders = _folders(ref, examples=False)
    if not folders:
        print(
            "no project of yours has a brief: `mph brief new <id>` writes one "
            "(an example is assembled only when you name it)"
        )
    made = [_assembled(cfg, ctx, folder, parts, how) for folder in folders]
    for problem in parts.problems:
        print(f"! part {problem}")
    return 0 if all(made) else 1


def _assembled(cfg: Config, ctx: Context, folder: Path, parts: registry.Registry, how: How) -> bool:
    """Assemble one project, or explain it; False when its brief can't be."""
    checked = _checked(cfg, ctx, folder, parts)
    if checked.blocked:
        _show_one(checked)
        return False
    had = None if how.fresh else project.had(folder, checked.brief)
    found = assemble.assemble(
        checked.brief, parts, cfg.master, cfg.audio, stars_of=_stars(cfg), had=had
    )
    if how.why:
        print("\n".join(explain.lines(found)))
        print("  nothing written: `mph assemble` without --explain writes it")
        return True
    outcome = project.write(folder, found, force=how.force)
    runs.append(cfg.data_dir, runs.of_assembly(found, datetime.now(UTC)))
    _show_made(folder, found, outcome)
    return True


def _show_made(folder: Path, found: Assembly, outcome: project.Outcome) -> None:
    b, bars = found.brief, int(found.track["bars"])
    first, last = found.block
    lasts = explain.length(bars, found.bpm)
    print(f"{b.project}: level {b.level}, seed {b.seed}: {found.track_id}, {bars} bars ({lasts})")
    print(f"  its first block is {found.block_id}, bars {first} to {last}")
    wrote = [name for name, state in outcome.files.items() if state != project.KEPT]
    print(f"  in {folder}: {', '.join([*wrote, projects.ASSEMBLED_FILE])}")
    for name in outcome.kept:
        print(
            f"  ! {name} was changed since it was assembled, so it is kept: put the change in "
            "the brief ([parts], [tags] or [knobs]) or in a part and assemble again, or add "
            "--force to overwrite it"
        )
    for change in outcome.changes:
        print(f"  since the last time: {change}")
    if kept := explain.kept(found):
        parts = "1 part is" if kept == 1 else f"{kept} parts are"
        print(
            f"  {parts} kept from the last time, where its seed would draw another now: "
            f"`mph assemble {b.project} --fresh` draws them all again"
        )
    for line in explain.gaps(found):
        print(line)
    engine = b.engines[0]
    print(
        f"  next: `mph bench render {found.block_id} --variant {engine}`, then "
        f"`mph bench report {found.block_id}`; `mph assemble {b.project} --explain` says why"
    )


def _stars(cfg: Config) -> choose.StarsOf:
    """A part's stars: the catalogue's standing rating for each take it came from
    (REQ-FBK-02), or else the stars it recorded."""
    path = cfg.data_dir / db.FILENAME
    if not path.is_file():
        return choose.recorded_stars
    rated: dict[str, list[ratings.Rating]] = {}

    def history(benchmark: str) -> list[ratings.Rating]:
        if benchmark not in rated:
            try:
                with closing(readonly.connect(path)) as conn:
                    rated[benchmark] = ratings.history(conn, benchmark)
            except (Unanswerable, sqlite3.Error):
                rated[benchmark] = []
        return rated[benchmark]

    def stars_of(part: registry.Part) -> int | None:
        found = []
        for source in part.sources:
            own = [r for r in history(source.benchmark) if r.score_hash == source.score]
            stands = next((r for s in ("take", "all") for r in own if r.scope == s), None)
            stars = source.stars if stands is None or stands.cleared else stands.stars
            found += [] if stars is None else [stars]
        return max(found, default=None)

    return stars_of


def _installed(ctx: Context, engine: str) -> bool:
    """Whether an engine can render here, as `mph bench render` decides it."""
    if engine == "renoise":
        return bridge.status(ctx.host.home) == "ready"
    return sc.find_tools(ctx.runner) is not None


def _catalogue(cfg: Config) -> Callable[[str], bool] | None:
    """Whether the catalogue has a sound, read only; None before the first scan."""
    path = cfg.data_dir / db.FILENAME
    if not path.is_file():
        return None

    def has(digest: str) -> bool:
        try:
            with closing(readonly.connect(path)) as conn:
                row = conn.execute("SELECT 1 FROM asset WHERE hash = ?", (digest,)).fetchone()
        except Unanswerable:
            return False
        return row is not None

    return has


def _show_one(checked: check.Checked) -> None:
    b = checked.brief
    blend = ", ".join(f"{s} {w:.0%}" for s, w in b.styles.items()) or "a remix"
    print(f"{b.project}: level {b.level}, {blend}")
    if checked.forms:
        print(f"  forms: {', '.join(checked.forms)}")
    if checked.roles:
        print(f"  roles: {', '.join(checked.roles)}")
    for gap in checked.gaps:
        mark = "✗" if gap.blocking else "!"
        print(f"  {mark} {gap.what}\n      fill: {gap.fill}")
    if not checked.gaps:
        print("  ✓ the parts can supply everything it asks for")
    elif checked.blocked:
        print("  it can't be assembled until each ✗ is filled")


def _show(found: list[check.Checked], parts: registry.Registry, ref: str | None) -> None:
    if not found and ref is None:
        print("no project that is on has a brief: `mph brief new <id>` writes one")
    for checked in found:
        _show_one(checked)
    for problem in parts.problems:
        print(f"! part {problem}")
