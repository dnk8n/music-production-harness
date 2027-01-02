"""The list of what a release can hold, and what of it goes in (spec/components/release.md,
REQ-REL-11 and REQ-REL-13).

Every file of a release belongs to one ``Row``: one of the finished track's, a file or a
folder of what made it, a stem, or a recording. Booth's table, ``mph deliver`` and the list of
what was excluded (``mph.bench.excluded``) all go by these rows, so none of them can say what
another doesn't. ``Choice`` is what the user changed of what mph would do, and ``word`` stands
for the private things that they say they may pass on.
"""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath
from typing import Any

from mph.bench import arrangement, bandcamp, bundle, credits, played, sharing
from mph.bench import scd as code
from mph.bench.bundle import Gathered, Share
from mph.bench.credits import Recording
from mph.bench.played import File
from mph.catalogue.scanner import blake2b_file

TRACK, MADE, STEMS = "The track", "What made it", "Stems"
RECORDINGS, OWN = "Recordings", "What it came from"
COVER = "Cover.jpg"
ALL_STEMS = f"{bundle.STEMS}/"  # one row for them all, before a take's first render
STARTED_FROM = f"{bundle.STARTED_FROM}/"
UNPLACED, UNREAD = "a sound that mph can't place", "what mph can't read"
Kit = Mapping[str, Mapping[str, Any]]  # a take's voices, each with what its report says of it


@dataclass(frozen=True, slots=True)
class Inside:
    """Something in a row that mph can't say its user may pass on."""

    digest: str  # the hash of the recording, or of a file that mph can't read
    said: str


@dataclass(frozen=True, slots=True)
class Row:
    """Something that a release can hold."""

    name: str  # in the release, a folder's with "/" at its end
    group: str
    title: str
    says: str  # what it is, what it plays or what it has inside
    whose: str = ""  # a recording's: "by" its maker, or "from" its pack,
    licence: str = ""  # its licence
    link: str = ""  # and its page
    path: Path | None = None  # where it is now, when it is on this computer
    files: tuple[str, ...] = ()  # what goes in with it, by their names in the take's bundle
    inside: tuple[Inside, ...] = ()
    fixed: bool = False  # always in

    @property
    def private(self) -> bool:
        return bool(self.inside)

    @property
    def called(self) -> str:
        """What it is called away from its heading."""
        stem = self.group == STEMS and self.name != ALL_STEMS
        return f"the stem of {self.title}" if stem else self.title

    @property
    def gone(self) -> bool:
        """Whether nothing can be done to have it here: a render makes all but a recording."""
        return self.group == RECORDINGS and self.path is None


@dataclass(frozen=True, slots=True)
class Choice:
    """What a user changed of what goes in, by the names of its rows."""

    stems: bool = False  # every stem that isn't private
    put_in: Collection[str] = ()
    left_out: Collection[str] = ()

    def starts(self, row: Row) -> bool:
        """Whether a row is in unless the user says otherwise."""
        return row.fixed or (not row.private and (row.group != STEMS or self.stems))

    def takes(self, row: Row) -> bool:
        if row.fixed or (row.name in self.put_in and not row.gone):
            return True
        return self.starts(row) and row.name not in self.left_out

    def going(self, rows: Iterable[Row]) -> list[Row]:
        return [row for row in rows if self.takes(row)]

    def among(self, rows: Collection[Row]) -> Choice:
        """The same without what it says of anything that isn't one of ``rows``."""
        names = {row.name for row in rows}
        return Choice(
            self.stems and any(row.group == STEMS for row in rows),
            tuple(name for name in self.put_in if name in names),
            tuple(name for name in self.left_out if name in names),
        )

    def with_(self, rows: Iterable[Row], wanted: Mapping[str, bool]) -> Choice:
        """The same with each of the ``wanted`` rows in or out, and what is said of any that
        aren't among ``rows`` left as it was. With every stem in that isn't private, one that
        the take gets later is in too."""
        asked = [row for row in rows if row.name in wanted and not row.fixed]
        stems = [wanted[row.name] for row in asked if row.group == STEMS and not row.private]
        now = replace(self, stems=all(stems) if stems else self.stems)
        put_in, left_out = set(self.put_in), set(self.left_out)
        for row in asked:
            put_in.discard(row.name)
            left_out.discard(row.name)
            if wanted[row.name] != now.starts(row):
                (put_in if wanted[row.name] else left_out).add(row.name)
        return replace(now, put_in=tuple(sorted(put_in)), left_out=tuple(sorted(left_out)))


def word(rows: Iterable[Row]) -> str:
    """A short code for the private things among some rows: their names, and what is inside
    each. Another recording under the same name makes another code."""
    held = sorted((row.name, sorted(one.digest for one in row.inside)) for row in rows)
    said = "\n".join(f"{name}: {' '.join(inside)}" for name, inside in held if inside)
    return hashlib.blake2b(said.encode(), digest_size=5).hexdigest() if said else ""


# --- the finished track, and a version finished by hand --------------------------------------


def of_the_track(file: str) -> list[Row]:
    """The finished file, by its name, and what goes beside it, but for its cover."""
    return [
        Row(file, TRACK, file, "the finished track, tagged for a DJ's player", fixed=True),
        Row(bundle.README, TRACK, bundle.README, "what is in the bundle", fixed=True),
        Row(bandcamp.FILE, TRACK, bandcamp.FILE, "the text for its Bandcamp page"),
    ]


def the_cover(picture: Path | None) -> Row:
    return Row(COVER, TRACK, COVER, "its cover, at full size", path=picture)


def by_hand(file: Path | None, take: Sequence[Row], folder: Path | None) -> list[Row]:
    """What goes with a version that the user finished by hand (REQ-REL-10): the song or code
    it came from, the ``take`` it was started from, rendered into ``folder`` if it was yet,
    without what mph made to hear, and the recordings that it plays."""
    audio = (bundle.MASTER, f"{bundle.SOUNDS}/")
    made = [r for r in take if r.group == MADE and not r.private and r.name not in audio]
    rows = [
        Row(
            STARTED_FROM, OWN, STARTED_FROM,
            "the take that it was started from: its project, its code and its report",
            path=folder, files=tuple(name for row in made for name in row.files),
        )
    ]  # fmt: skip
    if file is not None:
        inside: tuple[Inside, ...] = ()
        if file.is_file() and not sharing.of_ones_own(file):
            inside = (Inside(blake2b_file(file), UNREAD),)
        came = f"what your version was rendered from{', with sounds inside' if inside else ''}"
        rows.insert(0, Row(file.name, OWN, file.name, came, path=file, inside=inside))
    return [*rows, *(row for row in take if row.group == RECORDINGS)]


def before_a_render() -> list[Row]:
    """What is known of a take that was never rendered."""
    says = "a stem for each voice that plays no recording"
    return [Row(ALL_STEMS, STEMS, "Its stems", says)]


# --- a take ----------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Sound:
    """A sound file that a take played, or that mph made one of those from: once for all of
    its voices."""

    digest: str
    path: Path | None  # None when it isn't on this computer
    credit: Recording  # its own, or that of the file it began as,
    steps: tuple[str, ...]  # and what mph made of that
    voices: tuple[str, ...]  # those that play it,
    made_into: tuple[str, ...]  # and those whose sound mph made from it
    names: tuple[str, ...]  # in the take's bundle

    @property
    def inside(self) -> Inside:
        return Inside(self.digest, credits.in_full(self.credit, self.steps))


def sounds(files: Iterable[File], conn: sqlite3.Connection | None) -> list[Sound]:
    """Each of a take's sound files once, in the order that its voices play them."""
    found: dict[str, list[File]] = {}
    for file in files:
        found.setdefault(file.digest, []).append(file)
    return [
        Sound(
            digest,
            same[0].path,
            *credits.of(conn, same[0]),
            tuple(file.voice for file in same if not file.origin),
            tuple(file.voice for file in same if file.origin),
            tuple(file.name for file in same),
        )
        for digest, same in found.items()
    ]


@dataclass(slots=True)
class _Files:
    """The files of a take's bundle, each of which one row takes."""

    left: dict[str, Path | None]  # by their names, with where each is
    folder: Path  # where the take was rendered

    def path(self, name: str) -> Path | None:
        """Where a file or a folder of the render's is, when it is there."""
        there = self.folder / name
        return there if there.exists() else None

    def take(self, *names: str) -> tuple[str, ...]:
        """Those of some names that are there still: a file's, or a folder's with "/" at its
        end."""
        found = tuple(
            one
            for one in self.left
            for name in names
            if one == name or (name.endswith("/") and one.startswith(name))
        )
        for one in found:
            self.left.pop(one, None)
        return found


def of_a_take(
    report: Mapping[str, Any],
    found: Gathered,
    marked: Collection[str] = (),
    conn: sqlite3.Connection | None = None,
) -> list[Row]:
    """What a take's bundle can hold beside its finished file, with ``marked`` the hashes of
    the sounds that are the user's to share. What its report names is there also when it has to
    be rendered first."""
    kit: Kit = {str(entry["voice"]): entry for entry in report.get("kit", ())}
    private = sharing.private(report, marked)
    files = _Files({entry.name: entry.path for entry in found.entries}, found.folder)
    files.take(str(report.get("files", {}).get("delivery")))  # the finished file is in its place
    known = sounds(found.files, conn)
    recordings = [_recording(one, kit, files, private=one.digest not in marked) for one in known]
    stems = [_stem(voice, kit, files, _inside(voice, private, known)) for voice in kit]
    song = tuple(dict.fromkeys(one for row in stems for one in row.inside))
    made = _made(report, files, song if kit else (Inside("", UNPLACED),))
    # A stem that nobody made for this take, such as one of a voice that it hasn't got any more.
    others = [
        Row(name, STEMS, name, UNPLACED, path=path, files=(name,), inside=(Inside("", UNPLACED),))
        for name, path in files.left.items()
        if name.startswith(ALL_STEMS)
    ]
    files.take(*(row.name for row in others))
    return [*made, *_rest(files, found.project), *stems, *others, *recordings]


def _voices(names: Iterable[str], kit: Kit) -> str:
    """ "Kick, Atmosphere (rain)": what each plays, and its own name where that says more."""
    return ", ".join(_plays(name, kit) for name in names)


def _plays(voice: str, kit: Kit) -> str:
    plays = credits.plays(kit[voice]) if voice in kit else arrangement.OTHER.label
    if plays == arrangement.OTHER.label:  # nobody said what it is
        return voice
    return plays if plays.lower() == voice else f"{plays} ({voice})"


def _recording(one: Sound, kit: Kit, files: _Files, *, private: bool) -> Row:
    credit = one.credit
    if one.voices:
        says = f"plays {_voices(one.voices, kit)}"
    else:
        says = f"what mph made the sound of {_voices(one.made_into, kit)} from"
    alone = [name for voice in one.voices for name in _alone(voice)]  # what each voice plays of it
    return Row(
        one.names[0],
        RECORDINGS,
        ", ".join([credit.title, *one.steps]),
        says,
        f"by {credit.by}" if credit.by else f"from {credit.pack}" if credit.pack else "",
        credit.licence_name,
        credit.link,
        one.path,
        files.take(*one.names, *alone),
        (one.inside,) if private else (),
    )


def _alone(voice: str) -> tuple[str, str]:
    """A voice's sound alone, in the render's folder of those: a file, or a folder of one for
    each note."""
    return f"{bundle.SOUNDS}/{voice}.wav", f"{bundle.SOUNDS}/{voice}/"


def _inside(voice: str, private: Collection[str], known: Iterable[Sound]) -> tuple[Inside, ...]:
    if voice not in private:
        return ()
    return tuple(one.inside for one in known if voice in one.voices) or (Inside("", UNPLACED),)


def _stem(voice: str, kit: Kit, files: _Files, inside: tuple[Inside, ...]) -> Row:
    name, entry = f"{ALL_STEMS}{voice}.wav", kit[voice]
    if inside:
        says = f"has inside: {'; '.join(one.said for one in inside)}"
    elif "turned" in entry:
        says = f"plays {str(entry['sound']).partition(':')[0]}"
    elif played.plays_a_file(entry):
        says = "plays a sound that is yours to share"
    else:
        says = "plays one of mph's own synths"
    names = (name, *(_alone(voice) if inside and not played.plays_a_file(entry) else ()))
    title = _voices([voice], kit)
    return Row(
        name, STEMS, title, says, path=files.path(name), files=files.take(*names), inside=inside
    )


def _made(report: Mapping[str, Any], files: _Files, inside: tuple[Inside, ...]) -> list[Row]:
    """What made a take, with what is ``inside`` its Renoise song, but for its project."""
    listed = report.get("files", {})
    song, rate = str(listed.get("project") or ""), report.get("production_rate", "?")
    many = f"{len(inside)} recordings" if len(inside) > 1 else "a recording"
    has = f", which has {many} inside" if inside else ""
    synths = any(not played.plays_a_file(entry) for entry in report.get("kit", ()))
    says = {
        bundle.MASTER: f"the master before delivery: 32-bit float, {rate} Hz",
        song: f"the Renoise song{has}",
        str(listed.get("renoise_devices") or ""): "what each Renoise device was set to",
        f"{code.FOLDER}/" if listed.get("supercollider") else "": "the take as SuperCollider code",
        f"{bundle.SOUNDS}/" if synths else "": "each synth's sound alone",
        "report.json": "every check and measurement, and each sound the take used",
    }
    return [
        Row(
            name, MADE, name, what, path=files.path(name), files=files.take(name),
            inside=inside if name == song else (),
        )
        for name, what in says.items()
        if name
    ]  # fmt: skip


def _rest(files: _Files, project: Path | None) -> Iterator[Row]:
    """The take's project, and what else there is: each file that mph can't read is a row of
    its own."""
    folder, odd = f"{bundle.PROJECT}/", []
    for name, path in files.left.items():
        read = sharing.of_ones_own(path) if path is not None else sharing.reads(name)
        inside = () if read else (Inside(blake2b_file(path) if path else "", UNREAD),)
        if inside or not name.startswith(folder):
            says = f"a file of its {'project' if name.startswith(folder) else 'render'}"
            odd.append(Row(name, MADE, name, says, path=path, files=(name,), inside=inside))
    files.take(*(row.name for row in odd))
    if whole := files.take(folder):
        says = "its mph project, to render it again"
        yield Row(folder, MADE, folder, says, path=project, files=whole)
    yield from odd


# --- what the README of a release says of them -------------------------------------------------


@dataclass(frozen=True, slots=True)
class Listed:
    """A release's list, and what its user chose of it."""

    rows: Sequence[Row]
    choice: Choice = field(default_factory=Choice)

    @property
    def going(self) -> list[Row]:
        return self.choice.going(self.rows)

    @property
    def private(self) -> list[Row]:
        """What goes in on the user's word alone (REQ-REL-13)."""
        return [row for row in self.going if row.private]

    @property
    def excluded(self) -> list[Row]:
        return [row for row in self.rows if not self.choice.takes(row)]

    @property
    def has_stems(self) -> bool:
        return any(row.group == STEMS for row in self.going)

    def share(self, files: Sequence[File], conn: sqlite3.Connection | None) -> Share:
        """What of a take goes in, and what the README says of the sound files that do and of
        those that don't."""
        names = frozenset(name for row in self.going for name in row.files)
        away = [one for one in files if not one.origin and one.name not in names]
        here = [one for one in files if one.name in names]
        voices = [row for row in self.rows if row.group == STEMS]
        there = sum(self.choice.takes(row) for row in voices)
        return Share(
            names,
            sharing.passed_on,
            "\n\n".join(filter(None, (self._away(away, conn), _here(here, conn)))),
            f"{there} of its {len(voices)} voices, each alone"
            if there < len(voices)
            else bundle.EACH_VOICE,
        )

    def _away(self, files: Sequence[File], conn: sqlite3.Connection | None) -> str:
        """The recordings that a release hasn't got, and what else isn't there for them."""
        if not files:
            return ""
        says = ["These play in the track and aren't to be passed on by themselves."]
        if any(row.name == f"{code.FOLDER}/" for row in self.going):
            says.append(
                "The code reads each by the name it has here: to run it, get your own copy and"
                " put it there."
            )
        out = [row for row in self.excluded if row.private]
        hold = {
            "the stems of those voices": self.has_stems and any(r.group == STEMS for r in out),
            "the take's Renoise song": any(PurePosixPath(r.name).suffix == ".xrns" for r in out),
        }
        held = " and ".join(what for what, isnt_there in hold.items() if isnt_there)
        also = f"What has them inside isn't here either: {held}." if held else ""
        parts = ("## The recordings that aren't here", " ".join(says), _lines(files, conn), also)
        return "\n\n".join(filter(None, parts))


def _here(files: Sequence[File], conn: sqlite3.Connection | None) -> str:
    if not files:
        return ""
    said = "The maker of this track judges that these may be passed on:"
    return "\n\n".join(("## Sound files", said, _lines(files, conn)))


def _lines(files: Iterable[File], conn: sqlite3.Connection | None) -> str:
    return "\n".join(f"- `{one.name}`: {one.voice}, {credits.said(conn, one)}" for one in files)
