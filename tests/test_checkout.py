"""The checkout a render names (REQ-BEN-03), and where its files can be read (REQ-REL-04)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from mph import checkout
from mph.proc import Result, SubprocessRunner
from tests.fake_setart import GitHub, github
from tests.fakes import FakeRunner

__all__ = ["github"]  # real git, on made-up repositories


def git(head: str, branch: str, changed: str, code: int = 0) -> FakeRunner:
    def answer(argv: Sequence[str]) -> Result:
        if "--abbrev-ref" in argv:
            return Result(0, branch)
        if "--porcelain" in argv:
            return Result(0, changed)
        return Result(code, head)

    return FakeRunner(responses={"git": answer})


@pytest.mark.req("REQ-BEN-03")
def test_a_render_names_the_commit_branch_and_uncommitted_changes(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    runner = git("c0ffee\n", "claude/stars\n", " M src/mph/bench/render.py\n")
    assert checkout.state(runner, tmp_path) == {
        "commit": "c0ffee",
        "branch": "claude/stars",
        "uncommitted": True,
    }
    assert runner.calls[0][0] == ("git", "-C", str(tmp_path), "rev-parse", "HEAD")
    detached = git("c0ffee\n", "HEAD\n", "")
    assert checkout.state(detached, tmp_path) == {
        "commit": "c0ffee",
        "branch": "",
        "uncommitted": False,
    }


@pytest.mark.req("REQ-BEN-03")
def test_outside_a_git_checkout_there_is_nothing_to_name(tmp_path: Path) -> None:
    runner = git("c0ffee\n", "main\n", "")
    assert checkout.state(runner, tmp_path) is None  # no .git here
    assert runner.calls == []
    (tmp_path / ".git").write_text("gitdir: elsewhere\n")  # a worktree's .git is a file
    assert checkout.state(git("", "", ""), tmp_path) is None  # git found no commit
    assert checkout.state(git("fatal: not a repo", "", "", code=128), tmp_path) is None


@pytest.mark.req("REQ-REL-04")
def test_a_link_is_given_only_to_what_github_has(tmp_path: Path, github: GitHub) -> None:
    git, there = SubprocessRunner(), github.make("someone/music")
    here = tmp_path / "here"
    assert git.run(["git", "clone", "-q", str(there), str(here)]).ok

    def head() -> str:
        return git.run(["git", "-C", str(here), "rev-parse", "HEAD"]).stdout.strip()

    pushed = head()
    assert checkout.published(git, pushed, here) is None  # it isn't a checkout from GitHub
    page = "https://github.com/someone/music"
    for address in (f"{page}.git", "git@github.com:someone/music.git", page):
        git.run(["git", "-C", str(here), "remote", "set-url", "origin", address])
        there_is = checkout.published(git, pushed, here)
        assert there_is is not None and there_is.page == page, address
    found = checkout.Published(git, pushed, page, here)
    assert found.link(here / "README.md") == f"{page}/blob/{pushed[:7]}/README.md"
    assert found.link(here / "albums") == f"{page}/tree/{pushed[:7]}/albums"
    (here / "new.toml").write_text("bpm = 120\n")
    assert found.link(here / "new.toml") == ""  # it isn't in that commit
    assert found.link(tmp_path / "elsewhere.toml") == ""
    git.run(["git", "-C", str(here), "add", "-A"])
    git.run(["git", "-C", str(here), "commit", "-q", "-m", "Not pushed"])
    assert head() != pushed and checkout.published(git, head(), here) is None
    for odd in ("", "main", "0" * 40):
        assert checkout.published(git, odd, here) is None
    assert checkout.published(git, pushed, tmp_path) is None  # no checkout
