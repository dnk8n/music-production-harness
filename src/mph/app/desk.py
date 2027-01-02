"""What Booth's own work needs: the forms and buttons that make something
(spec/components/companion-app.md: REQ-UX-03, REQ-UX-18, REQ-APP-26)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mph.app.jobs import Jobs
from mph.app.views import Library
from mph.config import Config
from mph.proc import Runner


@dataclass(frozen=True, slots=True)
class Desk:
    """Where the library is, and the tools to work on it."""

    cfg: Config
    lib: Library
    runner: Runner
    slow: Runner  # for a window that waits for its user
    jobs: Jobs
    home: Path  # where apps keep what they need, such as Renoise its tools
    tilde: Path  # the folder that ~ stands for in a path that the user types

    def path(self, text: str) -> Path | None:
        """A path as people write it: a whole one, or one from ~. None for anything else."""
        path = Path(text.strip())
        if path.parts[:1] == ("~",):
            path = self.tilde.joinpath(*path.parts[1:])
        return path if path.is_absolute() else None

    def written(self, path: Path) -> str:
        """A path as people write it."""
        if not path.is_relative_to(self.tilde):
            return str(path)
        return "/".join(("~", *path.relative_to(self.tilde).parts))
