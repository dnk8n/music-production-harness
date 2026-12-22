"""The repo's docs stay true (REQ-ENG-11). Spec: spec/process/engineering.md.

Every Markdown file is read the way GitHub shows it: each relative link
must lead to a file or folder in the repo, each link to a heading must name
one the page has, and each ``mph`` command in a shell block must parse with
mph's own command line. Shell blocks are fenced ``sh`` (or ``bash``,
``shell``, ``zsh``); in a ``console`` block only the lines after a ``$``
prompt are commands. Code is left out of the link check, so an example of
a link in code is never followed.
"""

from __future__ import annotations

import argparse
import contextlib
import functools
import io
import os
import re
import shlex
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

import pytest

from mph.cli import build_parser

REPO = Path(__file__).resolve().parents[1]
SHOWN_DOT_FOLDERS = frozenset({".claude", ".github"})  # other dot folders are tools' own
LOCAL_FOLDERS = frozenset({"build", "dist", "node_modules"})  # git ignores them, and /data/
FENCE = re.compile(
    r"^[ \t]*(?P<mark>`{3,}|~{3,})(?P<info>[^\n]*)\n(?P<body>.*?)^[ \t]*(?P=mark)[ \t]*$",
    re.MULTILINE | re.DOTALL,
)
INLINE_CODE = re.compile(r"`[^`\n]*`")
LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$", re.MULTILINE)
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")  # https:, mailto: and the like
SHELLS = frozenset({"sh", "bash", "shell", "zsh"})
OPERATOR = re.compile(r"^[;&|<>()]+$")  # ends a command: &&, |, ;, a redirect
ASSIGNMENT = re.compile(r"^[A-Za-z_]\w*=")  # HOME=/tmp/x before a command


def shown(folder: str, *, top: bool) -> bool:
    """Whether a folder holds the repo's docs, not a tool's or a checkout's own files."""
    if folder in SHOWN_DOT_FOLDERS:
        return True
    local = folder.startswith(".") or folder in LOCAL_FOLDERS or (top and folder == "data")
    return not local


def markdown_files(root: Path) -> list[Path]:
    """Every Markdown file under ``root``, in a stable order."""
    found: list[Path] = []
    for folder, subfolders, files in os.walk(root):
        top = Path(folder) == root
        subfolders[:] = sorted(name for name in subfolders if shown(name, top=top))
        found.extend(Path(folder, name) for name in sorted(files) if name.endswith(".md"))
    return found


def line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def blank(match: re.Match[str]) -> str:
    """Keep only a match's line breaks, so what follows keeps its line number."""
    return re.sub(r"[^\n]", " ", match.group(0))


def slug(heading: str) -> str:
    """A heading's anchor, spelt as GitHub spells it."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)  # a link keeps only its text
    text = re.sub(r"<[^>]+>", "", text).strip().lower()  # so does HTML
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


@functools.cache
def anchors(page: Path) -> frozenset[str]:
    """Every heading's anchor on a page; a repeated heading gets -1, -2, ..."""
    seen: Counter[str] = Counter()
    found: set[str] = set()
    for heading in HEADING.findall(FENCE.sub(blank, page.read_text("utf-8"))):
        name = slug(heading)
        found.add(f"{name}-{seen[name]}" if seen[name] else name)
        seen[name] += 1
    return frozenset(found)


def link_problem(page: Path, root: Path, target: str) -> str | None:
    """Why a link on ``page`` leads nowhere, or None when it leads somewhere."""
    if SCHEME.match(target):
        return None  # a web page or an address, which this doesn't follow
    path, _, heading = unquote(target).partition("#")
    if not path:
        dest = page
    elif path.startswith("/"):
        dest = (root / path.lstrip("/")).resolve()  # from the repo's top, as GitHub reads it
    else:
        dest = (page.parent / path).resolve()
    if not dest.is_relative_to(root) or not dest.exists():
        return "leads to no file in the repo"
    if heading and dest.suffix == ".md" and heading not in anchors(dest):
        return f"names no heading of {dest.relative_to(root)}"
    return None


def link_problems(page: Path, root: Path) -> list[str]:
    """Every link on ``page`` that leads nowhere, with its line."""
    text = INLINE_CODE.sub(blank, FENCE.sub(blank, page.read_text("utf-8")))
    where = page.relative_to(root)
    return [
        f"{where}:{line_of(text, link.start())}: {link.group(1)} {problem}"
        for link in LINK.finditer(text)
        if (problem := link_problem(page, root, link.group(1)))
    ]


def logical_lines(body: str, first: int) -> Iterator[tuple[int, str]]:
    """A block's lines, each ending in a backslash joined to the next, with
    the line each starts on."""
    start = first
    parts: list[str] = []
    for number, line in enumerate(body.splitlines(), first):
        if not parts:
            start = number
        if line.endswith("\\"):
            parts.append(line[:-1])
            continue
        parts.append(line)
        yield start, " ".join(parts)
        parts = []


def shell_lines(text: str) -> Iterator[tuple[int, str]]:
    """Each command line in a page's shell blocks, with the line it starts on."""
    for block in FENCE.finditer(text):
        language = (block["info"].split() or [""])[0].lower()
        if language not in SHELLS and language != "console":
            continue
        for number, line in logical_lines(block["body"], line_of(text, block.start("body"))):
            if language != "console":
                yield number, line
            elif line.startswith("$ "):
                yield number, line[2:]


def mph_args(words: list[str]) -> list[str] | None:
    """The arguments given to mph, alone or after ``uv run``, or None."""
    while words and ASSIGNMENT.match(words[0]):
        words = words[1:]
    if words[:1] == ["mph"]:
        return words[1:]
    if words[:2] == ["uv", "run"] and "mph" in words:
        return words[words.index("mph") + 1 :]
    return None


def mph_commands(line: str) -> Iterator[list[str]]:
    """The arguments of each mph command a shell line runs. Raises
    ValueError for a line the shell couldn't read, such as an open quote."""
    lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    command: list[str] = []
    for word in [*lexer, ";"]:
        if not OPERATOR.match(word):
            command.append(word)
            continue
        args = mph_args(command)
        if args is not None:
            yield args
        command = []


def parse_error(parser: argparse.ArgumentParser, args: list[str]) -> str | None:
    """What mph's command line says about ``args``, or None when it takes them."""
    said = io.StringIO()
    try:
        with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
            parser.parse_args(args)
    except SystemExit as stop:
        if stop.code:
            return said.getvalue().strip().splitlines()[-1]
    return None


def command_problems(page: Path, root: Path) -> list[str]:
    """Every mph command in ``page``'s shell blocks that mph refuses, with its line."""
    parser, where = build_parser(), page.relative_to(root)
    problems: list[str] = []
    for number, line in shell_lines(page.read_text("utf-8")):
        try:
            commands = list(mph_commands(line))
        except ValueError as error:
            problems.append(f"{where}:{number}: {line.strip()} ({error})")
            continue
        for args in commands:
            if said := parse_error(parser, args):
                problems.append(f"{where}:{number}: mph {shlex.join(args)} ({said})")
    return problems


@pytest.mark.req("REQ-ENG-11")
def test_every_link_in_the_docs_leads_somewhere() -> None:
    problems = [found for page in markdown_files(REPO) for found in link_problems(page, REPO)]
    assert problems == []


@pytest.mark.req("REQ-ENG-11")
def test_every_mph_command_in_the_docs_parses() -> None:
    problems = [found for page in markdown_files(REPO) for found in command_problems(page, REPO)]
    assert problems == []


@pytest.mark.req("REQ-ENG-11")
def test_the_docs_read_are_the_repo_s_own() -> None:
    pages = {page.relative_to(REPO).as_posix() for page in markdown_files(REPO)}
    assert {"README.md", "docs/tutorials/README.md", ".claude/skills/new-track/SKILL.md"} <= pages
    assert not [page for page in pages if page.startswith((".git/", ".venv/"))]


@pytest.mark.req("REQ-ENG-11")
def test_links_that_lead_nowhere_are_found(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    (root / "docs").mkdir()
    (root / "docs" / "guide.md").write_text("# Guide\n\n## Set up `mph`\n\n## Set up mph\n")
    page = root / "README.md"
    page.write_text(
        "# Top\n\n"
        "[ok](docs/guide.md#set-up-mph), [again](docs/guide.md#set-up-mph-1), [up](#top),\n"
        "[folder](docs/), [web](https://example.com/x.md), [mail](mailto:someone@example.com),\n"
        "[from the top](/docs/guide.md#guide) and `[in code](nowhere.md)`.\n\n"
        "```markdown\n[in a block](nowhere.md)\n```\n\n"
        "[gone](docs/missing.md) and [no heading](docs/guide.md#nothing)\n"
        "[outside](../elsewhere.md)\n"
    )
    assert link_problems(page, root) == [
        "README.md:11: docs/missing.md leads to no file in the repo",
        "README.md:11: docs/guide.md#nothing names no heading of docs/guide.md",
        "README.md:12: ../elsewhere.md leads to no file in the repo",
    ]


@pytest.mark.req("REQ-ENG-11")
def test_commands_mph_refuses_are_found(tmp_path: Path) -> None:
    root = tmp_path.resolve()
    page = root / "steps.md"
    page.write_text(
        "```sh\n"
        "uv sync && uv run mph doctor --json  # a comment\n"
        "uv run mph bench render BM-DRUM-02 \\\n"
        "  --variant supercollider\n"
        "HOME=/tmp/x mph status | head -5\n"
        "uv run mph bench render --colour red\n"
        "uv run mph catalogue sound <hash>\n"
        'uv run mph mcp call sound \'{"ref": "86b"}\n'
        "```\n\n"
        "```console\n$ uv run mph nonsense\nmph nonsense is what it printed\n```\n\n"
        "```\nuv run mph nonsense, in a block that isn't shell\n```\n"
    )
    found = command_problems(page, root)
    assert [problem.split(": ")[0] for problem in found] == [f"steps.md:{n}" for n in (6, 7, 8, 12)]
    assert "unrecognized arguments: --colour" in found[0]
    assert "No closing quotation" in found[2]
