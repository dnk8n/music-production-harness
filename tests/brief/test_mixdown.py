"""An assembled track's mix and master (spec/components/briefs.md, REQ-ASM-11)."""

from __future__ import annotations

from typing import Any

import pytest

from mph.brief import explain, mixdown
from mph.parts import registry
from mph.parts.registry import PRODUCTION, Part
from tests.brief import samples
from tests.brief.samples import JERSEY, registry_of

DUCK = {"trigger": "kick", "targets": ["bass"], "depth_db": 24.0, "release_ms": 430.0}
HALL = {"kind": "reverb", "decay_s": 3.2}
GROOVE = [p for p in samples.groove() if p.kind != "mix"]  # each test brings its own
HELD = "x" + " -" * 15
SINGS = {"synth": "mph_singer", "role": "vocal"}
SUNG = "a" + " -" * 15


def mix(name: str, body: dict[str, Any], /, **fields: Any) -> Part:
    return samples.part("mix", "house", name, body, **{"tags": (PRODUCTION,), **fields})


def track(*parts: Part, **fields: Any) -> dict[str, Any]:
    found = samples.assembled(registry_of(*GROOVE, *parts), **{"form": ["groove 16"], **fields})
    return dict(found.track)


# --- which mix ---------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-11")
def test_a_tracks_mix_is_one_made_for_production() -> None:
    made = mix("track", {"sidechain": DUCK}, stars=3)
    trial = mix("trial", {"sidechain": {**DUCK, "depth_db": 12.0}}, tags=(), stars=5)
    for seed in range(1, 21):
        assert track(made, trial, seed=seed)["sidechain"]["depth_db"] == 24.0
    # one that doesn't fit the styles stands in before a trial that does, and says so
    jersey = mix("jersey", {"sidechain": DUCK}, styles=JERSEY)
    found = samples.assembled(registry_of(*GROOVE, jersey, trial), form=["groove 16"])
    assert found.track["sidechain"]["depth_db"] == 24.0
    assert [(g.what, g.fill) for g in found.gaps] == [
        ("no mix fits detroit-techno 100%", "mix/house/jersey stands in")
    ]
    assert track(trial)["sidechain"]["depth_db"] == 12.0  # there is no other


@pytest.mark.req("REQ-ASM-11")
def test_the_brief_can_ask_for_another_mix_or_pin_one() -> None:
    made = mix("track", {"sidechain": DUCK})
    gentle = mix("gentle", {"sidechain": {**DUCK, "depth_db": 6.0}}, tags=("gentle",))
    assert track(made, gentle, tags={"mix": ["gentle"]})["sidechain"]["depth_db"] == 6.0
    pin = {"parts": {"mix": "mix/house/gentle"}}
    assert track(made, gentle, **pin)["sidechain"]["depth_db"] == 6.0


@pytest.mark.req("REQ-ASM-11")
def test_with_no_mix_at_all_each_voice_plays_at_its_roles_level() -> None:
    found = samples.assembled(registry_of(*GROOVE), form=["groove 16"])
    assert found.mix is None
    assert "sidechain" not in found.track and "sends" not in found.track
    assert all("mix" not in voice for voice in found.track["voices"].values())
    assert [g.what for g in found.gaps] == ["there is no mix part at all"]


# --- fitted to the voices there are ------------------------------------------------------


@pytest.mark.req("REQ-ASM-11")
def test_a_strip_goes_to_each_voice_of_its_role_and_a_send_stays_when_something_feeds_it() -> None:
    body: dict[str, Any] = {
        "voices": {
            "bass": {"mix": {"lowpass": 900, "send": {"echo": -12}}},
            "organ": {"mix": {"level": 3, "send": {"room": -6}}},
        },
        "sends": {
            "echo": {"kind": "delay", "beats": 0.75, "send": {"hall": -9}},
            "room": {"kind": "reverb", "decay_s": 0.6},
            "hall": HALL,
        },
    }
    knobs = {"drop": {"bass": {"gain_db": -3}}}
    found = track(mix("track", body), form=["groove 16", "drop 8"], knobs=knobs)
    voices = found["voices"]
    assert voices["bass"]["mix"] == voices["bass_drop"]["mix"] == body["voices"]["bass"]["mix"]
    assert "mix" not in voices["kick"]
    assert list(found["sends"]) == ["echo", "hall"]  # the bass's echo feeds the hall


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-ASM-04")
def test_a_voice_the_mix_has_no_strip_for_borrows_one_as_it_stands() -> None:
    own = {"voices": {"kick": {"mix": {"highpass": 28}}}, "sends": {"hall": HALL}}
    placed = {"lowpass": 900, "pan": 0.2, "send": {"hall": -12, "room": -9}}
    moves = {"lowpass": [[1, 200], [9, 900]], "room": [[1, -9], [9, -3]]}
    theirs = {
        "voices": {
            "kick": {"mix": {"highpass": 60}},
            "bass": {"mix": placed, "automate": moves},
        },
        "sends": {"hall": HALL, "room": {"kind": "reverb", "decay_s": 0.8}},
    }
    trial = mix("trial", {"voices": {"clap": {"mix": {"pan": -0.5}}}}, tags=())
    found = samples.assembled(
        registry_of(*GROOVE, mix("own", own), mix("lender", theirs), trial),
        form=["groove 16"],
        parts={"mix": "mix/house/own"},
    )
    voices = found.track["voices"]
    assert voices["kick"]["mix"] == {"highpass": 28}  # it has its own
    assert voices["bass"]["mix"] == {**placed, "send": {"hall": -12}}  # there is no room here
    assert "automate" not in voices["bass"]
    assert list(found.track["sends"]) == ["hall"]
    assert "mix" not in voices["clap"]  # nobody has one for it but a trial
    assert {u.part.id: u.plays for u in found.used() if u.part.kind == "mix"} == {
        "mix/house/own": ("mix",),
        "mix/house/lender": ("bass's strip",),
    }
    assert any(line.startswith("    strip    mix/house/lender") for line in explain.lines(found))


@pytest.mark.req("REQ-ASM-11")
def test_the_duck_finds_its_trigger_and_targets_among_the_voices() -> None:
    knobs = {"intro": {"kick": {"gain_db": -3}}}
    form = ["intro 8: kick", "groove 16"]
    found = track(mix("track", {"sidechain": DUCK}), form=form, knobs=knobs)
    names = {s["name"]: s["play"] for s in found["sections"]}
    assert found["sidechain"]["trigger"] == names["groove"][0]  # the fullest section's kick
    assert found["sidechain"]["targets"] == ["bass"]
    # none of its targets is here, so it ducks what plays notes
    pads = mix("pads", {"sidechain": {**DUCK, "targets": ["pad", "strings"]}})
    assert track(pads)["sidechain"]["targets"] == ["bass"]
    # nothing triggers it, or nothing is left to duck
    assert "sidechain" not in track(pads, form=["groove 16: clap bass"])
    assert "sidechain" not in track(pads, form=["groove 16: kick clap"])


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-BEN-12")
def test_a_duck_over_lines_that_answer_the_kick_only_makes_room() -> None:
    ducked = mix("track", {"sidechain": DUCK})

    def pumps(gate: str, *more: Part, form: str = "groove 16: kick bass") -> bool:
        line = samples.line("bass", "x", " ".join(["A1"] * 16), gate, key="A minor")
        found = samples.assembled(
            registry_of(*GROOVE[:4], *GROOVE[5:], ducked, line, *more), form=[form]
        )
        return bool(found.track["sidechain"].get("pumps", True))

    assert pumps(". x . . . x . . . x . . . x . .")  # right after each kick
    assert pumps("x - . . . . . . . . . . . . . .")  # or held over it, if only once
    assert not pumps(". . x - . . x - . . x - . . x -")
    assert not pumps("x . x . x . x . x . x . x . x .")  # a note on the kick is over by then
    # and nobody hears a dip after the soft stroke that leads into the next bar
    soft = samples.grid("kick", "four", f"{samples.FOUR[:-3]}g .")
    lead = ". . x - . . x - . . x - . . x x"
    line = samples.line("bass", "x", " ".join(["A1"] * 16), lead, key="A minor")
    found = samples.assembled(
        registry_of(soft, *GROOVE[1:4], *GROOVE[5:], ducked, line), form=["groove 16: kick bass"]
    )
    assert found.track["sidechain"]["pumps"] is False
    pad = samples.part("pattern", "pad", "x", {"notes": " ".join(["A2"] * 16), "gate": HELD})
    offbeat = ". . x - . . x - . . x - . . x -"
    wide = mix("track", {"sidechain": {**DUCK, "targets": ["bass", "pad"]}})
    found = samples.assembled(
        registry_of(
            *GROOVE[:4],
            *GROOVE[5:],
            wide,
            pad,
            samples.line("bass", "x", " ".join(["A1"] * 16), offbeat),
        ),
        form=["a 8: kick bass", "b 8: bass pad"],
    )
    assert found.track["sidechain"]["pumps"] is False  # the pad never plays with the kick


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-BEN-12")
def test_a_mix_that_pumps_takes_along_new_lines_and_what_keeps_time_over_the_hats() -> None:
    notes = " ".join(["A2"] * 16)
    more = [
        samples.line("strings", "long", notes, HELD),
        samples.line("organ", "long", notes, HELD),
        samples.part("pattern", "vox", "sung", {"notes": notes, "gate": HELD, "syllables": SUNG}),
        samples.sound("vox", "sung", "mph_vox", pitched=True, body={"sound": SINGS}),
        samples.grid("ride", "eighths", samples.EIGHTHS),
        samples.grid("shaker", "sixteenths", samples.SIXTEENTHS),
        samples.grid("rim", "offbeats", samples.OFFBEATS),
    ]
    form = ["groove 16: kick clap chh ride shaker rim bass strings organ vox"]
    knows: dict[str, Any] = {"organ": {"mix": {"lowpass": 5000}}}  # but it doesn't duck it

    def ducked(chain: dict[str, Any], *parts: Part) -> set[str]:
        body = {"voices": knows, "sidechain": chain}
        made = registry_of(*GROOVE, *more, *parts, mix("track", body))
        return set(samples.assembled(made, form=form).track["sidechain"]["targets"])

    assert ducked(DUCK) == {"bass", "strings", "ride", "shaker"}
    # one that only makes room for the kick ducks what it says
    assert ducked({**DUCK, "pumps": False}) == {"bass"}
    # so does one whose lines have all come and gone before the kick lets go
    late = " ".join([". . x -"] * 4)
    answers = [samples.line(role, "long", notes, late) for role in ("bass", "strings")]
    assert ducked({**DUCK, "targets": ["bass", "strings"]}, *answers) == {"bass", "strings"}
    # a mix that ducks a voice that sings says so
    assert "vox" in ducked({**DUCK, "targets": ["bass", "vox"]})


# --- what a pattern throws ---------------------------------------------------------------

THROW = ". . . . X . . . . . . . . . . ."
ECHO = {"echo": {"kind": "delay", "beats": 0.75}}


def thrown(*more: Part, **fields: Any) -> tuple[dict[str, Any], str]:
    """A clap that throws its first stroke into an echo, as a track plays it, and how it
    was fitted there."""
    body = {"grid": samples.BACKBEAT, "throws": {"echo": THROW}}
    clap = samples.part("pattern", "clap", "thrown", body)
    asked = {"form": ["groove 16"], "parts": {"clap": clap.id}, **fields}
    found = samples.assembled(registry_of(*GROOVE, clap, *more), **asked)
    voice = next(v for v in found.voices if v.name == "clap")
    return dict(found.track["voices"]["clap"]), "; ".join(voice.fitted)


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-MIX-07")
def test_a_pattern_throws_strokes_to_its_mixs_effect_of_that_name() -> None:
    """The jungle take of BM-DRUM-09, at 5 stars, throws its snare into an echo."""
    table, said = thrown(mix("track", {"sends": ECHO}))
    assert (table["throws"], table["mix"]) == ({"echo": THROW}, {"send": {"echo": 0}})
    assert "thrown to the mix's own echo" in said
    strip = {"clap": {"mix": {"pan": 0.1, "send": {"echo": -6}}}}
    table, said = thrown(mix("track", {"sends": ECHO, "voices": strip}))
    assert (table["throws"], table["mix"]) == ({"echo": THROW}, strip["clap"]["mix"])
    assert "thrown" not in said  # it goes there by as much as its strip says


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-MIX-07")
def test_a_throw_goes_nowhere_when_its_mix_has_no_such_effect_or_moves_it() -> None:
    table, said = thrown(mix("track", {"sends": {"hall": HALL}}))
    assert "throws" not in table and "without its throws to echo" in said
    strip = {"mix": {"send": {"echo": -30}}, "automate": {"echo": [[1, -30], [9, -6]]}}
    moves = mix("track", {"sends": ECHO, "voices": {"clap": strip}}, take="track", bars=16)
    form = samples.part("form", "house", "long", FORM, take="track", bars=16)
    table, said = thrown(moves, form, form="form/house/long")  # it opens and closes by itself
    assert "throws" not in table and "without its throws to echo" in said
    assert table["automate"]["echo"] == [[1, -30], [9, -6]]


# --- a mix that moves --------------------------------------------------------------------

MOVES: dict[str, Any] = {
    "voices": {
        "bass": {
            "mix": {"lowpass": 400, "send": {"hall": -30}},
            "automate": {
                "lowpass": [[1, 400], [5, 1000], [13, 1000], [16, 2000]],
                "hall": [[1, -30], [5, -12]],
            },
        }
    },
    "sends": {"hall": {**HALL, "automate": {"level": [[1, -20], [3, 0]]}}},
    "master": {"highpass": 25, "automate": {"lowpass": [[1, 500], [4, 20000]]}},
}
FORM = {
    "sections": [
        {"name": "Intro", "bars": [1, 4], "play": ["kick"]},
        {"name": "Groove", "bars": [5, 16], "play": ["kick", "clap", "bass"]},
    ]
}


def moving(**fields: Any) -> tuple[Part, Part]:
    """A track's mix and form, from the same take."""
    form = samples.part("form", "house", "long", FORM, take="track", bars=16)
    return mix("track", MOVES, take="track", bars=16, **fields), form


@pytest.mark.req("REQ-ASM-11")
def test_a_mix_moves_in_a_track_with_its_own_takes_form() -> None:
    whole = track(*moving(), form="form/house/long")
    assert whole["voices"]["bass"]["automate"] == MOVES["voices"]["bass"]["automate"]
    assert whole["sends"] == MOVES["sends"]
    assert whole["master"]["automate"] == MOVES["master"]["automate"]
    shorter = track(*moving(), form="form/house/long", length=12)
    assert "automate" in shorter["voices"]["bass"]


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-ASM-15")
def test_its_own_form_made_longer_stretches_what_it_does_there() -> None:
    longer = track(*moving(), form="form/house/long", length=32)
    bass = longer["voices"]["bass"]
    assert bass["automate"] == {"lowpass": [[5, 1000], [23, 1000], [31, 2000], [33, 2000]]}
    assert bass["mix"]["send"] == {"hall": -12}  # it had come up by the groove
    assert longer["sends"]["hall"]["automate"] == {"level": [[1, -20], [3, 0], [33, 0]]}


@pytest.mark.req("REQ-ASM-15")
def test_with_no_form_to_read_it_by_what_it_moves_is_held_at_the_middle() -> None:
    mixed, _ = moving()
    found = samples.assembled(registry_of(*GROOVE, mixed), form=["groove 16"])
    bass, hall, master = (
        found.track["voices"]["bass"],
        found.track["sends"]["hall"],
        found.track["master"],
    )
    # the values each spent most of its own sixteen bars at, not where it started or ended
    assert bass["mix"] == {"lowpass": 1000.0, "send": {"hall": -12.0}}
    assert hall == {**HALL, "level": 0.0}
    assert master["lowpass"] == 20000.0 and master["highpass"] == 25
    assert not any("automate" in table for table in (bass, hall, master))
    assert found.mix_fitted == (
        "held where its own track moves them, at the middle of their values: bass's lowpass and "
        "hall, hall's level, the master's lowpass",
    )


@pytest.mark.req("REQ-ASM-11")
@pytest.mark.req("REQ-MIX-06")
def test_an_effects_moving_settings_are_held_with_its_others() -> None:
    """They are the echo's own, not more places for it to send to."""
    echo = {"kind": "delay", "beats": 0.75, "feedback": 0.4}
    moves = {"feedback": [[1, 0.35], [16, 0.35], [16, 0.9]], "lowpass": [[1, 800], [16, 800]]}
    wobble = {"kind": "phaser", "beats": 16}
    body = {
        "voices": {"bass": {"mix": {"send": {"echo": -12, "wobble": -6}}}},
        "sends": {
            "echo": {**echo, "automate": moves},
            "wobble": {**wobble, "automate": {"high": [[1, 1000], [16, 1000]]}},
        },
    }
    found = track(mix("moving", body, bars=16))["sends"]
    assert found == {
        "echo": {**echo, "feedback": 0.35, "lowpass": 800},
        "wobble": {**wobble, "high": 1000},
    }


# --- the master --------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-11")
def test_the_master_is_the_briefs_and_settles_where_the_limiter_saturates() -> None:
    club = track()["master"]
    assert club == {
        "mono_below": 120.0,
        "warmth": 1.5,
        "glue": 2.0,
        "clipper": 2.0,
        "maximizer": {"boost": 10.0, "ceiling": -1.0},
        "loudness": -8.0,
        "true_peak": -0.3,
        "settle": True,
    }
    streaming = track(master="streaming")["master"]
    assert (streaming["loudness"], streaming["true_peak"]) == (-14.0, -1.0)
    own = mix(
        "own",
        {
            "master": {
                "highpass": 25,
                "warmth": 3,
                "maximizer": {"boost": 6.0, "ceiling": -2.0},
                "loudness": -9,
            }
        },
    )
    kept = track(own)["master"]
    assert kept["highpass"] == 25 and kept["maximizer"] == {"boost": 6.0, "ceiling": -2.0}
    assert kept["loudness"] == -8.0  # the take's was its own
    assert (kept["warmth"], kept["glue"]) == (3, 2.0)  # the mix's own stage, and the rest


@pytest.mark.req("REQ-ASM-11")
def test_deans_production_mixes_duck_as_dean_chose() -> None:
    """The remix's and the sidechain's exaggerated take: 24 dB, 430 ms."""
    found = registry.discover()
    for name in ("bm-ltdj-05", "bm-sc-01-exaggerated"):
        part = found.get(f"mix/detroit-techno/{name}")
        assert part is not None and PRODUCTION in part.tags
        chain = part.body["sidechain"]
        assert (chain["depth_db"], chain["release_ms"]) == (24.0, 430.0), name
    assert mixdown.chosen(samples.work(found), {"kick", "bass"}) is not None
