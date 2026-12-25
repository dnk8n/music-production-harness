"""CI's main check and the push hook run the same tests, side by side
(spec/process/engineering.md: REQ-ENG-07, REQ-ENG-12)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def pytest_args(line: str) -> list[str]:
    """What ``uv run pytest`` is given in ``line``."""
    words = shlex.split(line)
    return words[words.index("pytest") + 1 :]


def hook() -> list[str]:
    text = (REPO / ".pre-commit-config.yaml").read_text("utf-8")
    (entry,) = re.findall(r"^\s+entry: (uv run pytest .*)$", text, re.MULTILINE)
    return pytest_args(entry)


def main_check() -> list[str]:
    text = (REPO / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    checks = text.split("\n  browser:")[0]  # the jobs after it test Booth in browsers
    (run,) = re.findall(r"^\s+run: (uv run pytest .*)$", checks, re.MULTILINE)
    return pytest_args(run)


def given(args: list[str], option: str) -> str:
    return args[args.index(option) + 1]


@pytest.mark.req("REQ-ENG-07")
@pytest.mark.req("REQ-ENG-12")
def test_ci_and_the_push_hook_run_the_same_tests_side_by_side() -> None:
    for args in (hook(), main_check()):
        assert (given(args, "-n"), given(args, "--dist")) == ("auto", "worksteal")
        assert "--cov=mph" in args  # and the gate in pyproject.toml
    assert given(hook(), "-m") == given(main_check(), "-m")
