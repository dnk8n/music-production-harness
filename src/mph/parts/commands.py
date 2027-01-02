"""`mph parts ...` (spec/components/briefs.md). Rendering only: the parts are
``registry.py`` and the backfill ``backfill.py``.

- ``list``: every part, Dean's and the user's own, or those that have the words
  asked for, and any that won't load.
- ``backfill``: parts from the takes Dean passed (REQ-PRT-03), into ``parts/``
  in the repo, or with ``--own`` into the first of ``[parts].folders``.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from collections.abc import Sequence
from contextlib import closing, nullcontext
from pathlib import Path

from mph import retention
from mph.bench import projects
from mph.catalogue import db
from mph.config import Config
from mph.parts import backfill, registry
from mph.query import readonly


def add_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    found = sub.add_parser("parts", help="parts: the music briefs are assembled from")
    found_sub = found.add_subparsers(dest="action", required=True)
    listed = found_sub.add_parser("list", help="every part, and any that won't load")
    listed.add_argument(
        "word", nargs="*", help="only those with every word in their id, styles or tags"
    )
    filled = found_sub.add_parser(
        "backfill", help="make parts from the takes Dean passed (3 stars or more)"
    )
    filled.add_argument("project", nargs="*", help="projects by id or name (default: every one on)")
    filled.add_argument(
        "--own", action="store_true", help="write into your first [parts].folders, not parts/"
    )


def dispatch(args: argparse.Namespace, cfg: Config) -> int:
    projects.use(projects.settings_of(cfg))
    if args.action == "list":
        return cmd_list(cfg, args.word)
    try:
        return cmd_backfill(cfg, args.project, own=args.own)
    except projects.ProjectError as exc:
        print(exc, file=sys.stderr)
        return 2


def cmd_list(cfg: Config, words: Sequence[str] = ()) -> int:
    found = registry.discover(cfg.parts.folders)
    asked = {word.lower() for word in words}
    chosen = [
        part
        for part in found.parts.values()
        if asked <= {*part.id.split("/"), *part.styles, *part.tags}
    ]
    for part in chosen:
        stars = "unrated" if part.stars is None else f"{part.stars}★"
        mine = ", yours" if part.own else ""
        styles = ", ".join(found_style for found_style in part.styles) or "no style"
        print(f"{part.id}  ({styles}; {stars}{mine})")
    if asked and not chosen:
        print(f"no part has all of these in its id, styles or tags: {', '.join(words)}")
    for problem in found.problems:
        print(f"! {problem}")
    return 1 if found.problems else 0


def cmd_backfill(cfg: Config, refs: list[str], *, own: bool) -> int:
    if own and not cfg.parts.folders:
        print("--own writes into a folder of your own: add one to [parts].folders", file=sys.stderr)
        return 2
    folder = cfg.parts.folders[0] if own else registry.ROOT
    renders = cfg.data_dir / retention.RENDERS
    catalogue = cfg.data_dir / db.FILENAME
    reading = closing(readonly.connect(catalogue)) if catalogue.is_file() else nullcontext(None)
    with reading as conn:
        takes = backfill.passed_takes(renders, conn, refs)
        done = [*backfill.rated_again(conn, folder), *backfill.backfill(takes, folder)]
    _show(done, folder, len(takes))
    return 0


def _show(done: list[backfill.Done], folder: Path, takes: int) -> None:
    for item in done:
        if item.action != "already had":
            print(f"{item.action} {item.part} ({item.take})")
    counts = Counter(item.action for item in done)
    print(
        f"{takes} passed takes: wrote {counts['wrote']} parts, added a take to "
        f"{counts['added the take to']}, {counts['already had']} already there, "
        f"{counts['changed the stars of']} rated otherwise since ({folder})"
    )
