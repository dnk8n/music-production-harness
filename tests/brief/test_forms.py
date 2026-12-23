"""A brief's form (spec/components/briefs.md: REQ-BRF-02, REQ-ASM-01)."""

from __future__ import annotations

import pytest

from mph.brief import forms
from mph.brief.brief import BriefError
from mph.brief.forms import GROOVE, Section
from tests.brief import samples


def spans(sections: tuple[Section, ...]) -> list[tuple[str, int, int]]:
    return [(s.name, s.first, s.last) for s in sections]


@pytest.mark.req("REQ-BRF-02")
def test_sections_are_written_out_with_their_roles() -> None:
    found = forms.written(["intro 8: kick chh", "Main groove 32: kick clap chh ohh bass", "out 4"])
    assert spans(found) == [("intro", 1, 8), ("Main groove", 9, 40), ("out", 41, 44)]
    assert found[0].roles == ("kick", "chh")
    assert found[2].roles == GROOVE  # a section that names none plays a drum and bass groove


@pytest.mark.req("REQ-BRF-02")
def test_a_pinned_role_that_no_section_names_plays_where_none_are_named() -> None:
    found = forms.written(["intro 8: kick", "groove 16"], pinned=["rim", "kick", "bass"])
    assert found[0].roles == ("kick",)
    assert found[1].roles == (*GROOVE, "rim")


@pytest.mark.req("REQ-ASM-01")
def test_a_form_parts_sections_keep_their_bars_and_roles() -> None:
    body = {
        "sections": [
            {"name": "Intro", "bars": [1, 8], "play": ["kick"]},
            {"name": "Hook", "bars": [9, 24], "play": ["kick", "vox:train", "vox:love"]},
        ]
    }
    found = forms.of_part(samples.part("form", "house", "short", body))
    assert spans(found) == [("Intro", 1, 8), ("Hook", 9, 24)]
    assert found[1].roles == ("kick", "vox")  # its cues are the take's own


@pytest.mark.req("REQ-ASM-01")
def test_a_length_ends_the_form_early_or_makes_its_fullest_section_longer() -> None:
    whole = forms.written(["intro 8: kick", "groove 16", "outro 8: kick"])
    assert forms.fitted(whole, 32) == whole
    assert spans(forms.fitted(whole, 20)) == [("intro", 1, 8), ("groove", 9, 20)]
    assert spans(forms.fitted(whole, 48)) == [
        ("intro", 1, 8),
        ("groove", 9, 40),
        ("outro", 41, 48),
    ]


@pytest.mark.req("REQ-ASM-01")
def test_a_length_in_minutes_is_bars_at_the_tempo() -> None:
    assert forms.bars_of(64, 120) == 64
    assert forms.bars_of("2:00", 120) == 60  # two seconds a bar
    assert forms.bars_of("6:30", 128) == 208
    assert forms.bars_of("0:01", 120) == 1


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.parametrize(
    ("written", "block"),
    [
        (["intro 8: kick", "groove 24", "drop 24"], (9, 32)),  # the first of the fullest
        (["intro 8: kick", "groove 64"], (9, 40)),  # 32 bars at most
        (["intro 8: kick", "groove 4", "break 8: bass", "outro 16: kick"], (9, 24)),  # on past it
        (["intro 4: kick", "groove 8"], (5, 12)),  # as much as there is
    ],
)
def test_the_first_block_is_the_start_of_the_fullest_section(
    written: list[str], block: tuple[int, int]
) -> None:
    assert forms.block(samples.brief_of(), forms.written(written)) == block


@pytest.mark.req("REQ-ASM-01")
def test_the_brief_can_name_its_blocks_bars() -> None:
    sections = forms.written(["groove 32"])
    assert forms.block(samples.brief_of(block=[5, 12]), sections) == (5, 12)
    with pytest.raises(BriefError, match="bars 5 to 40 aren't in a track of 32 bars"):
        forms.block(samples.brief_of(block=[5, 40]), sections)
