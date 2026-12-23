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

# AppleScript's `choose folder` can't open over a browser that fills the screen, and macOS
# takes three seconds to bring its window to the front. This one is there at once, on every
# desktop, and has no icon in the Dock.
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
        raise FinderError(f"couldn't open the window to choose a {kind}: {asked.stderr[:SHOWN]}")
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
