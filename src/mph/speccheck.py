"""Deterministic gate for the spec (ADR-0006). Spec: spec/README.md.

This is the first, cheapest gate any spec change passes, before an advisory
LLM review or a human. It checks structure, not taste:

* every requirement/benchmark ID is defined exactly once,
* every one states a **Why** and a **Verify** method, but one struck through,
  which is retired: it keeps its ID and says why, and needs no Verify or test,
* every ID referenced anywhere (spec, code, tests, docs, example projects,
  skills, scripts) is defined, in the spec or, for a benchmark that ``mph
  assemble`` made in an example project, by the project's brief,
* every ADR declares a valid status,
* every ``Verify: test`` requirement in a ``built`` spec file is linked from a
  test (elsewhere it is reported as a warning, or an error with ``--strict``),
  and no retired one is,
* and every journey (``REQ-UX``) in a ``built`` spec file from an end-to-end
  test: one in a file marked ``e2e`` (REQ-APP-22).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from mph.brief import brief as briefs
from mph.brief.assembly import BLOCK, TRACK, benchmark_id

ITEM_ID = r"(?:REQ|BM)-[A-Z]{2,5}-\d{2}"
HEADING = re.compile(rf"^#{{2,4}} (~~)?({ITEM_ID})\b[:\s]*(.*?)(?:~~)?$", re.MULTILINE)
REFERENCE = re.compile(rf"\b({ITEM_ID}|ADR-\d{{4}})\b")
TEST_LINK = re.compile(rf"""mark\.req\(\s*["']({ITEM_ID})["']""")
ADR_FILE = re.compile(r"^(ADR-\d{4})-[a-z0-9-]+\.md$")
STATUS = re.compile(r"^\*\*Status:\*\*\s*(\w+)", re.MULTILINE)
JOURNEY = re.compile(r"^REQ-UX-\d{2}$")  # what Dean does in Booth, step by step
FILE_MARKS = re.compile(r"^pytestmark\s*=\s*(\[[^\]]*\]|[^\n]*)", re.MULTILINE)
VALID_STATUS = frozenset({"proposed", "accepted", "superseded", "rejected"})
VERIFY_METHODS = frozenset({"test", "listen", "measure", "inspect"})
# Everything else that names IDs: code, tests, docs, example projects, skills.
TEXT_FILES = (
    "src/**/*.py",
    "tests/**/*.py",
    "scripts/*",
    "*.md",
    ".github/**/*.md",
    ".claude/**/*.md",
    "docs/**/*.md",
    "examples/**/*.md",
    "examples/**/*.toml",
)
BRIEFS = ("examples/projects/*/brief.toml",)


@dataclass(frozen=True, slots=True)
class Item:
    id: str
    title: str
    file: Path
    why: bool
    verify: frozenset[str]
    built: bool = False  # the item's file declares **Status:** built
    retired: bool = False  # struck through: its ID stays, so nothing reuses it


@dataclass(slots=True)
class SpecReport:
    items: dict[str, Item] = field(default_factory=dict)
    adrs: set[str] = field(default_factory=set)
    errors: list[str] = field(default_factory=list)
    untested: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_items(path: Path, text: str) -> list[Item]:
    file_status = STATUS.search(text)
    built = bool(file_status and file_status.group(1).lower() == "built")
    matches = list(HEADING.finditer(text))
    items: list[Item] = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = text[match.end() : end]
        verify_line = re.search(r"\*\*Verify:\*\*\s*([^\n]*)", body)
        methods = (
            frozenset(
                word
                for word in re.findall(r"[a-z]+", verify_line.group(1).lower())
                if word in VERIFY_METHODS
            )
            if verify_line
            else frozenset()
        )
        retired = match.group(1) is not None
        title = match.group(3).strip()
        items.append(Item(match.group(2), title, path, "**Why:**" in body, methods, built, retired))
    return items


def _files(root: Path, patterns: Iterable[str]) -> list[Path]:
    return sorted(p for pattern in patterns for p in root.glob(pattern) if p.is_file())


def check(repo: Path) -> SpecReport:
    report = SpecReport()
    spec_files = _files(repo / "spec", ["**/*.md"])
    all_items = [
        item
        for f in spec_files
        for item in parse_items(f, f.read_text("utf-8"))
        if not _is_placeholder(item.id)
    ]
    for item_id, count in Counter(i.id for i in all_items).items():
        if count > 1:
            report.errors.append(f"{item_id} defined {count} times")
    for item in all_items:
        report.items.setdefault(item.id, item)
        where = item.file.relative_to(repo)
        if not item.why:
            report.errors.append(f"{item.id} ({where}) has no **Why:**")
        if not item.verify and not item.retired:
            report.errors.append(
                f"{item.id} ({where}) needs **Verify:** with one of {sorted(VERIFY_METHODS)}"
            )
    _check_adrs(repo, report)
    _check_references(repo, spec_files, report)
    _check_traceability(repo, report)
    return report


def _check_adrs(repo: Path, report: SpecReport) -> None:
    for path in _files(repo / "spec" / "decisions", ["ADR-*.md"]):
        match = ADR_FILE.match(path.name)
        if not match:
            report.errors.append(f"{path.name}: ADR files are named ADR-NNNN-kebab-title.md")
            continue
        report.adrs.add(match.group(1))
        status = STATUS.search(path.read_text("utf-8"))
        if not status or status.group(1).lower() not in VALID_STATUS:
            report.errors.append(f"{path.name}: needs **Status:** one of {sorted(VALID_STATUS)}")


def _briefed(repo: Path, report: SpecReport) -> set[str]:
    """The benchmarks of the example projects that come from a brief: it says what
    they are for, so the spec needs no entry for them (REQ-PRC-01)."""
    found = set()
    for path in _files(repo, BRIEFS):
        try:
            brief = briefs.load(path.parent)
        except briefs.BriefError as exc:
            report.errors.append(f"{path.relative_to(repo)}: {exc}")
            continue
        found |= {benchmark_id(brief, number) for number in (TRACK, BLOCK)}
    return found


def _check_references(repo: Path, spec_files: list[Path], report: SpecReport) -> None:
    code_files = _files(repo, TEXT_FILES)
    known = report.items.keys() | report.adrs | _briefed(repo, report)
    for path in [*spec_files, *code_files]:
        for line_no, line in enumerate(path.read_text("utf-8").splitlines(), start=1):
            for ref in REFERENCE.findall(line):
                if ref not in known and not _is_placeholder(ref):
                    report.errors.append(f"{path.relative_to(repo)}:{line_no} unknown ref {ref}")


DEMO = re.compile(r"^BM-DEMO[A-Z]?-\d{2}$")  # the demo library's made-up benchmarks


def _is_placeholder(ref: str) -> bool:
    """Examples in docs use zeroed IDs (REQ-XXX-00 style) that need not exist,
    and the demo library (REQ-APP-25) makes up benchmarks in areas that start
    with DEMO (REQ-PRC-01)."""
    return ref.endswith(("-00", "-0000")) or bool(DEMO.match(ref))


def is_end_to_end(test_file: str) -> bool:
    """Whether a test file's tests are all marked ``e2e`` (REQ-APP-22)."""
    return any("mark.e2e" in marks for marks in FILE_MARKS.findall(test_file))


def _check_traceability(repo: Path, report: SpecReport) -> None:
    tests = [p.read_text("utf-8") for p in _files(repo, ["tests/**/*.py"])]
    linked = {m for text in tests for m in TEST_LINK.findall(text)}
    journeys = {m for text in tests if is_end_to_end(text) for m in TEST_LINK.findall(text)}
    untested = [
        i
        for i in report.items.values()
        if "test" in i.verify and i.id not in linked and not i.retired
    ]
    report.untested = sorted(i.id for i in untested if not i.built)
    report.errors.extend(
        f"{i.id} is in a built spec but no test links it" for i in untested if i.built
    )
    report.errors.extend(
        f"{i.id} is retired, but a test still links it"
        for i in report.items.values()
        if i.retired and i.id in linked
    )
    report.errors.extend(
        f"{i.id} is a journey in a built spec but no e2e test links it"
        for i in report.items.values()
        if i.built and JOURNEY.match(i.id) and i.id in linked and i.id not in journeys
    )
