"""Booth's routes through Starlette's test client (REQ-APP-23): each view's
status, headers and structure, the changes Dean makes, audio and saved
copies, and the refusals of REQ-APP-16 to REQ-APP-19, against the demo
library."""

from __future__ import annotations

import html
import io
import logging
import re
import threading
import zipfile
from collections.abc import Iterator
from html.parser import HTMLParser
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mph import __version__
from mph.app import demo, guard, server, views
from mph.bench import feedback
from mph.bench.storedzip import Sink
from mph.catalogue import provenance, shares
from mph.proc import Result
from tests.app import live
from tests.app.conftest import FROM_A_PAGE, ORIGIN, PORT
from tests.fakes import FakeRunner

pytestmark = pytest.mark.req("REQ-APP-23")

PAGES = (
    "/",
    "/ideas",
    "/health",
    "/projects",
    "/projects/demo-drums",
    "/projects/demo-track",
    "/benchmarks/BM-DEMO-01",
    "/benchmarks/BM-DEMO-01?take=synth-kit",
    "/benchmarks/BM-DEMO-02?take=renoise",
    "/benchmarks/BM-DEMO-03",
    "/benchmarks/BM-DEMOT-05",
    "/benchmarks/BM-DEMOT-05/finalize?take=renoise",
    "/benchmarks/BM-DEMOX-01",
    "/search?q=demo",
    "/search?q=nothing+like+this",
    "/sounds",
    "/sounds?q=demo+124",
    "/sounds?key=purple&bpm=fast",
    "/made",
    "/components",
)
SOUND_PAGES = ("bass", "beat", "rain", "shaker", "song")  # demo_sounds.Sounds: every kind
HTMX = {**FROM_A_PAGE, "HX-Request": "true"}
CONTROLS = ("input", "select", "textarea")
ENDS_P = re.compile(  # what closes a paragraph that is still open, in every browser
    r"address|article|aside|blockquote|details|dialog|div|dl|fieldset|figcaption|figure|"
    r"footer|form|h[1-6]|header|hgroup|hr|main|menu|nav|ol|p|pre|search|section|table|ul"
)
QUOTED = re.compile(r"""(?:"[^"]*"|'[^']*')(.)""", re.S)  # an attribute's value, and what follows


class Structure(HTMLParser):
    """What a screen reader would find on a page: its landmarks, headings,
    controls and their labels, and every id. And what a browser has to mend first."""

    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.landmarks: list[str] = []
        self.headings: list[int] = []
        self.ids: list[str] = []
        self.labelled_ids: set[str] = set()
        self.controls: list[tuple[str, dict[str, str], bool]] = []  # tag, attrs, inside a label
        self.buttons: list[tuple[dict[str, str], str]] = []
        self.links: list[str] = []
        self.mended: list[str] = []
        self._paragraph = False  # one is open
        self._labels = 0
        self._inert = 0  # inside a <template>, which isn't part of the page until used
        self._button: dict[str, str] | None = None
        self._button_text = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._mend(tag)
        self._inert += tag == "template"
        if self._inert:
            return
        found = {name: value or "" for name, value in attrs}
        if "id" in found:
            self.ids.append(found["id"])
        if tag in CONTROLS and found.get("type") != "hidden":
            self.controls.append((tag, found, self._labels > 0))
        elif re.fullmatch(r"h[1-6]", tag):
            self.headings.append(int(tag[1]))
        elif tag == "a" and "href" in found:
            self.links.append(found["href"])
        else:
            self._landmark(tag, found)

    def _mend(self, tag: str) -> None:
        if self._paragraph and ENDS_P.fullmatch(tag):
            self.mended.append(f"a <{tag}> inside a <p>, which ends there")
            self._paragraph = False
        self._paragraph = self._paragraph or tag == "p"
        if any(after not in "/> \n" for after in QUOTED.findall(self.get_starttag_text() or "")):
            self.mended.append(f"no space between two attributes of a <{tag}>")

    def _landmark(self, tag: str, found: dict[str, str]) -> None:
        match tag:
            case "title":
                self._in_title = True
            case "header" | "main" | "footer":
                self.landmarks.append(tag)
            case "nav":
                self.landmarks.append(f"nav:{found.get('aria-label', '')}")
            case "form" if found.get("role") == "search":
                self.landmarks.append("search")
            case "label":
                self._labels += 1
                if "for" in found:
                    self.labelled_ids.add(found["for"])
            case "button":
                self._button, self._button_text = found, ""
            case _:
                pass

    def handle_endtag(self, tag: str) -> None:
        if tag == "p":
            self._paragraph = False
        if tag == "template":
            self._inert -= 1
        if self._inert:
            return
        if tag == "title":
            self._in_title = False
        elif tag == "label":
            self._labels -= 1
        elif tag == "button" and self._button is not None:
            self.buttons.append((self._button, self._button_text.strip()))
            self._button = None

    def handle_data(self, data: str) -> None:
        if self._inert:
            return
        if self._in_title:
            self.title += data
        if self._button is not None:
            self._button_text += data

    def unlabelled(self) -> list[str]:
        return [
            f"{tag} {attrs.get('id') or attrs.get('name')}"
            for tag, attrs, inside in self.controls
            if not (
                inside
                or attrs.get("id") in self.labelled_ids
                or attrs.get("aria-label")
                or attrs.get("aria-labelledby")
            )
        ]

    def nameless_buttons(self) -> list[dict[str, str]]:
        return [attrs for attrs, text in self.buttons if not (text or attrs.get("aria-label"))]


def structure(html: str) -> Structure:
    found = Structure()
    found.feed(html)
    found.close()
    return found


@pytest.fixture
def pages(client: TestClient, library: demo.Demo) -> Iterator[dict[str, Structure]]:
    made = library.sounds()
    gone = f"/sounds/{made.stems['vocals']}"  # emptied from the cache
    found = {}
    for address in (*PAGES, *(f"/sounds/{getattr(made, n)}" for n in SOUND_PAGES), gone):
        answer = client.get(address)
        assert answer.status_code == 200, address
        found[address] = structure(answer.text)
    yield found


# --- every view -------------------------------------------------------------------------


@pytest.mark.req("REQ-APP-18")
@pytest.mark.parametrize("address", PAGES)
def test_every_view_has_the_strict_headers(client: TestClient, address: str) -> None:
    answer = client.get(address)
    assert answer.status_code == 200
    for name, value in guard.HEADERS.items():
        assert answer.headers[name] == value
    assert answer.headers[server.VERSION_HEADER] == __version__
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["content-type"] == "text/html; charset=utf-8"
    assert "server" not in answer.headers


@pytest.mark.req("REQ-APP-06")
def test_every_view_has_the_same_frame(pages: dict[str, Structure]) -> None:
    for address, page in pages.items():
        assert page.landmarks[:4] == ["header", "nav:Main", "search", *page.landmarks[3:4]], address
        assert {"main", "footer", "nav:Main", "search"} <= set(page.landmarks), address
        assert page.title.endswith(" · Booth"), address
        assert page.links[0] == "#main", address  # the skip link comes first
        assert "/projects" in page.links and "/components" in page.links, address


@pytest.mark.req("REQ-APP-09")
def test_every_view_has_one_h1_headings_in_order_and_labels(pages: dict[str, Structure]) -> None:
    for address, page in pages.items():
        assert page.headings.count(1) == 1 and page.headings[0] == 1, address
        steps = [b - a for a, b in zip(page.headings, page.headings[1:], strict=False)]
        assert max(steps, default=0) <= 1, f"{address} skips a heading level: {page.headings}"
        assert page.unlabelled() == [], address
        assert page.nameless_buttons() == [], address
        repeated = {i for i in page.ids if page.ids.count(i) > 1}
        assert not repeated, f"{address} repeats ids {repeated}"


@pytest.mark.req("REQ-APP-09")
@pytest.mark.req("REQ-APP-11")
def test_a_browser_finds_nothing_to_mend_on_any_view(pages: dict[str, Structure]) -> None:
    assert {address: page.mended for address, page in pages.items() if page.mended} == {}
    pruned = "/benchmarks/BM-DEMO-02?take=renoise"  # its button to play is a form of its own
    assert pruned in pages


@pytest.mark.req("REQ-APP-06")
def test_the_current_section_and_the_breadcrumbs_are_marked(client: TestClient) -> None:
    page = client.get("/benchmarks/BM-DEMO-01").text
    assert '<a href="/projects" aria-current="page">Projects</a>' in page
    assert re.search(
        r'aria-label="Breadcrumbs">.*?Demo drums.*?aria-current="page">BM-DEMO-01', page, re.S
    )
    assert "<title>BM-DEMO-01 Four on the floor · Booth</title>" in page


@pytest.mark.req("REQ-APP-01")
@pytest.mark.req("REQ-UX-01")
def test_the_app_opens_on_the_inbox(client: TestClient) -> None:
    answer = client.get("/")
    assert answer.status_code == 200
    assert "<h1>Inbox</h1>" in answer.text
    assert '<a class="brand" href="/">' in answer.text


@pytest.mark.req("REQ-APP-01")
def test_head_says_it_is_booth(client: TestClient) -> None:
    answer = client.head("/projects")
    assert answer.status_code == 200 and answer.headers[server.VERSION_HEADER] == __version__


@pytest.mark.req("REQ-APP-06")
@pytest.mark.parametrize(
    ("address", "said"),
    [
        ("/nothing/here", "Nothing in Booth lives at /nothing/here."),
        ("/projects/no-such-project", "no project called no-such-project"),
        ("/benchmarks/BM-DEMO-99", "no benchmark called BM-DEMO-99"),
    ],
)
def test_an_address_that_matches_nothing_says_so_with_links_back(
    client: TestClient, address: str, said: str
) -> None:
    answer = client.get(address)
    assert answer.status_code == 404
    assert said in answer.text
    assert 'href="/projects"' in answer.text
    assert answer.headers["content-security-policy"] == guard.CSP


@pytest.mark.req("REQ-UX-06")
def test_a_link_to_a_take_opens_it_chosen(client: TestClient) -> None:
    page = client.get("/benchmarks/BM-DEMO-01?take=synth-kit").text
    chosen = re.search(r'<a class="tab chosen" href="([^"]+)"', page)
    assert chosen is not None and chosen.group(1) == "/benchmarks/BM-DEMO-01?take=synth-kit"
    assert 'id="rating-synth-kit-heading"' in page
    wrong = client.get("/benchmarks/BM-DEMO-01?take=no-such-take").text
    assert "BM-DEMO-01 has no take called no-such-take, so this shows renoise." in wrong
    long = client.get("/benchmarks/BM-DEMO-01?take=" + "x" * 500)
    assert long.status_code == 200 and "x" * (server.MAX_TAKE + 1) not in long.text


@pytest.mark.req("REQ-APP-07")
def test_search_opens_an_exact_id_and_lists_the_rest(client: TestClient) -> None:
    exact = client.get("/search?q=bm-demo-02")
    assert exact.status_code == 303 and exact.headers["location"] == "/benchmarks/BM-DEMO-02"
    page = client.get("/search?q=garage")
    assert page.status_code == 200
    assert 'href="/benchmarks/BM-DEMO-02"' in page.text
    assert 'value="garage"' in page.text  # the box keeps what was typed
    assert "Nothing matches" in client.get("/search?q=zzzz").text


def status_of(page: str) -> str:
    found = re.search(r'<p id="status"[^>]*>(.*?)</p>', page, re.S)
    assert found is not None
    return html.unescape(found.group(1))


@pytest.mark.req("REQ-UX-11")
def test_sounds_keeps_only_what_was_asked_in_its_address(client: TestClient) -> None:
    every = "&".join(f"{name}=" for name in ("role", "bpm", "key", "form", "shortest", "longest"))
    sent = client.get(f"/sounds?q=kick&{every}&quietest=&loudest=")
    assert sent.status_code == 303 and sent.headers["location"] == "/sounds?q=kick"
    assert client.get("/sounds?q=+&role=").headers["location"] == "/sounds"
    assert client.get("/sounds?q=kick&role=&page=2").headers["location"] == "/sounds?q=kick&page=2"
    page = client.get("/sounds?q=kick")
    assert page.status_code == 200
    assert 'value="kick"' in page.text and "demo kick.wav" in page.text
    assert '<a href="/sounds" aria-current="page">Sounds</a>' in page.text
    assert status_of(page.text) == "1 sound matches."
    assert status_of(client.get("/sounds").text) == ""  # nothing was asked


@pytest.mark.req("REQ-UX-11")
@pytest.mark.req("REQ-APP-13")
def test_a_filter_that_cant_be_read_is_named_beside_its_field(client: TestClient) -> None:
    page = client.get("/sounds?key=purple&bpm=fast")
    assert page.status_code == 200
    said = html.unescape(page.text)
    assert '<span class="wrong" id="find-key-wrong">“purple” isn\'t a key.</span>' in said
    assert 'value="purple"' in page.text and 'aria-invalid="true"' in page.text
    assert '<a href="#find-bpm">Tempo (BPM)</a> and <a href="#find-key">Key</a>' in page.text
    assert status_of(page.text) == "Not searched: check Tempo (BPM) and Key."
    assert 'id="sounds-count"' not in page.text  # nothing was searched


@pytest.mark.req("REQ-UX-13")
def test_a_sounds_page_is_at_its_full_hash(client: TestClient, library: demo.Demo) -> None:
    bass = library.sounds().bass
    page = client.get(f"/sounds/{bass}")
    assert page.status_code == 200
    for section in ("Licence", "Files", "Labels", "Analysis", "What the file says about itself",
                    "Lineage", "Made from it", "Takes that played it", "Selection"):  # fmt: skip
        assert f">{section}</h" in page.text, section
    short = client.get(f"/sounds/{bass[:8]}?page=2")
    assert short.status_code == 303 and short.headers["location"] == f"/sounds/{bass}?page=2"
    upper = client.get(f"/sounds/{bass.upper()}")
    assert upper.status_code == 303 and upper.headers["location"] == f"/sounds/{bass}"


@pytest.mark.req("REQ-UX-13")
@pytest.mark.parametrize(
    ("address", "said"),
    [
        ("/sounds/" + "f" * 64, "The catalogue has no sound ffffffffffff."),
        ("/sounds/abcdef12", "No sound's hash begins with abcdef12, or more than one's does."),
        ("/sounds/abc", "abc isn't a sound's hash."),
        ("/sounds/not-a-hash!", "not-a-hash! isn't a sound's hash."),
    ],
)
def test_a_sound_the_catalogue_doesnt_know_says_so_with_links_back(
    client: TestClient, address: str, said: str
) -> None:
    answer = client.get(address)
    assert answer.status_code == 404
    assert said in html.unescape(answer.text)
    assert 'href="/sounds"' in answer.text and 'href="/made"' in answer.text


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-13")
def test_an_edited_sounds_page_marks_it_as_the_users_to_share(
    client: TestClient, library: demo.Demo
) -> None:
    beat = library.sounds().beat
    address = f"/sounds/{beat}"

    def button() -> str:
        """What the form's one button sends."""
        (form,) = re.findall(rf'<form method="post" action="{address}/share".*?</form>',
                             client.get(address).text, re.S)  # fmt: skip
        (do,) = re.findall(r'<button type="submit" name="do" value="([^"]+)"', form)
        return str(do)

    assert button() == f"share:{beat}"
    assert shares.TERMS in client.get(address).text
    marked = client.post(f"{address}/share", headers=HTMX, data={"do": button()})
    assert marked.status_code == 200
    assert status_of(marked.text).startswith("Yours to share: 0 to 0.484 s of the drums")
    assert "Yours to share</strong> since" in marked.text and "I agree" not in marked.text
    assert button() == f"unshare:{beat}"
    # From a page without the script: back to the sound, at the page of its takes.
    back = client.post(f"{address}/share?page=2", headers=FROM_A_PAGE, data={"do": button()})
    assert back.status_code == 303 and back.headers["location"] == f"{address}?page=2"
    assert button() == f"share:{beat}"


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-13")
def test_a_sound_as_it_was_found_and_a_program_cant_mark_one(
    client: TestClient, library: demo.Demo
) -> None:
    made = library.sounds()
    assert "Mine to share" not in client.get(f"/sounds/{made.groove}").text
    agreed = {"do": f"share:{made.groove}"}
    refused = client.post(f"/sounds/{made.groove}/share", headers=HTMX, data=agreed)
    assert refused.status_code == 422
    assert status_of(refused.text).startswith("Not marked:")
    assert "is as it was found: only a sound that was edited in mph" in status_of(refused.text)
    unknown = client.post(f"/sounds/{'f' * 64}/share", headers=HTMX, data={"do": "share"})
    assert unknown.status_code == 404 and "The catalogue has no sound ffffffffffff." in unknown.text
    # Only the user agrees to the terms, on a page of Booth's (REQ-APP-17).
    assert client.post(f"/sounds/{made.beat}/share", data={"do": "share"}).status_code == 403
    with library.lib.connect() as conn:
        assert shares.standing(conn) == {}


@pytest.mark.req("REQ-UX-14")
def test_made_by_mph_lists_what_mph_made(client: TestClient, library: demo.Demo) -> None:
    page = client.get("/made")
    assert page.status_code == 200
    assert "mph made 7 sounds." in page.text
    assert "<code>stems(model=htdemucs_ft, part=vocals)</code>" in page.text  # #63
    assert page.text.count("<code>mph catalogue refresh</code>") == 1  # the emptied stem
    assert status_of(page.text) == ""
    crumbs = re.search(r'aria-label="Breadcrumbs">(.*?)</nav>', page.text, re.S)
    assert crumbs is not None and 'href="/sounds"' in crumbs.group(1)


@pytest.mark.req("REQ-APP-07")
@pytest.mark.req("REQ-UX-11")
def test_search_finds_sounds_and_opens_one_by_the_start_of_its_hash(
    client: TestClient, library: demo.Demo
) -> None:
    bass = library.sounds().bass
    exact = client.get(f"/search?q={bass[:10]}")
    assert exact.status_code == 303 and exact.headers["location"] == f"/sounds/{bass}"
    page = client.get("/search?q=bass").text
    assert f'href="/sounds/{bass}"' in page
    assert 'aria-label="Play demo bass 124 Am.wav"' in page


@pytest.mark.req("REQ-APP-11")
def test_the_components_view_shows_each_component(client: TestClient) -> None:
    page = client.get("/components").text
    for shown in ("Badges", "Stars", "Take tabs", "Rating form", "A save that worked", "Empty"):
        assert shown in page
    tone = client.get("/components/tone.wav")
    assert tone.status_code == 200 and tone.headers["content-type"] == "audio/wav"
    assert tone.content[:4] == b"RIFF"
    posted = client.post("/components", headers=HTMX, data={"stars": "3"})
    assert posted.status_code == 200 and "nothing was saved" in posted.text


@pytest.mark.req("REQ-APP-11")
def test_a_take_with_no_badge_leaves_no_gap_for_one(client: TestClient) -> None:
    for take, badged in (("renoise", True), ("fresh-take", False)):
        page = client.get(f"/benchmarks/BM-DEMO-01?take={take}").text
        assert ('class="badges"' in page) is badged, take


@pytest.mark.req("REQ-APP-21")
def test_static_files_are_served_from_the_checkout_and_revalidated(client: TestClient) -> None:
    for address, kind in [
        ("/static/app.js", "text/javascript"),
        ("/static/player.js", "text/javascript"),
        ("/static/app.css", "text/css"),
        ("/static/vendor/htmx/htmx.esm.js", "text/javascript"),
        ("/static/booth.svg", "image/svg+xml"),
    ]:
        answer = client.get(address)
        assert answer.status_code == 200, address
        assert answer.headers["content-type"].startswith(kind), address
        assert answer.headers["cache-control"] == "no-cache", address
        assert answer.headers["content-security-policy"] == guard.CSP
    assert client.get("/static/nothing.js").status_code == 404


@pytest.mark.req("REQ-APP-03")
def test_pages_load_nothing_from_another_origin(client: TestClient) -> None:
    for address in PAGES:
        page = client.get(address).text
        loads = re.sub(r"<a [^>]*>", "", page)  # a link loads nothing until it is followed
        assert not re.search(r'(?:src|href|action)="(?:https?:)?//', loads), address
        assert "<script>" not in page and " style=" not in page, address  # nothing inline


# --- refusals (REQ-APP-16 to REQ-APP-19) ------------------------------------------------


@pytest.mark.req("REQ-APP-16")
@pytest.mark.parametrize("host", ["evil.example:8765", "127.0.0.1:9999", "192.168.1.5:8765"])
def test_another_host_is_refused(booth: server.Booth, host: str) -> None:
    with TestClient(server.create(booth), base_url=f"http://{host}") as other:
        answer = other.get("/projects")
        assert answer.status_code == 403 and "Local use only" in answer.text
        assert answer.headers["content-security-policy"] == guard.CSP
        api = other.get("/api/anything")
        assert api.status_code == 403
        assert api.headers["content-type"] == "application/problem+json"
        assert api.json()["title"] == "Local use only"


@pytest.mark.req("REQ-APP-16")
def test_localhost_by_name_is_answered(booth: server.Booth) -> None:
    with TestClient(server.create(booth), base_url=f"http://localhost:{PORT}") as named:
        assert named.get("/projects").status_code == 200


@pytest.mark.req("REQ-APP-17")
@pytest.mark.parametrize(
    ("headers", "title"),
    [
        ({"Sec-Fetch-Site": "cross-site"}, "Not from Booth"),
        ({"Sec-Fetch-Site": "same-site"}, "Not from Booth"),
        ({"Origin": "http://evil.example"}, "Not from Booth"),
        ({"Sec-Fetch-Site": "same-origin", "Origin": "http://evil.example"}, "Not from Booth"),
        ({}, "Use the API"),
    ],
)
def test_a_change_not_from_booths_pages_is_refused(
    client: TestClient, library: demo.Demo, headers: dict[str, str], title: str
) -> None:
    answer = client.post(
        "/benchmarks/BM-DEMO-01/ratings",
        headers=headers,
        data={"scope": "take", "take": "synth-kit", "score_hash": "x", "stars": "5"},
    )
    assert answer.status_code == 403 and title in answer.text
    with library.lib.connect() as conn:
        assert conn.execute("SELECT count(*) FROM rating WHERE stars = 5").fetchone()[0] == 0


@pytest.mark.req("REQ-APP-17")
def test_an_old_browsers_own_origin_is_enough(client: TestClient) -> None:
    answer = client.post("/components", headers={"Origin": ORIGIN})
    assert answer.status_code == 200


@pytest.mark.req("REQ-APP-19")
def test_a_long_query_is_refused(client: TestClient) -> None:
    answer = client.get("/search?q=" + "a" * (guard.MAX_QUERY + 1))
    assert answer.status_code == 414 and "Address too long" in answer.text


@pytest.mark.req("REQ-APP-19")
def test_a_big_body_is_refused_whether_or_not_it_says_its_length(client: TestClient) -> None:
    big = b"notes=" + b"a" * guard.MAX_BODY
    said = client.post("/components", headers=FROM_A_PAGE, content=big)
    assert said.status_code == 413 and "Too much to send" in said.text

    def pieces() -> Iterator[bytes]:  # sent without a length, so only counting finds it
        yield b"notes="
        for _ in range(guard.MAX_BODY // 1024 + 1):
            yield b"a" * 1024

    streamed = client.post(
        "/benchmarks/BM-DEMO-01/ratings",
        headers={**FROM_A_PAGE, "Content-Type": "application/x-www-form-urlencoded"},
        content=pieces(),
    )
    assert streamed.status_code == 413


@pytest.mark.req("REQ-APP-19")
@pytest.mark.req("REQ-UX-18")
def test_only_the_finalize_form_takes_a_picture(client: TestClient) -> None:
    big = {"picture": ("mine.jpg", b"a" * (guard.MAX_PICTURE + guard.MB))}
    there = client.post("/benchmarks/BM-DEMOT-05/finalize", headers=HTMX, files=big)
    assert there.status_code == 413
    assert "Booth takes at most 26 MB in one request here." in there.text
    small = {"picture": ("mine.jpg", b"a" * guard.MAX_BODY)}
    elsewhere = client.post("/components", headers=FROM_A_PAGE, files=small)
    assert elsewhere.status_code == 413
    assert "Booth takes at most 64 KB in one request here." in elsewhere.text


@pytest.mark.req("REQ-APP-18")
def test_an_error_gives_nothing_away_and_goes_to_the_log(
    booth: server.Booth, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def broken(lib: views.Library, went: object = None) -> views.ProjectsView:
        raise RuntimeError("secret at /Users/someone/library.sqlite")

    monkeypatch.setattr(views, "projects_view", broken)
    log = server.keep_log(tmp_path / "data")
    try:
        with TestClient(server.create(booth), base_url=ORIGIN, raise_server_exceptions=False) as c:
            answer = c.get("/projects")
    finally:
        for handler in list(server.LOG.handlers):
            server.LOG.removeHandler(handler)
            handler.close()
    assert answer.status_code == 500
    assert "Something went wrong" in answer.text
    for leak in ("Traceback", "/Users/", "secret", "RuntimeError"):
        assert leak not in answer.text
    assert answer.headers["content-security-policy"] == guard.CSP
    logged = log.read_text()
    assert "GET /projects failed" in logged and "secret at /Users/someone" in logged


@pytest.mark.req("REQ-APP-18")
def test_the_log_keeps_at_most_three_files_of_10_mb(tmp_path: Path) -> None:
    log = server.keep_log(tmp_path / "data")
    again = server.keep_log(tmp_path / "elsewhere")  # moves it, never logs twice
    try:
        handlers = [h for h in server.LOG.handlers if isinstance(h, logging.Handler)]
        assert len(handlers) == 1
        handler = handlers[0]
        assert isinstance(handler, logging.handlers.RotatingFileHandler)
        assert (handler.maxBytes, handler.backupCount) == (10 * 1024 * 1024, 2)
        assert again == tmp_path / "elsewhere" / "logs" / "app.log"
        assert log.parent.is_dir()
    finally:
        for found in list(server.LOG.handlers):
            server.LOG.removeHandler(found)
            found.close()


def test_a_method_a_view_doesnt_take_is_not_allowed(client: TestClient) -> None:
    answer = client.post("/projects", headers=FROM_A_PAGE)
    assert answer.status_code == 405 and "Not allowed" in answer.text


# --- rating (REQ-UX-04, REQ-UX-05) ------------------------------------------------------


def score_hash(library: demo.Demo, benchmark_id: str, take: str) -> str:
    report = feedback.latest(library.lib.renders, benchmark_id, take)
    assert report is not None
    return str(report["score_hash"])


@pytest.mark.req("REQ-UX-04")
@pytest.mark.req("REQ-APP-04")
def test_saving_a_rating_shows_it_on_the_take_with_a_message(
    client: TestClient, library: demo.Demo
) -> None:
    form = {
        "scope": "take",
        "take": "synth-kit",
        "score_hash": score_hash(library, "BM-DEMO-01", "synth-kit"),
        "stars": "3",
        "status": "",
        "notes": "0:12 the clap is late",
    }
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=HTMX, data=form)
    assert answer.status_code == 200
    assert "Saved your rating for BM-DEMO-01 synth-kit: 3 stars" in answer.text
    assert '<span class="done" data-said>Saved.</span>' in answer.text
    assert 'aria-label="3 stars of 5"' in answer.text  # on its tab
    assert "0:12 the clap is late" in answer.text  # at the top of its ratings
    with library.lib.connect() as conn:  # kept by mph, not the browser
        stars = conn.execute("SELECT stars FROM rating ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert stars == 3


@pytest.mark.req("REQ-UX-04")
def test_a_page_without_scripts_goes_back_to_the_take_after_saving(
    client: TestClient, library: demo.Demo
) -> None:
    form = {
        "scope": "take",
        "take": "synth-kit",
        "score_hash": score_hash(library, "BM-DEMO-01", "synth-kit"),
        "stars": "4",
    }
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=FROM_A_PAGE, data=form)
    assert answer.status_code == 303
    assert answer.headers["location"] == "/benchmarks/BM-DEMO-01?take=synth-kit"


@pytest.mark.req("REQ-UX-04")
def test_zero_stars_clears_a_takes_own_rating(client: TestClient, library: demo.Demo) -> None:
    form = {
        "scope": "take",
        "take": "renoise",
        "score_hash": score_hash(library, "BM-DEMO-01", "renoise"),
        "stars": "0",
    }
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=HTMX, data=form)
    assert answer.status_code == 200
    assert "Cleared your own rating for BM-DEMO-01 renoise." in answer.text
    assert '<span class="done" data-said>Cleared.</span>' in answer.text


@pytest.mark.req("REQ-APP-13")
def test_a_failed_save_says_why_next_to_the_form_and_keeps_the_notes(
    client: TestClient, library: demo.Demo
) -> None:
    form = {
        "scope": "take",
        "take": "synth-kit",
        "score_hash": score_hash(library, "BM-DEMO-01", "synth-kit"),
        "stars": "0",
        "notes": "nothing to clear here",
    }
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=HTMX, data=form)
    assert answer.status_code == 422
    assert "Not saved:" in answer.text
    assert re.search(r'<p class="problem" role="alert">[^<]+</p>', answer.text)
    assert ">nothing to clear here</textarea>" in answer.text


@pytest.mark.req("REQ-APP-13")
@pytest.mark.parametrize("stars", ["²", "9", "many"])
def test_stars_that_cant_be_read_are_refused(
    client: TestClient, library: demo.Demo, stars: str
) -> None:
    form = {
        "scope": "take",
        "take": "synth-kit",
        "score_hash": score_hash(library, "BM-DEMO-01", "synth-kit"),
        "stars": stars,
        "notes": "kept",
    }
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=HTMX, data=form)
    assert answer.status_code == 422
    assert "Not saved:" in answer.text and ">kept</textarea>" in answer.text


@pytest.mark.req("REQ-APP-13")
def test_a_save_for_a_render_that_has_gone_says_to_render_it_again(client: TestClient) -> None:
    form = {"scope": "take", "take": "synth-kit", "score_hash": "0" * 16, "stars": "3"}
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=HTMX, data=form)
    assert answer.status_code == 422 and "render it again" in answer.text


@pytest.mark.req("REQ-UX-05")
def test_rating_every_take_covers_each_rendered_take(client: TestClient) -> None:
    form = {"scope": "all", "take": "", "score_hash": "", "stars": "2", "status": "unresolved"}
    answer = client.post("/benchmarks/BM-DEMO-01/ratings", headers=HTMX, data=form)
    assert answer.status_code == 200
    assert "Saved your rating for every take of BM-DEMO-01: 2 stars, unresolved." in answer.text
    whole = re.search(r'aria-labelledby="rating-all-heading">.*?</section>', answer.text, re.S)
    assert whole is not None and "for renoise, supercollider and synth-kit" in whole.group(0)
    assert views.listed(["a"]) == "a" and views.listed(["a", "b"]) == "a and b"


# --- Renoise (REQ-UX-09) ----------------------------------------------------------------


@pytest.mark.req("REQ-UX-09")
def test_open_in_renoise_opens_the_takes_own_song(client: TestClient, library: demo.Demo) -> None:
    answer = client.post("/benchmarks/BM-DEMO-01/renoise", headers=HTMX, data={"take": "renoise"})
    assert answer.status_code == 200
    assert "Opening BM-DEMO-01.xrns in Renoise." in answer.text
    opened = [call for call in library.runner.calls if call[-1].endswith("BM-DEMO-01.xrns")]
    assert opened, library.runner.calls
    plain = client.post(
        "/benchmarks/BM-DEMO-01/renoise", headers=FROM_A_PAGE, data={"take": "renoise"}
    )
    assert plain.status_code == 303


@pytest.mark.req("REQ-UX-09")
def test_open_in_renoise_says_why_it_couldnt(client: TestClient, library: demo.Demo) -> None:
    answer = client.post(
        "/benchmarks/BM-DEMO-01/renoise", headers=HTMX, data={"take": "supercollider"}
    )
    assert answer.status_code == 502
    said = "Couldn't open it in Renoise: BM-DEMO-01 supercollider has no Renoise song"
    assert said in html.unescape(answer.text)
    assert library.runner.calls == []


@pytest.mark.req("REQ-UX-09")
@pytest.mark.req("REQ-APP-13")
def test_when_renoise_wont_open_the_take_says_why_next_to_its_button(
    library: demo.Demo,
) -> None:
    failing = FakeRunner(responses={"open": Result(1, stderr="Renoise isn't installed")})
    booth = server.Booth(library.lib, failing, PORT, library.cfg)
    with TestClient(server.create(booth), base_url=ORIGIN) as client:
        answer = client.post(
            "/benchmarks/BM-DEMO-01/renoise", headers=HTMX, data={"take": "renoise"}
        )
    assert answer.status_code == 502
    form = re.search(r'action="/benchmarks/BM-DEMO-01/renoise".*?</form>', answer.text, re.S)
    assert form is not None
    assert "Renoise isn&#39;t installed" in form.group(0) and 'role="alert"' in form.group(0)


# --- audio and saved copies (REQ-APP-19, REQ-FBK-09) ------------------------------------


@pytest.mark.req("REQ-APP-19")
def test_a_take_streams_from_disk_with_byte_ranges(client: TestClient, library: demo.Demo) -> None:
    found = views.benchmark_view(library.lib, "BM-DEMO-01")
    assert found is not None and found.chosen is not None and found.chosen.play is not None
    whole = client.get(found.chosen.play.src)
    assert whole.status_code == 200
    assert whole.headers["content-type"] == "audio/wav"
    assert whole.headers["accept-ranges"] == "bytes"
    part = client.get(found.chosen.play.src, headers={"Range": "bytes=0-99"})
    assert part.status_code == 206 and part.content == whole.content[:100]
    stem = found.chosen.sounds[0].stem
    assert stem is not None and client.get(stem.src).status_code == 200


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-APP-09")
def test_every_button_that_is_off_points_at_the_note_that_says_why(
    client: TestClient, library: demo.Demo
) -> None:
    report = feedback.latest(library.lib.renders, "BM-DEMO-01", "renoise")
    assert report is not None
    folder = library.lib.renders / "BM-DEMO-01" / str(report["score_hash"])
    (folder / "sounds" / "ohh.wav").unlink()
    (folder / "stems" / "kick.wav").unlink()
    (library.root / "sounds" / "Demo Kit" / "demo clap.wav").unlink()
    trial = feedback.latest(library.lib.renders, "BM-DEMO-02", "supercollider")
    assert trial is not None
    rendered = library.lib.renders / "BM-DEMO-02" / str(trial["score_hash"])
    (rendered / "sounds" / "chh.wav").unlink()
    for address in (
        "/benchmarks/BM-DEMO-01?take=renoise",  # a sound, a part and a sample gone
        "/benchmarks/BM-DEMO-02?take=renoise",  # pruned: the take and its parts
        "/benchmarks/BM-DEMO-02?take=supercollider",  # a trial, and one of its sounds gone
        "/components",
    ):
        text = client.get(address).text
        off = re.findall(r'aria-disabled="true"[^>]*aria-describedby="([^"]+)"', text)
        ids = set(re.findall(r'\bid="([^"]+)"', text))
        assert off and set(off) <= ids, address
    page = client.get("/benchmarks/BM-DEMO-01?take=renoise").text
    assert page.count("data-gone") == 2  # one note for the render, one for the library
    assert "Render stems again" in page and "mph catalogue scan" in page


@pytest.mark.req("REQ-APP-19")
@pytest.mark.req("REQ-FBK-05")
def test_a_renders_own_sound_for_a_voice_is_served(client: TestClient, library: demo.Demo) -> None:
    """A plug-in voice's sound is the hit its render kept, not a catalogue
    sound (Dean, 2026-12-19: BM-LTFS-05's "sound" didn't play)."""
    found = views.benchmark_view(library.lib, "BM-DEMO-01")
    assert found is not None and found.chosen is not None
    hat = found.chosen.sounds[3]
    assert hat.voice == "ohh" and hat.alone is not None
    answer = client.get(hat.alone.src)
    assert answer.status_code == 200 and answer.content[:4] == b"RIFF"
    assert client.get(hat.alone.src.replace("ohh.wav", "rim.wav")).status_code == 404


@pytest.mark.req("REQ-APP-19")
@pytest.mark.parametrize(
    "address",
    [
        "/audio/renders/BM-DEMO-01/0000000000000000/take.wav",
        "/audio/renders/BM-DEMO-01/{hash}/../../secrets.wav",
        "/audio/renders/BM-DEMO-01/{hash}/not-in-the-report.wav",
        "/audio/renders/BM-DEMO-01/{hash}/sounds/rim.wav",
        "/audio/renders/BM-DEMO-01/{hash}/sounds/..%2Freport.json",
    ],
)
def test_only_files_a_report_lists_are_served(
    client: TestClient, library: demo.Demo, address: str
) -> None:
    render = feedback.latest(library.lib.renders, "BM-DEMO-01", "renoise")
    assert render is not None
    answer = client.get(address.format(hash=render["score_hash"]))
    assert answer.status_code == 404


@pytest.mark.req("REQ-APP-19")
def test_a_sound_is_served_by_its_hash_only(client: TestClient, library: demo.Demo) -> None:
    found = views.benchmark_view(library.lib, "BM-DEMO-01")
    assert found is not None and found.chosen is not None
    alone = found.chosen.sounds[0].alone
    assert alone is not None
    answer = client.get(alone.src)
    assert answer.status_code == 200 and answer.content[:4] == b"RIFF"
    assert client.get("/audio/sounds/not-a-hash").status_code == 404
    assert client.get("/audio/sounds/" + "f" * 64).status_code == 404
    digest = alone.src.rsplit("/", 1)[1]
    with library.lib.connect() as conn:
        path = provenance.locate(conn, library.lib.data_dir, digest)
    assert path is not None
    path.unlink()
    gone = client.get(alone.src)
    assert gone.status_code == 410 and "rescan" in gone.text


@pytest.mark.req("REQ-APP-19")
def test_a_sound_that_cant_be_decoded_says_so(client: TestClient, library: demo.Demo) -> None:
    with library.lib.connect() as conn:
        digest, rel = conn.execute(
            "SELECT asset_hash, rel_path FROM source_file LIMIT 1"
        ).fetchone()
        played = provenance.locate(conn, library.lib.data_dir, digest)
        assert played is not None
        played.rename(played.with_suffix(".aif"))
        conn.execute(
            "UPDATE source_file SET rel_path = ? WHERE rel_path = ?",
            (str(Path(rel).with_suffix(".aif")), rel),
        )
        conn.commit()
    answer = client.get(f"/audio/sounds/{digest}")
    assert answer.status_code == 415 and "Can't play this" in html.unescape(answer.text)


@pytest.mark.req("REQ-FBK-09")
def test_saving_the_delivered_file_keeps_it_as_made(client: TestClient, library: demo.Demo) -> None:
    found = views.benchmark_view(library.lib, "BM-DEMO-01")
    assert found is not None and found.chosen is not None and found.chosen.saved is not None
    saved = found.chosen.saved
    answer = client.get(saved.audio)
    assert answer.status_code == 200
    assert answer.headers["content-disposition"].startswith("attachment; filename=")
    assert answer.headers["cache-control"] == "no-store"
    assert answer.content[:4] == b"RIFF"
    assert client.get(saved.audio.rsplit("/", 1)[0] + "/other.wav").status_code == 404


@pytest.mark.req("REQ-FBK-09")
def test_saving_a_bundle_streams_one_zip_of_the_length_it_says(
    client: TestClient, library: demo.Demo
) -> None:
    found = views.benchmark_view(library.lib, "BM-DEMO-01")
    assert found is not None and found.chosen is not None and found.chosen.saved is not None
    answer = client.get(found.chosen.saved.bundle)
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "application/zip"
    assert int(answer.headers["content-length"]) == len(answer.content)
    assert "filename*=UTF-8''BM-DEMO-01" in answer.headers["content-disposition"]
    with zipfile.ZipFile(io.BytesIO(answer.content)) as made:
        names = made.namelist()
        assert made.testzip() is None
    assert any(name.endswith(".wav") for name in names)
    gone = client.get("/save/BM-DEMO-01/0000000000000000/bundle.zip")
    assert gone.status_code == 404


def test_a_saved_name_is_safe_for_every_browser() -> None:
    headers = server.saved_as('BM-01 "Café" take.wav')
    assert headers["Content-Disposition"] == (
        'attachment; filename="BM-01 -Caf-- take.wav"; '
        "filename*=UTF-8''BM-01%20%22Caf%C3%A9%22%20take.wav"
    )


@pytest.mark.req("REQ-FBK-09")
def test_a_save_streams_what_is_written_a_few_pieces_ahead() -> None:
    def write(sink: Sink) -> None:
        for n in range(20):
            sink.write(bytes([n]) * 3)

    assert b"".join(server.streamed(write, depth=2)) == b"".join(bytes([n]) * 3 for n in range(20))


@pytest.mark.req("REQ-FBK-09")
def test_a_save_that_fails_part_way_passes_the_error_on() -> None:
    def broken(sink: Sink) -> None:
        sink.write(b"start")
        raise OSError("the disk went away")

    pieces = server.streamed(broken)
    assert next(pieces) == b"start"
    with pytest.raises(OSError, match="the disk went away"):
        next(pieces)


@pytest.mark.req("REQ-FBK-09")
def test_a_save_stops_making_the_file_when_the_browser_stops() -> None:
    stopped = threading.Event()

    def endless(sink: Sink) -> None:
        try:
            while True:
                sink.write(b"x" * 10)
        except OSError:
            stopped.set()
            raise

    pieces = server.streamed(endless, depth=1)
    assert next(pieces) == b"x" * 10
    pieces.close()  # the browser stopped the save
    assert stopped.wait(timeout=5)


@pytest.mark.req("REQ-APP-15")
@pytest.mark.req("REQ-APP-05")
def test_the_page_of_a_long_list_is_in_its_address(big: demo.Demo) -> None:
    with TestClient(server.create(live.booth(big, PORT)), base_url=ORIGIN) as c:
        second = c.get("/projects/demo-many-benchmarks?page=2").text
        assert "Page 2 of 2: 51 to 51 of 51" in second
        assert '<a href="/projects/demo-many-benchmarks" rel="prev">Previous page</a>' in second
        first = c.get("/projects/demo-many-benchmarks?page=nonsense").text
        assert "Page 1 of 2: 1 to 50 of 51" in first
        assert 'href="/projects/demo-many-benchmarks?page=2" rel="next"' in first
        odd = c.get("/projects/demo-many-benchmarks?page=²").text  # a digit, though not a number
        assert "Page 1 of 2: 1 to 50 of 51" in odd
        found = c.get("/search?q=pattern&page=2").text
        assert "Page 2 of 2" in found and 'href="/search?q=pattern" rel="prev"' in found
