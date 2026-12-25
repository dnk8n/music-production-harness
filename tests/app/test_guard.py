"""Booth's request checks and headers, without a server (REQ-APP-16 to REQ-APP-19)."""

from __future__ import annotations

from http import HTTPStatus

import pytest

from mph.app import guard

PORT = 8765
HOST = {"host": f"127.0.0.1:{PORT}"}
PAGE = {**HOST, "sec-fetch-site": "same-origin", "origin": f"http://127.0.0.1:{PORT}"}


def refused(method: str, path: str, headers: dict[str, str], query: str = "") -> HTTPStatus | None:
    found = guard.check(method, path, query, headers, PORT)
    return None if found is None else found.status


@pytest.mark.req("REQ-APP-16")
@pytest.mark.parametrize("host", [f"127.0.0.1:{PORT}", f"localhost:{PORT}"])
def test_booth_answers_requests_addressed_to_this_mac(host: str) -> None:
    assert refused("GET", "/projects", {"host": host}) is None


@pytest.mark.req("REQ-APP-16")
@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "127.0.0.1:9999", None])
def test_booth_refuses_any_other_host(host: str | None) -> None:
    headers = {} if host is None else {"host": host}
    found = guard.check("GET", "/projects", "", headers, PORT)
    assert found is not None and found.status == HTTPStatus.FORBIDDEN
    assert found.title == "Local use only"


@pytest.mark.req("REQ-APP-17")
def test_a_link_from_anywhere_may_open_a_view() -> None:
    assert (
        refused("GET", "/benchmarks/BM-DEMO-01", {**HOST, "sec-fetch-site": "cross-site"}) is None
    )
    assert refused("HEAD", "/projects", {**HOST, "sec-fetch-site": "none"}) is None


@pytest.mark.req("REQ-APP-17")
@pytest.mark.parametrize(
    "headers",
    [
        {"sec-fetch-site": "cross-site"},
        {"sec-fetch-site": "same-site"},  # another port of this Mac
        {"sec-fetch-site": "none"},
        {"origin": "http://evil.example"},
        {"origin": f"http://127.0.0.1:{PORT + 1}"},
        {"sec-fetch-site": "same-origin", "origin": "http://evil.example"},
        {"sec-fetch-site": "cross-site", "origin": "null"},  # a page in a sandbox, say
        {"origin": "null"},
    ],
)
def test_no_other_site_can_change_what_dean_decides(headers: dict[str, str]) -> None:
    found = guard.check("POST", "/benchmarks/BM-DEMO-01/ratings", "", {**HOST, **headers}, PORT)
    assert found is not None and (found.status, found.title) == (
        HTTPStatus.FORBIDDEN,
        "Not from Booth",
    )


@pytest.mark.req("REQ-APP-17")
def test_a_browser_that_holds_the_origin_back_still_says_the_page_is_booths() -> None:
    # What Firefox sends for every change, and Chrome for a form sent without a script:
    # Booth's own Referrer-Policy has them keep the origin to themselves.
    firefox = {**HOST, "sec-fetch-site": "same-origin", "origin": "null"}
    assert refused("POST", "/benchmarks/BM-DEMO-01/ratings", firefox) is None


@pytest.mark.req("REQ-APP-17")
def test_the_pages_own_changes_need_the_browsers_word() -> None:
    assert refused("POST", "/benchmarks/BM-DEMO-01/ratings", PAGE) is None
    old_browser = {**HOST, "origin": f"http://localhost:{PORT}"}
    assert refused("POST", "/benchmarks/BM-DEMO-01/ratings", old_browser) is None
    found = guard.check("POST", "/benchmarks/BM-DEMO-01/ratings", "", HOST, PORT)
    assert found is not None and (found.status, found.title) == (
        HTTPStatus.FORBIDDEN,
        "Use the API",
    )
    assert refused("POST", "/api/tools/sound", HOST) is None  # a program, through the API


@pytest.mark.req("REQ-APP-19")
@pytest.mark.parametrize(
    ("length", "ok"),
    [("100", True), (str(64 * 1024), True), (str(64 * 1024 + 1), False), ("lots", False)],
)
def test_a_request_body_is_at_most_64_kb(length: str, ok: bool) -> None:
    found = refused("POST", "/benchmarks/BM-DEMO-01/ratings", {**PAGE, "content-length": length})
    assert found is (None if ok else HTTPStatus.REQUEST_ENTITY_TOO_LARGE)


@pytest.mark.req("REQ-APP-19")
@pytest.mark.req("REQ-UX-18")
@pytest.mark.parametrize(("megabytes", "ok"), [(26, True), (27, False)])
def test_the_finalize_form_brings_a_picture_too(megabytes: int, ok: bool) -> None:
    length = {"content-length": str(megabytes * guard.MB)}
    found = refused("POST", "/benchmarks/BM-DEMOT-05/finalize", {**PAGE, **length})
    assert found is (None if ok else HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
    assert refused("POST", "/benchmarks/BM-DEMOT-05/ratings", {**PAGE, **length}) is not None


@pytest.mark.req("REQ-APP-19")
def test_a_query_string_is_at_most_4_kb() -> None:
    assert refused("GET", "/search", HOST, "q=" + "a" * 4000) is None
    assert refused("GET", "/search", HOST, "q=" + "a" * 4095) == HTTPStatus.REQUEST_URI_TOO_LONG


@pytest.mark.req("REQ-APP-18")
def test_every_response_carries_strict_headers() -> None:
    assert guard.HEADERS["Content-Security-Policy"] == (
        "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; "
        "form-action 'self'"
    )
    assert guard.HEADERS["X-Content-Type-Options"] == "nosniff"
    assert guard.HEADERS["Referrer-Policy"] == "no-referrer"
    assert guard.HEADERS["Cross-Origin-Opener-Policy"] == "same-origin"
    assert guard.HEADERS["Cross-Origin-Resource-Policy"] == "same-origin"
