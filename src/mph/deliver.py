"""The single delivery step: one SRC, one dither (REQ-AUD-03, ADR-0003).

A 32-bit float master at the production rate becomes the deliverable: libsoxr
at very high quality (linear phase) to ``delivery_sample_rate``, then TPDF
dither once while reducing to ``delivery_bit_depth``, written as AIFF. The
dither noise is seeded, so delivering the same master twice gives the same
bytes (REQ-AUD-05). Nothing else in mph changes rate or bit depth.

A file that the user finished (REQ-REL-10) goes through here too: ``as_aiff`` keeps its
samples when a player takes them as they are, and converts them once when it can't.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile
import soxr

SUBTYPES = {16: "PCM_16", 24: "PCM_24"}
FORMATS = {"aiff": "AIFF", "wav": "WAV"}
DITHER_SEED = 0x6D7068  # "mph"
READS = {"WAV", "WAVEX", "RF64", "AIFF", "FLAC"}  # what a user's own version comes as
PLAYED = (44_100, 48_000)  # the rates that every club player takes (REQ-MST-13)
STEREO = 2


class DeliveryError(ValueError):
    pass


def tpdf_quantise(data: np.ndarray, bits: int, seed: int = DITHER_SEED) -> np.ndarray:
    """Float in [-1, 1) to integers of ``bits``, with triangular dither of +/-1 LSB."""
    scale = float(2 ** (bits - 1))
    rng = np.random.default_rng(seed)
    noise = rng.uniform(-0.5, 0.5, data.shape) + rng.uniform(-0.5, 0.5, data.shape)
    quantised = np.round(data.astype(np.float64) * scale + noise)
    return np.clip(quantised, -scale, scale - 1).astype(np.int32)


def deliver(
    master: np.ndarray, rate: int, out: Path, *, to_rate: int, bits: int, fmt: str = "aiff"
) -> Path:
    if bits not in SUBTYPES or fmt not in FORMATS:
        raise DeliveryError(f"can't deliver {bits}-bit {fmt}: use 16 or 24-bit aiff or wav")
    return _written(_resampled(master, rate, to_rate), out, rate=to_rate, bits=bits, fmt=fmt)


def _resampled(master: np.ndarray, rate: int, to_rate: int) -> np.ndarray:
    return master if rate == to_rate else np.asarray(soxr.resample(master, rate, to_rate, "VHQ"))


def _written(data: np.ndarray, out: Path, *, rate: int, bits: int, fmt: str) -> Path:
    integers = tpdf_quantise(data, bits)
    # libsndfile reads int32 as full scale: shift the samples to the top bits.
    out.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(
        str(out), integers << (32 - bits), rate, subtype=SUBTYPES[bits], format=FORMATS[fmt]
    )
    return out


def as_aiff(source: Path, out: Path, *, to_rate: int, bits: int) -> str:
    """Writes a file that the user finished as an AIFF for a club player, and says what
    that did to its sound. Stereo at 16 or 24 bits and a rate they play keeps every sample;
    anything else is converted here, once, unless that would clip it."""
    try:
        found = soundfile.info(str(source))
    except (OSError, RuntimeError) as exc:
        raise DeliveryError(f"{source.name} can't be read as a sound file") from exc
    if found.format not in READS:
        raise DeliveryError(f"{source.name} is {found.format_info}: give a WAV, an AIFF or a FLAC")
    if found.channels > STEREO:
        raise DeliveryError(f"{source.name} has {found.channels} channels: a track has two")
    played = found.samplerate in PLAYED
    if played and found.channels == STEREO and found.subtype in SUBTYPES.values():
        data, _ = soundfile.read(str(source), dtype="int32", always_2d=True)
        out.parent.mkdir(parents=True, exist_ok=True)
        soundfile.write(str(out), data, found.samplerate, subtype=found.subtype, format="AIFF")
        return "its samples as they were"
    data, rate = soundfile.read(str(source), dtype="float32", always_2d=True)
    wanted = rate if played else to_rate
    moved = _resampled(data, rate, wanted)
    if (peak := float(np.abs(moved).max(initial=0.0))) > 1:
        over = 20 * np.log10(peak)
        raise DeliveryError(
            f"{source.name} goes {over:.1f} dB over full scale at {bits} bits: render it at "
            f"least {np.ceil(over * 10) / 10:.1f} dB quieter, or limit it"
        )
    whole = np.repeat(moved, STEREO, axis=1) if found.channels == 1 else moved
    _written(whole, out, rate=wanted, bits=bits, fmt="aiff")
    was = f"{rate / 1000:g} kHz, {found.subtype_info}{', mono' if found.channels == 1 else ''}"
    return f"converted once, from {was}"
