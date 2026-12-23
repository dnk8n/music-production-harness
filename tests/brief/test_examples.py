"""The examples made from a brief: each assembles from the repo's own parts, its scores
are its brief's, and it is no copy of a take there is already (spec/components/briefs.md:
REQ-ASM-01, REQ-ASM-08, REQ-ASM-12; REQ-BEN-02, REQ-BEN-04).
tests/bench/test_real_supercollider.py renders a block."""

from __future__ import annotations

from pathlib import Path

import pytest

from mph.bench import projects, score
from mph.brief import assemble, brief, check, figures, project, written
from mph.parts import registry
from tests.brief.samples import AUDIO, TARGETS

EXAMPLES = sorted(p.parent for p in projects.EXAMPLES.glob(f"*/{projects.BRIEF_FILE}"))


def test_there_is_an_example_made_from_a_brief() -> None:
    assert "acid-clave" in {folder.name for folder in EXAMPLES}


@pytest.mark.req("REQ-BEN-02")
@pytest.mark.req("REQ-BEN-04")
@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda folder: folder.name)
def test_an_examples_scores_were_made_from_its_brief_as_it_is(folder: Path) -> None:
    """Its brief describes it, as the spec does a benchmark written by hand."""
    asked, record = brief.load(folder), project.record(folder)
    assert record["brief"] == project.digest(brief.path_of(folder).read_bytes())
    owner = projects.current().find(folder.name)
    assert owner.spec == projects.BRIEF_FILE and len(owner.scores) == 2
    for benchmark in owner.scores:
        loaded = score.load(benchmark)
        assert loaded.project == asked.name and loaded.hear
        assert (loaded.bpm, loaded.seed) == (record["bpm"], asked.seed)


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-ASM-08")
@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda folder: folder.name)
def test_an_examples_brief_assembles_from_the_repos_own_parts(folder: Path) -> None:
    asked, parts = brief.load(folder), registry.discover()
    checked = check.check(asked, parts, has_sound=None, installed=lambda engine: True)
    assert checked.gaps == ()
    found = assemble.assemble(asked, parts, TARGETS, AUDIO)
    assert found.gaps == ()
    heard = [(v.pattern, v.sound, v.rhythm) for v in found.voices]
    choices = [choice for each in [*heard, (found.form, found.mix)] for choice in each]
    assert not any(choice.stand_in for choice in choices if choice)  # only a feel may be one
    assert set(written.texts(found)) <= {p.name for p in folder.iterdir()}  # they load as scores


@pytest.mark.req("REQ-ASM-08")
@pytest.mark.req("REQ-ASM-12")
@pytest.mark.parametrize("folder", EXAMPLES, ids=lambda folder: folder.name)
def test_an_example_plays_nothing_of_the_remix_dean_has(folder: Path) -> None:
    """Dean, 2026-12-22, on the first one: too similar to the free remix."""
    found = assemble.assemble(brief.load(folder), registry.discover(), TARGETS, AUDIO)
    takes = {benchmark for used in found.used() for benchmark, _ in used.part.takes}
    assert takes and not [t for t in takes if t.startswith(("BM-LTDJ-", "BM-LTFS-"))]
    lines = [v for v in found.voices if v.role in figures.LINES]
    assert all(v.rhythm or not v.pattern.part.takes for v in lines)  # or written for it
