"""The git checkout mph runs from, for render reports to name (REQ-BEN-03).

Threads render from the branches they work on (REQ-QRY-09), so each report
names the commit it was rendered from, its branch, and whether the checkout
had uncommitted changes. That links a rating to the change that answered it
(REQ-FBK-06). Git runs through the ``Runner`` seam (REQ-ENG-03), and outside
a git checkout there is nothing to name.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from mph.proc import Runner

ROOT = Path(__file__).resolve().parents[2]  # src/mph/checkout.py -> the repo
GITHUB = re.compile(r"(?:https://|ssh://git@|git@)github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?")
COMMIT = re.compile(r"[0-9a-f]{7,64}")
SHORT = 7  # characters of a commit that GitHub takes in a link


def state(runner: Runner, root: Path = ROOT) -> dict[str, object] | None:
    """The commit, branch ("" when detached) and whether anything tracked is
    changed but not committed; None when ``root`` isn't a git checkout."""
    if not (root / ".git").exists():  # a folder, or a file in a worktree
        return None
    git = ["git", "-C", str(root)]
    head = runner.run([*git, "rev-parse", "HEAD"])
    commit = head.stdout.strip() if head.ok else ""
    if not commit:
        return None
    branch = runner.run([*git, "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    changed = runner.run([*git, "status", "--porcelain", "--untracked-files=no"]).stdout
    return {
        "commit": commit,
        "branch": "" if branch == "HEAD" else branch,
        "uncommitted": bool(changed.strip()),
    }


@dataclass(frozen=True, slots=True)
class Published:
    """A commit that anyone can open on GitHub (REQ-REL-04)."""

    runner: Runner
    commit: str
    page: str  # the repository's, "https://github.com/dnk8n/music-production-harness"
    root: Path = ROOT

    def link(self, path: Path) -> str:
        """Where a file or a folder of the checkout can be read as it was at this commit,
        or "" when it isn't in it."""
        whole = path.resolve()
        if not whole.is_relative_to(self.root):
            return ""
        inside = whole.relative_to(self.root).as_posix()
        git = ["git", "-C", str(self.root), "cat-file", "-t", f"{self.commit}:{inside}"]
        found = self.runner.run(git)
        kind = {"blob": "blob", "tree": "tree"}.get(found.stdout.strip()) if found.ok else None
        return f"{self.page}/{kind}/{self.commit[:SHORT]}/{inside}" if kind else ""


def published(runner: Runner, commit: str, root: Path = ROOT) -> Published | None:
    """The commit as GitHub has it: one that a branch fetched from there holds. None when
    this checkout doesn't know that it was pushed, or isn't of a repository on GitHub."""
    if not COMMIT.fullmatch(commit) or not (root / ".git").exists():
        return None
    git = ["git", "-C", str(root)]
    origin = GITHUB.fullmatch(runner.run([*git, "remote", "get-url", "origin"]).stdout.strip())
    holds = runner.run([*git, "branch", "--remotes", "--contains", commit, "--list", "origin/*"])
    if origin is None or not holds.ok or not holds.stdout.strip():
        return None
    return Published(runner, commit, f"https://github.com/{origin[1]}", root)
