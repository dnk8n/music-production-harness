"""`mph bench ...` subcommands (spec/components/benchmarks.md).

Rendering only: the work happens in ``render``. Audio libraries load on
first use, so ``mph bench list`` stays instant.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sqlite3
import sys
from collections.abc import Sequence
from contextlib import closing, nullcontext
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from mph.bench import feedback, jit, rerender, score
from mph.catalogue import commands as catalogue_commands
from mph.catalogue import db
from mph.config import Config
from mph.proc import Runner

if TYPE_CHECKING:
    from mph.renoise.bridge import Session

RENDERS = "renders"


def dispatch(args: argparse.Namespace, cfg: Config, runner: Runner, home: Path) -> int:
    if args.action == "list":
        return cmd_list(cfg)
    if args.action == "report":
        return cmd_report(cfg, args.id)
    if args.action == "export":
        return cmd_export(
            cfg,
            runner,
            args.ids,
            Export(args.variant, args.render, args.to, audio_only=args.audio_only),
        )
    if args.action == "serve":
        return catalogue_commands.cmd_browse(
            cfg,
            runner,
            args.port,
            open_page=not args.no_open,
            page="bench",
            renderer=jit.Renderer(render_on_demand(cfg, runner, home)),
        )
    return cmd_render(
        cfg,
        runner,
        args.ids,
        render_all=args.all,
        engine=args.engine,
        home=home,
        variants=args.variant,
        force=args.force_rerender,
        stems=args.stems,
    )


def render_on_demand(cfg: Config, runner: Runner, home: Path) -> jit.RenderOne:
    """What the listening page calls to make a missing render (REQ-RET-06)."""
    from mph.renoise import bridge  # noqa: PLC0415

    session = bridge.Session()  # one Renoise, started by mph, for the page's renders

    def render_one(benchmark_id: str, variant: str) -> str:
        """Renders a take's master, to listen to (REQ-BEN-26); returns anything the
        page should say about it (REQ-REN-08)."""
        from mph.bench import render  # noqa: PLC0415 - heavy audio imports, on first use

        before = len(session.kept)
        catalogue = cfg.data_dir / db.FILENAME
        try:
            with closing(db.connect(catalogue)) if catalogue.is_file() else nullcontext() as conn:
                render.run(
                    benchmark_id,
                    cfg,
                    runner,
                    conn,
                    home=home,
                    variant=variant,
                    session=session,
                    stems=False,
                )
        finally:
            still_open = bridge.finish(runner, session)  # leave no Renoise open (REQ-REN-03)
        notes = [kept.note() for kept in session.kept[before:]]
        return " ".join([*notes, still_open] if still_open else notes)

    return render_one


def latest_reports(cfg: Config, benchmark_id: str) -> list[dict[str, Any]]:
    """The newest report of each of the benchmark's takes that has one."""
    return feedback.newest_takes(cfg.data_dir / RENDERS, benchmark_id)


def cmd_list(cfg: Config) -> int:
    for benchmark_id in score.available():
        loaded = score.load(benchmark_id)
        found = latest_reports(cfg, benchmark_id)
        state = "not rendered"
        if found:
            passed = sum(bool(r["passed"]) for r in found)
            state = f"{passed} of {len(found)} takes measure well"
        print(
            f"{benchmark_id:<11} {loaded.title:<30} {loaded.bpm:g} BPM  "
            f"{loaded.project:<14} {state}"
        )
    return 0


def cmd_report(cfg: Config, benchmark_id: str) -> int:
    found = latest_reports(cfg, benchmark_id)
    if not found:
        print(f"{benchmark_id} hasn't been rendered: run `mph bench render {benchmark_id}`")
        return 1
    for report in found:
        print_report(report)
    return 0


def _jobs(ids: Sequence[str], variants: Sequence[str]) -> list[tuple[str, str, bool]]:
    """(benchmark, variant, named) to render: every take unless some are named.
    A named take must render; the others are skipped when they can't (REQ-BEN-07).
    Unknown ids are left for render to report."""
    jobs = []
    for benchmark_id in ids:
        if variants or benchmark_id not in score.available():
            jobs += [(benchmark_id, name, True) for name in variants or [""]]
            continue
        takes = score.all_variants(score.load(benchmark_id))
        jobs += [(benchmark_id, v.name, False) for v in takes]
    return jobs


@dataclass(frozen=True, slots=True)
class Export:
    """What ``mph bench export`` was asked for (REQ-FBK-09)."""

    variants: Sequence[str] = ()  # just these takes
    renders: Sequence[str] = ()  # just these renders, by score hash
    to: Path = Path("~/Documents")
    audio_only: bool = False  # the delivered file alone, not the bundle


def cmd_export(cfg: Config, runner: Runner, ids: Sequence[str], asked: Export) -> int:
    """Exports the newest render of each take asked for, or the renders named,
    into ``asked.to``: as a bundle (REQ-FBK-09), or the delivered file alone.
    It renders nothing, and never writes into a source folder (REQ-CAT-01)."""
    if refused := in_a_source(cfg, asked.to):
        print(refused, file=sys.stderr)
        return 2
    unknown = [b for b in ids if b not in score.available()]
    if unknown:
        print(f"no such benchmark: {', '.join(unknown)} (see `mph bench list`)", file=sys.stderr)
        return 2
    catalogue = cfg.data_dir / db.FILENAME
    with closing(db.connect(catalogue)) if catalogue.is_file() else nullcontext() as conn:
        done = [_export(cfg, runner, conn, benchmark_id, asked) for benchmark_id in ids]
    return 0 if all(done) else 1


def in_a_source(cfg: Config, folder: Path) -> str:
    """Why mph won't write into a folder: it is in a sample source, or ""
    (REQ-CAT-01)."""
    wanted = folder.expanduser().resolve()
    for source in cfg.sources:
        path = source.local_path
        if path is not None and wanted.is_relative_to(path.expanduser().resolve()):
            return f"{folder.expanduser()} is in the source {source.id}, which mph never writes to"
    return ""


def _chosen(cfg: Config, benchmark_id: str, asked: Export) -> list[dict[str, Any]]:
    """The reports asked for: the renders named by hash, or the newest of each take."""
    renders = cfg.data_dir / RENDERS
    if asked.renders:
        found = (feedback.report_of(renders, benchmark_id, h) for h in asked.renders)
        return [r for r in found if r is not None]
    return [
        r for r in latest_reports(cfg, benchmark_id)
        if not asked.variants or feedback.variant_of_report(r) in asked.variants
    ]  # fmt: skip


def _export(
    cfg: Config,
    runner: Runner,
    conn: sqlite3.Connection | None,
    benchmark_id: str,
    asked: Export,
) -> bool:
    """Exports one benchmark's takes; False when one asked for can't be."""
    found = _chosen(cfg, benchmark_id, asked)
    missing = _missing(benchmark_id, asked, found)
    if missing:
        print(f"{benchmark_id}: {missing}")
        return False
    folder = asked.to.expanduser()
    whole = True
    for report in found:
        take = feedback.variant_of_report(report)
        path = feedback.delivered(cfg.data_dir / RENDERS, report)
        if path is None:  # rendered, so a plain render skips it unless it changed (REQ-BEN-14)
            again = f"mph bench render {benchmark_id} --variant {take} --force-rerender"
            print(f"{benchmark_id} [{take}]: its audio was pruned: run `{again}`")
            whole = False
            continue
        folder.mkdir(parents=True, exist_ok=True)
        if asked.audio_only:
            print(_copy_to(path, folder / feedback.saved_name(report, path.suffix)))
        else:
            print(_bundle_to(cfg, runner, conn, report, into=folder))
    return whole


def _missing(benchmark_id: str, asked: Export, found: list[dict[str, Any]]) -> str:
    """What asked for isn't there, or "" when all of it is."""
    if asked.renders:
        have = {str(r.get("score_hash")) for r in found}
        lost = [h for h in asked.renders if h not in have]
        return (
            f"no render {', '.join(lost)} is kept (see `mph bench report {benchmark_id}`)"
            if lost
            else ""
        )
    if found:
        return ""
    named = "".join(f" --variant {v}" for v in asked.variants)
    return f"nothing rendered yet: run `mph bench render {benchmark_id}{named}`"


def _bundle_to(
    cfg: Config,
    runner: Runner,
    conn: sqlite3.Connection | None,
    report: dict[str, Any],
    *,
    into: Path,
) -> Path:
    """Writes the take's bundle into ``into``, or names the one already there."""
    from mph.bench import bundle  # noqa: PLC0415 - only an export needs it

    rendered = cfg.data_dir / RENDERS / str(report["id"]) / str(report["score_hash"])
    made = bundle.make(report, rendered, runner=runner, conn=conn, data_dir=cfg.data_dir)
    target = place_for(into / made.name, rendered)
    return target if target.exists() else bundle.write_folder(made, target)


def place_for(target: Path, rendered: Path) -> Path:
    """Where a take's bundle goes: the folder that this very take is in already, or
    else one that isn't there yet, "name 2" and so on when others are."""
    named, count = target, 1
    while named.exists() and not _same_take(named, rendered):
        count += 1
        named = target.with_name(f"{target.name} {count}")
    return named


def _same_take(target: Path, rendered: Path) -> bool:
    kept = target / "report.json"
    return kept.is_file() and filecmp.cmp(kept, rendered / "report.json", shallow=False)


def _copy_to(path: Path, target: Path) -> Path:
    """Copies ``path`` to ``target``, or beside it as "name 2" and so on when
    another file has that name: a copy kept before is never overwritten."""
    named, count = target, 1
    while named.exists():
        if filecmp.cmp(path, named, shallow=False):
            return named  # this very take is there already
        count += 1
        named = target.with_name(f"{target.stem} {count}{target.suffix}")
    shutil.copyfile(path, named)
    return named


# What a master went through, by its key in the report's `mastering` (REQ-MST-01, 09, 10).
MASTERED = (
    ("mono_below_hz", "mono under {:g} Hz"),
    ("warmth_db", "{:g} dB of warmth"),
    ("glue_db", "{:g} dB of glue"),
    ("clipper_db", "up to {:g} dB of clipping"),
    ("compressor", "Renoise's compressor from {[threshold]:g} dB"),
    ("boost_db", "{:g} dB of boost"),
    ("maximizer_db", "{:g} dB into the Maximizer"),
    ("held_db", "{:g} dB held off its loudest 3 s"),
)
TRIM_SAID_DB = 0.05  # a file turned down by less than this on its way out needs no word


def print_report(report: dict[str, Any]) -> None:
    verdict = "pass" if report["passed"] else "FAIL"
    if report.get("trial"):
        verdict += ", a trial: the master alone"
    variant = feedback.variant_of_report(report)
    print(f"{report['id']} {report['title']} [{variant}]: {verdict}   score {report['score_hash']}")
    for entry in report["kit"]:
        print(f"  sound  {entry['voice']:<7} {entry['sound']}  ({entry['why']})")
    for check in report["measurements"]:
        mark = "✓" if check["passed"] else "✗"
        note = f"  [{check['note']}]" if check["note"] else ""
        print(f"  {mark} {check['name']}: {check['value']} (want {check['limit']}){note}")
    levels, trim = report["levels"], float(report.get("delivery_gain_db") or 0.0)
    turned = f", then {trim:+g} dB on the way out" if trim <= -TRIM_SAID_DB else ""
    print(
        f"  level  {levels['integrated_lufs']} LUFS, true peak {levels['true_peak_dbtp']} dBTP"
        f"{turned}   {report['licence_marker']}"
    )
    if worked := report.get("mastering"):
        print("  master " + ", ".join(t.format(worked[k]) for k, t in MASTERED if worked.get(k)))
    if held := report.get("shape"):  # a mastered take's (REQ-MST-07, REQ-MST-11)
        at = f"{int(held['from_s']) // 60}:{int(held['from_s']) % 60:02d}"
        print(
            f"  shape  loudest 3 s {levels['max_short_term_lufs']} LUFS, range "
            f"{levels['loudness_range_lu']} LU; its loudest minute, from {at}: lows "
            f"{held['lows_db']:+g} dB, top {held['top_db']:+g}, width {held['width_db']:+g}, "
            f"gap {held['gap_db']:g}"
        )
        for word in held["says"]:
            print(f"         {word}")


def cmd_render(
    cfg: Config,
    runner: Runner,
    ids: list[str],
    *,
    render_all: bool,
    engine: str = "auto",
    home: Path | None = None,
    variants: Sequence[str] = (),
    force: bool = False,
    stems: bool = False,
) -> int:
    """Renders takes: their masters alone, or their stems too (REQ-BEN-26)."""
    chosen = score.available() if render_all else ids
    if not chosen:
        print("name a benchmark (see `mph bench list`) or use --all", file=sys.stderr)
        return 2
    failed, skipped = render_jobs(
        cfg, runner, _jobs(chosen, variants), engine=engine, home=home, force=force, stems=stems
    )
    if skipped:
        print(
            f"\n{skipped} skipped: resolved, or nothing changed since their newest render. "
            "--force-rerender renders them anyway."
        )
    print("\nlisten and rate them: mph bench serve")
    return 1 if failed else 0


def render_jobs(
    cfg: Config,
    runner: Runner,
    jobs: Sequence[tuple[str, str, bool]],
    *,
    engine: str = "auto",
    home: Path | None = None,
    force: bool = False,
    stems: bool = False,
) -> tuple[int, int]:
    """Renders each job that needs it, with one Renoise for them all, which it
    leaves as it found; returns how many failed and how many were skipped."""
    from mph.renoise import bridge  # noqa: PLC0415

    session = bridge.Session()  # one Renoise, started by mph, for every job (REQ-REN-03)
    try:
        done = _render_jobs(
            cfg, runner, jobs, engine=engine, home=home, force=force, session=session, stems=stems
        )
    finally:
        if still_open := bridge.finish(runner, session):  # leave no Renoise open (REQ-REN-03)
            print(f"\n{still_open}", file=sys.stderr)
    for kept in session.kept:  # songs someone had open in Renoise (REQ-REN-08)
        print(f"\n{kept.note()}")
    return done


def _render_jobs(
    cfg: Config,
    runner: Runner,
    jobs: Sequence[tuple[str, str, bool]],
    *,
    engine: str,
    home: Path | None,
    force: bool,
    session: Session,
    stems: bool,
) -> tuple[int, int]:
    from mph.bench import kit, render, sc  # noqa: PLC0415 - heavy audio imports, on demand
    from mph.renoise import bridge  # noqa: PLC0415

    catalogue = cfg.data_dir / db.FILENAME
    failed = skipped = 0
    with closing(db.connect(catalogue)) if catalogue.is_file() else nullcontext() as conn:
        for benchmark_id, variant, named in jobs:
            if not named and (why := _cannot(benchmark_id, variant, home)):
                print(f"{benchmark_id} [{variant}]: skipped, {why}")
                continue
            decision = _decide(
                cfg, conn, benchmark_id, variant, engine=engine, home=home, force=force,
                stems=stems,
            )  # fmt: skip
            if not decision.render:
                print(f"{benchmark_id} [{variant}]: skipped, {decision.why}")
                skipped += 1
                continue
            print(f"{benchmark_id} [{variant or 'first take'}]: rendering, {decision.why}")
            try:
                outcome = render.run(
                    benchmark_id,
                    cfg,
                    runner,
                    conn,
                    engine=engine,
                    home=home,
                    variant=variant,
                    session=session,
                    stems=stems,
                )
            except (score.ScoreError, kit.KitError, sc.RenderError, bridge.BridgeError) as exc:
                print(f"{benchmark_id} [{variant or 'first take'}]: {exc}", file=sys.stderr)
                failed += 1
                continue
            print_report(outcome.report)
            print(f"  files  {outcome.folder}   (made in {outcome.report['engine']})")
            failed += not outcome.passed
    return failed, skipped


def _decide(
    cfg: Config,
    conn: sqlite3.Connection | None,
    benchmark_id: str,
    variant: str,
    *,
    engine: str,
    home: Path | None,
    force: bool,
    stems: bool,
) -> rerender.Decision:
    """Whether this take renders (REQ-BEN-14). One that can't even be planned
    renders, so that render explains what's wrong."""
    from mph.bench import kit, render, sc  # noqa: PLC0415 - heavy audio imports, on demand

    try:
        take, chosen_variant, chosen = render.take(
            benchmark_id, variant, engine, Path.home() if home is None else home
        )
    except (score.ScoreError, sc.RenderError, OSError):
        return rerender.Decision(True, "to report what's wrong")
    renders = cfg.data_dir / RENDERS
    made, rating = feedback.standing(renders, conn, benchmark_id, chosen_variant.name)
    current = render.take_inputs(cfg, take, chosen)

    def sounds() -> str:  # only for a take that chooses its sounds afresh (REQ-BEN-15)
        try:
            choices = kit.choose(take, conn, cfg.data_dir)
        except kit.KitError as exc:
            return f"its sounds can't be chosen now ({exc})"
        return rerender.changed_sounds(made or {}, choices)

    return rerender.decide(made, rating, current, sounds=sounds, force=force, stems=stems)


def _cannot(benchmark_id: str, variant: str, home: Path | None) -> str:
    from mph.bench import render  # noqa: PLC0415 - heavy audio imports, on demand

    loaded = score.load(benchmark_id)
    _, take = score.variant_of(loaded, variant)
    return render.can_render(
        take, Path.home() if home is None else home, only=loaded.supercollider_only
    )
