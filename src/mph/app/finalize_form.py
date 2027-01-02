"""What the Finalize form's buttons do (spec/components/companion-app.md, REQ-UX-18).

Every button of the form saves all of it first (REQ-REL-05), so nothing that was typed is
lost, and then does its own: draws covers, opens a window to choose a folder in, goes back
to mph's text, or starts the release. That holds something private only when the user says
that they may pass it on, for this release alone (REQ-REL-13). Drawing and releasing are
``mph cover``'s and ``mph deliver``'s work, run beside the app (``mph.app.jobs``).
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Literal

from mph import jpeg, release
from mph.app import finalize, finalize_contents, finder, views
from mph.app.desk import Desk
from mph.app.finalize import COVERS, DRAWN, NONE, OFFER, RELEASE, Known, Went
from mph.app.finalize_contents import OWN, RENDER, Line
from mph.app.jobs import About, Step
from mph.bench import bandcamp, bundle, contents, covers, delivery, releases
from mph.bench.contents import Listed
from mph.bench.releases import Release
from mph.bench.score import Score

SUFFIX = 5  # letters of a picture's own kind that are worth keeping
CHOICES: Mapping[str, tuple[Literal["folder", "file"], str]] = {
    "to": ("folder", "Choose the folder to save the release in"),
    "own": ("file", "Choose your finished file"),
    "project_file": ("file", "Choose the song or the code it came from"),
}


@dataclass(frozen=True, slots=True)
class Picture:
    """One that the user gave."""

    name: str
    data: bytes


@dataclass(frozen=True, slots=True)
class Sent:
    """The form as a browser sends it."""

    fields: Mapping[str, str]
    picture: Picture | None = None


def act(desk: Desk, track: Score, variant: str, sent: Sent) -> Went:
    """Does what the button that was pressed says. Raises ``releases.ReleaseError`` when
    what was typed before can't be read."""
    do, _, what = sent.fields.get("do", "save").partition(":")
    if do == "show":
        return _show(desk, track, what)
    if do == "offer":
        return _offer(desk, track, variant)
    found = finalize.known(desk, track, variant)
    if errors := _wrong(sent.fields):
        return _not_saved(errors, sent)
    try:
        typed = _typed(desk, found, sent, back=do == "mine")
    except jpeg.CoverError as exc:
        return _not_saved({"picture": str(exc)}, sent)
    releases.save(desk.cfg.data_dir, track.id, typed)
    return _then(desk, replace(found, typed=typed), sent, do, what)


def _then(desk: Desk, found: Known, sent: Sent, do: str, what: str) -> Went:
    """What a button does once the form is saved."""
    match do:
        case "covers":
            return _draw(desk, found, what)
        case "choose" if what in CHOICES:
            return _choose(desk, found, what)
        case "finalize":
            return _start(desk, found, sent)
        case "mine":
            return Went("The text is mph's own again.")
        case _:
            return Went("Saved.")


def _not_saved(errors: Mapping[str, str], sent: Sent) -> Went:
    return Went(f"Not saved: {next(iter(errors.values()))}", errors, sent.fields)


def _wrong(fields: Mapping[str, str]) -> dict[str, str]:
    """What can't be saved, by its field."""
    found = {}
    for name in (name for name in finalize.FIELDS if name in fields):
        if problem := release.wrong(name, release.read(name, _plain(fields[name]))):
            found[name] = f"{finalize.label(name)} {problem}"
    if "title" in fields and not _plain(fields["title"]):
        found["title"] = "A track needs a title"
    return found


# --- what is kept of it (REQ-REL-05) ---------------------------------------------------------


def _plain(text: str) -> str:
    """As it is kept: a browser ends the lines of a longer text its own way."""
    return text.replace("\r\n", "\n").strip()


def _typed(desk: Desk, found: Known, sent: Sent, *, back: bool) -> Release:
    """The release as the form has it. A field that says what the page showed is left as
    it was, whatever has changed in the track since; ``back`` goes back to mph's text."""
    fields, shown = sent.fields, _shown(sent.fields)
    touched = {
        name: _plain(fields[name])
        for name in finalize.FIELDS
        if name in fields
        and (name in found.started or _plain(fields[name]) != _plain(shown.get(name, "")))
    }
    said = {name: value for name, value in found.typed.said.items() if name not in touched}
    said |= releases.differing(touched, found.own, found.started)
    text, changed = found.typed.text, _plain(fields.get("text", shown.get("text", "")))
    if back:
        text = ""
        said.pop(release.ABOUT, None)
    elif changed != _plain(shown.get("text", "")):
        text, said = _text(desk, found, changed, said)
    mine = _version(fields) == OWN
    own = fields.get("own", "").strip() if mine else ""
    goes = finalize_contents.chosen(
        finalize.lines(desk, found), finalize_contents.choice(found.typed), _version(fields), fields
    )
    typed = replace(
        found.typed,
        said=said,
        text=text,
        to=fields.get("to", found.typed.to).strip(),
        with_stems=goes.stems,
        put_in=tuple(goes.put_in),
        left_out=tuple(goes.left_out),
        own=own,
        project_file=fields.get("project_file", "").strip() if mine else "",
        offer="offer" in fields,
        begun={"version": OWN} if mine and not own else {},
    )
    return _with_cover(desk, replace(found, typed=typed), sent)


def _version(fields: Mapping[str, str]) -> str:
    return OWN if fields.get("version") == OWN else RENDER


def _shown(fields: Mapping[str, str]) -> Mapping[str, str]:
    """What the fields said when the page was made, which it sends back."""
    try:
        found = json.loads(fields.get("shown", ""))
    except ValueError:
        return {}
    return {str(k): str(v) for k, v in found.items()} if isinstance(found, dict) else {}


def _text(
    desk: Desk, found: Known, changed: str, said: Mapping[str, Any]
) -> tuple[str, dict[str, Any]]:
    """The text as the user left it, or only what it now says the track is about."""
    mphs, _ = finalize.words(desk, found)
    about = finalize.said(desk, found).get(release.ABOUT)
    text, start = bandcamp.changed(changed, mphs, about.value if about else "")
    rest = {name: value for name, value in said.items() if name != release.ABOUT}
    return text, rest | releases.differing({release.ABOUT: start}, found.own, {})


def _with_cover(desk: Desk, found: Known, sent: Sent) -> Release:
    """The release with the artwork that the form says it has (REQ-REL-06)."""
    comes_from, typed = sent.fields.get("cover_from", ""), found.typed
    picked = sent.fields.get("cover", "")
    if comes_from == DRAWN and picked.isdecimal():
        return covers.chosen(desk.cfg, typed, int(picked))
    said = {name: value for name, value in typed.said.items() if name != release.ARTWORK}
    if comes_from == OWN:
        if sent.picture is not None:
            _keep(desk, found.id, sent.picture)
        if (releases.folder(desk.cfg.data_dir, found.id) / covers.GIVEN).is_file():
            said[release.ARTWORK] = covers.GIVEN
    elif comes_from == NONE:
        said[release.ARTWORK] = ""
    begun = dict(typed.begun)
    if comes_from in (DRAWN, OWN) and release.ARTWORK not in said:
        begun["cover_from"] = comes_from
    return replace(typed, said=said, drawn=None, begun=begun)


def _keep(desk: Desk, benchmark_id: str, picture: Picture) -> None:
    kind = Path(picture.name).suffix
    kind = kind if kind[1:].isalnum() and len(kind) <= SUFFIX else ""
    with tempfile.TemporaryDirectory(prefix="mph-") as work:
        file = Path(work) / f"your picture{kind}"
        file.write_bytes(picture.data)
        covers.given(desk.cfg, desk.runner, benchmark_id, file)


# --- what each button does then --------------------------------------------------------------


def about(kind: str, title: str, benchmark_id: str, variant: str) -> About:
    """What each kind of Finalize's work is, for the header and the Inbox (REQ-APP-26)."""
    here = views.finalize_href(benchmark_id, variant)
    match kind:
        case finalize.COVERS:
            return About(
                f"Drawing covers for {title}",
                f"The covers for {title} are drawn",
                f"Couldn't draw covers for {title}",
                f"{here}#finalize-cover",
            )
        case finalize.OFFER:
            return About(
                f"Offering the cover of {title} to Setart",
                f"The cover of {title} is offered to Setart",
                f"Couldn't offer the cover of {title}",
                here,
            )
        case _:
            return About(
                f"Finalizing {title}", f"{title} is finalized", f"Couldn't finalize {title}", here
            )


def _title(desk: Desk, found: Known) -> str:
    title = finalize.said(desk, found).get("title")
    return title.value if title and title.value else found.id


def _draw(desk: Desk, found: Known, first: str) -> Went:
    number = first if first.isdecimal() else "0"
    step = Step(("cover", found.id, f"--from={number}"), "Drawing covers")
    said = about(COVERS, _title(desk, found), found.id, found.variant)
    if desk.jobs.start((COVERS, found.id), [step], said):
        return Went("Drawing six covers.", started=COVERS)
    return Went("It is drawing covers already.")


def _choose(desk: Desk, found: Known, what: str) -> Went:
    kind, question = CHOICES[what]
    before = desk.path(getattr(found.typed, what))
    try:
        chosen = finder.choose(desk.slow, kind, question, before or desk.tilde)
    except finder.FinderError as exc:
        return Went(str(exc), {what: str(exc)})
    if chosen is None:
        return Went("Nothing was chosen.")
    now: dict[str, Any] = {what: desk.written(chosen)}
    releases.save(desk.cfg.data_dir, found.id, replace(found.typed, **now))
    return Went(f"Chose {chosen.name}.")


def _start(desk: Desk, found: Known, sent: Sent) -> Went:
    """Starts the release, when nothing in the form keeps it from being made."""
    typed, fields, held = found.typed, sent.fields, finalize.lines(desk, found)
    listed = _listed(desk, found, held, _version(fields))
    said = fields.get("allowed", "")
    unsaid = _not_said(listed, said, finalize_contents.word(held))
    errors = {**_no_cover(desk, found, fields), **_no_files(desk, found, fields), **unsaid}
    if errors:
        first = next(iter(errors.values()))
        return Went(f"Saved, but not finalized: {first}", errors, allowed="" if unsaid else said)
    asked = delivery.Asked(
        found.id,
        found.variant,
        desk.path(typed.to) or desk.tilde,
        zipped=True,
        choice=listed.choice,
        agreed=contents.word(listed.private),
        own=desk.path(typed.own),
        project_file=desk.path(typed.project_file),
    )
    steps = [Step(delivery.words(asked), "Making the release", fine=(0, delivery.UNSAFE))]
    if typed.offer and covers.is_drawn(typed):
        steps.append(_offering(found.id))
    title = _title(desk, found)
    if desk.jobs.start((RELEASE, found.id), steps, about(RELEASE, title, found.id, found.variant)):
        return Went(f"Finalizing {title}.", started=RELEASE)
    return Went("It is being finalized already.")


def _listed(desk: Desk, found: Known, held: Sequence[Line], version: str) -> Listed:
    """The list of the version that goes out, and what is chosen of it: only what that
    version can hold, by names that `mph deliver` knows."""
    image = finalize.said(desk, found).get(release.ARTWORK)
    rows = [
        row
        for row in finalize_contents.of(held, version)
        if row.name != contents.COVER or (image and image.value)
    ]
    return Listed(rows, finalize_contents.choice(found.typed).among(rows))


def _not_said(listed: Listed, said: str, shown: str) -> dict[str, str]:
    """What is still to be said of what is private in it (REQ-REL-13): the box that was ticked
    stands for what the page showed."""
    if not listed.private or said == shown:
        return {}
    return {"allowed": finalize_contents.CHANGED if said else finalize_contents.UNSAID}


def _offering(benchmark_id: str) -> Step:
    """The release stands without it, so it may fail."""
    return Step(("cover", benchmark_id, "--offer"), "Offering its cover to Setart", needed=False)


def _no_cover(desk: Desk, found: Known, fields: Mapping[str, str]) -> dict[str, str]:
    """What is still to be said of its cover, by the field that says it."""
    match fields.get("cover_from", ""):
        case finalize.DRAWN if not covers.is_drawn(found.typed):
            there = covers.drawn(desk.cfg.data_dir, found.id)
            return {"cover": "Pick one of the covers" if there else "Draw some covers and pick one"}
        case finalize_contents.OWN if finalize.own_picture(desk.cfg, found.id) is None:
            return {"picture": "Choose your picture"}
        case "":
            return {"cover_from": "Say where its cover comes from, or that it has none"}
        case _:
            return {}


def _no_files(desk: Desk, found: Known, fields: Mapping[str, str]) -> dict[str, str]:
    """Which files it needs that aren't there, and why its folder won't do."""
    errors, typed = {}, found.typed
    if fields.get("version") == OWN:
        errors["own"] = _no_file(desk, typed.own) if typed.own else "Say which file it is"
        errors["project_file"] = _no_file(desk, typed.project_file) if typed.project_file else ""
    to = desk.path(typed.to)
    if to is None:
        errors["to"] = "Write a whole path, such as ~/Documents"
    elif to.exists() and not to.is_dir():
        errors["to"] = f"{typed.to} isn't a folder"
    else:
        errors["to"] = bundle.in_a_source(desk.cfg, to)
    return {name: why for name, why in errors.items() if why}


def _no_file(desk: Desk, text: str) -> str:
    path = desk.path(text)
    if path is None:
        return "Write a whole path, such as ~/Music/my mix.wav"
    return "" if path.is_file() else f"There's no file at {text}"


# --- the buttons beside what came of it ------------------------------------------------------


def _show(desk: Desk, track: Score, name: str) -> Went:
    """The release in the Finder, or something that it left out, by its name."""
    done = delivery.last_delivery(desk.cfg.data_dir, track.id)
    if done is None:
        return Went("It isn't finalized yet.")
    places = {one.name: one.where for one in done.excluded} if name else {"": done.path}
    if not places.get(name):
        return Went("It isn't on this computer.")
    path = Path(places[name])
    try:
        finder.show(desk.runner, path)
    except finder.FinderError as exc:
        return Went(str(exc), {RELEASE: str(exc)})
    return Went(f"Showing {path.name} in the Finder.")


def _offer(desk: Desk, track: Score, variant: str) -> Went:
    found = finalize.known(desk, track, variant)
    said = about(OFFER, _title(desk, found), track.id, variant)
    if desk.jobs.start((OFFER, track.id), [replace(_offering(track.id), needed=True)], said):
        return Went("Offering its cover to Setart.", started=OFFER)
    return Went("Its cover is being offered already.")
