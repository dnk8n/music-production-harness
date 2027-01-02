"""A stand-in for GitHub, its `gh`, and Setart run by uv (REQ-REL-08, REQ-REL-09).

git is the real one, on small repositories in a temporary folder: a github.com address is
turned into a path there, so nothing reaches the network.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from mph.proc import Result, SubprocessRunner

ADDRESS = "https://github.com/"
README = "| Album | |\n| --- | --- |\n| [old](albums/old/brief.md) | By hand |\n"
TOOLS = ("git", "uv", "gh", "ffmpeg")


@dataclass
class GitHub:
    """Runs what mph runs (mph.proc.Runner), against made-up repositories."""

    root: Path
    login: str = "someone"
    may_push: bool = False
    signed_in: bool = True
    tools: tuple[str, ...] = TOOLS
    offline: bool = False
    draws: bool = True
    calls: list[tuple[str, ...]] = field(default_factory=list)
    pulls: list[dict[str, str]] = field(default_factory=list)
    others: Mapping[str, Callable[[Sequence[str]], Result]] = field(default_factory=dict)
    git: SubprocessRunner = field(default_factory=SubprocessRunner)

    def run(
        self, argv: Sequence[str], *, interactive: bool = False, stdin: str | None = None
    ) -> Result:
        self.calls.append(tuple(argv))
        program = Path(argv[0]).name
        if program in self.others:
            return self.others[program](argv)
        if program not in self.tools:
            return Result(127, stderr=f"not found: {argv[0]}")
        answers = {"git": self._git, "uv": self._uv, "gh": self._gh}
        return answers[program](list(argv))

    def capture(self, argv: Sequence[str]) -> Result:
        return self.run(argv)

    def follow(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        found = self.run(argv)
        for line in found.stdout.splitlines():
            said(line)
        return found

    def which(self, name: str) -> str | None:
        return f"/bin/{name}" if name in self.tools else None

    # -- git, on the folder instead of the network ----------------------------------------

    def _git(self, argv: list[str]) -> Result:
        away = any(word.startswith(ADDRESS) for word in argv) or "origin" in argv
        if self.offline and away:
            return Result(128, stderr="fatal: could not resolve host: github.com")
        return self.git.run([word.replace(ADDRESS, f"{self.root}/") for word in argv])

    def make(self, repo: str, *, like: str = "") -> Path:
        """A repository on this GitHub, with one album in it, or a fork of another."""
        folder = self.root / f"{repo}.git"
        if like:
            self._must("git", "clone", "-q", "--bare", str(self.root / f"{like}.git"), str(folder))
            return folder
        work = self.root / "work" / repo
        (work / "albums" / "old").mkdir(parents=True)
        (work / "README.md").write_text(README)
        (work / "albums" / "old" / "brief.md").write_text("By hand.\n")
        self._must("git", "init", "-q", "-b", "main", str(work))
        self.commit(repo, "The first")
        self._must("git", "clone", "-q", "--bare", str(work), str(folder))
        self._must("git", "-C", str(work), "remote", "add", "origin", str(folder))
        return folder

    def commit(self, repo: str, message: str) -> None:
        work = self.root / "work" / repo
        self._must("git", "-C", str(work), "add", "-A")
        self._must("git", "-C", str(work), "commit", "-q", "-m", message)

    def _must(self, *argv: str) -> str:
        done = self.git.run(argv)
        assert done.ok, done.stderr
        return done.stdout

    def merge(self, repo: str, branch: str) -> None:
        """Merges a branch into the repository's main one, as its owner would."""
        folder = str(self.root / f"{repo}.git")
        self._must("git", "-C", folder, "update-ref", "refs/heads/main", f"refs/heads/{branch}")

    def files(self, repo: str, branch: str) -> dict[str, str]:
        git = ["git", "-C", str(self.root / f"{repo}.git")]
        names = self._must(*git, "ls-tree", "-r", "--name-only", branch).split()
        return {name: self._must(*git, "show", f"{branch}:{name}") for name in names}

    def log(self, repo: str, branch: str) -> list[str]:
        git = ["git", "-C", str(self.root / f"{repo}.git")]
        return self._must(*git, "log", "--format=%an <%ae> %s", branch).splitlines()

    # -- Setart, run by uv ----------------------------------------------------------------

    def _uv(self, argv: list[str]) -> Result:
        words = argv[argv.index("setart") + 1 :]
        said = {words[i]: words[i + 1] for i in range(len(words) - 1) if words[i][:2] == "--"}
        if not self.draws:
            return Result(2, stderr="setart: error: unrecognized arguments: --track")
        albums = Path(said["--albums"])
        if "new" in words:
            return self._new(albums, words[words.index("new") + 1], said)
        name = words[words.index("render") + 1]
        folder = albums / name.replace("-", "_")
        assert (folder / "track.py").is_file(), "an album is written before it is drawn"
        size = f"-x{said['--scale']}" if "--scale" in said else ""
        lines = []
        for seed in (words[i + 1] for i, word in enumerate(words) if word == "--seed"):
            picture = Path(said["--out"]) / folder.name / f"seed-{seed}{size}" / "cover.jpg"
            picture.parent.mkdir(parents=True)
            picture.write_bytes(picture_of(f"{name} {seed}{size}"))
            lines += [str(picture), f"rendered 1 artefact(s) in 0.1s -> {picture.parent}"]
        return Result(0, "\n".join(lines))

    def _new(self, albums: Path, name: str, said: Mapping[str, str]) -> Result:
        track = json.loads(Path(said["--track"]).read_text())
        folder = albums / name.replace("-", "_")
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "track.py").write_text(f"TRACK = {track!r}\n")
        (folder / "brief.md").write_text(f"# {track['title']}\n\nSeed {said['--seed']}\n")
        readme = albums.parent / "README.md"
        if readme.is_file():
            row = f"| [{folder.name}](albums/{folder.name}/brief.md) | {track['title']} |\n"
            old = readme.read_text().replace(row, "")
            readme.write_text(old + row)
        return Result(0, f"created {folder}")

    # -- GitHub's own command --------------------------------------------------------------

    def _gh(self, argv: list[str]) -> Result:
        if not self.signed_in or self.offline:
            return Result(4, stderr="To get started with GitHub CLI, please run:  gh auth login")
        assert argv[1] == "api", argv
        said = dict(w.split("=", 1) for i, w in enumerate(argv) if argv[i - 1] in ("-f", "-F"))
        path = next(w for w in argv[2:] if w == "user" or w.startswith("repos/"))
        method = argv[argv.index("-X") + 1] if "-X" in argv else "GET"
        if path == "user":
            return Result(0, f"{self.login} 42\n")
        repo = re.fullmatch(r"repos/([^/]+/[^/]+)(/.+)?", path)
        assert repo is not None, path
        if repo[2] is None:
            return Result(0, f"main {str(self.may_push).lower()}\n")
        if repo[2] == "/forks" and method == "POST":
            mine = f"{self.login}/{repo[1].split('/')[1]}"
            if not (self.root / f"{mine}.git").is_dir():
                self.make(mine, like=repo[1])
            return Result(0, mine + "\n")
        assert repo[2] == "/pulls", path
        return self._pulls(repo[1], method, said)

    def _pulls(self, repo: str, method: str, said: dict[str, str]) -> Result:
        if method == "GET":
            there = [p["url"] for p in self.pulls if p["head"] == said["head"] and p["open"]]
            return Result(0, "".join(there) + "\n")
        url = f"{ADDRESS}{repo}/pull/{len(self.pulls) + 1}"
        self.pulls.append({**said, "repo": repo, "url": url, "open": "yes"})
        return Result(0, url + "\n")


def picture_of(says: str, side: int = 600) -> bytes:
    """What passes for a JPEG: its start, a frame header, and some text."""
    frame = bytes([0xFF, 0xC0, 0, 11, 8, *side.to_bytes(2), *side.to_bytes(2), 3, 0, 0])
    return b"\xff\xd8" + frame + says.encode()


@pytest.fixture
def github(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> GitHub:
    """A GitHub with Setart on it, where nobody's own git settings count."""
    settings = tmp_path / "gitconfig"
    settings.write_text(
        '[user]\nname = Owner\nemail = owner@example.org\n[protocol "file"]\nallow = always\n'
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    made = GitHub(tmp_path / "github")
    made.make("dnk8n/setart")
    return made


def track_file(folder: Path, **said: Any) -> Path:
    path = folder / "track.json"
    path.write_text(json.dumps({"title": "Night bus", **said}))
    return path
