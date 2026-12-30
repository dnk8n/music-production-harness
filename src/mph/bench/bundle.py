"""A take's bundle (spec/components/feedback.md, REQ-FBK-09).

A bundle holds what it takes to hear a take, open it in the software that made
it, change it there and render it again: the take's render folder as it was
made, without work files (a Renoise take's song is in it, and a SuperCollider
take's code, REQ-BEN-23); the sound files it played and the files mph made
them from; its project as it was rendered; and a README that says what each
is. ``mph bench export`` writes it as a folder, and the listening page sends it
as one zip, written as it is sent (``storedzip``).

A finished track's bundle (REQ-MST-02, REQ-REL-01) has its own file and what goes with it
in front of all that, or, when the user finished it by hand (REQ-REL-10), the take it
started from in a folder of its own. It has no more of the take than may be passed on
(``Share``, REQ-REL-11). ``write_zip_file`` saves one as a compressed zip.

Sources are only read (REQ-CAT-01). Git runs through the ``Runner`` seam.
"""

from __future__ import annotations

import filecmp
import itertools
import re
import shutil
import sqlite3
import zipfile
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

from mph import checkout
from mph.bench import feedback, played, projects, storedzip
from mph.bench import scd as code
from mph.bench.storedzip import Member as Entry  # one file: copied from a path, or data
from mph.catalogue.scanner import is_junk
from mph.config import Config
from mph.proc import Runner

README = "README.md"
PROJECT = "project"
WORK = "work"
PARTIAL = ".mph-partial"  # a file or folder being written, renamed when it is whole
STEMS, SOUNDS, MASTER = "stems", "sounds", "master.wav"
EACH_VOICE = "each voice alone"  # what the stems are, in the README
STARTED_FROM = "started-from"  # the take that the user finished by hand (REQ-REL-10)
SMALL_ALREADY = {".jpg", ".flac", ".ogg", ".mp3", ".m4a", ".xrns", ".zip"}
FASTEST = 1  # deflate's: audio shrinks about as much as at its best, many times sooner
REPO = "https://github.com/dnk8n/music-production-harness"
SURGE = "https://surge-synthesizer.github.io"
LOUDNESS = "integrated loudness as delivered"  # a mastered take's check (REQ-MST-05)
LIMITER = "mph's limiter"
YOURS = (
    "This copy is yours alone: these recordings aren't to be passed on by themselves, and"
    " neither is a stem or a song with one of them inside. `mph deliver`, and Finalize in"
    " Booth, make a release without them."
)
NAMES_FOLDERS = (
    " It also says which folders on your computer they came from, though Renoise doesn't show"
    " that: to pass the song on, take the one out of a release, which has only their names."
)
BOOST = re.compile(r"([-+]?\d+(?:\.\d+)?) dB of boost")  # a boost may be a cut


@dataclass(frozen=True, slots=True)
class Bundle:
    name: str  # the folder it unpacks to: the take's saved name
    entries: tuple[Entry, ...]  # named by their paths in the bundle
    made: datetime  # when the take was rendered, which its zip's files say
    stays: tuple[Entry, ...] = ()  # what may not be passed on, so isn't in it (REQ-REL-11)


@dataclass(frozen=True, slots=True)
class Finished:
    """A track's own file as `mph deliver` leaves it, named and tagged (REQ-MST-02)."""

    name: str
    path: Path
    says: str  # what it says about itself, in a line
    beside: tuple[tuple[Entry, str], ...] = ()  # what goes with it, and what each file is


@dataclass(frozen=True, slots=True)
class Share:
    """What of a take goes into a bundle that is made to be passed on (REQ-REL-11)."""

    goes: Callable[[str], bool]  # whether a file may, by its name in the bundle,
    passed_on: Callable[[Entry], Entry] = lambda entry: entry  # and what of it does
    without: Collection[str] = ()  # the files and folders that nobody asked for (``stems``)
    sounds: str = ""  # what the README says of the sound files, a section of it
    stems: str = EACH_VOICE  # and which stems there are


@dataclass(frozen=True, slots=True)
class Notes:
    """What the README says about the parts found while gathering them."""

    sounds: str = ""  # its section on them
    stems: str = EACH_VOICE
    project: str = ""
    finished: Finished | None = None
    released: bool = False  # whether it is made to be passed on


def make(
    report: Mapping[str, Any],
    folder: Path,
    *,
    runner: Runner,
    conn: sqlite3.Connection | None,
    data_dir: Path,
    finished: Finished | None = None,
    share: Share | None = None,
) -> Bundle:
    """The bundle of the take rendered into ``folder``: all of it for its user, or the
    ``share`` of it that may be passed on, with its finished file in place of the
    delivered one when it has one."""
    files, released = played.files(report, conn, data_dir), share is not None
    if share is None:
        share = Share(lambda _: True, sounds=_sound_files(files))
    project, about = _project(report, runner)
    found = [Entry(file.name, file.path) for file in files if file.path is not None]
    everything = [*_rendered(folder), *found, *project]
    asked = [e for e in everything if e.name.split("/")[0] not in share.without]
    entries = [share.passed_on(e) for e in asked if share.goes(e.name)]
    stays = tuple(e for e in asked if not share.goes(e.name))
    if finished is not None:
        old = str(report["files"]["delivery"])
        own = [Entry(finished.name, finished.path), *(e for e, _ in finished.beside)]
        entries = [*own, *(e for e in entries if e.name != old)]
    text = readme(report, entries, Notes(share.sounds, share.stems, about, finished, released))
    name = feedback.saved_name(dict(report), "")
    return Bundle(name, (Entry(README, data=text.encode()), *entries), _made(report), stays)


def by_hand(whole: Bundle, finished: Finished) -> Bundle:
    """The bundle of a version that the user finished by hand, from that of the take it
    started from, which goes into a folder of its own (REQ-REL-10)."""
    rows = [(finished.name, f"the finished track: {finished.says}")]
    rows += [(entry.name, what) for entry, what in finished.beside]
    rows.append((f"{STARTED_FROM}/", f"the take it started from, {whole.name}, with its README"))
    title = finished.name.rsplit(".", 1)[0]
    text = f"# {title}\n\nFinished by hand from a take that mph rendered.\n\n{_rows(rows)}\n"
    entries = [
        Entry(README, data=text.encode()),
        Entry(finished.name, finished.path),
        *(entry for entry, _ in finished.beside),
        *(replace(e, name=f"{STARTED_FROM}/{e.name}") for e in whole.entries),
    ]
    return Bundle(title, tuple(entries), whole.made, whole.stays)


def _made(report: Mapping[str, Any]) -> datetime:
    try:
        return datetime.fromisoformat(str(report.get("rendered_at")))
    except ValueError:
        return datetime.now(UTC)


def _rendered(folder: Path) -> list[Entry]:
    """The render folder as it was made, without its work files (REQ-RET-03)."""
    return [Entry(str(name), path) for name, path in _files(folder) if name.parts[0] != WORK]


def _files(folder: Path) -> Iterator[tuple[PurePosixPath, Path]]:
    """Each file in a folder, by its name there."""
    for path in sorted(folder.rglob("*")):
        name = PurePosixPath(path.relative_to(folder).as_posix())
        if path.is_file() and not _left(name):
            yield name, path


def _left(name: PurePosixPath) -> bool:
    """Whether a program left a file there for itself: Finder's notes on a folder, a
    waveform's picture, or the history of a project that is a git repository of its own."""
    return any(part.startswith(".") for part in name.parts) or is_junk(name.name)


def _sound_files(files: Sequence[played.File]) -> str:
    """The README's section on the sound files in the user's own copy of a take."""
    if not files:
        return ""
    return "\n".join(["## Sound files", "", YOURS, "", *map(_sound_file, files)])


def _sound_file(file: played.File) -> str:
    where, short = f"`{file.name}`", file.digest[:12]
    if file.origin:
        if file.path is None:
            return f"  - made from {file.sound} ({short}), not on this computer"
        return f"  - made from {where}: {file.sound}"
    if file.path is None:
        return f"- {file.voice}: {file.sound} ({short}) isn't on this computer"
    return f"- {where}: {file.voice}, {file.sound} (licence: {file.licence})"


def _project(report: Mapping[str, Any], runner: Runner) -> tuple[list[Entry], str]:
    """The take's project: one in mph's repo as at the commit the take was
    rendered from, if the checkout has that commit; otherwise as it is now."""
    try:
        project = projects.current().owner(str(report["id"]))
    except projects.ProjectError as missing:
        return [], f"isn't here ({missing}), so it isn't in the bundle"
    state = report.get("checkout") or {}
    commit = str(state.get("commit") or "")
    folder = project.folder.resolve()
    if not folder.is_relative_to(checkout.ROOT):
        return _now(folder), "a project of your own, as it is now"
    if not commit:
        return _now(folder), "as it is now: the take's report doesn't name a commit"
    then = _at_commit(runner, folder.relative_to(checkout.ROOT).as_posix(), commit)
    rendered = f"commit {commit[:7]}, which the take was rendered from"
    if then is None:
        return _now(folder), f"as it is now: this checkout doesn't have {rendered}"
    if not then:
        return _now(folder), f"as it is now: it wasn't committed yet at {rendered}"
    changed = " (with changes not committed then)" if state.get("uncommitted") else ""
    return then, f"as it was at commit {commit[:7]}{changed}, which the take was rendered from"


def _now(folder: Path) -> list[Entry]:
    return [Entry(f"{PROJECT}/{name}", path) for name, path in _files(folder)]


def _at_commit(runner: Runner, inside: str, commit: str) -> list[Entry] | None:
    """The files of the project at ``inside`` (in the repo) at ``commit``: none
    when the project wasn't committed then, None when this checkout doesn't
    have the commit."""
    git = ["git", "-C", str(checkout.ROOT)]
    listed = runner.run([*git, "ls-tree", "-r", "-z", "--name-only", commit, "--", inside])
    if not listed.ok:
        return None
    entries = []
    for name in (n for n in listed.stdout.split("\0") if n):
        relative = PurePosixPath(name).relative_to(inside)
        if _left(relative):
            continue
        shown = runner.capture([*git, "show", f"{commit}:{name}"])  # bytes, as committed
        if not shown.ok:
            return None
        entries.append(Entry(f"{PROJECT}/{relative}", data=shown.data))
    return entries


# --- the README -----------------------------------------------------------------------


def readme(report: Mapping[str, Any], entries: Sequence[Entry], notes: Notes) -> str:
    take = report.get("variant_title") or feedback.variant_of_report(dict(report))
    named = " ".join(str(part) for part in (report["id"], report.get("title")) if part)
    title = f"{named} ({take})"
    files, holds = report.get("files", {}), _table(report, entries, notes)
    parts = [
        f"# {title}\n\n{_summary(report, notes)}\n\n## What's here\n\n{holds}",
        _renoise(report, notes) if any(e.name == files.get("project") for e in entries) else "",
        _supercollider(report) if files.get("supercollider") else "",
        notes.sounds,
        _again(report, notes.project),
    ]
    return "\n\n".join(p for p in parts if p) + "\n"


def _summary(report: Mapping[str, Any], notes: Notes) -> str:
    state = report.get("checkout") or {}
    commit = str(state.get("commit") or "")[:7]
    made = f"from mph at commit {commit}" if commit else "from mph"
    checks = report.get("measurements", [])
    failed = sum(not c["passed"] for c in checks)
    verdict = "every check passed" if not failed else f"{failed} of {len(checks)} checks failed"
    if report.get("trial") and notes.finished is None:  # REQ-BEN-26
        verdict += " (it is a trial, its master alone, so nothing else was checked)"
    elif report.get("trial"):  # a finished track is no trial to whoever gets it (REQ-MST-02)
        verdict += " (those that its master can answer: no part was rendered alone)"
    levels = report.get("levels", {})
    trim = float(report.get("delivery_gain_db") or 0.0)
    after = f", then {trim:+g} dB on the way out" if trim else ""
    when = _made(report).astimezone(UTC).strftime("%Y-%m-%d at %H:%M UTC")
    return (
        f"mph rendered this take on {when} {made}: score "
        f"{report['score_hash']}, {len(checks)} checks, {verdict}. The master measured "
        f"{levels.get('integrated_lufs', '?')} LUFS, true peak "
        f"{levels.get('true_peak_dbtp', '?')} dBTP{after}, and it was delivered as a "
        f"48 kHz / 24-bit AIFF. Its sounds: {report.get('licence_marker', '?')}."
    )


def _table(report: Mapping[str, Any], entries: Sequence[Entry], notes: Notes) -> str:
    files = report.get("files", {})
    own = [(str(files.get("delivery", "")), "the take as delivered")]
    if (done := notes.finished) is not None:
        own = [(done.name, f"the finished track: {done.says}")]
        own += [(entry.name, what) for entry, what in done.beside]
    have = {e.name.split("/")[0] for e in entries}
    rate = report.get("production_rate", "?")
    rows = [
        *own,
        (MASTER, f"the master before delivery: 32-bit float, {rate} Hz"),
        (f"{STEMS}/", notes.stems),
        (f"{SOUNDS}/", "each sound alone, as the listening page plays it"),
        ("report.json", "every check and measurement, and each sound the take used"),
        (files.get("project", ""), "the Renoise song (below)"),
        (files.get("renoise_devices", ""), "what each Renoise device was set to"),
        (code.FOLDER + "/", "the take as SuperCollider code (below)"),
        ("samples/", "the sound files the take played (below)"),
        (PROJECT + "/", "its mph project, to render it again (below)"),
    ]
    return _rows([(n, what) for n, what in rows if n and n.rstrip("/") in have])


def _rows(rows: Sequence[tuple[str, str]]) -> str:
    return "| File | What it is |\n|---|---|\n" + "\n".join(f"| `{n}` | {w} |" for n, w in rows)


def _renoise(report: Mapping[str, Any], notes: Notes) -> str:
    song = report["files"]["project"]
    kit = report.get("kit", [])
    plugged = sorted({str(k["sound"]).split(":")[0] for k in kit if "turned" in k})
    needs = (
        f" Voices that play a plug-in need it installed: {', '.join(plugged)}"
        + (f" (free: {SURGE})" if "Surge XT" in plugged else "")
        + ". Their patches and knob settings are saved in the song."
        if plugged
        else ""
    )
    chancy = sorted(str(k["voice"]) for k in kit if k.get("chance"))
    chance = (
        f" {', '.join(chancy)} play by chance, so each render of the song plays them a"
        " little differently; the delivered file is the performance this take kept."
        if chancy
        else ""
    )
    finished = ""
    if report.get("mastering"):  # what mph does once Renoise is done (REQ-MST-01, REQ-MST-09)
        did = " and ".join(filter(None, (_stages(report), "put the middle of its wave on zero")))
        finished = f" It renders the master as it was before mph {did}."
    return (
        f"## Open it in Renoise\n\nOpen `{song}` in Renoise 3.5 or later to play it, change "
        "it by hand and render it. Its samples are inside the song."
        f"{'' if notes.released else NAMES_FOLDERS}{needs}{chance}{finished}"
    )


def _delivered(report: Mapping[str, Any]) -> str:
    """What mph did to the master on its way out, as the take's report says."""
    trim = float(report.get("delivery_gain_db") or 0.0)
    turned = f", turned {trim:+g} dB to keep its true peaks under the ceiling" if trim else ""
    return f"mph delivered it as a 48 kHz / 24-bit AIFF{turned}"


# What each stage before the limiter did to a master (REQ-MST-09, REQ-MST-10), by
# its key in the report.
STAGES = (
    ("mono_below_hz", "summed what is under {:g} Hz to mono"),
    ("warmth_db", "bent its highest peaks {:g} dB down over a soft curve"),
    ("glue_db", "turned its loudest three seconds down {:g} dB with a slow compressor"),
)


def _stages(report: Mapping[str, Any]) -> str:
    """The stages a take's master went through before mph's limiter, or ""."""
    worked = report.get("mastering") or {}
    did = [said.format(worked[key]) for key, said in STAGES if worked.get(key)]
    if len(did) > 1:
        did[-1] = f"and {did[-1]}"
    return (", " if len(did) > 2 else " ").join(did)  # noqa: PLR2004 - three or more take commas


def limited(report: Mapping[str, Any]) -> str:
    """What mph's own limiter did to a SuperCollider take's master (REQ-MST-08),
    from the take's loudness check, or "" when it didn't master the take."""
    for check in report.get("measurements", []):
        note = str(check.get("note") or "")
        boost = BOOST.search(note)
        if str(check["name"]).startswith(LOUDNESS) and LIMITER in note and boost:
            trim = float(report.get("delivery_gain_db") or 0.0)
            turned = f", turned {trim:+g} dB on the way out," if trim else ""
            first = f"mph {before}. " if (before := _stages(report)) else ""
            return (
                f"{first}mph's own limiter then mastered it into `master.wav` with {boost[1]} dB of"
                f" boost{turned} to {check['value']} LUFS as delivered"
            )
    return ""


# What scsynth prints as it renders, which looks worse than it is (seen on Dean's Mac, 2026-12-13).
NOISE = (
    " SuperCollider prints a line for each bundle it plays, and `FAILURE IN SERVER /n_set"
    " Node … not found` where the score stops a sound that has already stopped, such as a"
    " closed hat choking an open hat that has died away: such a message changes nothing,"
    " and mph's own render sent the same ones."
)


def _supercollider(report: Mapping[str, Any]) -> str:
    runner = PurePosixPath(str(report["files"]["supercollider"])).name
    mastered, stages = limited(report), _stages(report)
    if mastered:
        before = "mastering" if stages else "limiter"
        made = f"the master as it was before mph's {before}. {mastered}, a 48 kHz / 24-bit AIFF."
    elif stages:
        made = f"the master as it was before mph {stages}. {_delivered(report)}."
    else:
        made = f"the take's `master.wav`, sample for sample. {_delivered(report)}."
    return (
        "## Run it in SuperCollider\n\n"
        f"Open `{code.FOLDER}/{runner}` in SuperCollider 3.13 or later and run it (click"
        " inside its parentheses and press Cmd-Return), or run"
        f" `sclang {runner}` in `{code.FOLDER}/`. It compiles the synths in"
        f" `{code.SYNTHDEFS}`, reads `{code.SCORE}` (a bundle of OSC messages a line: every"
        " note, hit and move of the take) and renders it with SuperCollider's own"
        f" non-realtime mode into `{code.FOLDER}/{code.MIX}`: {made} Change a synth in"
        f" `{code.SYNTHDEFS}` or a note in `{code.SCORE}` and run it again.{NOISE}"
    )


def _again(report: Mapping[str, Any], project: str) -> str:
    take = feedback.variant_of_report(dict(report))
    return (
        f"## Render it again with mph\n\n`{PROJECT}/` holds the take's project, {project}. "
        f"With mph ({REPO}, or a fork), put it in a folder of your projects "
        "(`[projects].folders` in mph's config, docs/getting-started.md) and run "
        f"`uv run mph bench render {report['id']} --variant {take}`, with `--stems` for each"
        " voice alone and every check."
    )


# --- where to -----------------------------------------------------------------------


def in_a_source(cfg: Config, folder: Path) -> str:
    """Why mph won't write into a folder: it is in a sample source, or ""
    (REQ-CAT-01)."""
    wanted = folder.expanduser().resolve()
    for source in cfg.sources:
        path = source.local_path
        if path is not None and wanted.is_relative_to(path.expanduser().resolve()):
            return f"{folder.expanduser()} is in the source {source.id}, which mph never writes to"
    return ""


def names(target: Path) -> Iterator[Path]:
    """A file's name itself, then "name 2" and so on, for beside what has it already."""
    yield target
    for number in itertools.count(2):
        yield target.with_name(f"{target.stem} {number}{target.suffix}")


def place_for(target: Path, rendered: Path, private: Collection[str] = ()) -> Path:
    """Where a take's bundle goes: the folder that this very take is in already, or
    else one that isn't there yet, "name 2" and so on when others are. One that has any
    of the ``private`` files in it, by their names, is another copy (REQ-REL-11)."""
    named, count = target, 1
    while named.exists() and (
        not _same_take(named, rendered) or any((named / name).exists() for name in private)
    ):
        count += 1
        named = target.with_name(f"{target.name} {count}")
    return named


def _same_take(target: Path, rendered: Path) -> bool:
    kept = target / "report.json"
    return kept.is_file() and filecmp.cmp(kept, rendered / "report.json", shallow=False)


# --- writing ------------------------------------------------------------------------


def write_folder(bundle: Bundle, target: Path) -> Path:
    """Writes the bundle into ``target``, which must not exist yet: under a
    temporary name first, renamed when it is whole."""
    partial = target.with_name(target.name + PARTIAL)
    shutil.rmtree(partial, ignore_errors=True)  # an export that stopped half way
    for entry in bundle.entries:
        write_entry(entry, partial)
    partial.rename(target)
    return target


def write_entry(entry: Entry, folder: Path) -> None:
    out = folder / entry.name
    out.parent.mkdir(parents=True, exist_ok=True)
    if entry.path is None:
        out.write_bytes(entry.data)
    else:
        shutil.copyfile(entry.path, out)


def _members(bundle: Bundle) -> list[Entry]:
    """The zip's members: each file at the size it had when the bundle was made,
    so the zip's length and the zip agree."""
    return [Entry(f"{bundle.name}/{e.name}", e.path, e.data, e.size) for e in bundle.entries]


def zip_length(bundle: Bundle) -> int:
    """The length of the bundle's zip, before it is written."""
    return storedzip.length(_members(bundle))


def write_zip(bundle: Bundle, stream: storedzip.Sink) -> int:
    """Writes the bundle to ``stream`` as one zip, as it goes: the stream
    needn't seek, so a web page can save it as it arrives."""
    return storedzip.write(_members(bundle), stream, bundle.made)


@contextmanager
def whole_or_not(target: Path) -> Iterator[Path]:
    """A temporary name to write a file under. It gets its own when it is whole, and goes
    when it can't be."""
    partial = target.with_name(target.name + PARTIAL)
    try:
        yield partial
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def write_zip_file(bundle: Bundle, target: Path) -> Path:
    """Writes the bundle as one compressed zip (REQ-REL-01)."""
    with (
        whole_or_not(target) as partial,
        zipfile.ZipFile(partial, "w", strict_timestamps=False) as whole,
    ):
        for entry in _members(bundle):
            small = PurePosixPath(entry.name).suffix.lower() in SMALL_ALREADY
            how = zipfile.ZIP_STORED if small else zipfile.ZIP_DEFLATED
            if entry.path is not None:
                whole.write(entry.path, entry.name, how, FASTEST)
            else:
                when = zipfile.ZipInfo(entry.name, bundle.made.timetuple()[:6])
                when.external_attr = storedzip.FILE_MODE
                whole.writestr(when, entry.data, how, FASTEST)
    return target
