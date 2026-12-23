"""A SuperCollider take as code (spec/components/benchmarks.md, REQ-BEN-23)."""

from __future__ import annotations

import math
import re
import struct
from dataclasses import replace
from pathlib import Path

import pytest

from mph.bench import kit, osc, sc, scd, scmix, score
from mph.bench.osc import Arg, Bundle, Message

TOKEN = re.compile(
    r"""\s*(?:
        (?P<open>Int8Array\[|\[) | (?P<close>\]) | (?P<comma>,)
      | (?P<number>-?inf|-?\d+(?:\.\d+)?(?:e[+-]?\d+)?)
      | (?P<symbol>\\[a-z][A-Za-z0-9_]*) | '(?P<quoted>[^']*)'
      | "(?P<string>(?:[^"\\]|\\.)*)"
    )""",
    re.VERBOSE,
)


def read_back(line: str) -> Bundle:
    """One line of score.scd, read as sclang reads it: an array of a time and
    messages, each an array of its address and arguments."""
    stack: list[list[object]] = [[]]
    blobs: list[bool] = []
    at = 0
    while at < len(line):
        found = TOKEN.match(line, at)
        assert found, line[at:]
        at = found.end()
        kind, text = found.lastgroup, found.group(found.lastgroup or 0)
        if kind == "open":
            stack.append([])
            blobs.append(text.startswith("Int8Array"))
        elif kind == "close":
            done = stack.pop()
            blob = blobs.pop()
            item = struct.pack(f">{len(done)}b", *done) if blob else done
            stack[-1].append(item)
        elif kind == "number":
            stack[-1].append(float(text) if re.search(r"[.ei]", text) else int(text))
        elif kind == "symbol":
            stack[-1].append(text[1:])
        elif kind in {"quoted", "string"}:
            stack[-1].append(re.sub(r"\\(.)", r"\1", text))
    (line_read,) = stack[0]
    assert isinstance(line_read, list)
    time, *messages = line_read
    assert isinstance(time, float)
    return Bundle(time, tuple(_message(m) for m in messages))


def _message(raw: object) -> Message:
    assert isinstance(raw, list)
    address, *args = raw
    # sclang sends a float as a float32 and an integer as an int32, as mph does.
    sent: list[Arg] = [scd.float32(a) if isinstance(a, float) else a for a in args]
    return Message(str(address), tuple(sent))


def score_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("[")]


@pytest.mark.req("REQ-BEN-23")
@pytest.mark.parametrize(
    "value",
    [0.0, 1.0, -1.0, 0.1, 0.5, 1 / 3, 1e-5, 2.08e-5, 1.5e6, 3.4e38, 1.1754944e-38, -0.25],
)
def test_a_float_is_written_as_the_shortest_decimal_sclang_reads_back(value: float) -> None:
    sent = scd.float32(value)
    text = scd.number(sent)
    assert scd.float32(float(text)) == sent
    assert "." in text or "e" in text  # sclang reads it as a Float, not an Integer
    assert len(text.replace("-", "").replace(".", "")) <= len(repr(sent))


@pytest.mark.req("REQ-BEN-23")
def test_arguments_are_written_as_sclang_literals() -> None:
    assert scd.literal(7) == "7"
    assert scd.literal(0.5) == "0.5"
    assert scd.literal(math.inf) == "inf"
    assert scd.literal("amp") == "\\amp"  # a symbol
    assert scd.literal("a path/x.wav") == '"a path/x.wav"'  # not a symbol's shape: a string
    assert scd.literal('say "hi"\\') == '"say \\"hi\\"\\\\"'
    assert scd.literal(b"\x01\xff") == "Int8Array[1, -1]"
    for bad in (True, math.nan):
        with pytest.raises(scd.CodeError):
            scd.literal(bad)


def plan_for(benchmark_id: str, tmp_path: Path, **changes: object) -> sc.Plan:
    loaded = score.load(benchmark_id)
    choices = list(kit.choose(loaded, None, tmp_path))
    plan = sc.Plan(loaded, choices, 96000, tmp_path / "defs")
    return replace(plan, **changes)  # type: ignore[arg-type]


@pytest.mark.req("REQ-BEN-23")
def test_the_score_reads_back_as_mphs_with_sounds_named_from_the_bundle(tmp_path: Path) -> None:
    plan = plan_for("BM-DRUM-02", tmp_path)
    sample = kit.Choice("kick", "mph_sample", "picked", path="/lib/drums/Big Kick.wav")
    choices = [sample if c.voice == "kick" else c for c in plan.choices]
    plan = replace(plan, choices=choices)
    sent = osc.decode_score(osc.encode_score(sc.build(plan, score.events(plan.score))))
    files = {sample.path: scd.sample_file("kick", sample.path)}
    text = scd.score_text("BM-DRUM-02 Jersey garage shuffle", sent, files)
    back = [read_back(line) for line in score_lines(text)]
    assert len(back) == len(sent)
    for mine, theirs in zip(back, sent, strict=True):
        assert mine.time_s == theirs.time_s
        expected = []
        for message in theirs.messages:
            args = list(message.args)
            if message.address == "/d_loadDir":
                args = ["synthdefs"]
            if message.address == "/b_allocRead":
                args[1] = "samples/kick/Big Kick.wav"
            expected.append(Message(message.address, tuple(args)))
        assert list(mine.messages) == expected
    loads = [m for b in back for m in b.messages if m.address == "/b_allocRead"]
    assert [m.args[1] for m in loads] == ["samples/kick/Big Kick.wav"]
    with pytest.raises(scd.CodeError, match="isn't one of the take's sounds"):
        scd.score_text("x", sent, {})


@pytest.mark.req("REQ-BEN-23")
def test_a_mixs_score_holds_its_synths_and_automation(tmp_path: Path) -> None:
    plan = plan_for("BM-LTFS-01", tmp_path, master_only=True)
    sent = osc.decode_score(osc.encode_score(sc.build(plan, score.events(plan.score))))
    back = [read_back(line) for line in score_lines(scd.score_text("x", sent, {}))]
    assert [b.messages for b in back] == [
        tuple(
            Message(m.address, ("synthdefs",)) if m.address == "/d_loadDir" else m
            for m in b.messages
        )
        for b in sent
    ]
    assert any(m.address == "/n_set" for b in back for m in b.messages)  # automation


@pytest.mark.req("REQ-BEN-23")
def test_times_snapped_to_their_tags_give_mphs_tags_when_sclang_truncates() -> None:
    # sclang's asRawOSC truncates a time's fraction; mph's tags round it. The
    # runner adds half a unit to the time rounded to its tag (as doubles).
    unit = 4294967296.0
    for t in (0.0, 0.1, 1 / 3, 12.345678901, 59.99999999, 481.0 - 1 / 96000, 1234.5 / 96000):
        snapped = (round(t * unit) + 0.5) / unit
        whole = int(snapped)
        assert struct.pack(">II", whole, int((snapped - whole) * unit)) == osc.timetag(t)


@pytest.mark.req("REQ-BEN-23")
@pytest.mark.parametrize(("benchmark_id", "mixed"), [("BM-LTFS-01", True), ("BM-DRUM-02", False)])
def test_the_runner_renders_as_mph_does(tmp_path: Path, benchmark_id: str, mixed: bool) -> None:
    plan = plan_for(benchmark_id, tmp_path, master_only=mixed)
    text = scd.runner_text(f"{benchmark_id} its title", plan)
    memory = scmix.memory_kb(plan.score, plan.rate)
    flags = f"-o {plan.channels} -w {sc.WIRE_BUFFERS} -m {memory} -r {sc.GENERATORS} -N"
    assert f'Server.program + "{flags}"' in text
    assert '+ "96000 WAV float"' in text
    assert "4294967296.0" in text  # a Float: the Integer literal would overflow
    # `sclang <id>.scd` names no folder, and the sound files are in the one above it.
    assert "File.realpath(thisProcess.nowExecutingPath).dirname" in text
    assert ("mixdown" in text) is not mixed
    assert ('"voices.wav"' in text) is not mixed
    assert text.count("(") == text.count(")") and text.count("{") == text.count("}")


@pytest.mark.req("REQ-BEN-23")
def test_the_synths_load_into_a_running_sclang_or_run_as_mph_runs_them(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    text = scd.synthdefs_text()
    assert scd.LOADED_FOLDER in text and scd.ARGV_FOLDER not in text
    assert "\n0.exit;" not in text and "if(~mph_synthdefs.isNil) { 0.exit };" in text
    assert (
        text.replace(scd.LOADED_FOLDER, scd.ARGV_FOLDER).replace(scd.LOADED_EXIT, scd.EXIT)
        == sc.synthdef_source()
    )  # every synth as mph renders it
    monkeypatch.setattr(scd, "synthdef_source", lambda: "var dir = 1;")
    with pytest.raises(scd.CodeError):
        scd.synthdefs_text()


@pytest.mark.req("REQ-BEN-23")
def test_the_code_is_written_beside_the_render(tmp_path: Path) -> None:
    plan = plan_for("BM-DRUM-02", tmp_path)
    score_file = tmp_path / "work" / "render.osc"
    score_file.parent.mkdir()
    score_file.write_bytes(osc.encode_score(sc.build(plan, score.events(plan.score))))
    named = scd.write(tmp_path, score_file, plan, "BM-DRUM-02 Jersey garage shuffle")
    assert named == "supercollider/BM-DRUM-02.scd"
    code = tmp_path / "supercollider"
    assert sorted(p.name for p in code.iterdir()) == [
        "BM-DRUM-02.scd",
        "score.scd",
        "synthdefs.scd",
    ]
    assert (code / "score.scd").read_text().startswith("// BM-DRUM-02 Jersey garage shuffle")
