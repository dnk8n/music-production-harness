"""Compare a take's sound with a target's, role by role (spec/components/mix.md: REQ-MIX-05).

    uv run python scripts/take_compare.py BM-LTFS-01 BM-LTDJ-01
    uv run python scripts/take_compare.py BM-ID BM-RAVE-01 --take supercollider \\
        --target-take supercollider

It reads the newest render of each take in data_dir/renders and, from their
dry stems (before the strips, REQ-MIX-04), prints for each role both of them
play, and for the sum of those roles: its loudness where it plays, its level
against that sum, its spectral centroid, its share of energy in five bands, its
width and its strongest partial, the take's beside the target's with how far
apart they are, then the widest gaps first. A role is a voice by its name, or
all the voices whose score, or the brief it was assembled from, says they play
it (REQ-PRT-03), so a brief's track can be held beside the one its parts are
from. Roles only one of them plays are named and left out of both sums. Only
numbers are printed and nothing is copied, so a private stem's sound stays
where it is.
"""

from __future__ import annotations

import argparse
import math
import sys
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from mph import config
from mph.bench import audio, feedback, projects
from mph.match import describe
from mph.parts import assembled

# The bands a sound's energy is shared between, with their edges in Hz.
BANDS = (
    ("sub", 20.0, 60.0),
    ("low", 60.0, 250.0),
    ("mid", 250.0, 2000.0),
    ("high", 2000.0, 8000.0),
    ("air", 8000.0, 20000.0),
)
FFT = 1 << 16  # 1.4 s at 48 kHz, so a kick's body is read to under a hertz
QUIET_DB = -120.0
MONO_DB = describe.MONO_DB  # a side this far under its mid, or quieter, is mono
SUM = "mix"  # the sum of the roles both takes play
# A gap is among the widest once it reaches its threshold, a difference
# that's plain to hear: 2 dB of level, half an octave of brightness, 6 dB
# of a band's share or of width.
GAP_LEVEL_DB = 2.0
GAP_OCTAVES = 0.5
GAP_BAND_DB = 6.0
GAP_WIDTH_DB = 6.0
# A band this far under the sound's whole energy, or further, is too faint
# to hear beside the rest, so a gap counts it as this far.
BAND_FLOOR_DB = -40.0
# A side this far under its mid (its channels 0.998 alike) or narrower is
# mono to the ear, so a gap counts it as this far.
WIDTH_FLOOR_DB = -30.0
# A partial is a pitch once it stands this far over the spectrum within a
# third of an octave of it; a noise's loudest bin doesn't.
TONAL_DB = 15.0
THIRD = 2 ** (1 / 3)


class CompareError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Sound:
    """What a stem, or a sum of stems, measures."""

    energy: float  # summed over both channels
    lufs: float  # its loudness where it plays: its silences don't count
    centroid_hz: float
    bands_db: tuple[float, ...]  # each of BANDS' share of its energy
    width_db: float  # its side against its mid, MONO_DB at the narrowest
    peak_hz: float  # its strongest partial, 0 if it has no pitch (a noise)

    @property
    def silent(self) -> bool:
        return self.energy <= 0.0


@dataclass(frozen=True, slots=True)
class Take:
    """A benchmark take's newest render: where it is and its stems."""

    benchmark: str
    take: str
    folder: Path
    rendered_at: str
    stems: dict[str, list[Path]]  # role -> the stems of the voices that play it

    def title(self) -> str:
        return f"{self.benchmark}'s {self.take} take ({self.folder.name}, {self.rendered_at})"


@dataclass(frozen=True, slots=True)
class Gap:
    """How far a role's measure is from the target's, against its threshold."""

    role: str
    measure: str
    gap: float  # the take's minus the target's
    unit: str
    threshold: float
    said: str  # the two values, as heard

    @property
    def size(self) -> float:
        return abs(self.gap) / self.threshold


def newest_take(renders: Path, benchmark: str, take: str) -> Take:
    """A take's newest render with its stems on disk, or why there's none."""
    report = feedback.latest(renders, benchmark, take)
    if report is None:
        raise CompareError(f"{benchmark} has no {take} take in {renders}")
    folder = renders / benchmark / str(report["score_hash"])
    stems = {Path(s).stem: folder / s for s in report["files"].get("stems", [])}
    missing = sorted(v for v, path in stems.items() if not path.is_file())
    if not stems or missing:
        raise CompareError(
            f"{benchmark}'s {take} take ({folder.name}) has no stems on disk"
            + (f" for {', '.join(missing)}" if missing else "")
        )
    roles, by_role = roles_of(benchmark), dict[str, list[Path]]()
    for voice, path in stems.items():
        by_role.setdefault(roles.get(voice, voice), []).append(path)
    return Take(benchmark, take, folder, str(report.get("rendered_at", "")), by_role)


def roles_of(benchmark: str) -> Mapping[str, str]:
    """The role of each voice that isn't one by its name, as its score says, or the brief
    that it was assembled from; none when the score is gone."""
    chosen = projects.current()
    if benchmark not in chosen.owners:
        return {}
    found = chosen.score(benchmark)
    raw = tomllib.loads(found.text)
    whole = str(raw.get("excerpt", {}).get("of", benchmark))
    if made := assembled.read(found.project.folder, [found.project.path(whole).name]):
        return made.roles
    return dict(tomllib.loads(chosen.score(whole).text).get("roles", {}))


def spectrum(data: np.ndarray, rate: int) -> tuple[np.ndarray, np.ndarray]:
    """The mean power spectrum of a sound's mid, Hann frames half overlapped."""
    mid = data.mean(axis=1)
    size = min(FFT, 1 << max(1, (len(mid) - 1).bit_length()))
    padded = np.zeros(max(size, len(mid)), dtype=np.float64)
    padded[: len(mid)] = mid
    window = np.hanning(size)
    hop = size // 2
    power = np.zeros(size // 2 + 1)
    for start in range(0, len(padded) - size + 1, hop):
        power += np.abs(np.fft.rfft(padded[start : start + size] * window)) ** 2
    return np.fft.rfftfreq(size, 1 / rate), power


def measure(data: np.ndarray, rate: int) -> Sound:
    """A stem's measures: a mono one is heard in the middle."""
    frames = data.reshape(len(data), -1).astype(np.float64)
    pair = frames[:, :2] if frames.shape[1] > 1 else np.repeat(frames, 2, axis=1)
    energy = float(np.sum(pair**2))
    freqs, power = spectrum(pair, rate)
    heard = (freqs >= BANDS[0][1]) & (freqs < BANDS[-1][2])
    total = float(power[heard].sum())
    if energy <= 0.0 or total <= 0.0:
        return Sound(0.0, QUIET_DB, 0.0, tuple(QUIET_DB for _ in BANDS), MONO_DB, 0.0)
    shares = tuple(
        _db(float(power[(freqs >= low) & (freqs < high)].sum()) / total) for _, low, high in BANDS
    )
    mid = float(np.sum(((pair[:, 0] + pair[:, 1]) / 2) ** 2))
    side = float(np.sum(((pair[:, 0] - pair[:, 1]) / 2) ** 2))
    return Sound(
        energy,
        audio.integrated_lufs(pair, rate),
        float((freqs[heard] * power[heard]).sum() / total),
        shares,
        max(_db(side / mid), MONO_DB) if mid > 0 else MONO_DB,
        peak_of(freqs, power, heard),
    )


def peak_of(freqs: np.ndarray, power: np.ndarray, heard: np.ndarray) -> float:
    """The strongest partial's frequency, between FFT bins (a parabola through
    the log power of the loudest bin and its neighbours), or 0 for a noise."""
    k = int(np.flatnonzero(heard)[int(np.argmax(power[heard]))])
    near = power[(freqs >= freqs[k] / THIRD) & (freqs <= freqs[k] * THIRD)]
    if power[k] < float(np.median(near)) * 10 ** (TONAL_DB / 10):
        return 0.0
    if not 0 < k < len(power) - 1 or min(power[k - 1], power[k + 1]) <= 0:
        return float(freqs[k])
    a, b, c = (math.log(power[n]) for n in (k - 1, k, k + 1))
    bend = a - 2 * b + c
    offset = 0.5 * (a - c) / bend if bend < 0 else 0.0
    return float(freqs[k] + offset * (freqs[1] - freqs[0]))


def _db(ratio: float) -> float:
    return max(10 * math.log10(ratio), QUIET_DB) if ratio > 0 else QUIET_DB


def sounds(take: Take, roles: Sequence[str]) -> dict[str, Sound]:
    """Each role's measures, and their sum's under SUM."""
    found, total, rate = {}, np.zeros((0, 1)), 0
    for role in roles:
        whole = np.zeros((0, 1))
        for stem in take.stems[role]:
            data, rate = audio.read(stem)
            whole = _added(whole, data)
        found[role] = measure(whole, rate)
        total = _added(total, whole)
    return {**found, SUM: measure(total, rate)}


def _added(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Two sounds at once, the shorter with silence after it, a mono one in the middle."""
    total = np.zeros((max(len(a), len(b)), max(a.shape[1], b.shape[1])))
    total[: len(a)] += a
    total[: len(b)] += b
    return total


def level_db(sound: Sound, whole: Sound) -> float:
    """A role's level against the sum it's in."""
    return _db(sound.energy / whole.energy) if whole.energy > 0 else QUIET_DB


def gaps(mine: Mapping[str, Sound], theirs: Mapping[str, Sound]) -> list[Gap]:
    """Every gap between the take and the target, the widest first."""
    found = []
    for role in theirs:
        a, b = mine[role], theirs[role]
        if a.silent or b.silent:
            continue
        if role != SUM:
            said = f"{a.lufs:.1f} against {b.lufs:.1f} LUFS"
            found.append(Gap(role, "loudness", a.lufs - b.lufs, "LU", GAP_LEVEL_DB, said))
            ours, target = level_db(a, mine[SUM]), level_db(b, theirs[SUM])
            said = f"{ours:.1f} against {target:.1f} dB"
            found.append(Gap(role, "level", ours - target, "dB", GAP_LEVEL_DB, said))
        octaves = math.log2(a.centroid_hz / b.centroid_hz)
        said = f"{a.centroid_hz:.0f} against {b.centroid_hz:.0f} Hz"
        found.append(Gap(role, "centroid", octaves, "octaves", GAP_OCTAVES, said))
        for (band, low, high), share, theirs_share in zip(
            BANDS, a.bands_db, b.bands_db, strict=True
        ):
            x, y = max(share, BAND_FLOOR_DB), max(theirs_share, BAND_FLOOR_DB)
            said = f"{_share(x)} against {_share(y)} of its energy"
            found.append(Gap(role, f"{band} ({low:g}-{high:g} Hz)", x - y, "dB", GAP_BAND_DB, said))
        x, y = max(a.width_db, WIDTH_FLOOR_DB), max(b.width_db, WIDTH_FLOOR_DB)
        said = f"{_width(a.width_db)} against {_width(b.width_db)}, side against mid"
        found.append(Gap(role, "width", x - y, "dB", GAP_WIDTH_DB, said))
    return sorted(found, key=lambda g: -g.size)


def _width(db: float) -> str:
    if db <= WIDTH_FLOOR_DB:
        return "mono" if db <= MONO_DB else f"{db:.1f} dB (mono to the ear)"
    return f"{db:.1f} dB"


def _partial(hz: float) -> str:
    return f"{hz:.1f} Hz {describe.note_name(hz)}" if hz else "none (a noise)"


def _share(db: float) -> str:
    return f"under {BAND_FLOOR_DB:.0f} dB" if db <= BAND_FLOOR_DB else f"{db:.1f} dB"


def lines_for(role: str, mine: Mapping[str, Sound], theirs: Mapping[str, Sound]) -> list[str]:
    """A role's measures in the take, beside the target's."""
    a, b = mine[role], theirs[role]
    if a.silent or b.silent:
        where = "both" if a.silent and b.silent else "the take" if a.silent else "the target"
        return [f"{role}: silent in {where}"]
    rows = [
        role,
        f"  loudness  {a.lufs:6.1f} LUFS target {b.lufs:6.1f}   gap {a.lufs - b.lufs:+.1f}",
    ]
    if role != SUM:
        ours, target = level_db(a, mine[SUM]), level_db(b, theirs[SUM])
        rows.append(f"  level     {ours:6.1f} dB   target {target:6.1f}   gap {ours - target:+.1f}")
    octaves = math.log2(a.centroid_hz / b.centroid_hz)
    ours_bands = " ".join(f"{x:5.1f}" for x in a.bands_db)
    their_bands = " ".join(f"{y:5.1f}" for y in b.bands_db)
    rows += [
        f"  centroid  {a.centroid_hz:6.0f} Hz   target {b.centroid_hz:6.0f}"
        f"   gap {octaves:+.2f} oct",
        f"  bands     {ours_bands}   target {their_bands}",
        f"  width     {_width(a.width_db):>9}   target {_width(b.width_db)}",
        f"  partial   {_partial(a.peak_hz):>18}   target {_partial(b.peak_hz)}",
    ]
    return rows


def report(mine: Take, theirs: Take, *, widest: int = 12) -> str:
    shared = [v for v in theirs.stems if v in mine.stems]
    if not shared:
        raise CompareError(f"{mine.benchmark} and {theirs.benchmark} share no role")
    ours, target = sounds(mine, shared), sounds(theirs, shared)
    only = [f"{v} (only {mine.benchmark})" for v in mine.stems if v not in theirs.stems] + [
        f"{v} (only {theirs.benchmark})" for v in theirs.stems if v not in mine.stems
    ]
    names = " / ".join(f"{band} {low:g}-{high:g}" for band, low, high in BANDS)
    lines = [
        f"{mine.title()}",
        f"  against {theirs.title()}",
        "From their dry stems, before the strips (REQ-MIX-04)."
        + (f" Left out: {', '.join(only)}." if only else ""),
        f"Bands: each band's share of the sound's energy, in dB ({names} Hz).",
        "",
    ]
    for role in [SUM, *shared]:
        lines += lines_for(role, ours, target)
    found = [g for g in gaps(ours, target) if g.size >= 1.0][:widest]
    lines += ["", "Widest gaps, the take's minus the target's:"]
    lines += [f"  {g.role} {g.measure}: {g.gap:+.2f} {g.unit} ({g.said})" for g in found] or [
        "  none"
    ]
    return "\n".join(lines)


def arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Compare a take's sound with a target's.")
    parser.add_argument("benchmark", help="the take's benchmark, e.g. BM-LTFS-01")
    parser.add_argument("target", help="the target's benchmark, e.g. BM-LTDJ-01")
    parser.add_argument("--take", default="renoise", help="the benchmark's take (renoise)")
    parser.add_argument("--target-take", default="renoise", help="the target's take (renoise)")
    parser.add_argument("--widest", type=int, default=12, help="gaps listed at the end")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(sys.argv[1:] if argv is None else argv)
    cfg = config.load()
    projects.use(projects.settings_of(cfg))
    renders = cfg.data_dir / "renders"
    try:
        mine = newest_take(renders, args.benchmark, args.take)
        theirs = newest_take(renders, args.target, args.target_take)
        print(report(mine, theirs, widest=args.widest))
    except CompareError as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
