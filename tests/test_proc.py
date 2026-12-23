"""The one place that spawns processes (REQ-ENG-03), on small real ones."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from mph.proc import OF_ONE_REPOSITORY, SubprocessRunner

TALKS = """
import sys, time
print("one", flush=True)
time.sleep(0.4)
print("two", file=sys.stderr, flush=True)
print("three")
sys.exit(3)
"""


@pytest.mark.req("REQ-ENG-03")
def test_a_followed_program_is_heard_line_by_line_as_it_talks() -> None:
    heard: list[tuple[str, float]] = []
    start = time.monotonic()
    found = SubprocessRunner().follow(
        [sys.executable, "-c", TALKS], lambda line: heard.append((line, time.monotonic() - start))
    )
    assert [line for line, _ in heard] == ["one", "two", "three"]  # its errors among them
    assert heard[1][1] - heard[0][1] > 0.2
    assert found.code == 3 and found.stdout == "one\ntwo\nthree\n"


@pytest.mark.req("REQ-ENG-03")
def test_a_followed_program_that_never_ends_is_stopped() -> None:
    forever = "import time; print('here', flush=True); time.sleep(60)"
    heard: list[str] = []
    found = SubprocessRunner(timeout_s=1.0).follow([sys.executable, "-c", forever], heard.append)
    assert heard == ["here"]
    assert found.code == 124 and "timed out after 1.0s" in found.stderr


@pytest.mark.req("REQ-ENG-03")
def test_a_followed_program_stops_when_nobody_can_hear_it() -> None:
    def deaf(line: str) -> None:
        raise RuntimeError(line)

    with pytest.raises(RuntimeError, match="one"):
        SubprocessRunner().follow([sys.executable, "-c", TALKS], deaf)
    missing = SubprocessRunner().follow(["mph-has-no-such-program"], deaf)
    assert missing.code == 127 and "not found" in missing.stderr


@pytest.mark.req("REQ-ENG-03")
def test_git_works_in_the_repository_it_is_told_even_under_another_ones_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A push from a worktree runs every test under a hook, which names its repository in
    GIT_DIR: `git -C` alone made and committed to that one (2026-12-23)."""
    hooked, mine = tmp_path / "hooked", tmp_path / "mine"
    runner = SubprocessRunner()
    assert runner.run(["git", "init", "-q", str(hooked)]).ok
    monkeypatch.setenv("GIT_DIR", str(hooked / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(hooked / ".git" / "index"))
    assert runner.run(["git", "init", "-q", str(mine)]).ok
    where = ["git", "-C", str(mine), "rev-parse", "--absolute-git-dir"]
    heard: list[str] = []
    assert runner.run(where).stdout.strip() == str(mine / ".git")
    assert runner.capture(where).data.decode().strip() == str(mine / ".git")
    assert runner.follow(where, heard.append).ok and heard == [str(mine / ".git")]
    named = runner.run(["git", "rev-parse", "--local-env-vars"]).stdout.split()
    assert set(named) <= OF_ONE_REPOSITORY  # a newer git may know more
