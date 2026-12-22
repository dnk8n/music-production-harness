"""A SuperCollider take as code (spec/components/benchmarks.md, REQ-BEN-23).

mph renders a SuperCollider take by handing scsynth an OSC score (``sc.py``,
ADR-0002). Written out as sclang, the same score is code that a SuperCollider
user can read, change and run without mph. The render writes three files into
the take's ``supercollider/`` folder:

- ``score.scd``: the master's pass of the score, a bundle a line, each an sclang
  array of its time in seconds and its messages;
- ``synthdefs.scd``: every synth, as rendered: mph's own ``synthdefs.scd``,
  which writes to the folder in ``~mph_synthdefs`` when the runner sets it;
- ``<id>.scd``: the runner, which compiles the synths, reads the score and
  renders it with scsynth's non-realtime mode and the options mph uses.

A sample file is named from the take's bundle (REQ-FBK-09) as
``samples/<voice>/<file name>``, and the synths' folder as ``synthdefs``; the
runner resolves both. Numbers are written so that sclang reads back what mph
sent: an integer as an integer (OSC int32), a float as the shortest decimal
whose float32 is the one mph sent, and a time as the double that mph's time tag
stands for. sclang truncates a time to its tag where mph rounds it
(``osc.timetag``), so the runner adds half a tag's unit to each time rounded to
its tag, which gives mph's tags for any time written in the score.
"""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Mapping, Sequence
from pathlib import Path

from mph.bench import scmix
from mph.bench.osc import Arg, Bundle, Message, decode_score
from mph.bench.sc import GENERATORS, WIRE_BUFFERS, Plan, synthdef_source

FOLDER = "supercollider"
SCORE = "score.scd"
SYNTHDEFS = "synthdefs.scd"
DEFS = "synthdefs"  # the compiled synths' folder, beside the code
MIX = "mix.wav"
VOICES = "voices.wav"  # a score without a mix: each voice's own pair of channels
LOAD_DIR = "/d_loadDir"
LOAD_FILE = "/b_allocRead"  # its second argument is a sound file
SYMBOL = re.compile(r"[a-z][A-Za-z0-9_]*\Z")
FLOAT_DIGITS = 9  # enough for any float32
# mph runs synthdefs.scd as `sclang synthdefs.scd <folder>`, which exits when
# it is done; the take's runner loads it into a running sclang instead.
ARGV_FOLDER = "var dir = thisProcess.argv[0];"
LOADED_FOLDER = "var dir = ~mph_synthdefs ? thisProcess.argv[0];  // the runner sets it"
EXIT = "\n0.exit;\n"
LOADED_EXIT = "\nif(~mph_synthdefs.isNil) { 0.exit };  // sclang stays running for the runner\n"


class CodeError(ValueError):
    pass


def sample_file(voice: str, path: str) -> str:
    """Where a sound file a take played sits in the take's bundle (REQ-FBK-09)."""
    return f"samples/{voice}/{Path(path).name}"


def float32(value: float) -> float:
    return float(struct.unpack(">f", struct.pack(">f", value))[0])


def number(value: float) -> str:
    """The shortest decimal that sclang reads as this float32, written as a float."""
    if math.isnan(value):
        raise CodeError("a score can't send NaN")
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    text = repr(value)
    for digits in range(1, FLOAT_DIGITS + 1):
        if float32(float(shortest := f"{value:.{digits}g}")) == value:
            text = shortest
            break
    return text if any(c in text for c in ".e") else f"{text}.0"


def string(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def literal(arg: Arg) -> str:
    """One OSC argument as sclang writes it: an int32, a float32, a symbol or
    string (both OSC strings), or a blob."""
    if isinstance(arg, bool):
        raise CodeError("OSC has no bool here")
    if isinstance(arg, int):
        return str(arg)
    if isinstance(arg, float):
        return number(arg)
    if isinstance(arg, str):
        return f"\\{arg}" if SYMBOL.match(arg) else string(arg)
    signed = struct.unpack(f">{len(arg)}b", bytes(arg))  # sclang's Int8Array holds bytes signed
    return "Int8Array[" + ", ".join(str(b) for b in signed) + "]"


def _message(message: Message, files: Mapping[str, str]) -> str:
    args = [literal(a) for a in message.args]
    if message.address == LOAD_DIR:
        args = [string(DEFS)]
    elif message.address == LOAD_FILE:
        path = str(message.args[1])
        if path not in files:
            raise CodeError(f"the score reads {path}, which isn't one of the take's sounds")
        args[1] = string(files[path])
    return "[" + ", ".join([f"'{message.address}'", *args]) + "]"


def score_text(title: str, bundles: Sequence[Bundle], files: Mapping[str, str]) -> str:
    """The score, a bundle a line; ``files`` names each sound file from the bundle."""
    head = [
        f"// {title}: the take's non-realtime score (REQ-BEN-23), a bundle a line:",
        "// [time in seconds, [OSC command, arguments ...], ...]. A sound file is named",
        "// from the take's bundle, and \"synthdefs\" is the compiled synths' folder.",
    ]
    body = [
        f"[{bundle.time_s!r}, {', '.join(_message(m, files) for m in bundle.messages)}]"
        for bundle in bundles
    ]
    return "\n".join([*head, *body]) + "\n"


MIXDOWN = """
// A score without a mix writes each voice to its own pair of channels, and
// the mix is their sum, as mph's master is.
var mixdown = { |from, to|
    var voices = SoundFile.openRead(from), channels = voices.numChannels;
    var sum = SoundFile.new.headerFormat_("WAV").sampleFormat_("float")
        .numChannels_(2).sampleRate_(voices.sampleRate);
    var chunk = FloatArray.newClear(8192 * channels);
    sum.openWrite(to);
    while { voices.readData(chunk); chunk.size > 0 } {
        var frames = chunk.size div: channels, pair = FloatArray.newClear(frames * 2);
        frames.do { |i|
            (channels div: 2).do { |v|
                pair[2 * i] = pair[2 * i] + chunk[(i * channels) + (2 * v)];
                pair[(2 * i) + 1] = pair[(2 * i) + 1] + chunk[(i * channels) + (2 * v) + 1];
            };
        };
        sum.writeData(pair);
        chunk = FloatArray.newClear(8192 * channels);
    };
    voices.close;
    sum.close;
};
"""


def runner_text(title: str, plan: Plan) -> str:
    """``<id>.scd``: compiles the synths, reads the score and renders it as mph did."""
    mixed = plan.layout.mixed
    out = MIX if mixed else VOICES
    memory = scmix.memory_kb(plan.score, plan.rate)
    flags = f"-o {plan.channels} -w {WIRE_BUFFERS} -m {memory} -r {GENERATORS}"
    done = (
        '"Rendered %".format(mix).postln'
        if mixed
        else 'mixdown.(out, mix); "Rendered % and %".format(out, mix).postln'
    )
    return f"""// {title}: the take as SuperCollider code (REQ-BEN-23).
// Run this file in SuperCollider 3.13 or later (open it, click inside the
// parentheses below and press Cmd-Return), or run `sclang {plan.score.id}.scd`.
// It compiles the synths in synthdefs.scd into ./synthdefs, reads score.scd (a
// bundle a line: a time in seconds, then OSC messages) and renders it with
// scsynth's non-realtime mode, with the options mph used, into ./{MIX}{
        "" if mixed else f" (each voice's pair of channels in ./{VOICES}, then their sum)"
    }.
// Change a synth, a note or a level, and run it again.
(
var here = File.realpath(thisProcess.nowExecutingPath).dirname;  // whole, however it was named
var root = here.dirname;  // the take's bundle: sound files are named from it
var defs = here +/+ "{DEFS}";
var oscFile = here +/+ "score.osc";
var out = here +/+ "{out}";
var mix = here +/+ "{MIX}";
var bundles = List.new;
var file, command;
{"" if mixed else MIXDOWN}
File.mkdir(defs);
~mph_synthdefs = defs;
(here +/+ "{SYNTHDEFS}").load;
~mph_synthdefs = nil;
File.readAllString(here +/+ "{SCORE}").split($\\n).do {{ |line|
    if(line.beginsWith("[")) {{ bundles.add(line.interpret) }};
}};
bundles.do {{ |bundle|
    // sclang truncates a time to its OSC time tag where mph rounds it: half a
    // tag's unit on top of the time rounded to its tag gives mph's tag.
    bundle[0] = ((bundle[0] * 4294967296.0).round + 0.5) / 4294967296.0;
    bundle.drop(1).do {{ |message|
        switch(message[0].asString)
            {{ "{LOAD_DIR}" }} {{ message[1] = defs }}
            {{ "{LOAD_FILE}" }} {{ message[2] = root +/+ message[2] }};
    }};
}};
// In time order, keeping the order of bundles at the same time, as mph does.
bundles = bundles.asArray.collect {{ |bundle, i| [bundle[0], i, bundle] }}
    .sort {{ |a, b| (a[0] < b[0]) or: {{ (a[0] == b[0]) and: {{ a[1] < b[1] }} }} }}
    .collect {{ |entry| entry[2] }};
file = File(oscFile, "w");
bundles.do {{ |bundle| var raw = bundle.asRawOSC; file.putInt32(raw.size); file.write(raw) }};
file.close;
command = Server.program + "{flags} -N" + oscFile.quote + "_" + out.quote
    + "{plan.rate} WAV float";
"Rendering %".format(out).postln;
command.unixCmd({{ |code|
    if(code == 0) {{ {done} }} {{ "scsynth stopped with code %".format(code).postln }};
    if(Platform.ideName == "none") {{ code.exit }};
}});
)
"""


def synthdefs_text() -> str:
    """mph's ``synthdefs.scd`` as the runner loads it: it writes the synths to
    the folder in ``~mph_synthdefs`` when that is set, and doesn't exit then."""
    source = synthdef_source()
    if source.count(ARGV_FOLDER) != 1 or source.count(EXIT) != 1:
        raise CodeError("synthdefs.scd no longer takes its folder or exits as scd.py expects")
    return source.replace(ARGV_FOLDER, LOADED_FOLDER).replace(EXIT, LOADED_EXIT)


def write(folder: Path, score_file: Path, plan: Plan, title: str) -> str:
    """Writes the take's code into ``folder/supercollider`` from the OSC score
    that scsynth rendered; returns the runner's name in the render folder."""
    code = folder / FOLDER
    code.mkdir(parents=True, exist_ok=True)
    files = {c.path: sample_file(c.voice, c.path) for c in plan.choices if c.is_sample}
    bundles = decode_score(score_file.read_bytes())
    (code / SCORE).write_text(score_text(title, bundles, files), "utf-8")
    (code / SYNTHDEFS).write_text(synthdefs_text(), "utf-8")
    runner = code / f"{plan.score.id}.scd"
    runner.write_text(runner_text(title, plan), "utf-8")
    return f"{FOLDER}/{runner.name}"
