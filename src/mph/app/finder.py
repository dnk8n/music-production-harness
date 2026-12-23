"""The Mac's own windows, opened for a page (spec/components/companion-app.md, REQ-UX-18):
one to choose a folder or a file in, and the Finder on a finished file.

A browser's own window for files keeps the path from the page, and a release needs one, so
Booth asks macOS for it with AppleScript. What the window says and where it opens reach the
script as its arguments, so nothing that anyone typed is ever read as a script.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from mph.proc import Runner

CHOOSE = """
on run argv
  set {theKind, theQuestion, theStart} to argv
  set startAt to (POSIX file theStart) as alias
  activate
  if theKind is "folder" then
    set theChoice to choose folder with prompt theQuestion default location startAt
  else
    set theChoice to choose file with prompt theQuestion default location startAt
  end if
  return POSIX path of theChoice
end run
"""
CANCELLED = "-128"  # AppleScript's number for somebody who pressed Cancel
SHOWN = 200  # characters of what macOS says went wrong


class FinderError(RuntimeError):
    """Why a window couldn't be opened, in a sentence for people."""


def can_choose(runner: Runner) -> bool:
    return runner.which("osascript") is not None


def choose(
    runner: Runner, kind: Literal["folder", "file"], question: str, start: Path
) -> Path | None:
    """The folder or the file that the user chose, or None when they closed the window.
    It opens at ``start``, or as near to it as there is a folder."""
    there = next(p for p in (start, *start.parents) if p.is_dir())
    asked = runner.run(["osascript", "-e", CHOOSE, kind, question, str(there)])
    if asked.ok and (chosen := asked.stdout.rstrip("\n")):
        return Path(chosen)
    if CANCELLED in asked.stderr:
        return None
    raise FinderError(f"couldn't open the window to choose a {kind}: {asked.stderr[:SHOWN]}")


def can_show(runner: Runner) -> bool:
    return runner.which("open") is not None


def show(runner: Runner, file: Path) -> None:
    """Opens the Finder on the folder a file is in, with the file selected."""
    if not file.exists():
        raise FinderError(f"{file.name} isn't in {file.parent} any more")
    if not runner.run(["open", "-R", str(file)]).ok:
        raise FinderError(f"couldn't open the Finder on {file}")
