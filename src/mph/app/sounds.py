"""View models for the sound views (spec/components/companion-app.md, REQ-APP-02):
Sounds, the catalogue searched (REQ-UX-11); a sound's page (REQ-UX-13); Made by mph
(REQ-UX-14); and the sounds the header's search finds (REQ-APP-07). The selection
beside them is the browser's own (REQ-UX-12, REQ-APP-04): what each + adds to it
comes with the page.

Every fact comes from the functions the CLI and the query channel use
(REQ-QRY-03): hits and why they matched from ``mph.catalogue.search``, a sound from
the ``sound`` answer (``mph.query.answers``), worded as ``mph catalogue sound``
words it (``mph.query.sound_words``), its licence as a render records it
(``mph.bench.kit``) and what that allows as a release goes by it
(``mph.bench.credits``), and lineage and what mph made from
``mph.catalogue.provenance``. What is left here is choosing and wording for a page.
"""

from __future__ import annotations

import math
import re
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlencode

from mph.app import views
from mph.app.views import Badge, Crumb, Frame, Gone, Library, Paging, Playable
from mph.bench import credits, kit
from mph.catalogue import provenance, search, shares
from mph.query import answers, sound_words

SECTION = "sounds"
SOUNDS = "/sounds"
MADE = "/made"
SCAN = "mph catalogue scan"
REFRESH = "mph catalogue refresh"
FIELDS = ("q", "role", "bpm", "key", "form", "shortest", "longest", "quietest", "loudest")
MOST_ASKED = 200  # characters of one field that the address may hold
TAKES = "#takes"  # where a sound's page lists the takes that played it, far down
SHOWN_IN_SEARCH = 10  # sounds the header's search lists, before "all of them, on Sounds"
PREFIX = 8  # the fewest characters of a hash that open its sound (REQ-APP-07)
HASH_LENGTH = 64  # BLAKE2b-256, in hex
HEX = frozenset("0123456789abcdef")
FORMS = {"oneshot": "one-shot", "loop": "loop", "phrase": "phrase", "track": "track"}
TEMPOS = (1.0, 999.0)  # beats per minute a search may ask for
LENGTHS = (0.0, 24 * 60 * 60.0)  # seconds
LEVELS = (-200.0, 20.0)  # LUFS
MINUTE = 60.0
ORIGINS = {  # where a label came from (REQ-CAT-03), in words
    "folder": "its folders",
    "filename": "its file name",
    "embedded": "inside the file",
    "analysis": "analysis",
    "human": "you",
}
LABELS = {  # a label's name, in words
    "bpm": "Tempo",
    "key": "Key",
    "form": "Form",
    "role": "Role",
    "character": "Character",
    "pack": "Pack",
    "root": "Root note",
    "title": "Title",
    "artist": "Artist",
    "album": "Album",
    "genre": "Genre",
    "record_label": "Record label",
    "catalogue_number": "Catalogue number",
    "year": "Year",
    "track": "Track",
}
LICENCES = {  # a licence's short name (REQ-CAT-07), in words
    kit.OWN: "your own recording",
    "cc0": "CC0: free to use",
    "public-domain": "in the public domain",
    "cc-by": "CC BY: free to use, with credit",
    "cc-by-sa": "CC BY-SA: free to use, with credit, and shared alike",
    "cc-by-nd": "CC BY-ND: free to use unchanged, with credit",
    "cc-by-nc": "CC BY-NC: not for selling",
    "cc-by-nc-sa": "CC BY-NC-SA: not for selling, and shared alike",
    "cc-by-nc-nd": "CC BY-NC-ND: not for selling, and unchanged",
    "sampling-plus": "Sampling+",
    "commercial-pack": "a sample pack's licence",
    "varies": "each sound's own",
    "unknown": "not known",
}
REASON = re.compile(  # one of search's reasons: "bass (folder 0.5)", "124 BPM (filename)"
    rf"(?P<what>.+) \((?P<origin>{'|'.join(ORIGINS)})(?: (?P<sure>[0-9.]+))?\)"
)
KEY = re.compile(r"\b([A-G][#b]?):(major|minor)\b")  # "A:minor", as search writes a key
# What a licence allows (REQ-REL-03, REQ-MST-04).
FREE = Badge("ok", "free to share", "A track that plays it may be released")
IN_A_TRACK = Badge(
    "ok", "fine in a track", "A track that plays it may be released, but not the sound by itself"
)
NOT_RELEASED = Badge("mid", "not for a release", "Its licence doesn't allow a release")


def sound_href(digest: str) -> str:
    return f"{SOUNDS}/{digest}"


def length_words(seconds: float | None) -> str:
    """A length as the page shows it: "0.48 s", or "4:05" from a minute up."""
    if seconds is None or not math.isfinite(seconds):
        return ""
    if seconds < MINUTE:
        return f"{views.number(round(seconds, 2))} s"
    whole = round(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def _key_words(key: str) -> str:
    return key.replace(":", " ")


def _licence_words(licence: str) -> str:
    return LICENCES.get(licence, licence)


def _playable(digest: str, name: str) -> Playable:
    return Playable(f"/audio/sounds/{digest}", name, sound_href(digest), key=digest)


def _gone(origin: str) -> Gone:
    """What makes a sound again that isn't on disk now (REQ-UX-03)."""
    if origin == "source":
        said = (
            "This sample from your library isn't where the catalogue last saw it. "
            "If it moved, scan the library again:"
        )
        return Gone(views.SCAN, said, SCAN)
    if origin == "download":
        return Gone(views.REFRESH, "mph downloaded this sound. It isn't on disk now:", REFRESH)
    said = "mph made this sound. The cache was emptied and no stash keeps it, so make it again:"
    return Gone(views.REFRESH, said, REFRESH)


def _hearing(
    conn: sqlite3.Connection, data_dir: Path, digest: str, name: str
) -> tuple[Playable | None, Gone | None]:
    """How to hear a sound: its play button, or, when it isn't on disk now, what makes
    it again."""
    row = conn.execute("SELECT origin FROM asset WHERE hash = ?", (digest,)).fetchone()
    path = provenance.locate(conn, data_dir, digest)
    if path is not None and path.is_file():
        return _playable(digest, name), None
    return None, _gone(str(row[0]) if row else "source")


# --- what a sound is called -------------------------------------------------------------


def _file_name(conn: sqlite3.Connection, digest: str) -> str:
    row = conn.execute(
        "SELECT f.rel_path FROM source_file f JOIN source s ON s.id = f.source_id "
        "WHERE f.asset_hash = ? ORDER BY s.kind = 'local' DESC, f.rel_path LIMIT 1",
        (digest,),
    ).fetchone()
    return PurePosixPath(str(row[0])).name if row else ""


def name_of(conn: sqlite3.Connection, digest: str) -> str:
    """A sound as a person calls it: its file's name, or what mph did to which file:
    "The drums of The Made-Ups - Demo song.wav"."""
    made = provenance.made(conn, digest)
    file = _file_name(conn, made.began) or made.began[:12]
    if not made.steps:
        return file  # as it is spelled on disk
    named = " of ".join([*made.steps, file])
    return named[:1].upper() + named[1:]


# --- the search form (REQ-UX-11) --------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Filter:
    """One field of the search: what was asked, kept as it was typed, and why it can't
    be read, if it can't (REQ-APP-13)."""

    name: str  # its name in the address
    label: str
    value: str = ""
    error: str = ""
    hint: str = ""
    choices: tuple[tuple[str, str], ...] = ()  # a list box's values and their words
    number: bool = False

    @property
    def key(self) -> str:
        return f"find-{self.name}"

    @property
    def wide(self) -> bool:
        """The words: a box of its own, as wide as the form."""
        return self.name == "q"

    @property
    def where(self) -> str:
        """Where its value comes from, as other forms say: here, from the address."""
        return ""


def asked_of(params: Mapping[str, str]) -> dict[str, str]:
    """What an address asks of Sounds, field by field."""
    return {name: str(params.get(name, "")).strip()[:MOST_ASKED] for name in FIELDS}


def _read_number(text: str, bounds: tuple[float, float]) -> float | None:
    """A number within ``bounds``; a comma for the decimal point is fine too."""
    try:
        found = float(text.replace(",", ".") if "." not in text else text)
    except ValueError:
        return None
    low, high = bounds
    return found if math.isfinite(found) and low <= found <= high else None


@dataclass(slots=True)
class _Reading:
    """What a search asks, read field by field, and what can't be read."""

    asked: Mapping[str, str]
    wrong: dict[str, str]

    def number(self, name: str, bounds: tuple[float, float], words: str) -> float | None:
        text = self.asked[name]
        if not text:
            return None
        found = _read_number(text, bounds)
        if found is None:
            self.wrong[name] = words.format(text)
        return found

    def key(self) -> str | None:
        text = self.asked["key"]
        if not text:
            return None
        try:
            return search.parse_key_query(text)
        except search.QueryError:
            self.wrong["key"] = f"“{text}” isn't a key."
            return None

    def form(self) -> str | None:
        text = self.asked["form"]
        if text and text not in FORMS:
            self.wrong["form"] = f"“{text}” isn't a form. Choose one from the list."
        return text or None

    def order(self, low: float | None, high: float | None, name: str, words: str) -> None:
        if low is not None and high is not None and high < low:
            self.wrong[name] = words


def _query(asked: Mapping[str, str]) -> tuple[search.Query, dict[str, str]]:
    read = _Reading(asked, {})
    seconds = "“{}” isn't a length. Type seconds, such as 0.5."
    level = "“{}” isn't a loudness. Type LUFS, such as -14."
    shortest = read.number("shortest", LENGTHS, seconds)
    longest = read.number("longest", LENGTHS, seconds)
    quietest = read.number("quietest", LEVELS, level)
    loudest = read.number("loudest", LEVELS, level)
    read.order(shortest, longest, "longest", "This is shorter than the shortest.")
    read.order(quietest, loudest, "loudest", "This is quieter than the quietest.")
    query = search.Query(
        roles=(asked["role"],) if asked["role"] else (),
        bpm=read.number("bpm", TEMPOS, "“{}” isn't a tempo. Type beats per minute, such as 124."),
        key=read.key(),
        form=read.form(),
        min_lufs=quietest,
        max_lufs=loudest,
        min_seconds=shortest,
        max_seconds=longest,
        text=tuple(asked["q"].split()),
        limit=views.PAGE_SIZE,
    )
    return query, read.wrong


def _choices(known: Sequence[tuple[str, str]], asked: str) -> tuple[tuple[str, str], ...]:
    """A list box's choices, with what the address asked for among them, if it isn't."""
    values = {value for value, _ in known}
    return (*known, *([(asked, asked)] if asked and asked not in values else []))


def _filters(
    asked: Mapping[str, str], wrong: Mapping[str, str], roles: Sequence[str]
) -> tuple[Filter, ...]:
    def one(name: str, label: str, **more: Any) -> Filter:
        return Filter(name, label, asked[name], wrong.get(name, ""), **more)

    every_role = [("", "Any role"), *((r, r.replace("_", " ")) for r in roles)]
    forms = [("", "Any form"), *((name, words.capitalize()) for name, words in FORMS.items())]
    return (
        one("q", "Words", hint="In its name, its folders or its labels"),
        one("role", "Role", choices=_choices(every_role, asked["role"])),
        one("bpm", "Tempo (BPM)", hint="Half and double time match too", number=True),
        one("key", "Key", hint="Such as Am, F# or Ab minor"),
        one("form", "Form", choices=_choices(forms, asked["form"])),
        one("shortest", "Shortest (seconds)", number=True),
        one("longest", "Longest (seconds)", number=True),
        one("quietest", "Quietest (LUFS)", number=True),
        one("loudest", "Loudest (LUFS)", number=True),
    )


def _roles(conn: sqlite3.Connection) -> list[str]:
    return [
        str(row[0])
        for row in conn.execute("SELECT DISTINCT value FROM tag WHERE name = 'role' ORDER BY 1")
    ]


# --- a hit (REQ-UX-11) ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SoundHit:
    """One sound in a list: what it is, why it is there, and how to hear it."""

    digest: str
    name: str
    href: str
    folder: str  # where it is: "Demo Loops / Drums", or where it was fetched from
    labels: tuple[str, ...]  # "drums", "124 BPM", "loop", "1.94 s", "-15.8 LUFS"
    why: str  # what matched: "drums (filename 0.6), 124 BPM (filename)"
    licence: str  # in words
    play: Playable | None  # None when it isn't on disk now
    gone: Gone | None = None


def _folder(conn: sqlite3.Connection, path: str, digest: str) -> str:
    fetched = conn.execute(
        "SELECT source_id FROM download WHERE asset_hash = ? LIMIT 1", (digest,)
    ).fetchone()
    if fetched:
        return f"Fetched from {fetched[0]}"
    return " / ".join(PurePosixPath(path).parent.parts)


def _labels(hit: search.Hit) -> tuple[str, ...]:
    facts = hit.facts
    found = [
        facts.get("role", "").replace("_", " "),
        f"{facts['bpm']} BPM" if facts.get("bpm") else "",
        _key_words(facts.get("key", "")),
        FORMS.get(facts.get("form", ""), facts.get("form", "")),
        length_words(hit.duration_s),
        f"{views.number(round(hit.lufs, 1))} LUFS" if hit.lufs is not None else "",
    ]
    return tuple(label for label in found if label)


def reason_words(reason: str) -> str:
    """One of search's reasons (REQ-CAT-05) in words: "bass (folder 0.5)" is "bass, from
    its folders, 50% sure"."""
    said = KEY.sub(r"\1 \2", reason)
    found = REASON.fullmatch(said)
    if found is None:
        return said
    sure = f", {round(100 * float(found['sure']))}% sure" if found["sure"] else ""
    return f"{found['what']}, from {ORIGINS[found['origin']]}{sure}"


def _words_found(conn: sqlite3.Connection, digest: str, terms: Sequence[str]) -> list[str]:
    """Where a search's words are in a sound: words filter, so they add nothing to its
    score's reasons (REQ-CAT-05), but they are why it is in the list."""
    paths = [
        PurePosixPath(str(row[0]))
        for row in conn.execute("SELECT rel_path FROM source_file WHERE asset_hash = ?", (digest,))
    ]
    labels = [
        str(row[0]) for row in conn.execute("SELECT value FROM tag WHERE asset_hash = ?", (digest,))
    ]
    places = {
        "its name": [path.name for path in paths],
        "its folders": [str(path.parent) for path in paths],
        "its labels": labels,
        "its path": [str(path) for path in paths],  # a phrase from a folder into the name
    }
    said = {place: "".join(map(search.words, texts)) for place, texts in places.items()}
    found: dict[str, list[str]] = {}  # the words found in each place, in the order asked
    for term in terms:
        wanted = search.phrase(term)
        where = next((place for place, text in said.items() if f" {wanted} " in text), "")
        if wanted and where:
            found.setdefault(where, []).append(f"“{term}”")
    return [f"{views.listed(words)} in {where}" for where, words in found.items()]


def _hit(
    conn: sqlite3.Connection, data_dir: Path, hit: search.Hit, terms: Sequence[str] = ()
) -> SoundHit:
    name = PurePosixPath(hit.path).name
    return SoundHit(
        hit.digest,
        name,
        sound_href(hit.digest),
        _folder(conn, hit.path, hit.digest),
        _labels(hit),
        "; ".join([*map(reason_words, hit.reasons), *_words_found(conn, hit.digest, terms)]),
        _licence_words(hit.licence),
        *_hearing(conn, data_dir, hit.digest, name),
    )


# --- Sounds (REQ-UX-11) -----------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class SoundsView:
    frame: Frame
    filters: tuple[Filter, ...]
    hits: tuple[SoundHit, ...]
    matched: int  # every hit, on every page
    asked: bool  # whether anything was asked: else every sound, by its folder and name
    searched: bool  # False when a field can't be read, and nothing was searched
    catalogued: bool  # False before the first scan
    paging: Paging | None
    count: str  # "3 sounds match."
    wrong: tuple[Crumb, ...] = ()  # the fields that can't be read, each a link to it
    note: str = ""  # what a loudness filter left out
    scan: str = SCAN

    @property
    def status(self) -> str:
        """What the status area says: what a search found, or why it didn't search."""
        if self.wrong:
            return f"Not searched: check {views.listed([field.label for field in self.wrong])}."
        return self.count if self.asked else ""


def address_of(asked: Mapping[str, str], page: int = 1) -> str:
    """Where Sounds shows a search: only the fields asked, and the page if not the first."""
    kept = {name: value for name, value in asked.items() if value}
    return views.with_page(f"{SOUNDS}?{urlencode(kept)}" if kept else SOUNDS, page)


def _matched_words(matched: int, asked: bool) -> str:
    if not asked:
        return f"{_count(matched, 'sound')} in the catalogue."
    if not matched:
        return "No sound matches."
    return f"{_count(matched, 'sound')} {'matches' if matched == 1 else 'match'}."


def _count(n: int, thing: str) -> str:
    return f"{n:,} {thing}{'' if n == 1 else 's'}"


def sounds_view(lib: Library, params: Mapping[str, str], page: int = 1) -> SoundsView:
    """The catalogue searched by words and filters, best first, or with nothing asked
    every sound by its folder and name; a filter that can't be read searches nothing."""
    asked = asked_of(params)
    query, wrong = _query(asked)
    frame = Frame("Sounds", SECTION)
    with lib.connect() as conn:
        filters = _filters(asked, wrong, _roles(conn))
        catalogued = conn.execute("SELECT 1 FROM source_file LIMIT 1").fetchone() is not None
        if wrong:
            fields = tuple(Crumb(f.label, f"#{f.key}") for f in filters if f.error)
            return SoundsView(frame, filters, (), 0, True, False, catalogued, None, "", fields)
        start = replace(query, offset=(page - 1) * views.PAGE_SIZE)
        found = search.search(conn, start)
        page, paging = views.paging(found.matched, page, lambda n: address_of(asked, n))
        if start.offset != (page - 1) * views.PAGE_SIZE:  # asked for a page past the last
            found = search.search(conn, replace(query, offset=(page - 1) * views.PAGE_SIZE))
        hits = tuple(_hit(conn, lib.data_dir, hit, query.text) for hit in found.hits)
    any_asked = any(asked.values())
    note = ""
    if found.unanalysed_skipped:
        skipped = found.unanalysed_skipped
        isnt, them = ("isn't", "it") if skipped == 1 else ("aren't", "them")
        note = (
            f"{_count(skipped, 'sound')} {isnt} analysed yet, so a loudness filter leaves "
            f"{them} out: `mph catalogue analyse` measures {them}."
        )
    count = _matched_words(found.matched, any_asked) if catalogued else ""
    return SoundsView(
        frame, filters, hits, found.matched, any_asked, True, catalogued, paging, count, note=note
    )


# --- the header's search (REQ-APP-07) ---------------------------------------------------


def _by_prefix(conn: sqlite3.Connection, words: str) -> str:
    """The one sound whose hash begins with ``words``, or ""."""
    prefix = words.lower()
    if not PREFIX <= len(prefix) <= HASH_LENGTH or not set(prefix) <= HEX:
        return ""
    rows = conn.execute(
        "SELECT hash FROM asset WHERE hash >= ? AND hash < ? LIMIT 2", (prefix, prefix + "g")
    ).fetchall()
    return str(rows[0][0]) if len(rows) == 1 else ""


def search_view(lib: Library, query: str, page: int = 1) -> views.SearchView:
    """What the header's search finds: projects and benchmarks (``views.search_view``),
    and on its first page the best sounds for its words, with the way to all of them on
    Sounds. The first 8 or more characters of a sound's hash open its page."""
    words = query.strip()
    with lib.connect() as conn:
        if digest := _by_prefix(conn, words):
            return views.SearchView(Frame(f"Search: {words}"), words, exact=sound_href(digest))
    found = views.search_view(lib, query, page)
    if found.exact or not words or page > 1:
        return found
    with lib.connect() as conn:
        result = search.search(conn, search.Query(text=tuple(words.split()), limit=SHOWN_IN_SEARCH))
        hits = tuple(
            _search_hit(_hit(conn, lib.data_dir, hit, words.split())) for hit in result.hits
        )
    if not hits:
        return found
    more = None
    if result.matched > len(hits):
        everything = address_of({**dict.fromkeys(FIELDS, ""), "q": words})
        more = Crumb(f"All {_count(result.matched, 'sound')} that match, on Sounds", everything)
    return replace(
        found,
        hits=(*found.hits, *hits),
        groups=(*found.groups, ("Sound", hits)),
        more_sounds=more,
    )


def _search_hit(hit: SoundHit) -> views.Hit:
    gone = "" if hit.play else "not on disk now"
    detail = " · ".join(part for part in (hit.folder, ", ".join(hit.labels), gone) if part)
    return views.Hit("Sound", hit.name, hit.href, detail, hit.play)


# --- a sound's page (REQ-UX-13) ---------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Licence:
    """A sound's licence, as a render records it, and where a download says it is from."""

    short: str
    words: str
    badge: Badge  # what it allows
    made_from: Crumb | None = None  # for one that mph made: the sound whose licence it has
    title: str = ""  # a download's own name for it
    creator: str = ""
    page: str = ""  # where it was fetched from
    terms: str = ""  # the licence's own page
    fetched: str = ""
    fetched_iso: str = ""


@dataclass(frozen=True, slots=True)
class Mark:
    """Whether a sound that was edited in mph is the user's to share (REQ-CAT-13)."""

    address: str  # where its button is sent
    since: str = ""  # when they agreed to the terms, if they have
    terms: str = shares.TERMS


@dataclass(frozen=True, slots=True)
class FileRow:
    source: str
    path: str
    full_path: str
    licence: str  # its source's, in words
    there: bool  # on disk now


@dataclass(frozen=True, slots=True)
class LabelRow:
    name: str
    value: str
    origin: str
    sure: str  # how sure, "60%"


@dataclass(frozen=True, slots=True)
class Measure:
    name: str
    value: str


@dataclass(frozen=True, slots=True)
class Inside:
    """What the file says about itself (REQ-CAT-12)."""

    said: str = ""  # when there is nothing to list: why
    tags: tuple[tuple[str, str], ...] = ()
    chunks: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Step:
    """One step of a sound's lineage, back to the file it began with (REQ-CAT-06)."""

    digest: str
    name: str
    recipe: str  # "stems(model=htdemucs_ft, part=drums)"; "" for a file as it was found
    href: str
    play: Playable | None
    gone: Gone | None
    here: bool  # the sound the page is for
    inputs: tuple[Step, ...] = ()

    @property
    def key(self) -> str:
        return self.digest[:12]


@dataclass(frozen=True, slots=True)
class MadeRow:
    """A sound mph made (REQ-UX-14)."""

    digest: str
    name: str
    recipe: str
    href: str
    made_from: tuple[Crumb, ...]
    length: str
    when: str
    when_iso: str
    stashes: str  # the stashes keeping it, "" when none does
    play: Playable | None
    gone: Gone | None

    @property
    def key(self) -> str:
        return self.digest[:12]


@dataclass(frozen=True, slots=True)
class TakeUse:
    """A take whose renders played the sound."""

    label: str  # "BM-DEMO-01 renoise"
    href: str
    voices: str  # "kick", "kick and clap"
    renders: str  # "3 renders"
    when: str  # the newest
    when_iso: str


@dataclass(frozen=True, slots=True)
class SoundView:
    frame: Frame
    digest: str
    name: str
    described: str  # "source, wav, 22050 Hz, 16-bit, 1 ch, 0.3 s"
    play: Playable | None
    gone: Gone | None
    licence: Licence
    mark: Mark | None  # None for a sound as it was found, which can't have one
    files: tuple[FileRow, ...]
    labels: tuple[LabelRow, ...]
    measures: tuple[Measure, ...]
    measured: str  # when it was analysed, or why it wasn't
    inside: Inside
    lineage: Step | None  # for a sound mph made
    made_from_it: tuple[MadeRow, ...]
    made_cut: str  # "The newest 50 of 120", or "" when they are all there
    stashes: tuple[str, ...]
    takes: tuple[TakeUse, ...]
    used: str  # "3 renders of 2 takes played it."
    paging: Paging | None

    @property
    def short(self) -> str:
        return self.digest[:12]

    @property
    def kept(self) -> str:
        """The stashes that keep it, in words."""
        return views.listed(self.stashes)


def full_hash(lib: Library, prefix: str) -> str:
    """The sound a hash, or the first 8 or more characters of one, names, or ""."""
    with lib.connect() as conn:
        return _by_prefix(conn, prefix)


def sound_view(lib: Library, digest: str, page: int = 1) -> SoundView | None:
    """Everything mph knows about the sound with this full hash, laid out from the
    ``sound`` answer (REQ-CAT-09); None for one the catalogue doesn't know."""
    with lib.connect() as conn:
        if conn.execute("SELECT 1 FROM asset WHERE hash = ?", (digest,)).fetchone() is None:
            return None
        used = answers.renders_using(lib.renders, digest)
        answer = answers.sound_answer(conn, lib.data_dir, digest, used)
        name = name_of(conn, digest)
        licence = _licence(conn, lib, digest)
        lineage = _lineage(conn, lib, digest) if answer["made_from"] else None
        newest, made_cut = views.newest(provenance.made_from_it(conn, digest))
        made = tuple(_made_row(conn, lib, one) for one in newest)
    takes = _takes(used, lib)
    page, paging = views.paging(
        len(takes), page, lambda n: views.with_page(sound_href(digest), n) + TAKES
    )
    start = (page - 1) * views.PAGE_SIZE
    there = bool(answer["on_disk"]["present"])
    crumbs = (Crumb("Sounds", SOUNDS), *((Crumb("Made by mph", MADE),) if lineage else ()))
    return SoundView(
        Frame(name, SECTION, crumbs),
        digest,
        name,
        sound_words.described(answer),
        _playable(digest, name) if there else None,
        None if there else _gone(str(answer["origin"])),
        licence,
        _mark(answer, lib, page) if lineage else None,
        _files(answer),
        _label_rows(answer["tags"]),
        _measures(answer["analysis"]),
        _measured(answer["analysis"], lib),
        _inside(answer),
        lineage,
        made,
        made_cut,
        tuple(answer["stashes"]),
        takes[start : start + views.PAGE_SIZE],
        _used(len({(r["benchmark"], r["score_hash"]) for r in used}), len(takes)),
        paging,
    )


def _allows(licence: str) -> Badge:
    """What a licence allows: a sample pack's lets a track play its sounds, and not the
    sounds go out by themselves."""
    if kit.clear(licence):
        return FREE
    return IN_A_TRACK if licence in credits.MAY_BE_RELEASED else NOT_RELEASED


def _licence(conn: sqlite3.Connection, lib: Library, digest: str) -> Licence:
    short, whose = kit.licensed(conn, digest)
    found = Licence(short, _licence_words(short), _allows(short))
    if whose != digest:
        found = replace(found, made_from=Crumb(name_of(conn, whose), sound_href(whose)))
    fetched = answers.download(conn, whose)
    if fetched is None:
        return found
    return replace(
        found,
        title=str(fetched["title"] or ""),
        creator=str(fetched["creator"] or ""),
        page=str(fetched["page_url"] or ""),
        terms=str(fetched["licence_url"] or ""),
        fetched=views.when(str(fetched["fetched_at"]), lib.tz),
        fetched_iso=str(fetched["fetched_at"]),
    )


def _mark(answer: Mapping[str, Any], lib: Library, page: int) -> Mark:
    since = answer["share"]["agreed_at"] if answer["share"] else ""
    address = views.with_page(f"{sound_href(str(answer['hash']))}/share", page)
    return Mark(address, views.when(since, lib.tz) if since else "")


def mark(lib: Library, digest: str, *, mine: bool) -> str:
    """Marks a sound that the user edited as theirs to share, once they have agreed to the
    terms that stand above the button, or takes the mark back (REQ-CAT-13); what became of
    it, in words. Raises ``ProvenanceError`` for a sound as it was found."""
    with lib.connect() as conn:
        if mine:
            shares.agree(conn, digest)
        else:
            shares.take_back(conn, digest)
        name = name_of(conn, digest)
    return f"{'Yours to share' if mine else 'Not yours to share any more'}: {name}."


def _files(answer: Mapping[str, Any]) -> tuple[FileRow, ...]:
    return tuple(
        FileRow(
            str(f["source"]),
            str(f["path"]),
            str(f["full_path"]),
            _licence_words(str(f["source_licence"])),
            Path(str(f["full_path"])).is_file(),
        )
        for f in answer["files"]
    )


def _label_value(name: str, value: str) -> str:
    if name == "key":
        return _key_words(value)
    if name == "form":
        return FORMS.get(value, value)
    if name == "bpm":
        return f"{value} BPM"
    return value.replace("_", " ") if name == "role" else value


def _label_rows(tags: Sequence[Mapping[str, Any]]) -> tuple[LabelRow, ...]:
    return tuple(
        LabelRow(
            LABELS.get(str(t["name"]), str(t["name"]).replace("_", " ").capitalize()),
            _label_value(str(t["name"]), str(t["value"])),
            ORIGINS.get(str(t["origin"]), str(t["origin"])),
            f"{round(100 * float(t['confidence']))}%",
        )
        for t in tags
    )


def _measure_words(features: Mapping[str, Any]) -> tuple[Measure, ...]:
    """What analysis measured (REQ-CAT-04), each in words."""
    found: list[Measure] = []

    def add(label: str, name: str, words: Callable[[float | str], str]) -> None:
        value = features.get(name)
        if isinstance(value, int | float | str) and not isinstance(value, bool) and value != "":
            found.append(Measure(label, words(value)))

    def share(value: float | str) -> str:
        return f"{round(100 * float(value))}%"

    def level(unit: str, digits: int) -> Callable[[float | str], str]:
        return lambda value: f"{views.number(round(float(value), digits))} {unit}"

    sure = features.get("bpm_confidence")
    tempo = f" ({share(sure)} sure)" if isinstance(sure, int | float) and sure else ""
    add("Length", "duration_s", lambda value: length_words(float(value)))
    add("Form", "form", lambda value: FORMS.get(str(value), str(value)))
    add("Tempo", "bpm", lambda value: f"{float(value):g} BPM{tempo}")
    add("Key", "key", lambda value: _key_words(str(value)))
    add("Loudness", "lufs", level("LUFS", 1))
    add("Peak", "peak_dbfs", level("dBFS", 2))
    add("Average level", "rms_dbfs", level("dBFS", 1))
    add("Hits found", "onsets", lambda value: str(int(float(value))))
    add("Brightness", "centroid_hz", lambda value: f"{round(float(value)):,} Hz")
    add("Energy below 150 Hz", "low_ratio", share)
    add("Percussive", "percussive_ratio", share)
    add("First beat at", "beat_s", level("s", 3))
    add("Beats off the grid by", "drift_ms", level("ms", 1))
    return tuple(found)


def _measures(analysis: Sequence[Mapping[str, Any]]) -> tuple[Measure, ...]:
    newest = next((a for a in analysis if not a["error"]), None)
    if newest is None:
        return ()
    return _measure_words(newest["features"])


def _measured(analysis: Sequence[Mapping[str, Any]], lib: Library) -> str:
    newest = next((a for a in analysis if not a["error"]), None)
    if newest is not None:
        return f"Analysed {views.when(str(newest['analysed_at']), lib.tz)}."
    if analysis:
        return f"Analysis couldn't read it: {analysis[0]['error']}"
    return "Not analysed yet. `mph catalogue analyse` measures its tempo, key and loudness."


def _inside(answer: Mapping[str, Any]) -> Inside:
    found = answer["embedded"]
    if found is None:
        if answer["origin"] == "derivative":
            return Inside("mph writes nothing inside the sounds it makes.")
        return Inside("Not read yet: `mph catalogue scan` reads what the file says about itself.")
    if found.get("error"):
        return Inside(f"It couldn't be read: {found['error']}")
    tags = tuple(
        (LABELS.get(name, name.replace("_", " ").capitalize()), sound_words.value(value))
        for name, value in sorted(found.get("tags", {}).items())
    )
    chunks = tuple(sound_words.chunk_lines(found))
    return Inside(
        "" if tags or chunks else "Nothing: the file says nothing about itself.", tags, chunks
    )


def _lineage(conn: sqlite3.Connection, lib: Library, digest: str) -> Step:
    def step(node: provenance.Node) -> Step:
        name = name_of(conn, node.digest)
        return Step(
            node.digest,
            name,
            node.label if node.kind == "derivative" else "",
            sound_href(node.digest),
            *_hearing(conn, lib.data_dir, node.digest, name),
            node.digest == digest,
            tuple(step(parent) for parent in node.inputs),
        )

    return step(provenance.lineage_tree(conn, digest))


def _made_row(conn: sqlite3.Connection, lib: Library, made: provenance.Derivative) -> MadeRow:
    name = name_of(conn, made.digest)
    return MadeRow(
        made.digest,
        name,
        made.recipe,
        sound_href(made.digest),
        tuple(Crumb(name_of(conn, one), sound_href(one)) for one in made.inputs),
        length_words(made.duration_s),
        views.when(made.created_at, lib.tz),
        made.created_at,
        views.listed(made.stashes),
        *_hearing(conn, lib.data_dir, made.digest, name),
    )


def _takes(used: Sequence[Mapping[str, Any]], lib: Library) -> tuple[TakeUse, ...]:
    """A row for each take whose renders played the sound, the newest first."""
    takes: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for render in used:  # newest first
        takes.setdefault((str(render["benchmark"]), str(render["take"])), []).append(render)
    rows = []
    for (benchmark_id, take), renders in takes.items():
        voices = sorted({str(r["voice"]) for r in renders if r["voice"]})
        made = {str(r["score_hash"]) for r in renders}
        rows.append(
            TakeUse(
                f"{benchmark_id} {take}",
                views.benchmark_href(benchmark_id, take),
                views.listed(voices),
                _count(len(made), "render"),
                views.when(str(renders[0]["rendered_at"]), lib.tz),
                str(renders[0]["rendered_at"]),
            )
        )
    return tuple(rows)


def _used(renders: int, takes: int) -> str:
    if not renders:
        return "No render has played it yet."
    return f"{_count(renders, 'render')} of {_count(takes, 'take')} played it."


# --- Made by mph (REQ-UX-14) ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class MadeView:
    frame: Frame
    made: tuple[MadeRow, ...]
    count: int
    paging: Paging | None
    derive: str = "mph catalogue derive"

    @property
    def said(self) -> str:
        """ "mph made 6 sounds." """
        return f"mph made {_count(self.count, 'sound')}."


def made_view(lib: Library, page: int = 1) -> MadeView:
    """Everything mph made, the newest first (REQ-CAT-06)."""
    with lib.connect() as conn:
        every = provenance.derivatives(conn)
        page, paging = views.paging(len(every), page, lambda n: views.with_page(MADE, n))
        start = (page - 1) * views.PAGE_SIZE
        rows = tuple(_made_row(conn, lib, one) for one in every[start : start + views.PAGE_SIZE])
    return MadeView(
        Frame("Made by mph", SECTION, (Crumb("Sounds", SOUNDS),)), rows, len(every), paging
    )
