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
from collections.abc import Callable, Generator, Mapping, Sequence
from dataclasses import dataclass, field
from http import HTTPStatus
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.parse import quote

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
from mph.app import audio, components, finalize, finalize_form, guard, pages, stems, views
from mph.app.desk import Desk
from mph.app.jobs import Jobs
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
    decodes: audio.Decodes = field(init=False)
    desk: Desk = field(init=False)

    def __post_init__(self) -> None:
        self.decodes = audio.Decodes(self.runner, self.decode_limit)
        slow = self.slow or self.runner
        jobs = Jobs(slow, self.mph)
        tilde = self.tilde or self.home
        self.desk = Desk(self.cfg, self.lib, self.runner, slow, jobs, self.home, tilde)


def page(template: str, view: Any, status: HTTPStatus = HTTPStatus.OK, **context: Any) -> Response:
    frame = context.pop("frame", None) or view.frame
    said = context.pop("said_status", "") or getattr(view, "status", "")
    body = pages.render(template, view=view, frame=frame, status=said, **context)
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def missing(found: views.Missing) -> Response:
    return page("missing.html", found, HTTPStatus.NOT_FOUND)


def problem_page(status: HTTPStatus, title: str, said: str) -> Response:
    frame = views.Frame(title)
    body = pages.render("error.html", view=None, frame=frame, said=said, status="")
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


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


async def home(request: Request) -> Response:
    """The Inbox arrives with its slice (REQ-UX-01); until then, Projects."""
    return RedirectResponse("/projects", status_code=HTTPStatus.FOUND)


async def projects_page(request: Request) -> Response:
    view = await run_in_threadpool(views.projects_view, booth(request).lib)
    return page("projects.html", view)


def _page(request: Request) -> int:
    """Which page of a long list the address asks for (REQ-APP-15)."""
    asked = request.query_params.get("page", "")[:6]
    return int(asked) if asked.isdigit() else 1


async def project_page(request: Request) -> Response:
    project_id = request.path_params["project_id"]
    view = await run_in_threadpool(
        views.project_view, booth(request).lib, project_id, _page(request)
    )
    if view is None:
        return missing(
            views.Missing(
                views.Frame("No such project"),
                f"There is no project called {project_id} turned on here.",
                (views.Crumb("Projects", "/projects"),),
            )
        )
    return page("project.html", view)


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
) -> Response:
    desk = booth(request).desk

    def made() -> views.BenchmarkView | None:
        rendering = desk.jobs.every(stems.KIND)  # before what it leaves is read (REQ-APP-26)
        found = views.benchmark_view(desk.lib, benchmark_id, take, status=status, outcomes=outcomes)
        return stems.on_page(desk, found, rendering) if found else None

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
    return page("benchmark.html", view, code)


async def search_page(request: Request) -> Response:
    query = request.query_params.get("q", "")
    view = await run_in_threadpool(views.search_view, booth(request).lib, query, _page(request))
    if view.exact:
        return RedirectResponse(view.exact, status_code=HTTPStatus.SEE_OTHER)
    return page("search.html", view, query=query)


async def components_page(request: Request) -> Response:
    said = ""
    if request.method == "POST":  # its forms are made up: nothing is saved
        said = "That form is a made-up one, so nothing was saved."
    return page("components_view.html", components.view(), said_status=said)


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
        "stars": int(stars) if stars.isdigit() else stars,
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
        chosen = int(stars) if stars.isdigit() else None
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


async def render_stems(request: Request) -> Response:
    """Render a take's stems beside its page (REQ-UX-03, REQ-APP-26)."""
    benchmark_id, form = request.path_params["benchmark_id"], await request.form()
    take = _field(form, "take")
    said = await run_in_threadpool(stems.start, booth(request).desk, benchmark_id, take)
    if not request.headers.get("hx-request"):
        return _back(benchmark_id, take)
    return await _benchmark(request, benchmark_id, take, status=said)


async def stems_progress(request: Request) -> Response:
    """How that goes, asked every second: its part of the page while it runs, and all of the
    page once it has ended."""
    desk, benchmark_id = booth(request).desk, request.path_params["benchmark_id"]
    take = _take(request)
    if (work := await run_in_threadpool(stems.progress, desk, benchmark_id, take)) is not None:
        return _part("working.html", work=work)
    said = await run_in_threadpool(stems.ended, desk, benchmark_id, take)
    return _instead(await _benchmark(request, benchmark_id, take, status=said))


WHOLE_PAGE = {"HX-Retarget": "#main", "HX-Reselect": "#main", "HX-Reswap": "outerMorph"}


def _part(template: str, **context: Any) -> Response:
    """A part of a page, for a question the page asks by itself."""
    return HTMLResponse(pages.render(template, **context), headers={"Cache-Control": "no-store"})


def _instead(whole: Response) -> Response:
    """The whole page, in answer to a question that a part of it asked."""
    whole.headers.update(WHOLE_PAGE)
    return whole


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
    return found if isinstance(found, Response) else await _finalize_view(*found)


async def _finalize_view(
    desk: Desk, track: score.Score, take: str, went: finalize.Went | None = None
) -> Response:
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
    return page("finalize.html", view, code)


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
    return await _finalize_view(desk, track, take, went)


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
    return _instead(await _finalize_view(desk, track, take, went))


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
        Route("/", home),
        Route("/projects", projects_page),
        Route("/projects/{project_id}", project_page),
        Route("/benchmarks/{benchmark_id}", benchmark_page),
        Route("/benchmarks/{benchmark_id}/ratings", rate, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/renoise", open_in_renoise, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/stems", stems_progress),
        Route("/benchmarks/{benchmark_id}/stems", render_stems, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/finalize", finalize_page),
        Route("/benchmarks/{benchmark_id}/finalize", finalize_act, methods=["POST"]),
        Route("/benchmarks/{benchmark_id}/finalize/progress/{kind}", finalize_progress),
        Route("/benchmarks/{benchmark_id}/finalize/covers/{name}", finalize_cover),
        Route("/benchmarks/{benchmark_id}/finalize/playlist", finalize_playlist),
        Route("/search", search_page),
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
