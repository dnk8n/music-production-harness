"""A version that the user finished by hand (spec/components/release.md, REQ-REL-10).

What mph renders is a start: the user goes on in Renoise, SuperCollider or anything else,
and releases the file that came of it. mph keeps its sound, says what it measures and what
a club player or a listener would trip over, and lets the ear that made it decide.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from mph import aiff, deliver
from mph.bench import audio, checks, shape
from mph.config import AudioPolicy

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
    if not source.is_file():
        raise deliver.DeliveryError(f"there's no file at {source}")
    did = deliver.as_aiff(
        source, out, to_rate=policy.delivery_sample_rate, bits=policy.delivery_bit_depth
    )
    data, rate = audio.read(out)
    if not data.any():
        raise deliver.DeliveryError(f"{source.name} is silent")
    levels = audio.levels(data, rate)
    return Version(out, did, levels, _warnings(data, rate, aiff.sound(out).bits, levels))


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
