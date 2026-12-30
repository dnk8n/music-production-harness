"""A small Renoise song for the demo library (spec/components/companion-app.md, REQ-APP-25): a
track and an instrument for each voice, its sound inside and its notes in one pattern.

The song of a real take is Renoise's own work (ADR-0009). The demo runs without Renoise, but
whoever tries it opens what they were given, and Renoise crashes on a song with no pattern in
it. So this writes down what Renoise 3.5 needs to open a song and play it, in Renoise's own
words. What isn't there, Renoise makes as it does for a new song.
"""

from __future__ import annotations

import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path

from mph import xrns

FORMAT = 67  # Renoise 3.5's number for the way it writes a song
LINES_PER_BEAT = 4
NOTE = "C-4"  # plays a sound at its own pitch
FULL = 0x80  # what a note's volume column says for a hit at full strength


@dataclass(frozen=True, slots=True)
class Part:
    """One voice of the song: its sound, and when it plays."""

    name: str
    sound: bytes  # a WAV file
    came_from: Path  # which file it was; Renoise writes that down too
    volume: float  # of the sound, 1 for as it is
    hits: Sequence[float]  # how hard each line of the pattern hits it, 0 for not at all


@dataclass(frozen=True, slots=True)
class Song:
    title: str
    artist: str
    bpm: float
    parts: Sequence[Part]


def write(path: Path, song: Song) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        out.writestr(zipfile.ZipInfo(xrns.TEXT), text(song), zipfile.ZIP_DEFLATED)
        for n, part in enumerate(song.parts):
            folder = f"SampleData/Instrument{n:02d} ({part.name})"
            out.writestr(zipfile.ZipInfo(f"{folder}/Sample00 ({part.name}).wav"), part.sound)


def text(song: Song) -> str:
    """The song's own text, as Renoise writes one."""
    whole = [
        _says(BeatsPerMin=song.bpm, LinesPerBeat=LINES_PER_BEAT, TicksPerLine=12),
        _says(SongName=song.title, Artist=song.artist, GlobalTrackHeadroom=1.0),
        _says(PlaybackEngineVersion=6),
    ]
    tracks = [_of_kind("SequencerTrack", _says(Name=part.name)) for part in song.parts]
    inside = [
        _holds("GlobalSongData", *whole),
        _holds("Instruments", *map(_instrument, song.parts)),
        _holds("Tracks", *tracks, _of_kind("SequencerMasterTrack", _says(Name="Mst"))),
        _holds("PatternPool", _holds("Patterns", _pattern(song.parts))),
        _holds(
            "PatternSequence", _holds("SequenceEntries", _holds("SequenceEntry", _says(Pattern=0)))
        ),
    ]
    start = '<?xml version="1.0" encoding="UTF-8"?>\n'
    return f'{start}<RenoiseSong doc_version="{FORMAT}">\n{"\n".join(inside)}\n</RenoiseSong>\n'


def _instrument(part: Part) -> str:
    keys = _holds("Mapping", _says(BaseNote=48, NoteStart=0, NoteEnd=119))  # 48 is C-4
    sample = _holds(
        "Sample",
        _says(Name=part.name, FileName=f"//File:{part.came_from}", Volume=round(part.volume, 6)),
        keys,
    )
    return _holds(
        "Instrument", _says(Name=part.name), _holds("SampleGenerator", _holds("Samples", sample))
    )


def _pattern(parts: Sequence[Part]) -> str:
    tracks = [
        _of_kind("PatternTrack", _holds("Lines", *_lines(n, part.hits)))
        for n, part in enumerate(parts)
    ]
    lines = max(len(part.hits) for part in parts)
    return _holds(
        "Pattern",
        _says(NumberOfLines=lines),
        _holds("Tracks", *tracks, _of_kind("PatternMasterTrack")),
    )


def _lines(instrument: int, hits: Sequence[float]) -> list[str]:
    return [
        f'<Line index="{line}">{_note(instrument, strength)}</Line>'
        for line, strength in enumerate(hits)
        if strength
    ]


def _note(instrument: int, strength: float) -> str:
    said = _says(Note=NOTE, Instrument=f"{instrument:02X}", Volume=f"{round(strength * FULL):02X}")
    return _holds("NoteColumns", _holds("NoteColumn", said))


def _holds(name: str, *inside: str) -> str:
    return f"<{name}>{''.join(inside)}</{name}>"


def _of_kind(name: str, *inside: str) -> str:
    """One of several kinds of track, which Renoise tells by an attribute."""
    return f'<{name} type="{name}">{"".join(inside)}</{name}>'


def _says(**values: object) -> str:
    return "".join(_holds(name, escape(str(value), quote=False)) for name, value in values.items())
