"""What a Renoise take's master needs, found in one run (spec/components/mastering.md:
REQ-MST-01).

    uv run python scripts/renoise_master.py BM-MST-01
    uv run python scripts/renoise_master.py BM-LTFS-05 --thresholds=-24,-16 --boosts=9,12 --beside

Run it where Renoise is, with Renoise closed. The Maximizer and the Bus
Compressor are set from measurement: render, read, turn a knob, render again.
This does all of it in two builds of the take's song:

1. its master track gets a row of Bus Compressors, each at a threshold of its own.
   The mix is rendered with none of them on, then with one at a time, and the
   threshold that takes ``--glue`` dB off the loudest three seconds is read
   off the curve (``--glue 0`` leaves the compressor out);
2. that compressor is followed by a row of Maximizers, each with a boost of its own,
   rendered one at a time, and the boost that reaches the score's loudness is
   read off that curve, with the highest ceiling that holds its true peaks: the
   ceiling turns the whole master down, so a lower one only asks for more boost.

It prints both curves and the lines to put in ``[master]``. ``--beside`` renders the
second row without the compressor too, to compare what each costs in range. Each
value is one more render of the whole take, so give a long track two or three of
each. Nothing the take has rendered is touched, and what this renders is deleted.
"""

from __future__ import annotations

import argparse
import copy
import itertools
import math
import sys
from collections.abc import Mapping, Sequence
from contextlib import closing, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from mph import config, proc
from mph.bench import audio, kit, limiter, mastering, render, sc, score
from mph.catalogue import db
from mph.renoise import bridge, mixplan, plan

THRESHOLDS_DB = tuple(range(-40, -7, 4))
BOOSTS_DB = tuple(range(0, 19, 3))  # as far as the Maximizer goes (REQ-MST-01)
TENTH = 10  # settings are rounded to a tenth of a dB
TRIES = 8  # at a boost and its ceiling, each found from the other
USUAL = {key: usual for key, (_, _, usual) in score.COMPRESSOR.items() if usual is not None}
MIX, GLUED = "mix.wav", "glued.wav"  # what reaches the Maximizer, without and with the glue


class MasterError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Here:
    """What the search runs with; a test brings its own."""

    cfg: config.Config
    runner: proc.Runner
    home: Path
    clock: bridge.Clock | None = None


@dataclass(frozen=True, slots=True)
class Heard:
    """The master at one boost, as it would be delivered but for its trim."""

    boost: float
    lufs: float
    loudest: float  # its loudest three seconds, LUFS
    span: float  # its loudness range, LU
    true_peak: float
    held: float  # what the Maximizer took off the loudest three seconds, dB


@dataclass(frozen=True, slots=True)
class Found:
    """Where a curve puts the Maximizer."""

    boost: float
    ceiling: float
    lufs: float
    saturated: bool  # more boost would add next to nothing, short of the loudness


# --- reading a curve ------------------------------------------------------------------


def threshold_for(takes_db: Mapping[float, float], wanted: float) -> float:
    """The threshold that takes ``wanted`` dB off, between the ones tried."""
    tried = sorted(takes_db, reverse=True)  # the lower it is, the more it takes
    took = np.maximum.accumulate([takes_db[t] for t in tried])
    if not took[0] <= wanted <= took[-1]:
        raise MasterError(
            f"{wanted:g} dB off isn't between what thresholds of {tried[0]:g} and "
            f"{tried[-1]:g} dB take ({took[0]:.1f} and {took[-1]:.1f} dB): try others"
        )
    return math.floor(float(np.interp(wanted, took, tried)) * TENTH) / TENTH


def _saturates_at(curve: Sequence[Heard]) -> float:
    """The boost from which a dB more adds a third of a LU or less (REQ-MST-06)."""
    for low, high in itertools.pairwise(curve):
        if high.lufs - low.lufs <= limiter.SATURATED_LU * (high.boost - low.boost):
            return low.boost
    return curve[-1].boost


def setting_for(curve: Sequence[Heard], loudness: float, ceiling: float, limit: float) -> Found:
    """The boost and the ceiling that deliver ``loudness`` with true peaks under ``limit``,
    from a curve rendered at ``ceiling``. The ceiling moves the whole master once the
    Maximizer has worked, and peaks between samples go over it, further the harder that
    works. So it sits as high as they let it, and the boost makes up the rest."""
    boosts, lufs, peaks = ([getattr(h, k) for h in curve] for k in ("boost", "lufs", "true_peak"))
    most, boost, at = _saturates_at(curve), 0.0, ceiling
    for _ in range(TRIES):  # each move of the ceiling asks for another boost, which moves it less
        boost = min(float(np.interp(loudness - (at - ceiling), lufs, boosts)), most)
        over = float(np.interp(boost, boosts, peaks)) - ceiling
        at = math.floor(min(limit - over, 0.0) * TENTH + 1e-9) / TENTH
    reached = float(np.interp(boost, boosts, lufs)) + at - ceiling
    return Found(round(boost, 1), at, reached, reached < loudness - 0.5)


# --- rendering ------------------------------------------------------------------------


def _roles(song: Mapping[str, Any], *more: str) -> list[str]:
    """What is on in a render of the mix before the Maximizer, and ``more``."""
    return [*song["modes"]["null"], *more]


def _with_master(song: dict[str, Any], rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """A copy of the take's song whose master ends in ``rows`` of devices instead of its
    own compressor and Maximizer, to be saved beside the renders."""
    made = copy.deepcopy(song)
    devices = made["mix"]["master"]["devices"]
    strip = [d for d in devices if d["path"] not in (mixplan.COMPRESSOR, mixplan.MAXIMIZER)]
    made["mix"]["master"]["devices"] = [*strip, *rows]
    return made


def _render(song: dict[str, Any], work: Path, file: str, roles: list[str]) -> None:
    """Asks for a render with those roles on: a mode of its own, named for its file."""
    song["modes"][file] = roles
    song["renders"].append({"file": str(work / file), "mode": file})


class Desk:
    """The take's song, and Renoise to render it in with other masters."""

    def __init__(self, here: Here, setup: render.Setup, tools: sc.Tools | None) -> None:
        self.here, self.own = here, setup.score.mastering
        self.work, self.name = setup.folder / "work", f"{setup.score.id}-master"
        self.rate = setup.rate
        self.session = bridge.Session()
        _, job, _ = render.renoise_build(
            here.cfg,
            here.runner,
            here.home,
            setup,
            tools,
            clock=here.clock,
            session=self.session,
            stems=False,
        )
        self.song = job["songs"][0]
        self.song["save"] = str(self.work / "master.xrns")
        self.song["renders"] = self.song["renders"][:1]  # its warm-up
        self.lead = round(plan.lead_in_s(self.song) * self.rate)

    def run(self, song: dict[str, Any]) -> dict[str, audio.Audio]:
        """Each render of the song by its file's name, as it would be delivered."""
        job = {"songs": [song]}
        bridge.run_job(
            self.here.cfg,
            self.here.runner,
            self.here.home,
            self.name,
            job,
            timeout_s=render.renoise_timeout_s(job),
            clock=self.here.clock,
            session=self.session,
        )
        found = {}
        for one in song["renders"]:
            path = Path(str(one["file"]))
            if "mode" in one:
                found[path.name] = self._delivered(audio.read(path)[0][self.lead :])
            path.unlink()
        Path(str(song["save"])).unlink(missing_ok=True)
        return found

    def _delivered(self, data: audio.Audio) -> audio.Audio:
        if self.own is not None and self.own.mono_below:
            data = mastering.mono_below(data, self.rate, self.own.mono_below)
        return audio.resample(data, self.rate, self.here.cfg.audio.delivery_sample_rate)

    def close(self) -> None:
        if still_open := bridge.finish(self.here.runner, self.session, self.here.clock):
            print(still_open, file=sys.stderr)


def compressors(
    desk: Desk, like: score.Compressor, thresholds: Sequence[float]
) -> dict[float, float]:
    """What a Bus Compressor at each threshold takes off the loudest three seconds, in dB."""
    names = {t: f"glue{t:g}.wav" for t in thresholds}
    row = [
        {**mixplan.bus_compressor(replace(like, threshold=t, makeup=0.0)), "role": name}
        for t, name in names.items()
    ]
    song = _with_master(desk.song, row)
    _render(song, desk.work, MIX, _roles(song))
    for name in names.values():
        _render(song, desk.work, name, _roles(song, name))
    made = desk.run(song)
    to_rate = desk.here.cfg.audio.delivery_sample_rate
    return {t: -audio.louder_by(made[MIX], made[name], to_rate) for t, name in names.items()}


def maximizers(
    desk: Desk, own: score.Mastering, boosts: Sequence[float], *, beside: bool
) -> dict[str, list[Heard]]:
    """The master at each boost, after the compressor ``own`` has, if any, and, when
    asked to, ``beside`` it without one."""
    glue = "glue"
    row: list[Mapping[str, Any]] = []
    if own.compressor is not None:
        row.append({**mixplan.bus_compressor(own.compressor), "role": glue})
    row += [{**mixplan.maximizer(replace(own, boost=b)), "role": f"boost{b:g}"} for b in boosts]
    song = _with_master(desk.song, row)
    ways = {GLUED: [glue]} if own.compressor is not None else {MIX: []}
    if beside:
        ways[MIX] = []
    for before, on in ways.items():
        _render(song, desk.work, before, _roles(song, *on))
        for b in boosts:
            _render(song, desk.work, f"{b:g}-{before}", _roles(song, *on, f"boost{b:g}"))
    made = desk.run(song)
    to_rate = desk.here.cfg.audio.delivery_sample_rate
    return {
        before: [
            heard(replace(own, boost=b), made[before], made[f"{b:g}-{before}"], to_rate)
            for b in boosts
        ]
        for before in ways
    }


def heard(own: score.Mastering, before: audio.Audio, after: audio.Audio, rate: int) -> Heard:
    found = audio.levels(after, rate)
    return Heard(
        own.boost,
        found["integrated_lufs"],
        found["max_short_term_lufs"],
        found["loudness_range_lu"],
        found["true_peak_dbtp"],
        render.maximizer_held(own, before, after, rate),
    )


# --- saying it ------------------------------------------------------------------------


def said_curve(curve: Sequence[Heard]) -> list[str]:
    head = "    boost    LUFS   loudest 3 s   range   true peak   held off"
    return [head] + [
        f"    {h.boost:5g}  {h.lufs:6.2f}  {h.loudest:12.2f}  {h.span:6.2f}  {h.true_peak:10.2f}"
        f"  {round(h.held, 2) + 0.0:9.2f}"  # and never -0.00
        for h in curve
    ]


def said_setting(own: score.Mastering, curve: Sequence[Heard]) -> list[str]:
    """The lines for ``[master]`` that this curve gives, and what they deliver."""
    limit = render.DELIVERY_CEILING_DBTP if own.true_peak is None else own.true_peak
    if own.loudness is None:
        return ["  the score asks for no loudness, so there is no boost to pick"]
    found = setting_for(curve, own.loudness, own.ceiling, limit)
    lines = []
    if own.compressor is not None:
        lines.append(f"    compressor = {{ threshold = {own.compressor.threshold:g} }}")
    lines.append(f"    maximizer = {{ boost = {found.boost:g}, ceiling = {found.ceiling:g} }}")
    about = f"about {found.lufs:.1f} LUFS as delivered"
    if found.saturated:
        about += f", not {own.loudness:g}: past that boost a dB more adds a third of a LU or less"
    return [*lines, f"    # {about}, true peaks under {limit:g} dBTP"]


def numbers(text: str) -> list[float]:
    return [float(part) for part in text.split(",")]


def arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Find what a Renoise take's master needs.")
    parser.add_argument("benchmark", help="a benchmark whose master has a Maximizer")
    parser.add_argument("--variant", default="renoise", help="one of its Renoise takes (renoise)")
    parser.add_argument(
        "--glue", type=float, default=2.0, help="dB the compressor takes off (2; 0: none)"
    )
    parser.add_argument("--thresholds", type=numbers, default=list(THRESHOLDS_DB))
    parser.add_argument("--boosts", type=numbers, default=list(BOOSTS_DB))
    parser.add_argument(
        "--beside", action="store_true", help="the Maximizer without the compressor too"
    )
    return parser.parse_args(argv)


def search(args: argparse.Namespace, here: Here) -> str:
    take, variant, engine = render.take(args.benchmark, args.variant, "renoise", here.home)
    own = take.mastering
    if engine != "renoise" or own is None:
        raise MasterError(f"{take.id}'s {variant.name} take has no Maximizer in Renoise")
    catalogue = here.cfg.data_dir / db.FILENAME
    with closing(db.connect(catalogue)) if catalogue.is_file() else nullcontext() as conn:
        choices = kit.choose(take, conn, here.cfg.data_dir)
    setup, tools, _ = render.prepare(here.cfg, here.runner, take, choices, engine)
    lines = [f"{take.id} [{variant.name}], what its master needs in Renoise"]
    desk = Desk(here, setup, tools)
    try:
        own = replace(own, compressor=None)
        if args.glue:
            like = take.mastering.compressor or score.Compressor(threshold=0.0, **USUAL)
            took = compressors(desk, like, args.thresholds)
            lines += ["  threshold   takes off the loudest 3 s, dB"]
            lines += [f"    {t:7g}   {round(took[t], 2) + 0.0:6.2f}" for t in args.thresholds]
            threshold = threshold_for(took, args.glue)
            own = replace(own, compressor=replace(like, threshold=threshold))
        curves = maximizers(desk, own, args.boosts, beside=args.beside and bool(args.glue))
    finally:
        desk.close()
    for before, curve in curves.items():
        mine = own if before == GLUED else replace(own, compressor=None)
        how = (
            f"after a compressor at {own.compressor.threshold:g} dB" if mine.compressor else "alone"
        )
        lines += [f"  the Maximizer {how}, ceiling {own.ceiling:g} dB", *said_curve(curve)]
        lines += said_setting(mine, curve)
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    args = arguments(sys.argv[1:] if argv is None else argv)
    try:
        print(search(args, Here(config.load(), proc.SubprocessRunner(), Path.home())))
    except (
        MasterError,
        score.ScoreError,
        kit.KitError,
        sc.RenderError,
        bridge.BridgeError,
    ) as exc:
        print(exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
