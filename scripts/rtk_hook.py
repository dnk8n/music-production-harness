"""Hand an agent's Bash command to rtk before it runs, where rtk is installed (REQ-PRC-09).

Claude Code runs this before every Bash call (``.claude/settings.json``), with
the call as JSON on stdin. Where rtk (https://github.com/rtk-ai/rtk) is on the
PATH, rtk may rewrite the command so that its output comes back short: a test
run's failures with their assertions and none of its passing tests, a
one-line ``git status``. rtk's answer goes back to Claude Code as it is, and
Claude Code's own permission rules still judge the command rtk wrote.

It leaves alone the commands that rtk saves nothing on or shows too little of
(docs/research/agent-output-tools.md): reading and searching files, which
Claude Code may also count as reading the file, and diffs, logs and listings,
which rtk cuts without saying where the rest is. A command it can't read, a
missing rtk and any failure of rtk's all let the command run as it was
written: this hook never stops a command. ``MPH_RTK=0`` turns it off.

It runs on every Bash call, under whichever ``python3`` the machine has
(macOS's own is 3.9), so it uses the standard library alone.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys

# Commands, or a command and its first word, that rtk doesn't see.
LEFT_ALONE = (
    ("cat",),
    ("head",),
    ("tail",),
    ("grep",),
    ("rg",),
    ("ls",),
    ("diff",),
    ("git", "diff"),
    ("git", "show"),
    ("git", "log"),
)
# Words in front of a command that don't change which one runs.
WRAPPERS = {"builtin", "command", "env", "exec", "nice", "nohup", "noglob", "sudo", "time"}
# Options that take the next word as their value, before the command or subcommand they precede.
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
UV_VALUE_OPTIONS = {"--with", "--with-editable", "--with-requirements", "--python", "-p"}
UV_VALUE_OPTIONS |= {"--project", "--directory", "--package", "--group", "--extra", "--env-file"}
TIMEOUT_VALUE_OPTIONS = {"-s", "--signal", "-k", "--kill-after"}
OPERATOR = set("&|;()")
TIMEOUT = 5.0


def segments(command: str) -> list[list[str]]:
    """The words of each simple command in a shell command line, split at ``&&``, ``|``, ``;``
    and the like. Each line counts as its own command."""
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    found: list[list[str]] = [[]]
    for word in lexer:
        if set(word) <= OPERATOR:
            found.append([])
        else:
            found[-1].append(word)
    return [words for words in found if words]


def _is_assignment(word: str) -> bool:
    name, sep, _ = word.partition("=")
    return bool(sep) and name.isidentifier()


def _options_skipped(words: list[str], take_values: set[str]) -> list[str]:
    while words and words[0].startswith("-"):
        words = words[2:] if words[0] in take_values else words[1:]
    return words


def program(words: list[str]) -> list[str]:
    """The words from the program that runs onwards: without ``NAME=value`` in front, wrappers
    such as ``time``, ``timeout 60`` and ``uv run``, or git's own options before its
    subcommand."""
    rest = list(words)
    while rest:
        if _is_assignment(rest[0]) or rest[0] in WRAPPERS:
            rest = rest[1:]
        elif rest[:2] == ["uv", "run"]:
            rest = _options_skipped(rest[2:], UV_VALUE_OPTIONS)
        elif rest[0] == "timeout":  # then its options, and the time it may take
            rest = _options_skipped(rest[1:], TIMEOUT_VALUE_OPTIONS)[1:]
        else:
            break
    if rest[:1] == ["git"]:
        rest = ["git", *_options_skipped(rest[1:], GIT_VALUE_OPTIONS)]
    return rest


def leaves_alone(command: str) -> bool:
    """Whether rtk shouldn't see this command line: any part of it is one of LEFT_ALONE, or it
    can't be read as shell words."""
    try:
        parts = segments(command)
    except ValueError:
        return True
    return any(tuple(program(words)[: len(kept)]) == kept for words in parts for kept in LEFT_ALONE)


def main() -> int:
    """Pass the call to ``rtk hook claude`` and print its answer, or print nothing."""
    rtk = shutil.which("rtk")
    if os.environ.get("MPH_RTK") == "0" or rtk is None:
        return 0
    payload = sys.stdin.read()
    try:
        command = json.loads(payload)["tool_input"]["command"]
    except (ValueError, KeyError, TypeError):
        return 0
    if not isinstance(command, str) or leaves_alone(command):
        return 0
    try:
        # rtk is found on the PATH and given only the call Claude Code gave this hook.
        answer = subprocess.run(  # noqa: S603
            [rtk, "hook", "claude"],
            input=payload,
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    if answer.returncode == 0:
        sys.stdout.write(answer.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
