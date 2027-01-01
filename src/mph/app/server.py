"""Booth's server (spec/components/companion-app.md): its routes, the checks and
headers every request and response gets, and starting it.

The only module that imports Starlette and uvicorn (REQ-APP-02). Each route
turns a request into one call to a view model or a domain function, and
renders the result as a page. Work that reads files or the catalogue runs in
a worker thread, so audio keeps streaming while a page is made.
"""

from __future__ import annotations

import logging
import queue
import re
import socket
import threading
from collections.abc import Awaitable, Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import (
    FileResponse,
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
    StreamingResponse,
)
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from mph import __version__, m3u
from mph.app import (
    audio,
    components,
    ended,
    finalize,
    finalize_form,
    finder,
    guard,
    health,
    ideas,
    inbox,
    pages,
    renders,
    sounds,
    views,
    work,
)
from mph.app.desk import Desk
from mph.app.jobs import Jobs
from mph.app.views import IdeaWent
from mph.app.work import Now
from mph.bench import delivery, feedback, projects, ratings, releases, score
from mph.bench.storedzip import Sink
from mph.catalogue import provenance
from mph.config import Config
from mph.proc import Runner
from mph.renoise import bridge

App = ASGIApp  # what ``create`` makes, for modules that don't import Starlette
Listening = socket.socket  # where Booth listens: 127.0.0.1 only (REQ-APP-16)
LOG = logging.getLogger("mph.app")
LOG_BYTES = 10 * 1024 * 1024  # REQ-APP-18: at most three files of 10 MB
LOG_FILES = 3
HASH = re.compile(r"^[0-9a-f]{8,64}$")
BUNDLE = "bundle.zip"
VERSION_HEADER = "Booth-Version"  # how `mph app` knows Booth already holds a port
MAX_TAKE = 100  # characters in a take's name, as asked in an address
NO_STORE = {"Cache-Control": "no-store"}


@dataclass(slots=True)
class Booth:
    """What the routes need: where the library is, and the tools they use."""

    lib: views.Library
    runner: Runner
    port: int
    cfg: Config
    slow: Runner | None = None  # for work that takes minutes; ``runner`` when there is none
    mph: Sequence[str] = ("mph",)  # what starts this very mph, for that work (REQ-APP-26)
    home: Path = field(default_factory=Path.home)
    tilde: Path | None = None  # what ~ stands for, when it isn't ``home`` (the demo's is its own)
    decode_limit: int = audio.DECODE_CACHE_MB * 1024 * 1024
    check: health.Check = health.unchecked  # what Health checks: the doctor (REQ-UX-15)
    decodes: audio.Decodes = field(init=False)
    desk: Desk = field(init=False)
    work: work.LongWork = field(init=False)  # and what of it ended (REQ-APP-26)
    checkup: health.Checkup = field(init=False)

    def __post_init__(self) -> None:
        self.decodes = audio.Decodes(self.runner, self.decode_limit)
        slow = self.slow or self.runner
        log = ended.Log(self.lib.data_dir)
        jobs = Jobs(slow, self.mph, log.add, lambda key, done: renders.made(self.desk, key, done))
        self.work = work.LongWork(jobs, log)
        self.checkup = health.Checkup(self.check)
        tilde = self.tilde or self.home
        self.desk = Desk(self.cfg, self.lib, self.runner, slow, jobs, self.home, tilde)


def page(template: str, view: Any, status: HTTPStatus = HTTPStatus.OK, **context: Any) -> Response:
    frame = context.pop("frame", None) or view.frame
    said = context.pop("said_status", "") or getattr(view, "status", "")
    line = context.pop("line", None) or work.Line("")
    body = pages.render(template, view=view, frame=frame, status=said, line=line, **context)
    return HTMLResponse(body, status_code=status, headers=NO_STORE)


def shown(
    request: Request,
    template: str,
    view: Any,
    status: HTTPStatus = HTTPStatus.OK,
    *,
    now: Now | None = None,
    **context: Any,
) -> Response:
    """A view, with the header's line of long work (REQ-APP-26). ``now`` is the moment the
    view was made at, so that the header and the view say the same of a job."""
    line = work.line_of(now or booth(request).work.now())
    return page(template, view, status, line=line, **context)


WHOLE_PAGE = {"HX-Retarget": "#main", "HX-Reselect": "#main", "HX-Reswap": "outerMorph"}


def _part(template: str, **context: Any) -> Response:
    """A part of a page, for a question the page asks by itself."""
    return HTMLResponse(pages.render(template, **context), headers=NO_STORE)


def _instead(whole: Response) -> Response:
    """The whole page, in answer to a question that a part of it asked."""
    whole.headers.update(WHOLE_PAGE)
    return whole


def missing(found: views.Missing) -> Response:
    return page("missing.html", found, HTTPStatus.NOT_FOUND)


def problem_page(status: HTTPStatus, title: str, said: str) -> Response:
    frame = views.Frame(title)
    body = pages.render(
        "error.html", view=None, frame=frame, said=said, status="", line=work.Line("")
    )
    return HTMLResponse(body, status_code=status, headers=NO_STORE)


def problem_json(status: HTTPStatus, title: str, detail: str) -> Response:
    """Problem details (RFC 9457) for the API (REQ-API-01)."""
    return JSONResponse(
        {"type": "about:blank", "title": title, "status": int(status), "detail": detail},
        status_code=status,
        media_type="application/problem+json",
    )


def refuse(path: str, refusal: guard.Refusal) -> Response:
    if path.startswith(guard.API):
        return problem_json(refusal.status, refusal.title, refusal.detail)
    return problem_page(refusal.status, refusal.title, refusal.detail)


# --- views ------------------------------------------------------------------------------


def booth(request: Request) -> Booth:
    found: Booth = request.app.state.booth
    return found


def _htmx(request: Request) -> bool:
    return bool(request.headers.get("hx-request"))


async def inbox_page(request: Request) -> Response:
    """What needs Dean now (REQ-UX-01)."""
    return await _inbox(request, _page(request))


async def _inbox(
    request: Request,
    number: int,
    status: str = "",
    code: HTTPStatus = HTTPStatus.OK,
    now: Now | None = None,
) -> Response:
    state = booth(request)
    now = now or state.work.now()
    view = await run_in_threadpool(
        lambda: inbox.inbox_view(
            state.lib,
            now,
            state.checkup,
            page=number,
            can_show=finder.can_show(state.runner),
        )
    )
    return shown(request, "inbox.html", view, code, now=now, said_status=status)


async def inbox_progress(request: Request) -> Response:
    """The Inbox's part for long work, asked every second while work goes on; once the line
    is empty, the whole Inbox, at the page that is open."""
    state, number = booth(request), _page(request)
    now = state.work.now()
    if now.line:
        can_show = finder.can_show(state.runner)
        part = inbox.work_part(state.lib, now, page=number, can_show=can_show)
        return _part("inbox_work.html", part=part)
    return _instead(await _inbox(request, number, now=now))


async def projects_page(request: Request) -> Response:
    return await _projects(request)


async def _projects(
    request: Request, went: IdeaWent | None = None, code: HTTPStatus = HTTPStatus.OK
) -> Response:
    view = await run_in_threadpool(views.projects_view, booth(request).lib, went)
    return shown(request, "projects.html", view, code)


def _page(request: Request) -> int:
    """Which page of a long list the address asks for (REQ-APP-15)."""
    asked = request.query_params.get("page", "")[:6]
    return int(asked) if asked.isdecimal() else 1


async def project_page(request: Request) -> Response:
    return await _project(request, request.path_params["project_id"], _page(request))


async def _project(
    request: Request,
    project_id: str,
    number: int,
    went: IdeaWent | None = None,
    code: HTTPStatus = HTTPStatus.OK,
) -> Response:
    view = await run_in_threadpool(views.project_view, booth(request).lib, project_id, number, went)
    if view is None:
        return missing(
            views.Missing(
                views.Frame("No such project"),
                f"There is no project called {project_id} turned on here.",
                (views.Crumb("Projects", "/projects"),),
            )
        )
    return shown(request, "project.html", view, code)


def _take(request: Request) -> str:
    return request.query_params.get("take", "")[:MAX_TAKE]


async def benchmark_page(request: Request) -> Response:
    benchmark_id = request.path_params["benchmark_id"]
    return await _benchmark(request, benchmark_id, _take(request))


async def _benchmark(
    request: Request,
    benchmark_id: str,
    take: str,
    *,
    status: str = "",
    outcomes: Mapping[str, views.Outcome] | None = None,
    code: HTTPStatus = HTTPStatus.OK,
    went: IdeaWent | None = None,
    now: Now | None = None,
) -> Response:
    state = booth(request)
    now = now or state.work.now()  # before the view, which is never older (REQ-APP-26)

    def made() -> views.BenchmarkView | None:
        found = views.benchmark_view(
            state.lib, benchmark_id, take, status=status, outcomes=outcomes, went=went
        )
        return renders.on_page(state.desk, found, now) if found else None

    try:
        view = await run_in_threadpool(made)
    except (score.ScoreError, projects.ProjectError):
        LOG.exception("the score for %s won't load", benchmark_id)
        return problem_page(
            HTTPStatus.INTERNAL_SERVER_ERROR,
            "This score won't load",
            f"{benchmark_id}'s score won't load. `mph doctor` says why.",
        )
    if view is None:
        return missing(views.missing_benchmark(benchmark_id))
    return shown(request, "benchmark.html", view, code, now=now)


async def search_page(request: Request) -> Response:
    query = request.query_params.get("q", "")
    view = await run_in_threadpool(sounds.search_view, booth(request).lib, query, _page(request))
    if view.exact:
        return RedirectResponse(view.exact, status_code=HTTPStatus.SEE_OTHER)
    return shown(request, "search.html", view, query=query)


# --- sounds (REQ-UX-11 to REQ-UX-14) -----------------------------------------------------


def _no_sound(said: str) -> Response:
    return missing(
        views.Missing(
            views.Frame("No such sound", sounds.SECTION),
            said,
            (views.Crumb("Sounds", sounds.SOUNDS), views.Crumb("Made by mph", sounds.MADE)),
        )
    )


async def sounds_page(request: Request) -> Response:
    """The catalogue searched (REQ-UX-11). The address holds the search, and only what
    was asked: a search sent with empty fields goes to the address without them."""
    params = request.query_params
    asked = sounds.asked_of(params)
    if any(not params[name].strip() for name in params if name in sounds.FIELDS):
        there = sounds.address_of(asked, _page(request))
        return RedirectResponse(there, status_code=HTTPStatus.SEE_OTHER)
    view = await run_in_threadpool(sounds.sounds_view, booth(request).lib, asked, _page(request))
    return shown(request, "sounds.html", view)


async def sound_page(request: Request) -> Response:
    """A sound's page (REQ-UX-13), at its full hash: the first 8 or more characters of
    one lead there."""
    asked = request.path_params["digest"]
    state = booth(request)
    if not HASH.match(asked.lower()):
        return _no_sound(f"{asked} isn't a sound's hash.")
    if len(asked) < sounds.HASH_LENGTH or asked != asked.lower():
        digest = await run_in_threadpool(sounds.full_hash, state.lib, asked)
        if not digest:
            return _no_sound(f"No sound's hash begins with {asked}, or more than one's does.")
        there = views.with_page(sounds.sound_href(digest), _page(request))
        return RedirectResponse(there, status_code=HTTPStatus.SEE_OTHER)
    return await _sound(request, asked)


async def _sound(
    request: Request, digest: str, said: str = "", code: HTTPStatus = HTTPStatus.OK
) -> Response:
    lib = booth(request).lib
    view = await run_in_threadpool(sounds.sound_view, lib, digest, _page(request))
    if view is None:
        return _no_sound(f"The catalogue has no sound {digest[:12]}.")
    return shown(request, "sound.html", view, code, said_status=said)


async def share_sound(request: Request) -> Response:
    """Mark a sound that was edited in mph as the user's to share, or take its mark back
    (REQ-UX-13, REQ-CAT-13)."""
    digest, state = request.path_params["digest"], booth(request)
    do, _, _ = _field(await request.form(), "do").partition(":")
    code = HTTPStatus.OK
    try:
        said = await run_in_threadpool(sounds.mark, state.lib, digest, mine=do == "share")
    except provenance.ProvenanceError as exc:
        said, code = f"Not marked: {exc}", HTTPStatus.UNPROCESSABLE_ENTITY
    if code == HTTPStatus.OK and not _htmx(request):
        there = views.with_page(sounds.sound_href(digest), _page(request))
        return RedirectResponse(there, HTTPStatus.SEE_OTHER)
    return await _sound(request, digest, said, code)


async def made_page(request: Request) -> Response:
    """Everything mph made (REQ-UX-14)."""
    view = await run_in_threadpool(sounds.made_view, booth(request).lib, _page(request))
    return shown(request, "made.html", view)


async def components_page(request: Request) -> Response:
    said = ""
    if request.method == "POST":  # its forms are made up: nothing is saved
        said = "That form is a made-up one, so nothing was saved."
    return shown(request, "components_view.html", components.view(), said_status=said)


async def tone(request: Request) -> Response:
    """A second of quiet tone, for the Components view's player."""
    return Response(components.tone(), media_type=audio.NATIVE[".wav"])


# --- changes Dean makes on the pages (REQ-APP-17) ---------------------------------------


def _field(form: FormData, name: str) -> str:
    value = form.get(name, "")
    return value if isinstance(value, str) else ""


async def rate(request: Request) -> Response:
    """Save a rating for one take, or for every take (REQ-UX-04, REQ-UX-05)."""
    benchmark_id = request.path_params["benchmark_id"]
    form = await request.form()
    scope = _field(form, "scope")
    take = _field(form, "take")
    notes = _field(form, "notes")
    stars = _field(form, "stars")
    status = _field(form, "status") or None
    payload = {
        "id": benchmark_id,
        "scope": scope,
        "score_hash": _field(form, "score_hash"),
        "stars": int(stars) if stars.isdecimal() else stars,
        "status": status,
        "notes": notes,
    }
    lib = booth(request).lib

    def save() -> dict[str, Any]:
        with lib.connect() as conn:
            return feedback.rate(conn, lib.renders, payload)

    key = take if scope == "take" else "all"
    try:
        saved = await run_in_threadpool(save)
    except feedback.FeedbackError as exc:
        chosen = int(stars) if stars.isdecimal() else None
        return await _benchmark(
            request,
            benchmark_id,
            take,
            status=f"Not saved: {exc}",
            outcomes={key: views.Outcome(error=str(exc), notes=notes, stars=chosen, status=status)},
            code=HTTPStatus.UNPROCESSABLE_ENTITY,
        )
    what = f"{benchmark_id} {take}" if scope == "take" else f"every take of {benchmark_id}"
    said = (
        f"Cleared your own rating for {what}."
        if saved["state"] == ratings.UNRATED
        else f"Saved your rating for {what}: {saved['stars']} star"
        f"{'' if saved['stars'] == 1 else 's'}, {saved['state']}."
    )
    if not request.headers.get("hx-request"):
        return _back(benchmark_id, take)
    done = "Cleared." if saved["state"] == ratings.UNRATED else "Saved."
    return await _benchmark(
        request, benchmark_id, take, status=said, outcomes={key: views.Outcome(said=done)}
    )


def _back(benchmark_id: str, take: str) -> Response:
    """After a save from a page without scripts: back to the take (POST, then GET)."""
    return RedirectResponse(views.benchmark_href(benchmark_id, take), HTTPStatus.SEE_OTHER)


async def open_in_renoise(request: Request) -> Response:
    """Open a take's Renoise song (REQ-UX-09, REQ-REN-07): only a song the
    render's own report lists."""
    benchmark_id = request.path_params["benchmark_id"]
    form = await request.form()
    take = _field(form, "take")
    state = booth(request)

    def opened() -> str:
        made = feedback.latest(state.lib.renders, benchmark_id, take)
        song = (
            None
            if made is None
            else feedback.project(state.lib.renders, benchmark_id, str(made["score_hash"]))
        )
        if song is None:
            raise bridge.BridgeError(f"{benchmark_id} {take} has no Renoise song to open")
        bridge.open_song(state.runner, song)
        return song.name

    try:
        name = await run_in_threadpool(opened)
    except bridge.BridgeError as exc:
        return await _benchmark(
            request,
            benchmark_id,
            take,
            status=f"Couldn't open it in Renoise: {exc}",
            outcomes={"renoise": views.Outcome(error=str(exc))},
            code=HTTPStatus.BAD_GATEWAY,
        )
    if not request.headers.get("hx-request"):
        return _back(benchmark_id, take)
    return await _benchmark(request, benchmark_id, take, status=f"Opening {name} in Renoise.")


# --- finalizing a track (REQ-UX-18, REQ-APP-26) ------------------------------------------


async def _finalizing(request: Request) -> tuple[Desk, score.Score, str] | Response:
    """The track and the take that an address is for, or the answer when it is another's:
    a block of a track is finalized as its whole track."""
    desk, asked = booth(request).desk, request.path_params["benchmark_id"]
    track = await run_in_threadpool(finalize.track_of, asked)
    if isinstance(track, views.Missing):
        return missing(track)
    if track.id != asked:
        there = views.finalize_href(track.id, _take(request))
        return RedirectResponse(there, status_code=HTTPStatus.SEE_OTHER)
    return desk, track, finalize.take_of(desk, track, _take(request))


async def finalize_page(request: Request) -> Response:
    found = await _finalizing(request)
    return found if isinstance(found, Response) else await _finalize_view(request, *found)


async def _finalize_view(
    request: Request, desk: Desk, track: score.Score, take: str, went: finalize.Went | None = None
) -> Response:
    now = booth(request).work.now()  # before the view, which is never older (REQ-APP-26)
    try:
        view = await run_in_threadpool(finalize.view, desk, track, take, went)
    except releases.ReleaseError as exc:
        LOG.error("%s can't be finalized: %s", track.id, exc)
        return problem_page(
            HTTPStatus.INTERNAL_SERVER_ERROR,
            "This release can't be read",
            f"What was typed for {track.id} before can't be read: {releases.FILE} in "
            f"data_dir/releases/{track.id} was changed by something else.",
        )
    saved = went is None or went.saved
    code = HTTPStatus.OK if saved else HTTPStatus.UNPROCESSABLE_ENTITY
    return shown(request, "finalize.html", view, code, now=now)


async def _sent(request: Request) -> finalize_form.Sent:
    """The form, and the picture that came with it."""
    async with request.form() as form:
        fields = {name: value for name, value in form.multi_items() if isinstance(value, str)}
        given, picture = form.get("picture"), None
        if isinstance(given, UploadFile) and given.size:
            picture = finalize_form.Picture(given.filename or "", await given.read())
    return finalize_form.Sent(fields, picture)


async def finalize_act(request: Request) -> Response:
    """One button of the form (REQ-UX-18): the whole form is saved, whatever it does."""
    found = await _finalizing(request)
    if isinstance(found, Response):
        return found
    try:
        went = await run_in_threadpool(finalize_form.act, *found, await _sent(request))
    except releases.ReleaseError:
        went = None  # the page says what is wrong
    desk, track, take = found
    if went is not None and not went.errors and not request.headers.get("hx-request"):
        there = views.finalize_href(track.id, take)
        return RedirectResponse(there, status_code=HTTPStatus.SEE_OTHER)
    return await _finalize_view(request, desk, track, take, went)


async def finalize_progress(request: Request) -> Response:
    """How long work goes, asked every second: its part of the page while it runs, and all
    of the page once it has ended."""
    found = await _finalizing(request)
    if isinstance(found, Response):
        return found
    kind = request.path_params["kind"]
    if (part := await run_in_threadpool(finalize.progress, *found, kind)) is not None:
        return _part("working.html", work=part.work, cover=part.cover)
    desk, track, take = found
    went = finalize.Went(await run_in_threadpool(finalize.ended, desk, track, kind))
    return _instead(await _finalize_view(request, desk, track, take, went))


async def finalize_playlist(request: Request) -> Response:
    """The audio that the track's last release left out, for a player (REQ-REL-12)."""
    found = await _finalizing(request)
    if isinstance(found, Response):
        return found
    desk, track, _ = found
    done = await run_in_threadpool(delivery.last_delivery, desk.cfg.data_dir, track.id)
    text = await run_in_threadpool(delivery.playlist, done) if done else ""
    if done is None or not text:
        why = "Its last release left out no audio that is still on this computer."
        return problem_page(HTTPStatus.NOT_FOUND, "No playlist", why)
    return Response(text, media_type=m3u.MIME, headers=saved_as(finalize.playlist_name(done)))


async def finalize_cover(request: Request) -> Response:
    """A cover to choose from, or the user's own picture."""
    found = await _finalizing(request)
    if isinstance(found, Response):
        return found
    desk, track, _ = found
    path = await run_in_threadpool(finalize.picture, desk, track, request.path_params["name"])
    if path is None:
        return problem_page(HTTPStatus.NOT_FOUND, "No such cover", "Draw the covers again.")
    return FileResponse(path, headers={"Cache-Control": "no-store"})


# --- ideas (REQ-UX-10, REQ-FBK-08) ------------------------------------------------------


async def ideas_page(request: Request) -> Response:
    """Every idea, by project; ``?idea=12`` goes to the page that shows idea 12."""
    lib = booth(request).lib
    asked = request.query_params.get("idea", "")[:9]
    if asked:
        at = await run_in_threadpool(ideas.page_of, lib, int(asked)) if asked.isdecimal() else 0
        if not at:
            return missing(
                views.Missing(
                    views.Frame("No such idea"),
                    f"There is no idea number {asked}.",
                    (views.Crumb("Ideas", ideas.IDEAS),),
                )
            )
        there = f"{views.with_page(ideas.IDEAS, at)}#idea-{asked}"
        return RedirectResponse(there, status_code=HTTPStatus.SEE_OTHER)
    return await _ideas(request, _page(request))


async def _ideas(
    request: Request, number: int, went: IdeaWent | None = None, code: HTTPStatus = HTTPStatus.OK
) -> Response:
    view = await run_in_threadpool(ideas.ideas_view, booth(request).lib, number, went)
    return shown(request, "ideas.html", view, code)


async def add_idea(request: Request) -> Response:
    """Save an idea from "+ Project idea", "+ Benchmark idea" or "+ Variant idea"."""
    form = await request.form()
    sent = {name: _field(form, name) for name in ("kind", "parent", *ideas.FIELDS)}
    went = await run_in_threadpool(ideas.add, booth(request).lib, sent)
    return await _went(request, _field(form, "back"), went)


async def drop_idea(request: Request) -> Response:
    """Drop an open idea and the open ideas under it, offering Undo (REQ-APP-12)."""
    return await _dropped(request, undo=False)


async def undo_idea(request: Request) -> Response:
    return await _dropped(request, undo=True)


async def _dropped(request: Request, *, undo: bool) -> Response:
    n: int = request.path_params["n"]
    form = await request.form()
    lib = booth(request).lib
    went = await run_in_threadpool(lambda: ideas.drop(lib, n, undo=undo))
    return await _went(request, _field(form, "back"), went)


async def _went(request: Request, back: str, went: IdeaWent) -> Response:
    """After an idea's form: the view it was on, as the action left it; without the page's
    script, that view again (POST, then GET), unless it has to say what is wrong."""
    code = HTTPStatus.UNPROCESSABLE_ENTITY if went.refused else HTTPStatus.OK
    found = _return_to(back, ideas.IDEAS)
    if not went.refused and not _htmx(request):
        return RedirectResponse(found.address, status_code=HTTPStatus.SEE_OTHER)
    return await found.show(request, went, "", code)


# --- the view a form came from ------------------------------------------------------------

Shows = Callable[[Request, IdeaWent | None, str, HTTPStatus], Awaitable[Response]]


@dataclass(frozen=True, slots=True)
class Return:
    """A view a form may send Dean back to, and how to show it again: with how an idea's
    form went, or what long work's button said, and the status to answer with."""

    address: str
    show: Shows


def _returns(named: str, page_no: int, take: str) -> tuple[tuple[str, Shows], ...]:
    """The views a form is on, by their paths: the Inbox, Projects, a project, a benchmark
    and Ideas."""
    return (
        (inbox.INBOX, lambda r, _, said, code: _inbox(r, page_no, said, code)),
        ("/projects", lambda r, went, _, code: _projects(r, went, code)),
        (ideas.IDEAS, lambda r, went, _, code: _ideas(r, page_no, went, code)),
        ("/projects/[^/]+", lambda r, went, _, code: _project(r, named, page_no, went, code)),
        (
            "/benchmarks/[^/]+",
            lambda r, went, said, code: _benchmark(
                r, named, take, status=said, code=code, went=went
            ),
        ),
    )


def _return_to(back: str, otherwise: str) -> Return:
    """The view ``back`` names, when a form is on it; else ``otherwise``, one that is.
    Any other address is never followed."""
    parts = urlsplit(back[:500])
    if not parts.scheme and not parts.netloc and parts.path.startswith("/"):
        asked = parse_qs(parts.query)
        number = asked.get("page", ["1"])[0]
        page_no = int(number) if number.isdecimal() else 1
        take = asked.get("take", [""])[0][:MAX_TAKE]
        named = unquote(parts.path.rsplit("/", 1)[-1])
        for path, show in _returns(named, page_no, take):
            if re.fullmatch(path, parts.path):
                return Return(back, show)
    return _return_to(otherwise, inbox.INBOX)


async def _done(request: Request, back: str, said: str) -> Response:
    """After one of long work's buttons: the view it was on, saying how it went."""
    found = _return_to(back, inbox.INBOX)
    if not _htmx(request):
        return RedirectResponse(found.address, status_code=HTTPStatus.SEE_OTHER)
    return await found.show(request, None, said, HTTPStatus.OK)


# --- long work: a take's render, the line, and what ended (REQ-APP-20, REQ-APP-26) ------------


async def render_take(request: Request) -> Response:
    """Render a take whose audio isn't on disk (REQ-UX-08)."""
    return await _render(request, renders.RENDER)


async def render_stems(request: Request) -> Response:
    """Render a take with its stems (REQ-UX-03, step 6)."""
    return await _render(request, renders.STEMS)


async def _render(request: Request, kind: str) -> Response:
    benchmark_id = request.path_params["benchmark_id"]
    take = _field(await request.form(), "take")[:MAX_TAKE]
    desk = booth(request).desk
    said = await run_in_threadpool(renders.start, desk, kind, benchmark_id, take)
    if not _htmx(request):
        return _back(benchmark_id, take)
    return await _benchmark(request, benchmark_id, take, status=said)


async def render_progress(request: Request) -> Response:
    return await _rendering(request, renders.RENDER)


async def stems_progress(request: Request) -> Response:
    return await _rendering(request, renders.STEMS)


async def _rendering(request: Request, kind: str) -> Response:
    """How a render stands, asked every second: its part of the page while it waits or runs,
    and all of the page once it has ended."""
    benchmark_id, take = request.path_params["benchmark_id"], _take(request)
    state = booth(request)
    now = state.work.now()
    if (part := renders.waiting(kind, benchmark_id, take, now)) is not None:
        return _part("render_progress.html", r=part)
    said = renders.ended(state.desk, benchmark_id, take, now)
    return _instead(await _benchmark(request, benchmark_id, take, status=said, now=now))


async def work_line(request: Request) -> Response:
    """The header's line, asked every second while work goes on (REQ-APP-26)."""
    line = work.line_of(booth(request).work.now())
    return _part("work_line.html", line=line)


async def take_off(request: Request) -> Response:
    """Take a job that waits off the line (REQ-APP-20)."""
    form = await request.form()
    key = (_field(form, "kind"), _field(form, "subject"))
    jobs = booth(request).work.jobs
    waiting = next((job for job in jobs.line() if job.key == key), None)
    if waiting is None:
        said = "It isn't in the line any more."
    elif jobs.take_off(key):
        said = f"Took “{waiting.about.doing}” off the line."
    else:
        said = f"“{waiting.about.doing}” has started, so it goes on."
    return await _done(request, _field(form, "back"), said)


async def ended_act(request: Request) -> Response:
    """A button beside long work that ended (REQ-UX-01): take it off the Inbox, try it again,
    or show the release in the Finder. Opening its link takes it off too, by the page's script,
    which then needs no view back."""
    n: int = request.path_params["n"]
    what = request.path_params["what"]
    form = await request.form()
    back = _field(form, "back")
    state = booth(request)
    found = state.work.log.get(n)
    if found is None or what not in _offered(found):
        raise HTTPException(HTTPStatus.NOT_FOUND)
    if what == "seen":
        state.work.log.seen(n)
        if not back:
            return Response(status_code=HTTPStatus.NO_CONTENT)
        said = f"Took “{found.said}” off the Inbox."
    elif what == "again":
        tried = state.work.again(n)
        said = f"Trying again: {found.about.doing}." if tried else "It was asked for again already."
    else:
        said = await run_in_threadpool(_show_release, state, found)
    return await _done(request, back, said)


def _offered(found: ended.Ended) -> frozenset[str]:
    """The buttons a notice has (``inbox.notice``): Try again when it failed, and Show in
    Finder for a release that was made."""
    if found.failed:
        return frozenset({"seen", "again"})
    if found.key[0] == inbox.RELEASE:
        return frozenset({"seen", "show"})
    return frozenset({"seen"})


def _show_release(state: Booth, found: ended.Ended) -> str:
    track = finalize.track_of(found.key[1])
    if isinstance(track, views.Missing):
        return track.said
    went = finalize_form.act(state.desk, track, "", finalize_form.Sent({"do": "show"}))
    return went.said


# --- Health (REQ-UX-15) -------------------------------------------------------------------


async def health_page(request: Request) -> Response:
    return _health(request)


def _health(request: Request, said: str = "") -> Response:
    state = booth(request)
    view = health.health_view(state.cfg, state.checkup, state.home, state.lib.tz)
    return shown(request, "health.html", view, said_status=said)


async def check_again(request: Request) -> Response:
    """Check anew, beside the page."""
    started = booth(request).checkup.start()
    if not _htmx(request):
        return RedirectResponse(health.HEALTH, status_code=HTTPStatus.SEE_OTHER)
    return _health(request, "Checking again…" if started else "It is checking already.")


async def health_progress(request: Request) -> Response:
    """Asked every second while the doctor checks: what it says until it is done, and then
    all of Health."""
    state = booth(request)
    view = health.health_view(state.cfg, state.checkup, state.home, state.lib.tz)
    if view.checking:
        return _part("health_progress.html", view=view)
    return _instead(_health(request))


# --- audio and saved copies (REQ-APP-19, REQ-FBK-09) ------------------------------------


async def render_audio(request: Request) -> Response:
    """A file a render's own report lists (REQ-FBK-05), as the player needs it."""
    params = request.path_params
    state = booth(request)
    found = await run_in_threadpool(
        feedback.playable,
        state.lib.renders,
        params["benchmark_id"],
        params["render_hash"],
        params["name"],
    )
    if found is None:
        return problem_page(HTTPStatus.NOT_FOUND, "No such render", "Render it again.")
    key = "render:" + "/".join((params["benchmark_id"], params["render_hash"], params["name"]))
    return await _audio(request, state, found, key)


async def sound_audio(request: Request) -> Response:
    """A sound the catalogue knows by its hash (REQ-BRW-01)."""
    digest = request.path_params["digest"]
    state = booth(request)
    if not HASH.match(digest):
        return problem_page(HTTPStatus.NOT_FOUND, "No such sound", "Check the sound's hash.")

    def where() -> tuple[bool, Path | None]:
        with state.lib.connect() as conn:
            known = conn.execute("SELECT 1 FROM asset WHERE hash = ?", (digest,)).fetchone()
            if known is None:
                return False, None
            return True, provenance.locate(conn, state.lib.data_dir, digest)

    known, path = await run_in_threadpool(where)
    if not known:
        return problem_page(HTTPStatus.NOT_FOUND, "No such sound", "Check the sound's hash.")
    if path is None or not path.is_file():
        return problem_page(
            HTTPStatus.GONE, "Not on disk", "Moved or deleted since the last scan: rescan."
        )
    return await _audio(request, state, path, f"sound:{digest}")


async def _audio(request: Request, state: Booth, path: Path, key: str) -> Response:
    mime = audio.native_type(path)
    if mime is not None:  # streamed from disk, with byte ranges
        return FileResponse(path, media_type=mime, headers={"Cache-Control": "no-store"})
    body = await run_in_threadpool(state.decodes.get, key, path)
    if body is None:
        return problem_page(
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Can't play this", "ffmpeg could not decode it."
        )
    part = audio.slice_of(request.headers.get("range"), len(body))
    return Response(
        body[part.start : part.end] if part.status != HTTPStatus.OK else body,
        status_code=part.status,
        headers=part.headers,
        media_type=audio.DECODED,
    )


def saved_as(name: str) -> dict[str, str]:
    """Headers that save a response as a file named ``name``."""
    plain = re.sub(r"[^ -~]", "-", name).replace('"', "-")  # for browsers that skip filename*
    return {
        "Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}",
        "Cache-Control": "no-store",
    }


async def save_copy(request: Request) -> Response:
    """A take to keep (REQ-FBK-09): its bundle as one zip, or its delivered
    file as it was made. Nothing is decoded or converted."""
    params = request.path_params
    state = booth(request)
    benchmark_id, render_hash, name = params["benchmark_id"], params["render_hash"], params["name"]
    if name == BUNDLE:
        return await _save_bundle(state, benchmark_id, render_hash)
    found = await run_in_threadpool(
        feedback.save_copy, state.lib.renders, benchmark_id, render_hash
    )
    if found is None or found[0].name != name:
        return problem_page(
            HTTPStatus.NOT_FOUND, "Nothing to save", "No such take, or its audio was pruned."
        )
    path, saved = found
    return FileResponse(path, headers=saved_as(saved), media_type=_saved_type(path))


def _saved_type(path: Path) -> str:
    return audio.native_type(path) or (
        "audio/aiff" if path.suffix.lower() in (".aif", ".aiff") else "application/octet-stream"
    )


async def _save_bundle(state: Booth, benchmark_id: str, render_hash: str) -> Response:
    from mph.bench import bundle  # noqa: PLC0415 - only a save needs it

    lib = state.lib

    def make() -> Any:
        report = feedback.report_of(lib.renders, benchmark_id, render_hash)
        if report is None or feedback.delivered(lib.renders, report) is None:
            return None
        with lib.connect() as conn:
            return bundle.make(
                report,
                lib.renders / benchmark_id / render_hash,
                runner=state.runner,
                conn=conn,
                data_dir=lib.data_dir,
            )

    made = await run_in_threadpool(make)
    if made is None:
        return problem_page(
            HTTPStatus.NOT_FOUND, "Nothing to save", "No such take, or its audio was pruned."
        )
    length = bundle.zip_length(made)
    return StreamingResponse(
        streamed(lambda sink: bundle.write_zip(made, sink)),
        media_type="application/zip",
        headers={**saved_as(f"{made.name}.zip"), "Content-Length": str(length)},
    )


class _Stopped(OSError):
    pass


Piece = bytes | BaseException | None  # a piece of the file, what went wrong, or the end


class _Pipe:
    """Where a save writes: a few pieces ahead of the browser, never more."""

    def __init__(self, depth: int) -> None:
        self.pieces: queue.Queue[Piece] = queue.Queue(maxsize=depth)
        self.stop = threading.Event()

    def put(self, item: Piece) -> bool:
        """Wait for room for ``item``; False once the browser has gone."""
        while not self.stop.is_set():
            try:
                self.pieces.put(item, timeout=0.2)
            except queue.Full:
                continue
            return True
        return False

    def write(self, data: bytes, /) -> int:
        if not self.put(bytes(data)):
            raise _Stopped("the browser stopped the save")
        return len(data)


def _fill(write: Callable[[Sink], object], pipe: _Pipe) -> None:
    try:
        write(pipe)
    except _Stopped:
        return
    except BaseException as exc:  # handed to the reader, which raises it
        pipe.put(exc)
        return
    pipe.put(None)


def streamed(write: Callable[[Sink], object], depth: int = 8) -> Generator[bytes, None, None]:
    """What ``write`` writes, as it writes it: a zip of gigabytes is sent as it
    is made, a few pieces ahead of the browser, and stops when the browser does."""
    pipe = _Pipe(depth)
    threading.Thread(target=_fill, args=(write, pipe), name="booth-save", daemon=True).start()
    try:
        while (piece := pipe.pieces.get()) is not None:
            if isinstance(piece, BaseException):
                raise piece
            yield piece
    finally:
        pipe.stop.set()


# --- every request (REQ-APP-16 to REQ-APP-19) -------------------------------------------


def _with_headers(message: Message, path: str) -> Message:
    """A response's start with Booth's headers added (REQ-APP-18)."""
    found = list(message.get("headers", []))
    have = {name.lower() for name, _ in found}
    extra = {**guard.HEADERS, VERSION_HEADER: __version__}
    if path.startswith("/static/"):  # always the files of this checkout
        extra["Cache-Control"] = "no-cache"
    found += [
        (name.lower().encode(), value.encode())
        for name, value in extra.items()
        if name.lower().encode() not in have
    ]
    return {**message, "headers": found}


def _checked(scope: Scope, port: int) -> guard.Refusal | None:
    headers = {
        name.decode("latin-1").lower(): value.decode("latin-1") for name, value in scope["headers"]
    }
    query = scope.get("query_string", b"").decode("latin-1")
    return guard.check(scope["method"], scope["path"], query, headers, port)


class _Bounded:
    """A request's body, refused once it grows past what its address takes (REQ-APP-19)."""

    def __init__(self, receive: Receive, most: int) -> None:
        self.receive = receive
        self.most = most
        self.taken = 0

    async def __call__(self) -> Message:
        message = await self.receive()
        self.taken += len(message.get("body", b""))
        if self.taken > self.most:  # answered by ``too_big``
            raise HTTPException(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
        return message


class Guarded:
    """Checks every request before the routes see it, bounds its body, and
    gives every response Booth's headers."""

    def __init__(self, app: ASGIApp, port: int) -> None:
        self.app = app
        self.port = port

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def sending(message: Message) -> None:
            if message["type"] == "http.response.start":
                message = _with_headers(message, scope["path"])
            await send(message)

        refusal = _checked(scope, self.port)
        if refusal is not None:
            await refuse(scope["path"], refusal)(scope, receive, sending)
            return
        await self.app(scope, _Bounded(receive, guard.most(scope["path"])), sending)


async def not_found(request: Request, exc: Exception) -> Response:
    if isinstance(exc, HTTPException) and exc.status_code == HTTPStatus.METHOD_NOT_ALLOWED:
        return problem_page(
            HTTPStatus.METHOD_NOT_ALLOWED, "Not allowed", "That address can't be used that way."
        )
    return missing(views.not_found(request.url.path))


async def too_big(request: Request, exc: Exception) -> Response:
    """A body that grew past the limit while it was read (REQ-APP-19)."""
    return refuse(request.url.path, guard.too_big(request.url.path))


async def server_error(request: Request, exc: Exception) -> Response:
    """REQ-APP-18: plain words on the page, the whole error in the log."""
    LOG.error("%s %s failed", request.method, request.url.path, exc_info=exc)
    return problem_page(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        "Something went wrong",
        "Booth couldn't show this. The details are in data_dir/logs/app.log.",
    )


def create(state: Booth) -> App:
    """Booth as an ASGI app, every request checked (REQ-APP-16 to REQ-APP-19)."""
    routes = [
        Route("/", inbox_page),
        Route("/inbox/progress", inbox_progress),
        Route("/projects", projects_page),
        Route("/projects/{project_id}", project_page),
        Route("/benchmarks/{benchmark_id}", benchmark_page),
        Route("/benchmarks/{benchmark_id}/ratings", rate, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/renoise", open_in_renoise, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/finalize", finalize_page),
        Route("/benchmarks/{benchmark_id}/finalize", finalize_act, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/finalize/progress/{kind}", finalize_progress),
        Route("/benchmarks/{benchmark_id}/finalize/covers/{name}", finalize_cover),
        Route("/benchmarks/{benchmark_id}/finalize/playlist", finalize_playlist),
        Route("/benchmarks/{benchmark_id}/renders", render_progress),
        Route("/benchmarks/{benchmark_id}/renders", render_take, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/stems", stems_progress),
        Route("/benchmarks/{benchmark_id}/stems", render_stems, methods=["POST"]),
        Route("/ideas", ideas_page),
        Route("/ideas", add_idea, methods=["POST"]),
        Route("/ideas/{n:int}/drop", drop_idea, methods=["POST"]),
        Route("/ideas/{n:int}/undo", undo_idea, methods=["POST"]),
        Route("/health", health_page),
        Route("/health", check_again, methods=["POST"]),
        Route("/health/progress", health_progress),
        Route("/work", work_line),
        Route("/work/off", take_off, methods=["POST"]),
        Route("/work/ended/{n:int}/{what}", ended_act, methods=["POST"]),
        Route("/search", search_page),
        Route("/sounds", sounds_page),
        Route("/sounds/{digest}", sound_page),
        Route("/sounds/{digest}/share", share_sound, methods=["POST"]),
        Route("/made", made_page),
        Route("/components", components_page, methods=["GET", "POST"]),
        Route("/components/tone.wav", tone),
        Route("/audio/renders/{benchmark_id}/{render_hash}/{name:path}", render_audio),
        Route("/audio/sounds/{digest}", sound_audio),
        Route("/save/{benchmark_id}/{render_hash}/{name}", save_copy),
        Mount("/static", StaticFiles(packages=[("mph.app", "static")]), name="static"),
    ]
    app = Starlette(
        routes=routes,
        exception_handlers={
            404: not_found,
            405: not_found,
            413: too_big,
            Exception: server_error,
        },
    )
    app.state.booth = state
    state.checkup.start()  # the doctor checks from when the app starts (REQ-UX-15)
    return Guarded(app, state.port)


def keep_log(data_dir: Path) -> Path:
    """Errors go to data_dir/logs/app.log, at most three files of 10 MB
    (REQ-APP-18), and only there: a second call moves the log."""
    folder = data_dir / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    for old in [h for h in LOG.handlers if isinstance(h, RotatingFileHandler)]:
        LOG.removeHandler(old)
        old.close()
    handler = RotatingFileHandler(
        folder / "app.log", maxBytes=LOG_BYTES, backupCount=LOG_FILES - 1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    LOG.addHandler(handler)
    LOG.setLevel(logging.INFO)
    return folder / "app.log"


def listen(port: int) -> Listening:
    """A socket on 127.0.0.1 only (REQ-APP-16); OSError if a program listens
    on the port. Connections to a Booth that was just stopped don't hold it,
    so Booth starts again at once (REQ-APP-01), as uvicorn's own sockets do."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((guard.HOST, port))
        sock.listen(128)
    except OSError:
        sock.close()
        raise
    return sock


def serve(app: App, sock: Listening) -> None:
    """Answer on ``sock`` until Ctrl-C."""
    config = uvicorn.Config(
        app,
        log_config=None,
        access_log=False,
        lifespan="off",
        server_header=False,
        timeout_graceful_shutdown=2,
    )
    uvicorn.Server(config).run(sockets=[sock])


def is_booth(port: int, timeout: float = 2.0) -> bool:
    """Whether Booth answers on ``port``: asked as a browser would, with a raw
    socket, since Booth imports no HTTP client (REQ-APP-03)."""
    try:
        with socket.create_connection((guard.HOST, port), timeout=timeout) as conn:
            conn.sendall(
                f"HEAD /projects HTTP/1.1\r\nHost: {guard.HOST}:{port}\r\n"
                "Connection: close\r\n\r\n".encode()
            )
            answer = conn.recv(4096).decode("latin-1").lower()
    except OSError:
        return False
    return f"\r\n{VERSION_HEADER.lower()}:" in answer
