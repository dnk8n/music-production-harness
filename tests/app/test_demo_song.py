"""The Renoise song of a demo take (spec/components/companion-app.md, REQ-APP-25): a small one
that Renoise opens, and that plays as the take sounds."""

from __future__ import annotations

import io
import wave
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
import numpy.typing as npt
import pytest

from mph import xrns
from mph.app import demo, demo_song
from mph.bench import feedback

pytestmark = pytest.mark.req("REQ-APP-25")

SAMPLE = "Instruments/Instrument/SampleGenerator/Samples/Sample"


def song_of(library: demo.Demo, benchmark_id: str) -> Path:
    report = feedback.latest(library.lib.renders, benchmark_id, "renoise")
    assert report is not None
    found = feedback.project(library.lib.renders, benchmark_id, str(report["score_hash"]))
    assert found is not None
    return found


def read(song: Path) -> ElementTree.Element:
    with zipfile.ZipFile(song) as opened:
        return ElementTree.fromstring(opened.read(xrns.TEXT))  # noqa: S314 - mph wrote it


def said(place: ElementTree.Element, path: str) -> list[str]:
    return [found.text or "" for found in place.findall(path)]


def heard(audio: bytes) -> npt.NDArray[np.float64]:
    with wave.open(io.BytesIO(audio)) as opened:
        assert (opened.getnchannels(), opened.getsampwidth()) == (1, 2)
        assert opened.getframerate() == demo.RATE
        frames = np.frombuffer(opened.readframes(opened.getnframes()), np.int16)
    return frames.astype(np.float64) / 32767


def played(song: Path) -> npt.NDArray[np.float64]:
    """What Renoise makes of a song as small as these: each note starts its instrument's
    sample, as loud as the sample's volume and the note's say."""
    whole = read(song)
    (beats,), (lines,) = (
        said(whole, f"GlobalSongData/{x}") for x in ("BeatsPerMin", "LinesPerBeat")
    )
    line_s = 60 / float(beats) / float(lines)
    with zipfile.ZipFile(song) as opened:
        sounds = [heard(opened.read(name)) for name in opened.namelist() if name != xrns.TEXT]
    volumes = [float(volume) for volume in said(whole, f"{SAMPLE}/Volume")]
    out = np.zeros(60 * demo.RATE)
    for line in whole.iterfind("PatternPool/Patterns/Pattern/Tracks/PatternTrack/Lines/Line"):
        ((note,), (which,), (volume,)) = (
            said(line, f"NoteColumns/NoteColumn/{x}") for x in ("Note", "Instrument", "Volume")
        )
        assert note == "C-4"  # each sample's own pitch
        at, sound = int(int(line.attrib["index"]) * line_s * demo.RATE), sounds[int(which, 16)]
        out[at : at + len(sound)] += sound * volumes[int(which, 16)] * int(volume, 16) / 0x80
    return out


def test_it_has_a_track_and_an_instrument_for_each_voice_and_one_pattern(
    library: demo.Demo,
) -> None:
    whole = read(song_of(library, "BM-DEMOT-05"))
    assert whole.attrib == {"doc_version": str(demo_song.FORMAT)}
    assert said(whole, "GlobalSongData/BeatsPerMin") == ["120"]
    voices = ["demo kick", "demo clap", "demo hat, for Surge XT", "demo hat open"]
    assert said(whole, "Tracks/SequencerTrack/Name") == voices
    assert said(whole, "Instruments/Instrument/Name") == voices
    assert said(whole, "PatternPool/Patterns/Pattern/NumberOfLines") == ["64"]  # four bars
    assert said(whole, "PatternSequence/SequenceEntries/SequenceEntry/Pattern") == ["0"]
    tracks = whole.findall("PatternPool/Patterns/Pattern/Tracks/*")
    assert [t.tag for t in tracks] == [*["PatternTrack"] * 4, "PatternMasterTrack"]
    # Renoise 3.5.4 crashes on a song whose tracks have no mixers (Dean's Mac, 2026-12-30).
    mixers = [t.find("FilterDevices/Devices/*") for t in whole.findall("Tracks/*")]
    kinds = [None if mixer is None else mixer.get("type") for mixer in mixers]
    assert kinds == [*["TrackMixerDevice"] * 4, "MasterTrackMixerDevice"]


@pytest.mark.parametrize("benchmark_id", ["BM-DEMO-01", "BM-DEMOT-05"])
def test_it_plays_as_the_take_sounds(library: demo.Demo, benchmark_id: str) -> None:
    song = song_of(library, benchmark_id)
    take = heard((song.parent / f"{benchmark_id}.wav").read_bytes())
    apart = np.abs(played(song)[: len(take)] - take).max()
    assert apart < 0.005  # a note's volume has 128 steps


def test_a_release_leaves_out_where_its_sounds_were(library: demo.Demo, tmp_path: Path) -> None:
    song = song_of(library, "BM-DEMOT-05")
    kit = library.root / "sounds" / "Demo Kit"
    names = ["demo kick.wav", "demo clap.wav", "chh.wav", "demo hat open.wav"]
    came_from = said(read(song), f"{SAMPLE}/FileName")
    assert [name.rpartition("/")[2] for name in came_from] == names
    assert all(name.startswith("//File:/") for name in came_from)
    assert all((kit / name).is_file() for name in names if name != "chh.wav")
    sent = tmp_path / "sent.xrns"
    sent.write_bytes(xrns.without_folders(song))
    assert said(read(sent), f"{SAMPLE}/FileName") == [f"//File:{name}" for name in names]
    assert (played(sent) == played(song)).all()


def test_what_a_name_has_in_it_doesnt_break_the_text(library: demo.Demo, tmp_path: Path) -> None:
    kick = library.root / "sounds" / "Demo Kit" / "demo kick.wav"
    part = demo_song.Part("a < b & c", kick.read_bytes(), tmp_path / "a & b.wav", 1.0, [1.0])
    song = tmp_path / "made" / "song.xrns"
    demo_song.write(song, demo_song.Song("Rain & <sun>", "The Made-Ups", 120, [part]))
    whole = read(song)
    assert said(whole, "GlobalSongData/SongName") == ["Rain & <sun>"]
    assert said(whole, "Tracks/SequencerTrack/Name") == ["a < b & c"]
