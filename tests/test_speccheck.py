from __future__ import annotations

from pathlib import Path

import pytest

from mph import speccheck

# Fixture IDs are assembled at runtime so the real repo's spec check (which
# scans tests/ for references) doesn't mistake them for dangling references.
R1, R2, BM1, ADR9 = "REQ-" + "ABC-01", "REQ-" + "ABC-02", "BM-" + "ABC-01", "ADR-" + "0009"
MARK = 'pytest.mark.req("' + R1 + '")'

GOOD_ITEM = f"""### {R1}: Thing
Statement.
- **Why:** because.
- **Verify:** test
"""


def make_repo(tmp_path: Path, spec: str, test: str = "", adr: str | None = None) -> Path:
    (tmp_path / "spec" / "decisions").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "spec" / "a.md").write_text(spec)
    (tmp_path / "tests" / "test_x.py").write_text(test)
    if adr is not None:
        (tmp_path / "spec" / "decisions" / "ADR-0001-x.md").write_text(adr)
    return tmp_path


@pytest.mark.req("REQ-PRC-01")
def test_clean_spec_passes(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, GOOD_ITEM, MARK, "**Status:** accepted\n")
    report = speccheck.check(repo)
    assert report.ok, report.errors
    assert report.untested == []
    assert report.adrs == {"ADR-0001"}


@pytest.mark.req("REQ-PRC-01")
def test_missing_why_and_verify(tmp_path: Path) -> None:
    report = speccheck.check(make_repo(tmp_path, f"### {R1}: Thing\nNo reasons.\n"))
    assert any("no **Why:**" in e for e in report.errors)
    assert any("needs **Verify:**" in e for e in report.errors)


@pytest.mark.req("REQ-PRC-01")
@pytest.mark.req("REQ-PRC-02")
def test_a_struck_through_item_is_retired(tmp_path: Path) -> None:
    """Its ID stays, so nothing reuses it and a reference still finds it. It says
    why it was retired, and needs no Verify and no test."""
    retired = f"""**Status:** built

### ~~{R2}: Old thing~~
~~What it asked for.~~
- **Why:** nobody needs it now.
"""
    report = speccheck.check(make_repo(tmp_path, GOOD_ITEM + retired + f"See {R2}.\n", MARK))
    assert report.ok, report.errors
    assert report.untested == []
    item = report.items[R2]
    assert (item.retired, item.title, item.verify) == (True, "Old thing", frozenset())
    assert not report.items[R1].retired
    again = speccheck.check(make_repo(tmp_path / "b", retired + retired.replace("Old", "New")))
    assert f"{R2} defined 2 times" in again.errors
    reasons = retired.replace("- **Why:** nobody needs it now.\n", "")
    assert any(
        "has no **Why:**" in e for e in speccheck.check(make_repo(tmp_path / "c", reasons)).errors
    )
    linked = speccheck.check(make_repo(tmp_path / "d", retired, MARK.replace(R1, R2)))
    assert f"{R2} is retired, but a test still links it" in linked.errors


@pytest.mark.req("REQ-PRC-01")
def test_duplicate_ids(tmp_path: Path) -> None:
    report = speccheck.check(make_repo(tmp_path, GOOD_ITEM + GOOD_ITEM))
    assert any("defined 2 times" in e for e in report.errors)


@pytest.mark.req("REQ-PRC-01")
def test_dangling_reference(tmp_path: Path) -> None:
    report = speccheck.check(make_repo(tmp_path, GOOD_ITEM + f"See {R2} and {ADR9}.\n"))
    assert sum("unknown ref" in e for e in report.errors) == 2


@pytest.mark.req("REQ-PRC-01")
@pytest.mark.parametrize(
    "where",
    [
        "docs/a.md",
        "examples/projects/p/README.md",
        "examples/projects/p/project.toml",
        ".claude/skills/s/SKILL.md",
        "scripts/check",
    ],
)
def test_references_checked_beyond_code(tmp_path: Path, where: str) -> None:
    # Docs, example projects, skills and scripts name IDs too, and a reader
    # following one there must find it in the spec.
    repo = make_repo(tmp_path, GOOD_ITEM, MARK)
    (repo / where).parent.mkdir(parents=True, exist_ok=True)
    (repo / where).write_text(f"See {R2}.\n")
    assert speccheck.check(repo).errors == [f"{where}:1 unknown ref {R2}"]


@pytest.mark.req("REQ-PRC-01")
def test_an_example_projects_brief_defines_its_benchmarks(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, GOOD_ITEM, MARK)
    folder = repo / "examples" / "projects" / "night-drive"
    folder.mkdir(parents=True)
    track, block, other = (f"BM-{'NGT'}-{n}" for n in ("05", "01", "02"))
    (folder / "README.md").write_text(f"{track}, and its block {block}.\n{other} isn't its own.\n")
    unread = [f"examples/projects/night-drive/README.md:{n} unknown ref" for n in (1, 1, 2)]
    refs = (track, block, other)
    without = [f"{where} {ref}" for where, ref in zip(unread, refs, strict=True)]
    assert speccheck.check(repo).errors == without
    brief = folder / "brief.toml"
    brief.write_text('level = 1\ncode = "NGT"\nstyles = { detroit-techno = 1 }\n')
    assert speccheck.check(repo).errors == without[2:]
    brief.write_text("level = 9\n")
    broken = speccheck.check(repo).errors
    assert broken[0].startswith("examples/projects/night-drive/brief.toml: brief.toml: ")
    assert broken[1:] == without


@pytest.mark.req("REQ-PRC-01")
def test_placeholder_refs_allowed(tmp_path: Path) -> None:
    report = speccheck.check(make_repo(tmp_path, GOOD_ITEM + "Format: REQ-XXX-00\n", MARK))
    assert report.ok, report.errors


@pytest.mark.req("REQ-PRC-01")
@pytest.mark.parametrize(
    ("name", "body", "message"),
    [
        ("ADR-0001-x.md", "no status", "needs **Status:**"),
        ("ADR-0001-x.md", "**Status:** maybe", "needs **Status:**"),
        ("ADR-1-Bad.md", "**Status:** accepted", "named ADR-NNNN"),
    ],
)
def test_adr_rules(tmp_path: Path, name: str, body: str, message: str) -> None:
    repo = make_repo(tmp_path, GOOD_ITEM)
    (repo / "spec" / "decisions" / name).write_text(body)
    assert any(message in e for e in speccheck.check(repo).errors)


@pytest.mark.req("REQ-PRC-02")
def test_untested_requirement_reported(tmp_path: Path) -> None:
    report = speccheck.check(make_repo(tmp_path, GOOD_ITEM))
    assert report.untested == [R1]
    assert report.ok  # untested is a warning unless --strict


@pytest.mark.req("REQ-PRC-02")
def test_listen_only_items_need_no_test(tmp_path: Path) -> None:
    spec = f"### {BM1}: Groove\n- **Why:** x\n- **Verify:** listen, measure\n"
    assert speccheck.check(make_repo(tmp_path, spec)).untested == []


def test_verify_methods_parsed() -> None:
    items = speccheck.parse_items(Path("a.md"), GOOD_ITEM.replace("test", "Measure, listen"))
    assert items[0].verify == frozenset({"measure", "listen"})


@pytest.mark.req("REQ-PRC-02")
def test_untested_item_in_built_spec_is_an_error(tmp_path: Path) -> None:
    report = speccheck.check(make_repo(tmp_path, "**Status:** built\n\n" + GOOD_ITEM))
    assert not report.ok
    assert any("built spec but no test" in e for e in report.errors)


UX = "REQ-" + "UX-01"
JOURNEY = f"""**Status:** built

### {UX}: Rate a take
1. Dean does this.
- **Why:** because.
- **Verify:** test
"""


@pytest.mark.req("REQ-APP-22")
@pytest.mark.parametrize(
    ("test", "ok"),
    [
        (f'pytestmark = pytest.mark.e2e\n@pytest.mark.req("{UX}")\n', True),
        (f'pytestmark = [pytest.mark.browser, pytest.mark.e2e]\nmark.req("{UX}")\n', True),
        (
            f'pytestmark = [\n    pytest.mark.browser,\n    pytest.mark.e2e,\n]\nmark.req("{UX}")',
            True,
        ),
        (f'pytestmark = pytest.mark.browser\n@pytest.mark.req("{UX}")\n', False),
        (f'@pytest.mark.req("{UX}")\n', False),
    ],
)
def test_a_journey_in_a_built_spec_needs_an_end_to_end_test(
    tmp_path: Path, test: str, ok: bool
) -> None:
    report = speccheck.check(make_repo(tmp_path, JOURNEY, test))
    assert report.ok is ok, report.errors
    if not ok:
        assert report.errors == [f"{UX} is a journey in a built spec but no e2e test links it"]


@pytest.mark.req("REQ-APP-22")
def test_a_journey_in_a_draft_spec_needs_no_end_to_end_test_yet(tmp_path: Path) -> None:
    draft = JOURNEY.replace("**Status:** built", "**Status:** draft")
    assert speccheck.check(make_repo(tmp_path, draft, f'mark.req("{UX}")')).ok


@pytest.mark.req("REQ-PRC-01")
@pytest.mark.req("REQ-APP-25")
def test_the_demo_librarys_made_up_benchmarks_need_not_exist(tmp_path: Path) -> None:
    made_up = " ".join("BM-" + area + "-01" for area in ("DEMO", "DEMOT", "DEMOX"))
    report = speccheck.check(make_repo(tmp_path, GOOD_ITEM + made_up + "\n", MARK))
    assert report.ok, report.errors
    near = "BM-" + "DEMXY-01"  # not a demo area
    other = speccheck.check(make_repo(tmp_path / "b", GOOD_ITEM + near + "\n", MARK))
    assert not other.ok
