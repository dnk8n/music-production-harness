"""A version that the user finished by hand (spec/components/release.md, REQ-REL-10)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import soundfile

from mph import aiff
from mph.bench import own
from mph.config import AudioPolicy
from mph.deliver import DeliveryError

POLICY = AudioPolicy(96000, 48000, 24, "aiff")
SECONDS = 4


def tone(rate: int, level: float = 0.25, *, right: float = 1.0) -> np.ndarray:
    """A bass note and something over it, the same on both sides unless ``right`` differs."""
    t = np.arange(SECONDS * rate) / rate
    left = level * (0.6 * np.sin(2 * np.pi * 60 * t) + 0.4 * np.sin(2 * np.pi * 900 * t))
    return np.stack([left, right * left], axis=1)


def file_of(
    folder: Path, data: np.ndarray, rate: int, subtype: str, name: str = "mine.wav"
) -> Path:
    path = folder / name
    soundfile.write(str(path), data, rate, subtype=subtype)
    return path


@pytest.mark.req("REQ-REL-10")
@pytest.mark.parametrize(
    ("rate", "subtype", "name"),
    [
        (44100, "PCM_16", "mine.wav"),
        (48000, "PCM_24", "mine.flac"),
        (48000, "PCM_24", "mine.aiff"),
    ],
)
def test_a_file_a_player_takes_keeps_every_sample(
    tmp_path: Path, rate: int, subtype: str, name: str
) -> None:
    mine = file_of(tmp_path, tone(rate), rate, subtype, name)
    made = own.finished(mine, tmp_path / "out.aiff", POLICY)
    before, _ = soundfile.read(str(mine), dtype="int32")
    after, after_rate = soundfile.read(str(made.file), dtype="int32")
    assert after_rate == rate and np.array_equal(before, after)
    assert made.did == "its samples as they were" and made.warnings == ()
    assert aiff.unsafe(made.file) == []
    assert made.levels["seconds"] == SECONDS


@pytest.mark.req("REQ-REL-10")
@pytest.mark.req("REQ-AUD-03")
def test_anything_else_is_converted_once(tmp_path: Path) -> None:
    mine = file_of(tmp_path, tone(96000), 96000, "FLOAT")
    made = own.finished(mine, tmp_path / "out.aiff", POLICY)
    assert (aiff.sound(made.file).rate, aiff.sound(made.file).bits) == (48000, 24)
    assert made.did == "converted once, from 96 kHz, 32 bit float"
    floats = file_of(tmp_path, tone(44100), 44100, "FLOAT")  # a rate they play stays
    assert aiff.sound(own.finished(floats, tmp_path / "b.aiff", POLICY).file).rate == 44100
    mono = file_of(tmp_path, tone(48000)[:, :1], 48000, "PCM_24", "mono.wav")
    found = own.finished(mono, tmp_path / "c.aiff", POLICY)
    assert aiff.sound(found.file).channels == 2 and found.did.endswith(", mono")


@pytest.mark.req("REQ-REL-10")
def test_a_conversion_that_would_clip_is_refused(tmp_path: Path) -> None:
    loud = file_of(tmp_path, tone(96000, 1.6), 96000, "FLOAT")
    with pytest.raises(DeliveryError, match=r"dB over full scale at 24 bits: render it at least"):
        own.finished(loud, tmp_path / "out.aiff", POLICY)
    assert not (tmp_path / "out.aiff").exists()


@pytest.mark.req("REQ-REL-10")
def test_what_a_player_or_a_listener_would_trip_over_is_said_not_refused(tmp_path: Path) -> None:
    data = np.clip(tone(48000, 2.5, right=-1.0) + 0.02, -1, 1)
    data[:4800] = 0
    made = own.finished(file_of(tmp_path, data, 48000, "PCM_24"), tmp_path / "out.aiff", POLICY)
    told = "\n".join(made.warnings)
    assert "samples are at full scale" in told
    assert "over full scale, which some players distort" in told
    assert "its wave sits off the middle" in told
    assert "its two sides differ below 120 Hz" in told
    assert "it starts with 100 ms of silence" in told


@pytest.mark.req("REQ-REL-10")
def test_a_file_that_isnt_a_track_is_named(tmp_path: Path) -> None:
    def tried(path: Path) -> None:
        own.finished(path, tmp_path / "out.aiff", POLICY)

    with pytest.raises(DeliveryError, match="there's no file at"):
        tried(tmp_path / "gone.wav")
    (tmp_path / "song.xrns").write_bytes(b"PK")
    with pytest.raises(DeliveryError, match=r"song\.xrns can't be read as a sound file"):
        tried(tmp_path / "song.xrns")
    with pytest.raises(DeliveryError, match="give a WAV, an AIFF or a FLAC"):
        tried(file_of(tmp_path, tone(48000), 48000, "VORBIS", "mine.ogg"))
    with pytest.raises(DeliveryError, match="has 4 channels: a track has two"):
        tried(file_of(tmp_path, np.zeros((100, 4)), 48000, "PCM_24", "four.wav"))
    with pytest.raises(DeliveryError, match=r"quiet\.wav is silent"):
        tried(file_of(tmp_path, np.zeros((4800, 2)), 48000, "PCM_24", "quiet.wav"))
