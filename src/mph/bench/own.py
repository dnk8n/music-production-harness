"""A version that the user finished by hand (spec/components/release.md, REQ-REL-10).

What mph renders is a start: the user goes on in Renoise, SuperCollider or anything else,
and releases the file that came of it. mph keeps its samples when a club player takes them
as they are, and converts them once, as it does its own master, when one can't
(REQ-AUD-03). It says what the sound measures and what a player or a listener would trip
over, and lets the ear that made it decide.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import soundfile

from mph import aiff, deliver
from mph.bench import audio, checks, shape
from mph.config import AudioPolicy

READS = {"WAV", "WAVEX", "RF64", "AIFF", "FLAC"}
PLAYED = (44_100, 48_000)  # the rates that every club player takes (REQ-MST-13)
STEREO = 2
FULL_SCALE_DBTP = 0.0


@dataclass(frozen=True, slots=True)
class Version:
    """The user's own file, as an AIFF that isn't tagged yet."""

    file: Path
    did: str  # what became of its sound on the way
    levels: dict[str, float]
    warnings: tuple[str, ...]


def finished(source: Path, out: Path, policy: AudioPolicy) -> Version:
    """The user's file as a club player takes it, written to ``out``, and what it is like."""
    did = _as_aiff(source, out, policy)
    data, rate = audio.read(out)
    if not data.any():
        raise deliver.DeliveryError(f"{source.name} is silent")
    levels = audio.levels(data, rate)
    return Version(out, did, levels, _warnings(data, rate, aiff.sound(out).bits, levels))


# --- its sound, for a club player ------------------------------------------------------------


def _as_aiff(source: Path, out: Path, policy: AudioPolicy) -> str:
    """Writes the file as an AIFF, and says what that did to its sound. Stereo at 16 or 24
    bits and a rate that they play keeps every sample."""
    found = _info(source)
    played = found.samplerate in PLAYED and found.channels == STEREO
    if not played or found.subtype not in deliver.SUBTYPES.values():
        return _converted(source, out, found, policy)
    data, _ = soundfile.read(str(source), dtype="int32", always_2d=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(str(out), data, found.samplerate, subtype=found.subtype, format="AIFF")
    return "its samples as they were"


def _info(source: Path) -> Any:
    """What the file says it is (``soundfile.info``), when it is one that can be a track."""
    if not source.is_file():
        raise deliver.DeliveryError(f"there's no file at {source}")
    try:
        found = soundfile.info(str(source))
    except (OSError, RuntimeError) as exc:
        raise deliver.DeliveryError(f"{source.name} can't be read as a sound file") from exc
    if found.format not in READS:
        kind = found.format_info
        raise deliver.DeliveryError(f"{source.name} is {kind}: give a WAV, an AIFF or a FLAC")
    if found.channels > STEREO:
        raise deliver.DeliveryError(f"{source.name} has {found.channels} channels: a track has two")
    return found


def _converted(source: Path, out: Path, found: Any, policy: AudioPolicy) -> str:
    """Converts it here, once, unless that would clip it."""
    data, rate = audio.read(source)
    wanted = rate if rate in PLAYED else policy.delivery_sample_rate
    moved, bits = audio.resample(data, rate, wanted), policy.delivery_bit_depth
    if (peak := float(np.abs(moved).max(initial=0.0))) > 1:
        over = audio.db(peak)
        raise deliver.DeliveryError(
            f"{source.name} goes {over:.1f} dB over full scale at {bits} bits: render it at "
            f"least {np.ceil(over * 10) / 10:.1f} dB quieter, or limit it"
        )
    mono = found.channels == 1
    whole = np.repeat(moved, STEREO, axis=1) if mono else moved
    deliver.deliver(whole, wanted, out, to_rate=wanted, bits=bits)
    was = f"{rate / 1000:g} kHz, {found.subtype_info}{', mono' if mono else ''}"
    return f"converted once, from {was}"


# --- what it is like -------------------------------------------------------------------------


def _warnings(data: audio.Audio, rate: int, bits: int, levels: dict[str, float]) -> tuple[str, ...]:
    """What a take of mph's own would fail for (REQ-MST-03), in words."""
    found = []
    if full := audio.at_full_scale(data, bits):
        found.append(f"{full} samples are at full scale, as when a sound has been cut off")
    if levels["true_peak_dbtp"] > FULL_SCALE_DBTP:
        found.append(
            f"its true peaks go {levels['true_peak_dbtp']:.1f} dB over full scale, which some "
            "players distort"
        )
    if levels["dc_offset_dbfs"] >= checks.DC_LIMIT_DBFS:
        found.append(f"its wave sits off the middle, by {levels['dc_offset_dbfs']:g} dBFS")
    if shape.agreement(data, rate, checks.LOW_END_HZ) < checks.LOW_END_AGREES:
        found.append(
            f"its two sides differ below {checks.LOW_END_HZ:g} Hz, and a club's mono low end "
            "loses what differs"
        )
    if levels["lead_in_ms"] > checks.LEAD_IN_LIMIT_MS:
        found.append(f"it starts with {levels['lead_in_ms']:.0f} ms of silence")
    return tuple(found)
