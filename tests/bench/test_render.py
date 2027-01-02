from __future__ import annotations

import json
import math
import os
import re
import sqlite3
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile

from mph import cli, config
from mph.bench import audio, checks, commands, kit, levels, osc, render, sc, score
from mph.catalogue import db
from mph.proc import Result
from mph.renoise import bridge
from tests.bench.fake_renoise import FakeRenoise
from tests.bench.fake_sc import fake_sclang, fake_scsynth
from tests.fakes import FakeRunner

TOOLS = {"scsynth": "/usr/bin/scsynth", "sclang": "/usr/bin/sclang"}


def runner(**responses: object) -> FakeRunner:
    return FakeRunner(
        on_path=dict(TOOLS),
        responses={
            "scsynth": fake_scsynth,
            "sclang": fake_sclang,
            "pgrep": Result(1),  # Renoise isn't open until mph starts it
            **responses,  # type: ignore[dict-item]
        },
    )


def cfg_for(tmp_path: Path, rate: int = 48000) -> config.Config:
    raw = config.deep_merge(
        config.defaults(),
        {"paths": {"data_dir": str(tmp_path / "data")}, "audio": {"production_sample_rate": rate}},
    )
    return config.parse(raw)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    connection = db.connect(tmp_path / "data" / db.FILENAME)
    yield connection
    connection.close()


def add_sample(
    conn: sqlite3.Connection,
    folder: Path,
    name: str,
    tags: list[tuple[str, str]],
    *,
    form: str = "oneshot",
    seconds: float = 0.3,
    container: str = "wav",
    licence: str = "commercial-pack",
    noise: bool = False,
    freq: float = 400.0,
    peak: float = 1.0,
    digest: str = "",
) -> str:
    rate = 44100
    t = np.arange(round(seconds * rate)) / rate
    tone = (
        np.random.default_rng(len(name)).uniform(-1, 1, len(t))
        if noise
        else np.sin(2 * np.pi * freq * t)
    )
    wave = peak * tone * np.exp(-((t * 8) % 1) * 20)
    folder.mkdir(parents=True, exist_ok=True)
    if container == "wav":
        soundfile.write(str(folder / name), wave, rate, subtype="PCM_16")
    else:
        (folder / name).write_bytes(b"not something scsynth can read")
    digest = digest or f"{abs(hash(name)):064x}"[:64]
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO source VALUES ('lib', 'local', ?, ?, NULL)",
            (str(folder), licence),
        )
        conn.execute(
            "INSERT INTO asset (hash, bytes, container, sample_rate, channels, duration_s, "
            "origin) VALUES (?, 1, ?, ?, 1, ?, 'source')",
            (digest, container, rate, seconds),
        )
        conn.execute("INSERT INTO source_file VALUES ('lib', ?, 1, 1, ?, 1)", (name, digest))
        for tag, value in tags:
            conn.execute("INSERT INTO tag VALUES (?, ?, ?, 'filename', 0.6)", (digest, tag, value))
        conn.execute(
            "INSERT INTO analysis VALUES (?, 'core', 2, 't', ?, NULL)",
            (digest, json.dumps({"form": form})),
        )
    return digest


# --- kit ------------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-05")
def test_kit_prefers_the_catalogue_and_falls_back_to_synths(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    lib = tmp_path / "lib"
    add_sample(conn, lib, "Kick 909.wav", [("role", "kick")])
    add_sample(conn, lib, "Kick 808.m4a", [("role", "kick")], container="m4a")
    add_sample(conn, lib, "Clap.wav", [("role", "clap")])
    choices = kit.choose(score.load("BM-DRUM-01"), conn, tmp_path / "data")
    by_voice = {c.voice: c for c in choices}
    assert by_voice["kick"].label == "Kick 909.wav"  # the m4a can't be read by scsynth
    assert by_voice["kick"].synthdef == "mph_play1"
    assert by_voice["kick"].reason == "catalogue: best kick oneshot matching 909"
    assert by_voice["clap"].reason == "catalogue: best clap oneshot"  # nothing says 909
    assert by_voice["chh"].synthdef == "mph_hat"
    assert by_voice["chh"].reason == "synth fallback: no hat in the catalogue"
    assert kit.licence_marker(choices) == "licence:private"
    plain = kit.choose(score.load("BM-DRUM-01"), None, tmp_path)
    assert all(not c.is_sample for c in plain) and kit.licence_marker(plain) == "licence:clear"
    assert kit.choose(score.load("BM-DRUM-04"), conn, tmp_path)[0].reason.startswith("the score")


@pytest.mark.req("REQ-BEN-05")
@pytest.mark.req("REQ-UX-13")
@pytest.mark.parametrize(
    ("licence", "free"),
    [("own", True), ("cc0", True), ("cc-by", True), ("public-domain", True),
     ("commercial-pack", False), ("private", False), ("unknown", False), ("", False)],
)  # fmt: skip
def test_a_sound_is_clear_to_publish_if_made_here_or_its_licence_allows_it(
    licence: str, free: bool
) -> None:
    # The licence marker and a sound's page in Booth both go by it.
    assert kit.clear(licence) is free


def test_a_role_with_no_synth_of_its_own_needs_a_sound(tmp_path: Path) -> None:
    odd = score.load_text(
        'id = "BM-X"\nbpm = 120\nbars = 1\n[voices.zz]\ngrid = "x . . . . . . . . . . . . . . ."'
    )
    with pytest.raises(kit.KitError, match="no synth voice"):
        kit.choose(odd, None, tmp_path)


# --- SuperCollider seam ---------------------------------------------------------------


@pytest.mark.parametrize(("fade_s", "passes"), [(0.005, True), (0.0072, True), (0.02, False)])
def test_a_choke_may_fade_but_not_ring(fade_s: float, passes: bool) -> None:
    """SuperCollider releases a choked hat in 5 ms, Renoise in about 7 ms (BM-DRUM-06)."""
    loaded, rate = score.load("BM-DRUM-06"), 48000
    found = score.events(loaded)
    ohh = np.zeros(round(loaded.length_s * rate))
    ring = np.exp(-np.arange(round(0.3 * rate)) / rate / 0.2)  # rings well past the closed hat
    for hit in (e for e in found if e.voice == "ohh"):
        start = round(hit.time_s * rate)
        piece = ring[: len(ohh) - start].copy()
        cut = next(e.time_s for e in found if e.voice == "chh" and e.time_s > hit.time_s)
        at, length = round((cut - hit.time_s) * rate), round(fade_s * rate)
        piece[at : at + length] *= np.linspace(1.0, 0.0, length)[: len(piece[at : at + length])]
        piece[at + length :] = 0.0
        ohh[start : start + len(piece)] = piece
    stems = {"ohh": ohh[:, None]}
    (check,) = checks.chokes(loaded, found, stems, {"ohh": float(np.abs(ohh).max())}, rate)
    assert check.passed is passes


@pytest.mark.req("REQ-BEN-20")
@pytest.mark.req("REQ-REN-13")
@pytest.mark.parametrize(("early_s", "passes"), [(0.0, True), (0.002, True), (0.012, False)])
def test_a_choke_is_heard_until_just_before_the_choked_voice_plays_again(
    early_s: float, passes: bool
) -> None:
    """A double tap's second strike can land 48 ms before the open hat's next
    note, and Renoise lets that note in a tick early, as its Choke lifts then
    (BM-DRUM-06). On Dean's Mac the next open hat's first 1.6 ms read as an
    open hat left ringing, -9.6 dB under its peak (BM-LTFS-01, 2026-12-12)."""
    loaded, rate = score.load("BM-DRUM-06"), 48000
    written = score.events(loaded)
    second = [e for e in written if e.voice == "ohh"][1]
    tap = next(e for e in written if e.voice == "chh" and e.time_s < second.time_s)
    found = sorted(
        [*written, replace(tap, time_s=second.time_s - 0.048, strike=1)], key=lambda e: e.time_s
    )
    ohh = np.zeros(round(loaded.length_s * rate))
    ring = np.exp(-np.arange(round(0.3 * rate)) / rate / 0.2)
    for hit in (e for e in found if e.voice == "ohh"):
        start = round((hit.time_s - early_s) * rate)  # it may sound a little before its note
        cut = next(e.time_s for e in found if e.voice == "chh" and e.time_s > hit.time_s)
        piece = ring[: round((cut - hit.time_s + early_s) * rate)]
        ohh[start : start + len(piece)] = piece
    stems = {"ohh": ohh[:, None]}
    (check,) = checks.chokes(loaded, found, stems, {"ohh": float(np.abs(ohh).max())}, rate)
    assert check.passed is passes


def test_tools_are_found_or_reported_missing() -> None:
    assert sc.find_tools(runner()) == sc.Tools(TOOLS["scsynth"], TOOLS["sclang"])
    assert sc.find_tools(FakeRunner()) is None


def test_tools_are_found_inside_the_mac_app_through_the_runner() -> None:
    """The app-bundle fallback asks the runner, never the real disk, so this
    holds on a Mac with SuperCollider.app installed too."""
    in_app = FakeRunner(on_path={sc.MAC_SCSYNTH: sc.MAC_SCSYNTH, sc.MAC_SCLANG: sc.MAC_SCLANG})
    assert sc.find_tools(in_app) == sc.Tools(sc.MAC_SCSYNTH, sc.MAC_SCLANG)
    assert sc.find_tools(FakeRunner(on_path={sc.MAC_SCSYNTH: sc.MAC_SCSYNTH})) is None


def test_synthdefs_compile_once(tmp_path: Path) -> None:
    fake = runner()
    tools = sc.find_tools(fake)
    assert tools
    folder = sc.compile_synthdefs(fake, tools, tmp_path)
    assert sc.compile_synthdefs(fake, tools, tmp_path) == folder
    assert [call[0][0] for call in fake.calls] == [TOOLS["sclang"]]
    assert (folder / "synthdefs.scd").read_text() == sc.synthdef_source()
    broken = runner(sclang=Result(1, stderr="ERROR: syntax"))
    with pytest.raises(sc.RenderError, match="syntax"):
        sc.compile_synthdefs(broken, tools, tmp_path / "other")


def test_score_bundles_schedule_hits_chokes_and_slices(tmp_path: Path) -> None:
    loaded = score.load("BM-DRUM-02")
    choices = kit.choose(loaded, None, tmp_path)
    plan = sc.Plan(loaded, choices, 48000, tmp_path / "defs")
    bundles = sc.build(plan, score.events(loaded))
    assert bundles[0].messages[0] == osc.Message("/d_loadDir", (str(tmp_path / "defs"),))
    chokes = [m for b in bundles for m in b.messages if m.address == "/n_set"]
    assert chokes and all(m.args[1:] == ("gate", 0) for m in chokes)
    assert bundles[-1].time_s == pytest.approx(loaded.length_s, abs=1e-4)
    times = [b.time_s * 48000 for b in bundles]
    assert all(abs(t - round(t)) < 1e-6 for t in times)  # every hit on a whole sample


def test_render_failures_are_explained(tmp_path: Path) -> None:
    loaded = score.load("BM-DRUM-01")
    plan = sc.Plan(loaded, kit.choose(loaded, None, tmp_path), 48000, tmp_path)
    tools = sc.Tools("scsynth", "sclang")
    failing = runner(scsynth=Result(1, stderr="exception in real time"))
    with pytest.raises(sc.RenderError, match="exception in real time"):
        sc.render(failing, tools, plan, score.events(loaded), tmp_path / "out.wav")
    assert sc.version(failing, tools) == "unknown"
    assert sc.version(runner(), tools) == "scsynth 3.13.0 (fake)"


# --- whole renders ----------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-03")
@pytest.mark.req("REQ-BEN-06")
@pytest.mark.req("REQ-AUD-05")
def test_render_writes_stems_master_delivery_and_report(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    git = {"--abbrev-ref": "claude/stars\n", "--porcelain": "", "HEAD": "c0ffee1234\n"}

    def answer(argv: Sequence[str]) -> Result:
        return Result(0, next(out for key, out in git.items() if key in argv))

    outcome = render.run("BM-DRUM-02", cfg, runner(git=answer), None, home=tmp_path)
    report = outcome.report
    # The code it was rendered from, to tie a rating to a change (REQ-BEN-03).
    assert report["checkout"] == {
        "commit": "c0ffee1234",
        "branch": "claude/stars",
        "uncommitted": False,
    }
    assert outcome.folder.parent == cfg.data_dir / "renders" / "BM-DRUM-02"
    assert outcome.folder.name == report["score_hash"]
    failures = [m for m in report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    names = {m["name"] for m in report["measurements"]}  # type: ignore[attr-defined]
    assert {"swing: chh", "choke: chh cuts ohh (dB left)"} <= names
    assert report["licence_marker"] == "licence:clear"
    assert report["tools"] == {"mph": report["tools"]["mph"], "scsynth": "scsynth 3.13.0 (fake)"}  # type: ignore[index]
    for stem in report["files"]["stems"]:  # type: ignore[index]
        info = soundfile.info(str(outcome.folder / stem))
        assert (info.samplerate, info.subtype) == (48000, "FLOAT")
    delivered = soundfile.info(str(outcome.folder / "BM-DRUM-02.aiff"))
    assert (delivered.samplerate, delivered.subtype) == (48000, "PCM_24")
    saved = json.loads((outcome.folder / "report.json").read_text())
    assert saved["score_hash"] == report["score_hash"] and outcome.passed


def test_render_measures_humanising_and_break_slices(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    cfg = cfg_for(tmp_path)
    shaker = render.run("BM-DRUM-08", cfg, runner(), None, home=tmp_path)
    assert shaker.passed
    add_sample(
        conn,
        tmp_path / "lib",
        "Photek Break 120bpm.wav",
        [("role", "break"), ("bpm", "120")],
        form="loop",
        seconds=2.0,
    )
    chopped = render.run("BM-DRUM-09", cfg, runner(), conn, home=tmp_path)
    names = [m["name"] for m in chopped.report["measurements"]]  # type: ignore[attr-defined]
    assert any(n.startswith("clicks: break") for n in names)
    assert chopped.report["kit"][0]["sound"] == "Photek Break 120bpm.wav"  # type: ignore[index]


def test_render_flags_a_wrong_render(tmp_path: Path) -> None:
    def late_scsynth(argv: list[str]) -> Result:
        result = fake_scsynth(argv)
        if "render.wav" in " ".join(argv):  # shift the real render, not the templates
            out = Path(argv[argv.index("-N") + 3])
            data, rate = soundfile.read(str(out), dtype="float32", always_2d=True)
            shifted = np.vstack([np.zeros((rate // 500, data.shape[1]), np.float32), data])
            audio.write_float(out, shifted, rate)
        return result

    outcome = render.run(
        "BM-DRUM-01", cfg_for(tmp_path), runner(scsynth=late_scsynth), None, home=tmp_path
    )
    failed = [m["name"] for m in outcome.report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert "timing: worst hit error (ms)" in failed
    assert "determinism: samples differing in a second render" in failed
    assert not outcome.passed


@pytest.mark.req("REQ-BEN-01")
def test_the_timing_check_names_the_hit_furthest_off() -> None:
    def hit(voice: str, step: int, error_ms: float) -> audio.Match:
        return audio.Match(score.Event(voice, step, step * 0.1, 1.0), error_ms, 1.0)

    found = checks.timing({"kick": [hit("kick", 0, 0.0)], "chh": [hit("chh", 3, -1.5)]})
    assert (found.value, found.passed) == (1.5, False)
    assert found.note == "2 hits checked; furthest off: chh step 3"
    assert checks.timing({"kick": [hit("kick", 0, 0.0)]}).note == "1 hits checked"


def test_render_needs_supercollider(tmp_path: Path) -> None:
    with pytest.raises(sc.RenderError, match="mph install supercollider"):
        render.run("BM-DRUM-01", cfg_for(tmp_path), FakeRunner(), None, home=tmp_path)


def test_templates_cover_every_distinct_sound() -> None:
    loaded = score.load("BM-DRUM-09")
    templates = render.template_events(loaded, score.events(loaded))
    assert sorted(e.slice for e in templates) == [1, 2, 3, 4, 5, 7, 8]
    ref = render.template_score(loaded, templates)
    assert ref.bars == 0 and ref.length_s == pytest.approx(7 * render.TEMPLATE_GAP_S)
    assert all(v.chokes == () for v in replace(score.load("BM-DRUM-06")).voices[:2])


@pytest.mark.req("REQ-BEN-01")
def test_a_bed_that_fades_in_under_itself_is_timed_by_its_first_hit() -> None:
    def timed(rules: str) -> list[float]:
        bed = score.load_text(
            f'id = "X"\nbpm = 120\nbars = 3\n[voices.rain]\ngrid = "X{" ." * 15}"\n{rules}\n'
            f'sound = {{ role = "place", hash = "{"ab" * 32}", why = "rain" }}\n'
        )
        return [e.time_s for e in render._timed(bed.voice("rain"), score.events(bed), 0.0)]

    every_bar = [0.0, 2.0, 4.0]
    assert timed("seconds = 2\nparams = { attack = 1, release = 1 }") == [0.0]
    assert timed("params = { attack = 1 }") == [0.0]  # it may play for as long as it lasts
    # One that is over by then starts in silence, and one that starts at once is heard.
    assert timed("seconds = 1\nparams = { attack = 1, release = 1 }") == every_bar
    assert timed("seconds = 2\nparams = { attack = 0.1, release = 1 }") == every_bar
    # A knob may be what fades it in (REQ-BEN-24): here from the third bar on.
    fading = "seconds = 2\nparams = { release = 1 }\nknobs = { attack = [[1, 0], [3, 0], [3, 1]] }"
    assert timed(fading) == [0.0, 2.0]


@pytest.mark.req("REQ-BEN-01")
@pytest.mark.req("REQ-BEN-30")
def test_of_mphs_rain_only_the_first_stroke_is_held_against_a_template(tmp_path: Path) -> None:
    """Each stroke is other rain, whether it comes in over the last one or after a rest."""
    bed = score.load_text(
        'id = "X"\nbpm = 120\nbars = 3\n[voices.hat]\ngrid = "x . . . . . . . x . . . . . . ."\n'
        'sound = { role = "hat" }\n[voices.rain]\ngrid = "X' + " ." * 15 + '"\n'
        'sound = { role = "place" }\nparams = { length = 1, attack = 0.1, release = 0.1 }\n'
        "knobs = { heavy = [[1, 0.9], [4, 0.1]] }\n"
    )
    plan = sc.Plan(bed, kit.choose(bed, None, tmp_path), 48000, tmp_path / "defs")
    assert render.fresh(plan) == ("rain",)
    found = render.comparable(score.events(bed), render.fresh(plan))
    assert [e.time_s for e in found if e.voice == "rain"] == [0.0]
    assert len([e for e in found if e.voice == "hat"]) == 6  # every hat is the one before it
    # So the template is of that stroke, which the knob's other settings would come before.
    (stroke,) = [t for t in render.template_events(bed, found) if t.voice == "rain"]
    assert (stroke.time_s, dict(stroke.knobs)) == (0.0, {"heavy": 0.9})


@pytest.mark.req("REQ-BEN-01")
def test_a_template_holds_a_long_note_only_briefly() -> None:
    # A pad held for a bar would still be ringing out when the next template starts.
    held = score.load_text(
        'id = "X"\nbpm = 120\nbars = 1\n[voices.pad]\n'
        f'notes = "{" ".join(["C4"] * 16)}"\ngate = "x{" -" * 15}"\n'
        'sound = { synth = "mph_strings" }\n'
    )
    found = score.events(held)
    assert found[0].length_s > render.TEMPLATE_HOLD_S
    assert [e.length_s for e in render.template_events(held, found)] == [render.TEMPLATE_HOLD_S]
    assert [e.length_s for e in render.spaced_templates(held, found)] == [render.TEMPLATE_HOLD_S]


@pytest.mark.req("REQ-BEN-01")
def test_a_long_release_dies_away_before_the_next_template() -> None:
    # Strings released over 1.4 s, held 0.75 s, would still sound 2 s on.
    half = "x" + " -" * 7
    chords = score.load_text(
        'id = "X"\nbpm = 120\nbars = 1\n[voices.pad]\n'
        f'notes = "{" ".join(["C4"] * 8 + ["D4"] * 8)}"\ngate = "{half} {half}"\n'
        'sound = { synth = "mph_strings" }\nparams = { release = 1.4 }\n'
        f'[voices.hat]\ngrid = "x{" ." * 15}"\nsound = {{ synth = "mph_hat909" }}\n'
    )
    found = score.events(chords)
    releases = {"pad": 1.4}
    slot = render.TEMPLATE_HOLD_S + 1.4 + render.SAMPLE_MARGIN_S
    plain = render.template_events(chords, found, releases)
    assert [e.time_s for e in plain if e.voice == "pad"] == [0.0, pytest.approx(slot)]
    assert [e.time_s for e in plain if e.voice == "hat"] == [0.0]  # a hit gets the usual 2 s
    one_song = render.spaced_templates(chords, found, releases)
    starts = [(e.voice, e.time_s) for e in one_song]
    whole = math.ceil(slot / chords.step_s) * chords.step_s  # on whole steps, for Renoise
    assert starts == [("pad", 0.0), ("pad", whole), ("hat", 2 * whole)]
    assert [e.time_s for e in render.spaced_templates(chords, found)] == [0.0, 2.0, 4.0]


# --- commands -------------------------------------------------------------------------


def run_cli(tmp_path: Path, *argv: str, fake: FakeRunner | None = None) -> int:
    args = cli.build_parser().parse_args(["bench", *argv])
    return commands.dispatch(args, cfg_for(tmp_path), fake or runner(), tmp_path)


def test_cli_render_list_and_report(
    tmp_path: Path, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_cli(tmp_path, "report", "BM-DRUM-01") == 1
    assert "hasn't been rendered" in capsys.readouterr().out
    assert run_cli(tmp_path, "render", "BM-DRUM-01", "--stems") == 0
    out = capsys.readouterr().out
    assert "BM-DRUM-01 Detroit four-to-the-floor [supercollider]: pass" in out
    assert "✓ timing" in out and "files" in out
    assert run_cli(tmp_path, "list") == 0
    listing = capsys.readouterr().out
    assert "4 of 4 takes measure well" in listing and "not rendered" in listing
    assert "Drum patterns" in listing
    assert run_cli(tmp_path, "report", "BM-DRUM-01") == 0
    assert "sound  kick" in capsys.readouterr().out


def test_cli_render_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run_cli(tmp_path, "render") == 2
    assert run_cli(tmp_path, "render", "BM-NOPE") == 1
    assert "no score for BM-NOPE" in capsys.readouterr().err
    (tmp_path / "data" / "renders" / "BM-DRUM-01" / "x").mkdir(parents=True)
    (tmp_path / "data" / "renders" / "BM-DRUM-01" / "x" / "report.json").write_text("{bad")
    assert commands.latest_reports(cfg_for(tmp_path), "BM-DRUM-01") == []


def test_cli_renders_against_the_catalogue_when_there_is_one(
    tmp_path: Path, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    add_sample(conn, tmp_path / "lib", "Kick.wav", [("role", "kick")])
    assert run_cli(tmp_path, "render", "BM-DRUM-01") in (0, 1)
    assert "Kick.wav" in capsys.readouterr().out


@pytest.mark.req("REQ-REN-08")
def test_cli_render_says_where_a_song_open_in_renoise_was_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    song = tmp_path / "data" / "renders" / "BM-DRUM-01" / "abc" / "BM-DRUM-01.xrns"
    kept = bridge.Kept(song, tmp_path / "data" / "renoise" / "scratch" / "x BM-DRUM-01.xrns")
    session = bridge.Session(kept=[kept])
    monkeypatch.setattr(bridge, "Session", lambda: session)
    run_cli(tmp_path, "render", "BM-DRUM-01")
    assert f"\n{kept.note()}\n" in capsys.readouterr().out


def test_main_wires_bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MPH_CONFIG", str(tmp_path / "none.toml"))
    assert cli.main(["bench", "list"]) == 0


# --- Renoise engine -------------------------------------------------------------------


def renoise_ready(tmp_path: Path, cfg: config.Config) -> Path:
    home = tmp_path / "home"
    (home / "Library/Preferences/Renoise/V3.5.4").mkdir(parents=True)
    bridge.install(cfg, home)
    return home


def test_engine_choice(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    assert render.pick_engine("auto", tmp_path) == "supercollider"
    assert render.pick_engine("supercollider", tmp_path) == "supercollider"
    with pytest.raises(sc.RenderError, match="mph renoise install"):
        render.pick_engine("renoise", tmp_path)
    with pytest.raises(sc.RenderError, match="engine must be one of"):
        render.pick_engine("tidal", tmp_path)
    home = renoise_ready(tmp_path, cfg)
    assert render.pick_engine("auto", home) == "renoise"
    assert render.pick_engine("supercollider", home) == "supercollider"


@pytest.mark.req("REQ-ENG-03")
def test_tests_never_see_the_real_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # On Dean's Mac the Renoise bridge is installed in his real home, so a render
    # that picks its own engine there would wait for Renoise. Tests get their own.
    real = Path(os.path.expanduser("~"))
    monkeypatch.setattr(bridge, "status", lambda home: "ready" if home == real else "missing")
    assert Path.home() == tmp_path / "home"
    assert render.pick_engine("auto", Path.home()) == "supercollider"


@pytest.mark.lua
@pytest.mark.req("REQ-BEN-10")
@pytest.mark.req("REQ-REN-02")
def test_renoise_render_builds_a_song_and_measures_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    measured: dict[str, Any] = {}
    real_measure = render.measure

    def measure(*args: Any, **kwargs: Any) -> list[checks.Check]:
        measured.update(kwargs)
        measured["reference"] = dict(kwargs["reference"])  # read while its files are there
        return real_measure(*args, **kwargs)

    monkeypatch.setattr(render, "measure", measure)
    outcome = render.run("BM-DRUM-02", cfg, runner(), None, home=home, clock=fake.clock())
    report = outcome.report
    # No voice is heard where another voice's template plays (REQ-BEN-10).
    rate, heard = measured["rate"], measured["reference"]
    assert sorted(heard) == ["chh", "clap", "kick", "ohh"]
    for template in measured["templates"]:
        at = template.sample(rate)
        quiet = [v for v in heard if v != template.voice]
        assert all(not np.abs(heard[v][at : at + rate // 4]).any() for v in quiet)
        assert np.abs(heard[template.voice][at : at + rate // 4]).any()
    failures = [m for m in report["measurements"] if not m["passed"]]  # type: ignore[attr-defined]
    assert failures == []
    assert report["engine"] == "renoise"
    assert report["tools"]["renoise"] == "3.5.4 (fake)"  # type: ignore[index]
    assert report["files"]["project"] == "BM-DRUM-02.xrns"  # type: ignore[index]
    assert zipfile.is_zipfile(outcome.folder / "BM-DRUM-02.xrns")
    main, templates = fake.performed[0]["songs"]
    assert [t["name"] for t in main["tracks"]] == ["kick", "clap", "chh", "ohh"]
    assert [r.get("solo") for r in main["renders"]] == [None, None, None, 1, 2, 3, 4]
    assert main["renders"][0]["file"].endswith("work/warm-up.wav")  # never measured
    # Each voice's templates are rendered with the others muted, as its stem is.
    assert [r["file"].rsplit("/", 1)[1] for r in templates["renders"]] == [
        "warm-up.wav",
        *(f"templates-{v}.wav" for v in ("kick", "clap", "chh", "ohh")),
    ]
    assert [r.get("solo") for r in templates["renders"]] == [None, 1, 2, 3, 4]
    # Synth voices were rendered once by SuperCollider and load as samples.
    assert main["tracks"][0]["sample"] == str(outcome.folder / "sounds" / "kick.wav")
    assert (outcome.folder / "sounds" / "kick.wav").is_file()
    assert templates["save"].endswith("work/templates.xrns")
    assert not (cfg.data_dir / "renders" / "BM-DRUM-02" / "staging").exists()
    # The same score through SuperCollider is a different render, in its own folder.
    plain = render.run("BM-DRUM-02", cfg, runner(), None, home=home, engine="supercollider")
    assert plain.folder != outcome.folder and plain.report["engine"] == "supercollider"


@pytest.mark.lua
@pytest.mark.req("REQ-BEN-10")
def test_renoise_render_slices_a_break(conn: sqlite3.Connection, tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    add_sample(
        conn,
        tmp_path / "lib",
        "Photek Break 120bpm.wav",
        [("role", "break"), ("bpm", "120")],
        form="loop",
        seconds=2.0,
    )
    fake = FakeRenoise(bridge.jobs_dir(cfg))
    chopped = render.run("BM-DRUM-09", cfg, runner(), conn, home=home, clock=fake.clock())
    track = fake.performed[0]["songs"][0]["tracks"][0]
    assert len(track["slices"]) == 8  # one bar of break, 8 slices a bar
    assert track["transpose"] == 1  # 120 BPM break played at 130 BPM
    timing = next(m for m in chopped.report["measurements"] if m["name"].startswith("timing"))  # type: ignore[attr-defined]
    assert timing["passed"]


@pytest.mark.lua
def test_renoise_problems_are_reported(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    home = renoise_ready(tmp_path, cfg)
    broken = FakeRenoise(bridge.jobs_dir(cfg), broken=True)
    with pytest.raises(bridge.BridgeError, match="could not load the kick"):
        render.run("BM-DRUM-04", cfg, runner(), None, home=home, clock=broken.clock())

    class WrongRate(FakeRenoise):
        def sleep(self, seconds: float) -> None:
            for job_file in self.jobs.glob("*.job.lua"):
                text = job_file.read_text("utf-8").replace("rate = 48000", "rate = 44100")
                job_file.write_text(text, "utf-8")
            super().sleep(seconds)

    wrong = WrongRate(bridge.jobs_dir(cfg))
    with pytest.raises(sc.RenderError, match="at 44100 Hz, not 48000"):
        render.run("BM-DRUM-04", cfg, runner(), None, home=home, clock=wrong.clock())


# --- levels ---------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-09")
def test_level_targets_match_the_spec_table() -> None:
    spec = (Path(__file__).parents[2] / "spec/components/benchmarks.md").read_text("utf-8")
    section = spec[spec.index("### REQ-BEN-09") : spec.index("### REQ-BEN-10")]
    rows = re.findall(r"^\| (\w+) \| (-?\d+) \|$", section, re.MULTILINE)
    assert {role: float(target) for role, target in rows} == levels.TARGETS_DB
    assert "aim for -18 dB" in section and levels.DEFAULT_TARGET_DB == -18.0


@pytest.mark.req("REQ-BEN-09")
def test_gains_bring_each_sound_to_its_role_target() -> None:
    rate = 48000
    t = np.arange(rate // 4) / rate
    tone = np.sin(2 * np.pi * 1000 * t)[:, None].astype(np.float32)
    loud = levels.hit_loudness(tone, rate)
    quiet = levels.hit_loudness(tone * 0.1, rate)
    assert loud - quiet == pytest.approx(20.0, abs=0.01)
    hat = score.Voice("chh", score.Sound(role="hat"), grid="x " * 16)
    assert levels.gain_db(hat, loud) == pytest.approx(-22.0 - loud, abs=0.01)
    pushed = replace(hat, gain_db=-3.0)
    assert levels.gain_db(pushed, loud) == pytest.approx(levels.gain_db(hat, loud) - 3.0)
    assert levels.gain_db(hat, -200.0) == 12.0  # clamped
    assert levels.gain_db(hat, 40.0) == -30.0
    assert levels.gain_db(hat, float("-inf")) == 0.0
    assert levels.hit_loudness(np.zeros((100, 2), np.float32), rate) == float("-inf")
    unknown = score.Voice("zz", score.Sound(), grid="x " * 16)
    assert levels.target_for(unknown) == -18.0


@pytest.mark.req("REQ-BEN-09")
def test_supercollider_renders_apply_the_gains(conn: sqlite3.Connection, tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    add_sample(conn, tmp_path / "lib", "Loud Hat.wav", [("role", "hat")])
    outcome = render.run("BM-DRUM-01", cfg, runner(), conn, home=tmp_path)
    gains = {k["voice"]: k["gain_db"] for k in outcome.report["kit"]}  # type: ignore[attr-defined]
    sample = audio.read(tmp_path / "lib" / "Loud Hat.wav")
    assert gains["chh"] == pytest.approx(-22.0 - levels.hit_loudness(*sample), abs=0.01)
    # The fake plays each hit at the amp it's given: velocity x the hat's gain.
    peak = float(np.abs(audio.read(outcome.folder / "stems" / "chh.wav")[0]).max())
    assert peak == pytest.approx(0.8 * levels.linear(gains["chh"]), rel=0.05)
    assert set(gains) == {"kick", "clap", "chh"}
    assert outcome.passed


@pytest.mark.req("REQ-BEN-09")
def test_a_sound_that_needs_more_than_a_gain_may_add_stays_under_its_level() -> None:
    assert levels.under_db(-20.0, -10.0) == 0.0
    assert levels.under_db(-20.0, -58.5) == 26.5  # the free remix's rim shot in Renoise
    assert levels.under_db(-24.0, -37.4) == 0.0  # its shaker, 1.4 dB short: hardly to be heard
    assert levels.under_db(-20.0, float("-inf")) == 88.0  # a patch that plays nothing


@pytest.mark.req("REQ-BEN-09")
def test_a_voice_that_stays_under_its_level_has_a_line_of_its_own(
    conn: sqlite3.Connection, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The free remix's rim shot was as good as silent in Renoise for four weeks, and every
    check of it passed: each holds a voice to itself."""
    add_sample(conn, tmp_path / "lib", "Faint Hat.wav", [("role", "hat")], peak=0.001)
    outcome = render.run("BM-DRUM-01", cfg_for(tmp_path), runner(), conn, home=tmp_path)
    assert outcome.passed
    entries = {k["voice"]: k for k in outcome.report["kit"]}  # type: ignore[attr-defined]
    assert [voice for voice, entry in entries.items() if "under_db" in entry] == ["chh"]
    hat = entries["chh"]
    loudness = levels.hit_loudness(*audio.read(tmp_path / "lib" / "Faint Hat.wav"))
    assert (hat["gain_db"], hat["under_db"]) == (12.0, round(-22.0 - loudness - 12, 1))
    commands.print_report(outcome.report)
    said = capsys.readouterr().out
    assert f"so quiet that it stays {hat['under_db']:g} dB under its level" in said
    assert "  ! too quiet for the level it should have, as said above: chh\n" in said


# --- variants -------------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-07")
def test_kit_can_pick_a_lower_match_or_any_synth(conn: sqlite3.Connection, tmp_path: Path) -> None:
    lib = tmp_path / "lib"
    add_sample(conn, lib, "Hat One.wav", [("role", "hat")])
    add_sample(conn, lib, "Hat Two.wav", [("role", "hat")])
    loaded = score.load("BM-DRUM-01")
    best = {c.voice: c for c in kit.choose(loaded, conn, tmp_path / "data")}["chh"]
    second_score = replace(
        loaded,
        voices=tuple(
            replace(v, sound=replace(v.sound, pick=2)) if v.name == "chh" else v
            for v in loaded.voices
        ),
    )
    second = {c.voice: c for c in kit.choose(second_score, conn, tmp_path / "data")}["chh"]
    assert {best.label, second.label} == {"Hat One.wav", "Hat Two.wav"}
    assert second.reason == "catalogue: second hat oneshot"
    synth_kit, _ = score.variant_of(loaded, "synth-kit")
    assert all(not c.is_sample for c in kit.choose(synth_kit, conn, tmp_path / "data"))


@pytest.mark.req("REQ-BEN-07")
def test_variants_render_into_their_own_folders_and_list_together(
    conn: sqlite3.Connection, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mph.bench import feedback  # noqa: PLC0415

    add_sample(conn, tmp_path / "lib", "Hat One.wav", [("role", "hat")])
    assert run_cli(tmp_path, "render", "BM-DRUM-01", "--variant", "synth-kit") == 0
    out = capsys.readouterr().out
    assert "BM-DRUM-01 Detroit four-to-the-floor [synth-kit]: pass" in out
    # Every take by default; Renoise isn't installed here, so that take is skipped, not failed.
    assert run_cli(tmp_path, "render", "BM-DRUM-01") == 0
    out = capsys.readouterr().out
    assert "BM-DRUM-01 [renoise]: skipped, Renoise isn't set up here" in out
    assert "[supercollider]: pass" in out and "[other-hat]: pass" in out
    assert "[fresh-take]: pass" in out  # its picks aren't here, so it falls back (REQ-BEN-16)
    assert run_cli(tmp_path, "render", "BM-DRUM-01", "--variant", "renoise") == 1  # named: must
    assert "BM-DRUM-01 [renoise]: Renoise can't render yet" in capsys.readouterr().err
    renders = cfg_for(tmp_path).data_dir / "renders"
    listed = next(b for b in feedback.listing(renders, None) if b["id"] == "BM-DRUM-01")
    by_name = {v["name"]: v for v in listed["takes"]}
    assert list(by_name) == ["renoise", "supercollider", "synth-kit", "other-hat", "fresh-take"]
    assert by_name["renoise"]["report"] is None
    assert by_name["synth-kit"]["report"]["variant_title"] == "every part a SuperCollider synth"
    hashes = {v["report"]["score_hash"] for v in by_name.values() if v["report"]}
    assert len(hashes) == 4
    fresh = {k["voice"]: k["why"] for k in by_name["fresh-take"]["report"]["kit"]}
    assert fresh["kick"].endswith("isn't in the catalogue")  # and says what became of the pick
    assert run_cli(tmp_path, "report", "BM-DRUM-01") == 0
    assert capsys.readouterr().out.count("BM-DRUM-01 Detroit four-to-the-floor [") == 4
    assert feedback.latest(renders, "BM-DRUM-01", "supercollider")["engine"] == "supercollider"  # type: ignore[index]


# --- the acid line (BM-BASS-01) ---------------------------------------------------------


def test_acid_notes_slide_on_the_held_synth(tmp_path: Path) -> None:
    loaded = score.load("BM-BASS-01")
    plan = sc.Plan(loaded, kit.choose(loaded, None, tmp_path), 48000, tmp_path / "defs")
    found = score.events(loaded)
    messages = [(b.time_s, m) for b in sc.build(plan, found) for m in b.messages]
    starts = [m for _, m in messages if m.address == "/s_new"]
    glides = [m for _, m in messages if m.address == "/n_set" and "freq" in m.args]
    slid = [e for e in found if e.step % 16 == 5]  # D#2 slides into C2 on step 5
    assert len(glides) == len(slid) == 8  # once a bar
    assert len(starts) == len(found) - len(glides)  # a slid note doesn't retrigger
    for glide in glides:
        _, name, hz, accent_name, accent = glide.args
        assert (name, accent_name, accent) == ("freq", "acc", 0)
        assert hz == pytest.approx(sc.hz(36))
    first = starts[0].args
    assert (
        first[0] == "mph_acid"
        and dict(zip(first[4::2], first[5::2], strict=True))["cutoff"] == 420.0
    )
    releases = [t for t, m in messages if m.address == "/n_set" and m.args[1:] == ("gate", 0)]
    assert releases[0] == pytest.approx(round(loaded.step_s / 2 * 48000) / 48000)


@pytest.mark.req("REQ-BEN-03")
@pytest.mark.req("REQ-AUD-04")
def test_acid_line_renders_in_supercollider_and_measures_its_notes(tmp_path: Path) -> None:
    cfg = cfg_for(tmp_path)
    # Keep work/ (REQ-RET-03 deletes it by default) to check the probe renders were made.
    cfg = replace(cfg, retention=replace(cfg.retention, keep_work=True))
    home = renoise_ready(tmp_path, cfg)  # Renoise is ready, but a melodic part needs SuperCollider
    outcome = render.run("BM-BASS-01", cfg, runner(), None, home=home)
    report = outcome.report
    assert report["engine"] == "supercollider"
    measured = {m["name"]: m for m in report["measurements"]}  # type: ignore[attr-defined]
    for name in (
        "accent: acid louder (dB)",
        "accent: acid brighter (centroid ratio)",
        "slide: acid level change into a slid note (dB)",
        "slide: acid pitch error once a glide settles (cents)",
        "aliasing: acid inharmonic energy (dB)",
    ):
        assert measured[name]["passed"], measured[name]
    assert [m for m in measured.values() if not m["passed"]] == []
    assert (outcome.folder / "work" / "probe-acid.wav").is_file()
    assert (outcome.folder / "work" / "glide-acid.wav").is_file()
    with pytest.raises(sc.RenderError, match="only SuperCollider can play"):
        render.run("BM-BASS-01", cfg, runner(), None, home=home, engine="renoise")
    # A variant isn't held to brighter accents: its controls sit at the ends of their range.
    wide = render.run("BM-BASS-01", cfg, runner(), None, home=home, variant="cutoff-high")
    names = {m["name"] for m in wide.report["measurements"]}  # type: ignore[attr-defined]
    assert "accent: acid brighter (centroid ratio)" not in names
    assert wide.folder != outcome.folder


def test_acid_templates_pair_each_accent_with_a_plain_note() -> None:
    loaded = score.load("BM-BASS-01")
    templates = render.template_events(loaded, score.events(loaded))
    kinds = {(e.pitch, e.accent) for e in templates}
    for pitch, accent in list(kinds):
        if accent:
            assert (pitch, False) in kinds
    assert not any(e.tie for e in templates)


@pytest.mark.req("REQ-BEN-05")
def test_kit_passes_over_hats_that_whistle(conn: sqlite3.Connection, tmp_path: Path) -> None:
    lib, hat = tmp_path / "lib", [("role", "hat")]
    add_sample(conn, lib, "A Analogue Hat 17.wav", hat, seconds=0.05, freq=9000.0)  # whistles
    loaded = score.load("BM-DRUM-01")
    # With nothing else to choose, the tonal hat is still used.
    only = {c.voice: c for c in kit.choose(loaded, conn, tmp_path / "data")}["chh"]
    assert only.label.endswith("A Analogue Hat 17.wav") and "passing over" not in only.reason
    add_sample(conn, lib, "B Closed Hat.wav", hat, seconds=0.05, noise=True)
    chosen = {c.voice: c for c in kit.choose(loaded, conn, tmp_path / "data")}["chh"]
    assert chosen.label.endswith("B Closed Hat.wav")
    assert chosen.reason.endswith("passing over 1 that whistle rather than hiss")
    # Other roles aren't judged this way: a kick is meant to have a pitch.
    add_sample(conn, lib, "A Kick.wav", [("role", "kick")])
    assert {c.voice: c for c in kit.choose(loaded, conn, tmp_path / "data")}["kick"].label.endswith(
        "A Kick.wav"
    )
    assert not kit.tonal(tmp_path / "missing.wav")  # unreadable: left for the render to report


@pytest.mark.req("REQ-BEN-05")
def test_garage_patterns_take_a_garage_snare(conn: sqlite3.Connection, tmp_path: Path) -> None:
    """Dean failed BM-DRUM-03 and 10 for a dubstep snare that won on its name (2026-11-10)."""
    lib, snare = tmp_path / "lib", [("role", "snare")]
    add_sample(conn, lib, "A Dubstep Snare 13.wav", snare)  # sorts first among equals
    add_sample(conn, lib, "Bass House And Garage Snare Clap 03.wav", snare)
    for benchmark in ("BM-DRUM-03", "BM-DRUM-10"):
        chosen = {c.voice: c for c in kit.choose(score.load(benchmark), conn, tmp_path / "data")}
        assert chosen["snare"].label == "Bass House And Garage Snare Clap 03.wav"
        assert chosen["snare"].reason == "catalogue: best snare oneshot matching garage"


# --- sounds an agent picked (REQ-BEN-16) ------------------------------------------------


def pinned(kick: str, hat: str, brk: str = "") -> score.Score:
    """A score that pins its kick and hat, and maybe a break, by their hashes."""
    loop = (
        f"""
[voices.brk]
slices = [1, 2, 3, 4, 5, 6, 7, 8]
sound = {{ role = "break", hash = "{brk}", why = "a dusty break" }}
"""
        if brk
        else ""
    )
    return score.load_text(
        f"""
id = "BM-P"
bpm = 120
bars = 1
[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = {{ role = "kick", words = ["909"], hash = "{kick}", why = "a rounder kick" }}
[voices.chh]
grid = ". . x . . . x . . . x . . . x ."
sound = {{ role = "hat", hash = "{hat}", why = "a crisp hat" }}
[voices.shaker]
grid = "x x x x x x x x x x x x x x x x"
sound = {{ synth = "mph_shaker", why = "Dean preferred the synth shaker" }}
"""
        + loop
    )


@pytest.mark.req("REQ-BEN-16")
def test_a_pinned_sound_plays_as_picked_and_says_why(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    lib, data = tmp_path / "lib", tmp_path / "data"
    add_sample(conn, lib, "A Kick 909.wav", [("role", "kick")])  # what the search would take
    kick = add_sample(conn, lib, "Z Kick 909.wav", [("role", "kick")])
    hat = add_sample(conn, lib, "Z Hat.wav", [("role", "hat")], seconds=0.05, noise=True)
    chosen = {c.voice: c for c in kit.choose(pinned(kick, hat), conn, data)}
    assert (chosen["kick"].label, chosen["kick"].digest) == ("Z Kick 909.wav", kick)
    assert chosen["kick"].reason == "picked: a rounder kick"
    assert chosen["kick"].licence == "commercial-pack"
    assert chosen["chh"].reason == "picked: a crisp hat"
    assert (chosen["shaker"].synthdef, chosen["shaker"].reason) == (
        "mph_shaker",
        "picked: Dean preferred the synth shaker",
    )
    # Reports record the pin with the request, so a passed take keeps it (REQ-BEN-15).
    voice = pinned(kick, hat).voice("kick")
    assert kit.request_of(voice)["hash"] == kick
    kept = kit.Kept(kick, "Z Kick 909.wav", "picked: a rounder kick", "feedfacefeedface")
    again = kit.choose(pinned(kick, hat), conn, data, keep={"kick": kept})[0]
    assert again.reason == "picked: a rounder kick; kept from passed render feedfacefeedface"


@pytest.mark.req("REQ-BEN-16")
def test_a_pinned_sound_that_cant_play_falls_back_and_says_so(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    lib, data = tmp_path / "lib", tmp_path / "data"
    add_sample(conn, lib, "A Kick 909.wav", [("role", "kick")])
    m4a = add_sample(conn, lib, "Kick 909.m4a", [("role", "kick")], container="m4a")
    gone = add_sample(conn, lib, "Gone Kick 909.wav", [("role", "kick")])
    (lib / "Gone Kick 909.wav").unlink()
    whistle = add_sample(conn, lib, "A Whistle Hat.wav", [("role", "hat")], freq=9000.0)
    add_sample(conn, lib, "B Hat.wav", [("role", "hat")], seconds=0.05, noise=True)
    search = "catalogue: best kick oneshot matching 909"

    def reasons(kick: str, hat: str) -> dict[str, str]:
        return {c.voice: c.reason for c in kit.choose(pinned(kick, hat), conn, data)}

    missing = "00" * 32
    found = reasons(missing, whistle)
    assert found["kick"] == f"{search}; the picked sound {missing[:12]} isn't in the catalogue"
    assert found["chh"] == (
        "catalogue: best hat oneshot, passing over 1 that whistle rather than hiss; "
        f"the picked sound {whistle[:12]} whistles rather than hisses"
    )
    assert reasons(m4a, whistle)["kick"].endswith(
        f"{m4a[:12]} is m4a, which SuperCollider can't play as it is"
    )
    assert reasons(gone, whistle)["kick"].endswith(f"{gone[:12]} isn't on disk")
    with conn:
        conn.execute("UPDATE asset SET channels = 6 WHERE hash = ?", (gone,))
    assert reasons(gone, whistle)["kick"].endswith(
        "has 6 channels, and a voice plays mono or stereo"
    )
    plain = {c.voice: c.reason for c in kit.choose(pinned(missing, whistle), None, data)}
    assert (
        plain["kick"]
        == f"synth fallback: no catalogue; the picked sound {missing[:12]} needs the catalogue"
    )
    # A break needs its tempo to be sliced, so a pinned loop without one gives way too.
    add_sample(conn, lib, "Break 170.wav", [("role", "break"), ("bpm", "170")], form="loop")
    still = add_sample(conn, lib, "Still Break.wav", [("role", "break")], form="loop")
    brk = {c.voice: c for c in kit.choose(pinned(missing, whistle, still), conn, data)}["brk"]
    assert brk.label == "Break 170.wav"
    assert brk.reason.endswith(f"{still[:12]} has no known tempo to slice it by")


# --- a pass is a pass (REQ-BEN-14, REQ-BEN-15) -------------------------------------------


def _kit(tmp_path: Path) -> dict[str, dict[str, Any]]:
    from mph.bench import feedback  # noqa: PLC0415

    made = feedback.latest(cfg_for(tmp_path).data_dir / "renders", "BM-DRUM-01", "supercollider")
    assert made is not None
    return {entry["voice"]: {**entry, "score_hash": made["score_hash"]} for entry in made["kit"]}


@pytest.mark.req("REQ-BEN-14")
@pytest.mark.req("REQ-BEN-15")
@pytest.mark.req("REQ-FBK-06")
def test_a_resolved_take_waits_for_force_and_a_pass_keeps_its_sounds(
    conn: sqlite3.Connection,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from mph.bench import feedback  # noqa: PLC0415

    # A minute between renders, as on a real machine: the newest render is the newest by time.
    minutes = iter(range(60))
    monkeypatch.setattr(render, "utc_now", lambda: f"2026-11-13T09:{next(minutes):02d}:00+00:00")
    lib = tmp_path / "lib"
    add_sample(conn, lib, "Kick B.wav", [("role", "kick")])
    take = ("render", "BM-DRUM-01", "--variant", "supercollider")
    assert run_cli(tmp_path, *take) == 0
    assert "[supercollider]: rendering, never rendered" in capsys.readouterr().out
    first = _kit(tmp_path)["kick"]
    assert first["sound"] == "Kick B.wav"
    assert first["request"] == {"role": "kick", "words": ["909"], "synth": "", "pick": 1}

    assert run_cli(tmp_path, *take) == 0  # rendered, not rated yet: nothing changed
    assert "skipped, not rated yet, and nothing changed" in capsys.readouterr().out

    renders = cfg_for(tmp_path).data_dir / "renders"

    def rate(**asked: object) -> None:
        feedback.rate(conn, renders, {"id": "BM-DRUM-01", "scope": "all", **asked})

    rate(stars=4)  # a pass, resolved by its stars
    assert run_cli(tmp_path, *take) == 0
    out = capsys.readouterr().out
    assert "[supercollider]: skipped, resolved (4 stars), so only --force-rerender" in out
    assert "1 skipped: resolved, or nothing changed since their newest render." in out

    # A new sound that sorts first would win a fresh choice, but the passed take keeps its kick.
    add_sample(conn, lib, "A Kick.wav", [("role", "kick")])
    assert run_cli(tmp_path, *take) == 0
    assert "skipped, resolved (4 stars)" in capsys.readouterr().out
    assert run_cli(tmp_path, *take, "--force-rerender") == 0
    assert "rendering, asked to (--force-rerender)" in capsys.readouterr().out
    again = _kit(tmp_path)["kick"]
    assert again["sound"] == "Kick B.wav"
    assert again["why"].endswith(f"; kept from passed render {first['score_hash']}")
    assert again["score_hash"] == first["score_hash"]  # same render, so the rating still stands

    # Unresolved, a pass keeps its sounds and waits for something to change.
    rate(stars=4, status="unresolved", notes="hats up a little")
    assert run_cli(tmp_path, *take) == 0
    assert "skipped, unresolved (4 stars), waiting for a change" in capsys.readouterr().out

    # A fail chooses afresh, so the kick that would win now is a change worth a render.
    rate(stars=2, notes="kick too soft")
    assert run_cli(tmp_path, *take) == 0
    assert "rendering, it would choose other sounds now (kick)" in capsys.readouterr().out
    assert _kit(tmp_path)["kick"]["sound"] == "A Kick.wav"
    # Other sounds make another render, which Dean hasn't heard: it waits for his rating,
    # and his stands for it till then (REQ-FBK-06).
    assert run_cli(tmp_path, *take) == 0
    out = capsys.readouterr().out
    assert "skipped, unresolved (2 stars), rendered again since it was rated: waiting" in out


@pytest.mark.req("REQ-BEN-15")
def test_a_kept_sound_gives_way_to_a_new_request_or_a_missing_file(
    conn: sqlite3.Connection, tmp_path: Path
) -> None:
    lib, data = tmp_path / "lib", tmp_path / "data"
    old = add_sample(conn, lib, "Kick B.wav", [("role", "kick")])
    add_sample(conn, lib, "A Kick.wav", [("role", "kick")])
    loaded = score.load("BM-DRUM-01")
    kick = loaded.voice("kick")
    asked = kit.request_of(kick)

    def chosen(kept: kit.Kept) -> str:
        return {c.voice: c for c in kit.choose(loaded, conn, data, keep={"kick": kept})}[
            "kick"
        ].label

    kept = kit.Kept(old, "Kick B.wav", "catalogue: best kick oneshot", "feedfacefeedface", asked)
    assert chosen(kept) == "Kick B.wav"
    assert chosen(replace(kept, request=None)) == "Kick B.wav"  # not recorded: kept
    assert chosen(replace(kept, request={**asked, "words": ["808"]})) == "A Kick.wav"
    assert chosen(replace(kept, digest="00" * 32)) == "A Kick.wav"  # not in the catalogue
    (lib / "Kick B.wav").unlink()
    assert chosen(kept) == "A Kick.wav"  # gone from disk
