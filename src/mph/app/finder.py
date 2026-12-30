"""The Mac's own windows, opened for a page (spec/components/companion-app.md, REQ-UX-18):
one to choose a folder or a file in, and the Finder on a finished file.

A browser's own window for files keeps the path from the page, and a release needs one, so
Booth opens macOS's window itself, with a script that every Mac can run. What the window
says and where it opens reach the script as its arguments, so nothing that anyone typed is
ever read as a script.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from mph.proc import Runner

# macOS took three seconds to bring the window of AppleScript's `choose folder` to the front
# (Dean's Mac, 2026-12-23). This one is there in one, without an icon in the Dock, and asks
# to be on every desktop, and over a browser that fills the screen.
CHOOSE = """
ObjC.import("AppKit");
const NO_DOCK_ICON = 1, ON_EVERY_DESKTOP = 1 << 0, OVER_A_FULL_SCREEN = 1 << 8, OPEN = 1;
function run([kind, question, start]) {
  const app = $.NSApplication.sharedApplication;
  app.setActivationPolicy(NO_DOCK_ICON);
  const panel = $.NSOpenPanel.openPanel;
  panel.canChooseDirectories = kind === "folder";
  panel.canChooseFiles = kind === "file";
  panel.canCreateDirectories = true;
  panel.message = $(question);
  panel.prompt = $("Choose");
  panel.directoryURL = $.NSURL.fileURLWithPath($(start));
  panel.collectionBehavior = ON_EVERY_DESKTOP | OVER_A_FULL_SCREEN;
  app.activateIgnoringOtherApps(true);
  const pressed = panel.runModal;
  return pressed == OPEN ? ObjC.unwrap(panel.URL.path) : "";
}
"""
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
    script = ["osascript", "-l", "JavaScript", "-e", CHOOSE]
    asked = runner.run([*script, kind, question, str(there)])
    if not asked.ok:
        why = asked.stderr.strip()[:SHOWN]
        said = f": {why}" if why else ""  # macOS says nothing when something else ended the window
        raise FinderError(f"couldn't open the window to choose a {kind}{said}")
    chosen = asked.stdout.rstrip("\n")
    return Path(chosen) if chosen else None


def can_show(runner: Runner) -> bool:
    return runner.which("open") is not None


def show(runner: Runner, file: Path) -> None:
    """Opens the Finder on the folder a file is in, with the file selected."""
    if not file.exists():
        raise FinderError(f"{file.name} isn't in {file.parent} any more")
    if not runner.run(["open", "-R", str(file)]).ok:
        raise FinderError(f"couldn't open the Finder on {file}")
