"""A track made into a release in Booth (spec/components/companion-app.md, REQ-UX-18): the
page, what each of its buttons does, and what is kept (spec/components/release.md)."""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
import zipfile
from collections.abc import Sequence
from dataclasses import dataclass
from html import unescape
from pathlib import Path

import httpx2 as httpx
import pytest
from starlette.testclient import TestClient

from mph import jpeg
from mph.app import demo, server
from mph.app.demo_release import OUTSIDE, PULL, Tools, picture
from mph.app.jobs import Jobs, Key, Progress, Step
from mph.bench import covers, releases
from mph.catalogue import shares
from mph.proc import Result
from tests.app import forms, live
from tests.app.conftest import FROM_A_PAGE, ORIGIN, PORT
from tests.fakes import FakeRunner

TRACK = "BM-DEMOT-05"
ADDRESS = f"/benchmarks/{TRACK}/finalize"
HTMX = {**FROM_A_PAGE, "HX-Request": "true"}
TITLE = "Demo track, the whole track"

pytestmark = pytest.mark.req("REQ-UX-18")


def words(page: str) -> str:
    """What a page says, without its marks and with plain quotes."""
    said = unescape(re.sub(r"<[^>]+>", " ", page))
    return re.sub(r"\s+", " ", said).replace("\N{RIGHT SINGLE QUOTATION MARK}", "'")


@dataclass
class Desk:
    """Somebody at the page of the demo's track."""

    client: TestClient
    booth: server.Booth
    library: demo.Demo
    take: str = "renoise"

    @property
    def address(self) -> str:
        return f"{ADDRESS}?take={self.take}"

    @property
    def tools(self) -> Tools:
        assert self.library.runner.tools is not None
        return self.library.runner.tools

    @property
    def folder(self) -> Path:
        """Where the release is kept."""
        return releases.folder(self.library.cfg.data_dir, TRACK)

    @property
    def typed(self) -> releases.Release:
        return releases.load(self.library.cfg.data_dir, TRACK)

    def page(self) -> str:
        found = self.client.get(self.address)
        assert found.status_code == 200
        return found.text

    def form(self) -> dict[str, str]:
        return forms.filled(self.page(), "finalize")

    def press(
        self, do: str, given: tuple[str, bytes] | None = None, /, **typed: str | None
    ) -> httpx.Response:
        """Sends the form as the page has it, but for what was ``typed`` (None unticks) and
        a picture that is ``given``."""
        fields = {**self.form(), **typed, "do": do}
        sent = {name: value for name, value in fields.items() if value is not None}
        files = {"picture": given or ("", b"")}  # a browser sends an empty one
        return self.client.post(self.address, data=sent, files=files, headers=HTMX)

    def ended(self, kind: str) -> Progress:
        """How its work went, once it has ended."""
        deadline = time.monotonic() + 20
        while (found := self.booth.desk.jobs.look((kind, TRACK))) is None or not found.ended:
            assert time.monotonic() < deadline, found
            time.sleep(0.01)
        return found

    def with_covers(self, **typed: str | None) -> None:
        assert self.press("covers:0", cover_from="drawn", **typed).status_code == 200
        assert not self.ended("covers").failed

    def finalized(self, **typed: str | None) -> Progress:
        answer = self.press("finalize", **typed)
        assert "Before it can be" not in answer.text, words(answer.text)
        return self.ended("release")

    def zips(self) -> list[Path]:
        return sorted(self.library.home.rglob("*.zip"))

    def asked(self) -> tuple[str, ...]:
        """The words of the last `mph deliver`."""
        return [call for call in self.library.runner.calls if "deliver" in call][-1]

    def trial(self) -> None:
        """Leaves its master alone of the track's render, as a first listen does."""
        (folder,) = (self.library.lib.renders / TRACK).iterdir()
        report = json.loads((folder / "report.json").read_text("utf-8"))
        report["trial"], report["files"]["stems"] = True, []
        (folder / "report.json").write_text(json.dumps(report), "utf-8")
        shutil.rmtree(folder / "stems")


@pytest.fixture
def desk(client: TestClient, booth: server.Booth, library: demo.Demo) -> Desk:
    return Desk(client, booth, library)


# --- what the form starts with ---------------------------------------------------------------


@pytest.mark.req("REQ-REL-05")
def test_the_form_starts_with_what_mph_knows_and_says_where_from(desk: Desk) -> None:
    found = desk.form()
    assert found["title"] == TITLE and found["bpm"] == "120" and found["mix"] == "Club master"
    assert (found["artist"], found["genre"], found["year"]) == (demo.ARTIST, "House", "2026")
    assert found["label"] == "Demo Records" and found["to"] == "~/Downloads"
    assert found["key"] == found["album"] == found["tags"] == ""
    assert (found["version"], found["offer"]) == ("render", "on")
    assert "stems" not in found  # they are rendered only for someone who wants them
    assert "cover_from" not in found  # it has to be said
    said = words(desk.page())
    for value in (
        "Title from its score",
        "Artist from [release] in your config",
        "Genre from [release] in its project",
        "Label as in your last release",
        "Year from the day it was rendered",
        "With its stems (1 of its 4 parts, 1 MB unpacked; the rest play a recording)",
        "take renoise , or supercollider , synth-kit",
    ):
        assert value in said, value
    assert "Finalized" not in said and "The finished track" not in said


@pytest.mark.req("REQ-REL-02")
@pytest.mark.req("REQ-REL-03")
def test_the_text_for_its_page_is_there_to_read_first(desk: Desk) -> None:
    text = desk.form()["text"]
    assert text.startswith("A made-up 16-bar track, and the two blocks cut from it.\n\nHouse, ")
    assert '- Kick: "demo kick" from Demo Kit, kick' in text.splitlines()
    desk.take = "supercollider"  # a take with no render yet has no sounds to credit
    assert "Kick" not in desk.form()["text"]
    assert "Its sounds are credited here once it is rendered." in words(desk.page())


def test_the_address_of_a_block_leads_to_its_whole_track(client: TestClient) -> None:
    answer = client.get("/benchmarks/BM-DEMOT-01/finalize?take=renoise")
    assert (answer.status_code, answer.headers["location"]) == (303, f"{ADDRESS}?take=renoise")
    assert client.get(ADDRESS).status_code == 200  # without a take: the newest one rendered
    assert client.get(f"{ADDRESS}?take=nope").status_code == 200


def test_only_a_mastered_track_can_be_finalized(client: TestClient) -> None:
    answer = client.get("/benchmarks/BM-DEMO-01/finalize")
    assert answer.status_code == 404
    assert "BM-DEMO-01 isn't mastered, and only a mastered track" in words(answer.text)
    assert client.get("/benchmarks/BM-NOPE-00/finalize").status_code == 404


def test_a_take_says_where_it_is_finalized(client: TestClient) -> None:
    def link(address: str) -> list[str]:
        return re.findall(
            r'<a class="button" href="([^"]+/finalize[^"]*)"', client.get(address).text
        )

    assert link(f"/benchmarks/{TRACK}?take=renoise") == [f"{ADDRESS}?take=renoise"]
    assert link(f"/benchmarks/{TRACK}?take=supercollider") == [f"{ADDRESS}?take=supercollider"]
    assert link("/benchmarks/BM-DEMOT-01") == [f"{ADDRESS}?take=renoise"]  # a block: its track
    assert link("/benchmarks/BM-DEMO-01") == []  # it isn't mastered


@pytest.mark.req("REQ-REL-11")
def test_what_stays_on_this_computer_is_said_before_a_release_is_made(desk: Desk) -> None:
    section, _, edited = stays(desk.page()).partition("Edited in mph")
    assert edited
    assert "aren't to be passed on by themselves: 4 recordings, and the stems" in words(section)
    assert [words(row).strip() for row in re.findall(r"<li>.*?</li>", section)] == [
        "demo kick from Demo Kit Kick · own recording",
        "demo clap from Demo Kit Clap · own recording",
        "demo hat open from Demo Kit Open hats · 0 to 0.2 s of it · own recording",
        "demo hat open from Demo Kit what mph made the sound of open hats from · own recording",
    ]
    desk.take = "supercollider"  # never rendered, so nobody knows yet
    said = words(desk.page())
    assert "The recordings it plays are listed here once it is rendered." in said
    assert "With its stems (one for each part, but for those that play a recording)" in said


def stays(page: str) -> str:
    """The form's part that says what stays on this computer."""
    start = page.index('<h2 id="stays-heading">')
    return page[start : page.index("</section>", start)]


@pytest.mark.req("REQ-CAT-13")
def test_an_edited_sound_goes_into_the_zip_once_its_terms_are_agreed_to(desk: Desk) -> None:
    def button(do: str) -> str:
        """What the button of the one edited sound sends."""
        (found,) = re.findall(rf'name="do" value="({do}:[0-9a-f]{{64}})"', stays(desk.page()))
        return str(found)

    section = stays(desk.page())
    edited = "Edited in mph demo hat open from Demo Kit Open hats · 0 to 0.2 s of it"
    assert f"{edited} · own recording Mine to share" in words(section)
    assert shares.TERMS in words(section) and "Take it back" not in section
    agreed = desk.press(button("share"), genre="Electro")
    assert 'It goes into the zip: 0 to 0.2 s of "demo hat open" from Demo Kit.' in words(
        agreed.text
    )
    assert desk.typed.said["genre"] == "Electro"  # as every button does, it saved the form
    section = stays(agreed.text)
    assert "by themselves: 3 recordings, and the stems" in words(section)
    assert "Yours to share since" in words(section) and "I agree" not in section
    assert "2 of its 4 parts" in words(agreed.text)
    assert not desk.finalized(cover_from="none", stems="on").failed
    (made,) = desk.zips()
    with zipfile.ZipFile(made) as whole:
        inside = {name.partition("/")[2] for name in whole.namelist()}
    assert {"stems/chh.wav", "stems/ohh.wav"} <= inside
    assert [name.split("/")[1] for name in inside if name.startswith("samples/")] == ["ohh"]

    back = desk.press(button("unshare"))
    assert 'It stays out of the zip: 0 to 0.2 s of "demo hat open"' in words(back.text)
    assert "by themselves: 4 recordings" in words(back.text) and "I agree" in back.text


@pytest.mark.req("REQ-CAT-13")
def test_a_sound_as_it_was_found_cant_be_marked_from_the_form(desk: Desk) -> None:
    report = json.loads(next(desk.library.lib.renders.glob(f"{TRACK}/*/report.json")).read_text())
    kick = next(entry["hash"] for entry in report["kit"] if entry["voice"] == "kick")
    refused = desk.press(f"share:{kick}")
    assert "is as it was found: only a sound that was edited in mph" in words(refused.text)
    assert "by themselves: 4 recordings" in words(refused.text)


def test_a_sound_that_may_not_be_released_is_named_first(desk: Desk) -> None:
    with desk.library.lib.connect() as conn, conn:
        conn.execute("UPDATE source SET licence = ?", ("cc-by-nc",))
    page = words(desk.page())
    not_allowed = page.index("has a licence that doesn't allow a release: CC BY-NC")
    assert page.index("demo kick") < not_allowed < page.index("On a DJ's player")


# --- what is kept ----------------------------------------------------------------------------


@pytest.mark.req("REQ-REL-05")
def test_a_field_left_alone_follows_the_track(desk: Desk) -> None:
    answer = desk.press("save", title="My own title", album="An album")
    assert answer.status_code == 200 and "Saved." in answer.text
    assert desk.typed.said == {
        "title": "My own title", "album": "An album", "label": "Demo Records",
    }  # fmt: skip
    assert f"typed for this release; its score says {TITLE}" in words(desk.page())
    project = desk.library.root / "projects" / "demo-track" / "project.toml"
    project.write_text(project.read_text().replace('"House"', '"Electro"'))
    assert desk.form()["genre"] == "Electro" and desk.form()["title"] == "My own title"
    desk.press("save", title=TITLE, genre="")  # back to the score's, and left empty for good
    assert "title" not in desk.typed.said and desk.typed.said["genre"] == ""
    assert desk.form()["genre"] == ""


@pytest.mark.parametrize(
    ("field", "value", "said"),
    [
        ("bpm", "fast", "Tempo (BPM) is a number from 20 to 400"),
        ("title", " ", "A track needs a title"),
        ("year", "soon", "Year is"),
        ("track", "0", "Track number is"),
    ],
)
def test_a_field_that_cant_be_used_is_named_and_nothing_is_saved(
    desk: Desk, field: str, value: str, said: str
) -> None:
    answer = desk.press("finalize", **{field: value, "album": "Still here"})
    assert answer.status_code == 422
    assert said in words(answer.text) and f'href="#finalize-{field}"' in answer.text
    assert f'id="finalize-{field}-wrong"' in answer.text and "data-failed" in answer.text
    again = forms.filled(answer.text, "finalize")
    assert again["album"] == "Still here" and again[field] == value  # as it was typed
    assert not (desk.folder / releases.FILE).exists()
    assert desk.booth.desk.jobs.look(("release", TRACK)) is None
    opens = '<details data-section="finalize-more" open>' in answer.text
    assert opens == (field == "track")  # what is folded away opens to show it


@pytest.mark.req("REQ-REL-05")
def test_the_text_is_mphs_until_it_is_changed_and_can_be_again(desk: Desk) -> None:
    before = desk.form()["text"]
    assert 'value="mine"' not in desk.page()  # there is nothing to go back to
    mine = before.replace("House, 120 BPM", "House at 120").replace("\n", "\r\n")  # a browser's
    desk.press("save", text=mine)
    assert desk.form()["text"] == before.replace("House, 120 BPM", "House at 120")
    desk.press("save", genre="Electro")
    assert "House at 120" in desk.form()["text"]  # whatever changes in the track
    answer = desk.press("mine")
    assert "The text is mph's own again." in words(answer.text)
    assert desk.form()["text"] == before.replace("House, 120 BPM", "Electro, 120 BPM")


@pytest.mark.req("REQ-REL-05")
def test_what_it_is_about_can_be_changed_and_the_facts_still_follow(desk: Desk) -> None:
    before = desk.form()["text"]
    about = before.split("\n\n")[0]
    desk.press("save", text=before.replace(about, "Eight bars of rain on a window."))
    assert desk.typed.said["about"] == "Eight bars of rain on a window." and not desk.typed.text
    desk.press("save", genre="Electro")
    assert desk.form()["text"].startswith("Eight bars of rain on a window.\n\nElectro, 120 BPM")


def test_a_choice_that_has_no_file_yet_is_kept(desk: Desk) -> None:
    desk.press("save", version="own", cover_from="own")
    assert (desk.form()["version"], desk.form()["cover_from"]) == ("own", "own")
    desk.press("save", version="render", cover_from="none")
    assert (desk.form()["version"], desk.form()["cover_from"]) == ("render", "none")
    assert "stems" not in desk.form() and desk.typed.said["artwork"] == ""


def test_a_release_that_cant_be_read_says_which_file(desk: Desk) -> None:
    desk.press("save", title="Kept")
    (desk.folder / releases.FILE).write_text('{"said": 1, "nothing": "mph wrote"}')
    for answer in (
        desk.client.get(ADDRESS),
        desk.client.post(ADDRESS, data={"do": "save"}, headers=HTMX),
    ):
        assert answer.status_code == 500
        assert f"release.json in data_dir/releases/{TRACK}" in words(answer.text)
        assert str(desk.folder) not in answer.text


def test_it_works_without_javascript(desk: Desk) -> None:
    fields = {**desk.form(), "do": "save", "title": "No script"}
    answer = desk.client.post(desk.address, data=fields, headers=FROM_A_PAGE)
    assert (answer.status_code, answer.headers["location"]) == (303, desk.address)
    assert desk.form()["title"] == "No script"
    fields |= {"do": "finalize"}  # and without a cover, the page says what is missing
    answer = desk.client.post(desk.address, data=fields, headers=FROM_A_PAGE)
    assert answer.status_code == 200 and "Say where its cover comes from" in answer.text


# --- the cover -------------------------------------------------------------------------------


@pytest.mark.req("REQ-REL-07")
@pytest.mark.req("REQ-REL-08")
@pytest.mark.req("REQ-APP-26")
def test_six_covers_are_drawn_and_each_is_shown_when_it_is_there(
    desk: Desk, held: threading.Semaphore
) -> None:
    assert "this fetches Setart from https://github.com/dnk8n/setart" in words(desk.page())
    answer = desk.press("covers:0", cover_from="drawn", title="Typed too")
    assert "Drawing six covers." in answer.text and desk.typed.said["title"] == "Typed too"
    asks = f"{ADDRESS}/progress/covers?take=renoise"
    assert f'hx-get="{asks}" hx-trigger="every 1s"' in answer.text
    held.release(4)  # its first word, and three covers
    there: list[str] = []
    while len(there) < 3:
        part = desk.client.get(asks)
        there = re.findall(r'<img src="([^"]+)"', part.text)
        assert "Drawing covers…" in part.text and "HX-Retarget" not in part.headers
        assert "<html" not in part.text
    small = desk.client.get(there[2])
    assert jpeg.frame_of(small.content) is not None
    assert small.headers["content-type"] == "image/jpeg"
    held.release(10)
    assert not desk.ended("covers").failed
    whole = desk.client.get(asks)  # once it has ended, all of the page
    assert whole.headers["HX-Retarget"] == whole.headers["HX-Reselect"] == "#main"
    assert "The covers are drawn." in whole.text and "Draw six more" in whole.text
    assert 'value="covers:6"' in whole.text  # the next six
    assert "fetches Setart" not in whole.text  # it is here now
    assert desk.client.get(f"{ADDRESS}/covers/9").status_code == 404


@pytest.mark.req("REQ-REL-07")
def test_the_picked_cover_is_kept_and_an_older_ones_are_drawn_afresh(desk: Desk) -> None:
    desk.with_covers()
    desk.press("save", cover="4")
    assert desk.form()["cover"] == "4" and covers.is_drawn(desk.typed)
    assert "Cover: drawn from the track by Setart" in desk.form()["text"]
    desk.press("save", title="Another title")  # a cover has its title in it
    page = desk.page()
    assert "The track has changed since these were drawn." in page
    assert 'value="covers:0"' in page and "Draw them again" in page
    desk.press("save", cover_from="none")
    assert "cover" not in desk.form() and desk.typed.drawn is None
    assert "Setart" not in desk.form()["text"]


@pytest.mark.req("REQ-REL-08")
def test_covers_that_cant_be_drawn_say_why(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo.DemoRunner, "which", lambda self, name: None)
    desk.press("covers:0", cover_from="drawn")
    assert desk.ended("covers").failed
    page = words(desk.page())
    assert "No covers drawn: " in page and "git" in page


@pytest.mark.req("REQ-REL-06")
def test_a_picture_of_ones_own_is_kept_and_shown_as_it_is_used(desk: Desk) -> None:
    mine = picture(jpeg.SMALLEST, "mine")
    answer = desk.press("save", ("holiday.JPG", mine), cover_from="own")
    assert answer.status_code == 200 and desk.typed.said["artwork"] == covers.GIVEN
    (address,) = re.findall(r'<img class="own-picture" src="([^"]+)"', answer.text)
    assert desk.client.get(address.replace("&amp;", "&")).content == mine
    assert "Bandcamp takes" not in answer.text
    small = desk.press("save", ("holiday.jpg", picture(600, "smaller")))
    assert "600 x 600" in words(small.text)  # said, and used all the same
    (other,) = re.findall(r'<img class="own-picture" src="([^"]+)"', small.text)
    assert other != address  # so a browser fetches the new one
    refused = desk.press("save", ("notes.txt", b"not a picture"), title="Kept")
    assert refused.status_code == 422 and 'id="finalize-picture-wrong"' in refused.text
    assert (desk.folder / covers.GIVEN).read_bytes() == picture(600, "smaller")
    assert forms.filled(refused.text, "finalize")["title"] == "Kept"


# --- where it goes ---------------------------------------------------------------------------


def test_the_macs_window_chooses_a_folder_or_a_file(desk: Desk) -> None:
    answer = desk.press("choose:to", title="Typed before")
    assert "Chose Music." in answer.text and desk.form()["to"] == "~/Music"
    assert desk.typed.said["title"] == "Typed before"  # every button saves the form
    desk.press("choose:own", version="own")
    assert (desk.form()["version"], desk.form()["own"]) == ("own", "~/Music/my own mix.wav")
    desk.tools.closes_windows = True
    assert "Nothing was chosen." in desk.press("choose:to").text
    assert desk.form()["to"] == "~/Music"


@pytest.mark.req("REQ-APP-25")
def test_whoever_tries_the_demo_has_their_own_windows_and_finds_what_they_made(
    library: demo.Demo, tmp_path: Path
) -> None:
    """Dean, 2026-12-30: no window opened, and the bundle was nowhere to be found."""
    me, chosen = tmp_path / "me", tmp_path / "me" / "New set"
    chosen.mkdir(parents=True)
    mac = FakeRunner(
        on_path={"osascript": "/usr/bin/osascript", "open": "/usr/bin/open"},
        responses={"osascript": Result(0, f"{chosen}/\n")},
    )
    assert library.runner.tools is not None
    library.runner.tools.mac = mac
    booth = server.Booth(
        *(library.lib, library.runner, PORT, library.cfg), home=library.home, tilde=me
    )
    with TestClient(server.create(booth), base_url=ORIGIN) as client:
        desk = Desk(client, booth, library)
        assert "Chose New set." in desk.press("choose:to").text
        ((window, _),) = mac.calls
        assert window[0] == "osascript" and window[-1] == str(me)  # it opens where they are
        assert desk.form()["to"] == "~/New set"
        assert not desk.finalized(cover_from="none").failed
        (made,) = chosen.glob("*.zip")
        assert f"{made.name} is in ~/New set" in words(desk.page())
        client.post(desk.address, data={"do": "show"}, headers=HTMX)
        assert mac.calls[-1] == (("open", "-R", str(made)), False)
        opened = client.post(
            f"/benchmarks/{TRACK}/renoise", data={"take": "renoise"}, headers=FROM_A_PAGE
        )
        assert "the demo's songs are made up" in words(opened.text)  # nothing says that it opened
        mac.on_path.clear()
        assert "Choose…" not in desk.page()  # a computer without such windows
    assert desk.zips() == []  # none in the demo's own home, where nobody would look


def test_without_the_macs_windows_a_path_is_typed(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "Choose…" in desk.page()
    monkeypatch.setattr(demo.DemoRunner, "which", lambda self, name: None)
    assert "Choose…" not in desk.page()


def test_a_window_that_wont_open_says_why_beside_the_field(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Tools, "_window", lambda self, kind: Result(1, stderr="no display"))
    answer = desk.press("choose:to")
    assert "couldn't open the window to choose a folder: no display" in words(answer.text)
    assert 'id="finalize-to-wrong"' in answer.text


@pytest.mark.parametrize(
    ("typed", "field", "said"),
    [
        ({}, "cover_from", "Say where its cover comes from, or that it has none"),
        ({"cover_from": "drawn"}, "cover", "Draw some covers and pick one"),
        ({"cover_from": "own"}, "picture", "Choose your picture"),
        ({"cover_from": "none", "to": "Music"}, "to", "Write a whole path, such as ~/Documents"),
        ({"cover_from": "none", "version": "own"}, "own", "Say which file it is"),
        (
            {"cover_from": "none", "version": "own", "own": "~/no.wav"},
            "own",
            "There's no file at ~/no.wav",
        ),
        (
            {"cover_from": "none", "version": "own", "own": "~/no.wav", "project_file": "x.xrns"},
            "project_file",
            "Write a whole path, such as ~/Music/my mix.wav",
        ),
    ],
)
def test_finalize_says_what_is_missing_and_starts_nothing(
    desk: Desk, typed: dict[str, str], field: str, said: str
) -> None:
    answer = desk.press("finalize", title="Kept", **typed)
    assert answer.status_code == 200
    assert said in words(answer.text) and f'href="#finalize-{field}"' in answer.text
    assert f'id="finalize-{field}' in answer.text  # the place it leads to
    assert desk.booth.desk.jobs.look(("release", TRACK)) is None and desk.zips() == []
    assert desk.typed.said["title"] == "Kept"  # what was typed is saved all the same


def test_a_folder_has_to_be_one(desk: Desk) -> None:
    file = desk.library.home / "a file"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.touch()
    answer = desk.press("finalize", cover_from="none", to="~/a file")
    assert "~/a file isn't a folder" in words(answer.text)


# --- the release -----------------------------------------------------------------------------


@pytest.mark.req("REQ-REL-01")
@pytest.mark.req("REQ-REL-07")
@pytest.mark.req("REQ-REL-09")
@pytest.mark.req("REQ-APP-26")
def test_a_release_is_made_beside_the_page_which_says_how_it_goes(
    desk: Desk, held: threading.Semaphore
) -> None:
    held.release(7)
    desk.with_covers(title="Rain")
    answer = desk.press("finalize", cover="2", tags="house, rain", credits="Mixed by the rain")
    assert "Finalizing Rain." in words(answer.text)
    asks = f"{ADDRESS}/progress/release?take=renoise"
    assert f'hx-get="{asks}"' in answer.text and 'aria-disabled="true"' in answer.text
    part = desk.client.get(asks).text
    assert "Making the release…" in part and "<html" not in part
    assert "It is being finalized already." in desk.press("finalize").text  # never twice at once
    assert "It is being finalized now" in desk.page()  # also after it is closed and opened again
    held.release(100)
    assert not desk.ended("release").failed
    whole = desk.client.get(asks)
    assert whole.headers["HX-Reswap"] == "outerMorph"
    said = words(whole.text)
    assert "Finalized: Rain (Club master).zip" in said
    assert "Rain (Club master).zip is in ~/Downloads" in said
    assert "48 kHz, 24-bit AIFF" in said and "Every CDJ since the first CDJ-2000" in said
    assert "Left out, not to be passed on: 4 recordings and 1 song." in said
    playlist = "Rain (Club master), private sounds.m3u8"
    assert f"The playlist beside it, {playlist} , says where they are." in said
    assert (desk.library.home / "Downloads" / playlist).is_file()
    assert f'<a href="{PULL}" target="_blank" rel="noreferrer">' in whole.text
    (made,) = desk.zips()
    with zipfile.ZipFile(made) as packed:
        inside = {name.partition("/")[2] for name in packed.namelist()}
        text = packed.read("Rain (Club master)/Bandcamp.md").decode()
    assert {"Rain (Club master).aiff", "Bandcamp.md", "Cover.jpg", "sounds/chh.wav"} <= inside
    assert not [name for name in inside if name.startswith("stems/")]
    copied = {name: forms_text(whole.text, f"finished-{name}") for name in ("text", "tags")}
    assert text.startswith(copied["text"].strip()[:200])
    assert "house, rain" in copied["tags"]


def forms_text(page: str, box: str) -> str:
    """What a box to copy from holds."""
    found = re.search(rf'<(?:textarea|input)[^>]*id="{box}"[^>]*>([^<]*)', page)
    assert found is not None, box
    value = re.search(r'value="([^"]*)"', found[0])
    return unescape(found[1] or (value[1] if value else ""))


@pytest.mark.req("REQ-REL-10")
def test_a_version_finished_by_hand_is_released(desk: Desk) -> None:
    desk.press("choose:own", version="own")
    done = desk.finalized(cover_from="none", offer=None)
    assert not done.failed, done.said
    (made,) = desk.zips()
    inside = zipfile.ZipFile(made).namelist()
    assert any("/started-from/" in name for name in inside)
    page = words(desk.page())
    assert "your own version" in page and "offered to Setart" not in page


@pytest.mark.req("REQ-REL-01")
@pytest.mark.req("REQ-MST-02")
def test_stems_go_along_for_someone_who_ticks_them_and_are_rendered_for_it(desk: Desk) -> None:
    def stems() -> list[str]:
        """Those in the newest zip."""
        names = zipfile.ZipFile(max(desk.zips(), key=lambda made: made.stat().st_mtime_ns))
        return [Path(name).name for name in names.namelist() if "/stems/" in name]

    desk.trial()
    desk.finalized(cover_from="none")
    assert stems() == [] and "--stems" not in desk.asked()
    assert "With its stems (1 of its 4 parts, rendered first; the rest play" in words(desk.page())
    desk.finalized(stems="on")  # a second one never takes the first one's place
    assert len(desk.zips()) == 2 and stems() == ["chh.wav"] and "--stems" in desk.asked()
    said = words(desk.page())
    assert "Left out, not to be passed on: 4 recordings, 3 stems and 1 song." in said
    assert "(1 of its 4 parts, 1 MB unpacked; the rest play a recording)" in said
    assert desk.form()["stems"] == "on" and desk.typed.with_stems  # as for the next one
    desk.press("choose:own", version="own")
    desk.finalized()  # it has none
    assert stems() == [] and "--stems" not in desk.asked()


def test_a_release_that_cant_be_made_says_why(desk: Desk, tmp_path: Path) -> None:
    done = desk.finalized(cover_from="none", to=str(tmp_path / "elsewhere"))
    assert done.failed and not (tmp_path / "elsewhere").exists()
    assert "Not finalized: the demo saves only in its own folder" in words(desk.page())
    assert done.last == OUTSIDE
    desk.take = "supercollider"  # never rendered
    assert desk.finalized(cover_from="none", to="~/Music").failed
    whole = desk.client.get(f"{ADDRESS}/progress/release")
    assert "Not finalized: the demo renders nothing" in words(whole.text)
    desk.take = "renoise"
    assert not desk.finalized().failed
    assert "Not finalized" not in desk.page()


@pytest.mark.req("REQ-REL-09")
def test_a_cover_that_cant_be_offered_can_be_again(desk: Desk) -> None:
    desk.with_covers()
    desk.tools.signed_in = False
    done = desk.finalized(cover="1")
    assert not done.failed and len(desk.zips()) == 1  # the release stands without it
    page = words(desk.page())
    assert "Its cover wasn't offered to Setart: " in page and "gh auth login" in page
    desk.tools.signed_in = True
    desk.client.post(desk.address, data={"do": "offer"}, headers=HTMX)
    assert not desk.ended("offer").failed
    assert PULL in desk.page() and "Offer it again" not in desk.page()


def test_the_finder_shows_the_zip_while_it_is_there(desk: Desk) -> None:
    show = {"do": "show"}
    answer = desk.client.post(desk.address, data=show, headers=HTMX)
    assert "It isn't finalized yet." in words(answer.text)
    desk.finalized(cover_from="none")
    (made,) = desk.zips()
    answer = desk.client.post(desk.address, data=show, headers=HTMX)
    assert f"Showing {made.name} in the Finder." in words(answer.text)
    assert ("open", "-R", str(made)) in desk.library.runner.calls
    page = desk.page()
    assert "Show in Finder" in page
    made.unlink()
    assert "Show in Finder" not in desk.page()
    answer = desk.client.post(desk.address, data=show, headers=HTMX)
    assert f"{made.name} isn't in" in words(answer.text)


@pytest.mark.req("REQ-APP-26")
def test_what_came_of_it_is_there_after_booth_starts_again(desk: Desk) -> None:
    desk.finalized(cover_from="none", credits="Mixed by nobody")
    again = server.create(live.booth(desk.library, PORT))
    with TestClient(again, base_url=ORIGIN) as client:
        page = client.get(ADDRESS).text
        assert "is in ~/Downloads" in words(page)
        assert forms_text(page, "finished-credits").strip() == "Mixed by nobody"
        whole = client.get(f"{ADDRESS}/progress/release")  # a page that was still open
        assert whole.headers["HX-Retarget"] == "#main"


@pytest.mark.req("REQ-APP-26")
def test_one_piece_of_work_waits_for_another_and_says_so(
    desk: Desk, held: threading.Semaphore
) -> None:
    desk.press("covers:0", cover_from="drawn")
    assert "It is drawing covers already." in desk.press("covers:0").text
    answer = desk.press("finalize", cover_from="none")
    assert "Waiting for 1 other job to end…" in answer.text
    held.release(100)
    assert not desk.ended("release").failed


@pytest.mark.req("REQ-APP-13")
@pytest.mark.req("REQ-APP-26")
def test_work_that_ended_at_once_says_how_it_went(
    desk: Desk, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    start = Jobs.start

    def and_wait(jobs: Jobs, key: Key, steps: Sequence[Step]) -> bool:
        started = start(jobs, key, steps)
        desk.ended(key[0])
        return started

    monkeypatch.setattr(Jobs, "start", and_wait)
    assert "The covers are drawn." in desk.press("covers:0", cover_from="drawn").text
    assert "Finalized: Demo track" in desk.press("finalize", cover="0").text
    answer = desk.press("finalize", to=str(tmp_path / "elsewhere"))
    assert "Not finalized: the demo saves only in its own folder" in answer.text


@pytest.mark.req("REQ-APP-26")
@pytest.mark.parametrize("address", ["", "/progress/covers"])
def test_work_that_ends_while_a_page_is_made_is_asked_about_again(
    desk: Desk, held: threading.Semaphore, monkeypatch: pytest.MonkeyPatch, address: str
) -> None:
    """The last cover came after the page had listed them and before it looked at the work, so
    it said that all were drawn, showed one too few and never asked again (CI, 2026-12-23)."""
    held.release(6)  # its first word, and five covers
    desk.press("covers:0", cover_from="drawn")
    list_them = covers.drawn

    def then_the_last_one_comes(data_dir: Path, benchmark_id: str) -> dict[int, Path]:
        listed = list_them(data_dir, benchmark_id)
        held.release(10)
        desk.ended("covers")
        return listed

    asks = f"{ADDRESS}/progress/covers?take=renoise"
    with monkeypatch.context() as while_it_is_made:
        while_it_is_made.setattr(covers, "drawn", then_the_last_one_comes)
        found = desk.client.get(f"{ADDRESS}{address}?take=renoise").text
    assert f'hx-get="{asks}"' in found and "Draw six more" not in found
    whole = desk.client.get(asks)
    assert whole.headers["HX-Retarget"] == "#main" and "Cover 5" in whole.text


def test_what_is_kept_is_a_file_that_a_person_can_read(desk: Desk) -> None:
    desk.press("save", title="Zwölf")
    text = (desk.folder / releases.FILE).read_text("utf-8")
    assert json.loads(text)["said"]["title"] == "Zwölf" and "Zwölf" in text
