"""Booth's request checks and response headers (spec/components/companion-app.md,
REQ-APP-16 to REQ-APP-19).

Plain functions of a request's method, address and headers, so they are
tested without a server; the server module applies them to every request
before any route sees it.

- Only requests addressed to this machine are answered (REQ-APP-16), so a
  page elsewhere can't reach Booth through a domain name it controls.
- GET and HEAD change nothing. Any other request that a browser marks as
  coming from another site is refused, and the pages' own changes need the
  browser's word that they came from Booth: ``Sec-Fetch-Site: same-origin``,
  or Booth's own ``Origin`` from a browser too old to send Fetch Metadata.
  A request with neither comes from a program, which may only use the API
  (REQ-APP-17). Beside ``Sec-Fetch-Site``, ``Origin: null`` says nothing:
  a browser holds the origin back because ``HEADERS`` ask it to.
- Every response carries the same strict headers (REQ-APP-18).
- Bodies and query strings are bounded (REQ-APP-19).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from http import HTTPStatus

HOST = "127.0.0.1"
NAMES = (HOST, "localhost")
SAFE = frozenset({"GET", "HEAD"})
API = "/api/"
KB, MB = 1024, 1024 * 1024
MAX_BODY = 64 * KB  # a form or JSON body
MAX_PICTURE = 25 * MB  # a picture that comes with the Finalize form (REQ-UX-18)
FINALIZE = "/finalize"  # how that form's address ends: its fields may take 1 MB more
MAX_QUERY = 4 * 1024  # a query string
MAX_PAGE = 200  # items on one page of a list

CSP = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
    "form-action 'self'"
)
HELD_BACK = "null"  # the Origin of a page with "Referrer-Policy: no-referrer" when it changes
# something: always in Firefox, and in Chrome for a form that the page's script didn't send
HEADERS: Mapping[str, str] = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


@dataclass(frozen=True, slots=True)
class Refusal:
    """Why a request is refused: its status, a title and what to do instead."""

    status: HTTPStatus
    title: str
    detail: str


def hosts(port: int) -> frozenset[str]:
    """The Host headers Booth answers on ``port``."""
    return frozenset(f"{name}:{port}" for name in NAMES)


def origins(port: int) -> frozenset[str]:
    return frozenset(f"http://{host}" for host in hosts(port))


def check(
    method: str, path: str, query: str, headers: Mapping[str, str], port: int
) -> Refusal | None:
    """None if the request may go on, else why not. ``headers`` are keyed in
    lower case, as ASGI gives them."""
    if headers.get("host") not in hosts(port):
        return Refusal(
            HTTPStatus.FORBIDDEN,
            "Local use only",
            f"Booth answers only at http://{HOST}:{port}/ on this Mac.",
        )
    if len(query.encode()) > MAX_QUERY:
        return Refusal(
            HTTPStatus.REQUEST_URI_TOO_LONG,
            "Address too long",
            f"Booth reads at most {MAX_QUERY // 1024} KB of query string.",
        )
    if method in SAFE:
        return None
    return _write(method, path, headers, port)


def _write(method: str, path: str, headers: Mapping[str, str], port: int) -> Refusal | None:
    site = headers.get("sec-fetch-site")
    origin = headers.get("origin")
    if site is not None and origin == HELD_BACK:
        origin = None
    if (site is not None and site != "same-origin") or (
        origin is not None and origin not in origins(port)
    ):
        return Refusal(
            HTTPStatus.FORBIDDEN,
            "Not from Booth",
            "Only Booth's own pages can change what you decide; another site can't.",
        )
    from_page = site == "same-origin" or origin is not None
    if not from_page and not path.startswith(API):
        return Refusal(
            HTTPStatus.FORBIDDEN,
            "Use the API",
            f"A program can change things only through Booth's API, under {API}.",
        )
    length = headers.get("content-length")
    if length is not None and (not length.isdecimal() or int(length) > most(path)):
        return too_big(path)
    return None


def most(path: str) -> int:
    """How many bytes a request to an address may send."""
    return MAX_PICTURE + MB if path.endswith(FINALIZE) else MAX_BODY


def too_big(path: str) -> Refusal:
    much = most(path)
    words = f"{much // MB} MB" if much >= MB else f"{much // KB} KB"
    return Refusal(
        HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
        "Too much to send",
        f"Booth takes at most {words} in one request here.",
    )
