"""The examples made from a brief: each assembles from the repo's own parts, and its
scores are its brief's (spec/components/briefs.md: REQ-ASM-01, REQ-ASM-08; REQ-BEN-02,
REQ-BEN-04). tests/bench/test_real_supercollider.py renders a block."""

from __future__ import annotations

from pathlib import Path

import pytest

from mph.bench import projects, score
from mph.brief import assemble, brief, check, project, written
from mph.parts import registry
from tests.brief.samples import AUDIO, TARGETS

EXAMPLES = sorted(p.parent for p in projects.EXAMPLES.glob(f"*/{projects.BRIEF_FILE}"))


def test_there_is_an_example_made_from_a_brief() -> None:
    assert "detroit-jersey-groove" in {folder.name for folder in EXAMPLES}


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
    assert not any(used.stand_in for used in found.used())
    assert set(written.texts(found)) <= {p.name for p in folder.iterdir()}  # they load as scores
