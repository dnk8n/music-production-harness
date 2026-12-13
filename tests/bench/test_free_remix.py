"""The free version of remix 1 (spec/tracks/love-train.md, issue #68).

Its scores load, keep remix 1's form, parts and mix, sing nothing (Dean
scrapped its machines' voices, 2026-11-29), syncopate every part in its own
way (Dean, 2026-12-12), cue the train's horn on even bars in the key, play
nothing but synths (so every render is licence:clear), and cut its blocks
from the whole track. Real renders are
measured on a Mac or in a cloud copy (`mph bench render BM-LTFS-05`).
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from mph.bench import kit, render, score, syncopation
from mph.renoise import plan as song_plan
from tests.bench.test_tracks import bar_of, own, rounded, shifted

WHOLE = "BM-LTFS-05"
BLOCKS = {  # the same bars as remix 1's blocks (BM-LTDJ-01 to 04)
    "BM-LTFS-01": (25, 52),
    "BM-LTFS-02": (53, 80),
    "BM-LTFS-03": (97, 128),
    "BM-LTFS-04": (173, 204),
}
SINGERS = ("lead", "robot", "choir", "shouts")  # the voices it had until 2026-11-29
C_MAJOR = {0, 2, 4, 5, 7, 9, 11}  # pitch classes of C major and A minor


@pytest.mark.req("REQ-TRK-01")
@pytest.mark.req("REQ-MIX-03")
@pytest.mark.req("REQ-MST-05")
def test_it_keeps_remix_ones_form_parts_and_mix() -> None:
    free, remix = score.load(WHOLE), score.load("BM-LTDJ-05")
    assert (free.bars, free.bpm, free.swing, free.rate) == (
        remix.bars,
        remix.bpm,
        remix.swing,
        48000,
    )
    assert free.length_s == remix.length_s
    assert [(s.name, s.first) for s in free.sections] == [(s.name, s.first) for s in remix.sections]
    # Instrumental: no voice sings, and none of the machines that sang is left.
    assert not any(v.sings for v in free.voices)
    assert not {v.name for v in free.voices} & set(SINGERS)
    # Remix 1's organ and stabs note for note, as they already syncopate; the Renoise
    # take may play a part on Surge XT (REQ-REN-15). The other parts syncopate more
    # (below).
    for name in ("organ", "stabs"):
        assert replace(free.voice(name), renoise=None) == remix.voice(name), name
    assert (free.sends, free.master, free.sidechain) == (remix.sends, remix.master, remix.sidechain)
    # Mastered for the club, which Dean heard as far better than the streaming master
    # (2026-12-13): -11 LUFS, true peaks at or under -0.3 dBTP, so the Maximizer's
    # ceiling sits under that.
    assert free.mastering is not None and remix.mastering is None
    assert (free.mastering.loudness, free.mastering.ceiling < -0.3) == (-11.0, True)
    # Every drum plays remix 1's part on a 909-style synth: the open hat and rim note for
    # note, the rest from remix 1's pattern, syncopated in its own way (below).
    for name in ("kick", "clap", "chh", "ohh", "ride", "rim", "shaker"):
        drum, was = free.voice(name), remix.voice(name)
        assert (drum.chokes, drum.sound.role) == (was.chokes, was.sound.role)
        assert drum.sound.synth.startswith("mph_") and not drum.sound.hash
        if name in ("ohh", "rim"):
            assert drum.grid == was.grid, name


@pytest.mark.req("REQ-BEN-22")
@pytest.mark.req("REQ-BEN-21")
def test_each_part_syncopates_in_its_own_way() -> None:
    # Dean, 2026-12-12: syncopation in every instrument, each class in its own way.
    free, remix = score.load(WHOLE), score.load("BM-LTDJ-05")
    found = score.events(free, chance=False)
    each = syncopation.of(free, found)["voices"]
    was = syncopation.of(remix, score.events(remix, chance=False))["voices"]
    assert isinstance(each, dict) and isinstance(was, dict)
    # Every part syncopates now, none less than in remix 1.
    assert all(value > 0 for value in each.values()), each
    assert all(value >= was.get(name, 0.0) for name, value in each.items()), (each, was)
    # The kick holds the pulse, the least syncopated part: four on the floor in three
    # bars of four, a skip and a push only where a phrase turns.
    kick = score.cells(free.voice("kick").grid)
    assert all(kick[bar * 16 : bar * 16 + 16 : 4] == ["X"] * 4 for bar in range(3))
    assert each["kick"] == min(each.values()) and each["kick"] < 1
    # The clap stays on 2 and 4 in every bar.
    clap = score.cells(free.voice("clap").grid)
    assert all(clap[at] == "x" for at in range(len(clap)) if at % 16 in (4, 12))
    # The bass answers the kick: never on the first or third beat, and the change to F
    # is pushed a sixteenth early, held over the bar line.
    bass = [e for e in found if e.voice == "bass"]
    assert not [e for e in bass if e.step % 16 in (0, 8)]
    pushes = [e for e in bass if e.step % 32 == 15]
    assert pushes and all(round(e.length_s / free.step_s) == 2 for e in pushes)
    # The strings syncopate where they change: the second chord comes in an eighth early.
    assert {e.step % 32 for e in found if e.voice == "strings_b"} == {14}
    assert {e.step % 32 for e in found if e.voice == "strings_a"} == {0, 6}


@pytest.mark.req("REQ-BEN-22")
@pytest.mark.req("REQ-MST-06")
def test_both_its_masters_are_played_and_as_written_is_a_reference() -> None:
    # Dean, 2026-12-12: "I prefer 'Played'"; keep "as written" for reference, and keep
    # both the streaming and club masters. Dean, 2026-12-13: the club master "should
    # be the default option going forward", so it is the score's own.
    free = score.load(WHOLE)
    streaming, _ = score.variant_of(free, "streaming")
    written, _ = score.variant_of(free, "as-written")
    assert free.chance and streaming.chance and not written.chance
    assert free.mastering is not None and streaming.mastering is not None
    # The club master's Maximizer saturated short of -9, so it stays where it began to.
    assert (free.mastering.loudness, free.mastering.true_peak) == (-11.0, -0.3)
    assert (free.mastering.boost, free.mastering.ceiling) == (12.0, -2.1)
    assert (streaming.mastering.loudness, streaming.mastering.true_peak) == (-14.0, None)
    assert (streaming.mastering.boost, streaming.mastering.ceiling) == (5.2, -2.0)
    assert written.mastering == free.mastering
    # Its SuperCollider take is the club master too, through mph's limiter (REQ-MST-08).
    played, _ = score.variant_of(free, "supercollider")
    assert played.chance and played.mastering == free.mastering


@pytest.mark.req("REQ-REN-14")
@pytest.mark.req("REQ-REN-15")
def test_its_renoise_take_plays_surge_xt_patches_at_notes_that_keep_the_key() -> None:
    # Every voice that plays in BM-LTFS-01 has a patch of Surge XT's own, by its path in
    # Surge XT's data folder: Dean's picks from the Surge XT lab (2026-12-04), moved toward
    # BM-LTDJ-01 by the lab aimed at it (2026-12-06). A melodic voice moves by whole
    # octaves, so its notes stay in the key. A drum's hit, middle C moved by its
    # transpose, is a note of the key too (round 2, 2026-12-06): the kick at A1 sits a
    # minor third under the bass's C2 and a major third over its F1, and the rim on E, a
    # note of both bars' chords. The clap and horn are built from Surge XT's plain Init
    # Saw, with routings, and fitted where they play (round 3, 2026-12-12): the clap at
    # middle C, the horn at its written notes. So are the ride and open hat (round 5,
    # 2026-12-12), at middle C.
    block = score.load("BM-LTFS-01")
    plugged = {v.name: v.renoise for v in block.voices if v.renoise}
    assert set(plugged) == {e.voice for e in score.events(block)}
    assert {(p.plugin, p.patch.endswith(".fxp")) for p in plugged.values()} == {("Surge XT", True)}
    melodic = {v.name for v in block.voices if v.melodic and v.renoise}
    assert melodic == {"bass", "stabs", "strings_a", "strings_b", "horn"}
    assert all(plugged[name].transpose % 12 == 0 for name in melodic)
    hits = {name: (60 + p.transpose) % 12 for name, p in plugged.items() if name not in melodic}
    assert set(hits.values()) <= C_MAJOR, hits
    assert (hits["kick"], hits["clap"], hits["rim"]) == (9, 0, 4)  # A, C and E
    built = {name: p for name, p in plugged.items() if p.route}
    assert set(built) == {"clap", "horn", "ride", "ohh"}
    init_saw = "patches_factory/Templates/Init Saw.fxp"
    assert {(p.patch, p.kind, p.transpose) for p in built.values()} == {(init_saw, "VST3", 0)}
    # The horn passes like a train (round 4): LFO 3 of each scene runs one formula,
    # whose four outputs move its pitch, level, filters and pan.
    horn = built["horn"]
    assert [lfo for lfo, _ in horn.formula] == ["a_lfo2", "b_lfo2"]
    assert len({code for _, code in horn.formula}) == 1
    assert {r.output for r in horn.route if r.source == "Voice LFO 3"} == {1, 2, 3, 4}
    # The ride and open hat after Jeff Mills' "The Bells" (round 5): LFO 1 of each scene
    # runs one formula on the song's clock, whose eight outputs sway their pitch, metal,
    # filters, hiss and pan and draw each hit's fate, and this take's faders set them
    # beneath the other parts: matched on one hit, their washes dominated the mix. The
    # closed hat, which filled the top of the mix, sits 4 dB down: Dean's block A.
    bells = [built["ride"], built["ohh"]]
    assert {lfo for p in bells for lfo, _ in p.formula} == {"a_lfo0", "b_lfo0"}
    assert len({code for p in bells for _, code in p.formula}) == 1
    assert "state.songpos" in bells[0].formula[0][1]
    for p in bells:
        assert {r.output for r in p.route if r.source == "Voice LFO 1"} == set(range(1, 9))
    assert [p.gain_db for p in bells] == [-21.1, -12.5]
    assert plugged["chh"].gain_db == -4.0
    faded = ("ride", "ohh", "chh")
    assert all(p.gain_db == 0 for name, p in plugged.items() if name not in faded)


@pytest.mark.req("REQ-MST-04")
@pytest.mark.req("REQ-BEN-05")
@pytest.mark.parametrize("benchmark", [WHOLE, *BLOCKS])
def test_every_sound_is_a_synth_so_every_render_is_clear(benchmark: str, tmp_path: Path) -> None:
    loaded = score.load(benchmark)
    choices = kit.choose(loaded, None, tmp_path)
    assert all(not c.is_sample and c.licence == kit.OWN for c in choices)
    assert not any(v.clips for v in loaded.voices)  # no recordings
    assert kit.licence_marker(choices) == "licence:clear"


@pytest.mark.req("REQ-TRK-08")
def test_its_horn_is_cued_on_even_bars_and_stays_in_the_key() -> None:
    free = score.load(WHOLE)
    horn = free.voice("horn")
    assert horn.phrases and horn.sound.synth
    assert all(bar % 2 == 0 for bar, _ in horn.cues)  # on its own chords
    found = score.events(free)
    played = {(e.pitch + k) % 12 for e in own(found, "horn") for k in horn.chord}
    assert played <= C_MAJOR, played - C_MAJOR
    # The horn's five chimes are a real horn's voicing moved into the key, a C
    # major sixth over E (Dean heard its E major chord as dissonant, rating
    # 246), and its fall of a fourth lands on a G major sixth, also in the key.
    assert [(e.pitch, round(e.length_s, 3)) for e in own(found, "horn")] == [(52, 7.5)] * 3
    assert horn.chord == (0, 3, 5, 8, 12)
    bend = round(dict(horn.params)["bend"])
    assert {(52 + bend + k) % 12 for k in horn.chord} <= C_MAJOR
    assert [bar for bar, _ in horn.cues] == [34, 110, 194]


@pytest.mark.req("REQ-TRK-03")
@pytest.mark.req("REQ-TRK-08")
@pytest.mark.parametrize("block", sorted(BLOCKS))
def test_its_blocks_are_cut_from_the_whole_track(block: str) -> None:
    whole, part = score.load(WHOLE), score.load(block)
    first, last = BLOCKS[block]
    assert part.excerpt == score.Excerpt(WHOLE, first, last)
    assert (part.bars, part.lead_bars, part.project) == (
        last - first + 1,
        first - 1,
        "Love Train remix 1, free: synthesised",
    )
    # Every voice, the horn's phrase too, plays what the track plays in those
    # bars: no note of theirs is held over a block's first bar.
    found, cut = score.events(whole), score.events(part)
    for voice in whole.voices:
        inside = [e for e in own(found, voice.name) if first <= bar_of(e, voice) <= last]
        assert rounded(own(cut, voice.name)) == shifted(inside, first - 1, 16, whole.bar_s), (
            voice.name
        )


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-REN-06")
def test_its_played_parts_leave_the_renoise_takes_small_songs_as_they_were() -> None:
    # The closed hat, rim and shaker are played (2026-12-12), so the take's song
    # finds its lines per beat from where chance put their notes. The songs that
    # frame, level and template its plug-ins play only the notes they are given,
    # with no sections for the horn's cue to name: on Dean's Mac the framing
    # job's song stopped at the horn's cue (6391846).
    for block in ("BM-LTFS-01", WHOLE):
        played = score.load(block)
        assert any(v.performed for v in played.voices)
        bare = render.template_score(played, [])
        plain = song_plan.MELODIC_LPB if bare.melodic else song_plan.LPB
        assert song_plan.lpb(bare) == (song_plan.TRIPLET_LPB if bare.triplets else plain)
        assert song_plan.lpb(played) >= song_plan.lpb(bare)
