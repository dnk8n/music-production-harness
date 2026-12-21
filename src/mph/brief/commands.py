"""`mph brief ...` (spec/components/briefs.md). Rendering only: a brief is
``brief.py``, its gaps ``check.py`` and the parts ``mph.parts.registry``.

- ``new``: a new project's folder with its brief (REQ-BRF-01).
- ``check``: what a brief asks of mph that the parts can't supply (REQ-BRF-03).
  Exit 1 only when a brief can't be assembled at all; 2 for a brief that
  can't be read or a project that isn't there (REQ-CLI-03).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from mph.bench import projects, sc
from mph.brief import brief, check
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


def dispatch(args: argparse.Namespace, cfg: Config, ctx: Context) -> int:
    projects.use(projects.settings_of(cfg))
    try:
        if args.action == "new":
            return cmd_new(cfg, args.id, args.level, args.style, args.source)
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


def _folders(ref: str | None) -> list[Path]:
    chosen = projects.current()
    if ref is not None:
        return [chosen.find(ref).folder]
    return [p.folder for p in chosen.on() if brief.path_of(p.folder).is_file()]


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
    )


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
