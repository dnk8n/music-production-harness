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
from html import escape, unescape
from pathlib import Path

import httpx2 as httpx
import pytest
from starlette.testclient import TestClient

from mph import aiff, jpeg, m3u
from mph.app import demo, server
from mph.app.demo_release import NO_FFMPEG, OUTSIDE, PULL, SIDE, Tools, picture
from mph.app.jobs import About, Jobs, Key, Progress, Step
from mph.bench import covers, delivery, releases
from mph.catalogue import shares
from mph.proc import Result
from mph.renoise import bridge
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

    def artwork(self) -> tuple[bytes, bytes]:
        """The newest release's cover, as it is beside the audio and in the audio's tags."""
        newest = max(self.zips(), key=lambda made: made.stat().st_mtime_ns)
        with zipfile.ZipFile(newest) as packed:
            (track,) = [n for n in packed.namelist() if n.endswith(".aiff")]
            (beside,) = [n for n in packed.namelist() if n.endswith("Cover.jpg")]
            tag = aiff.tag_of(Path(packed.extract(track, self.library.root / "unpacked")))
            assert tag is not None
            return packed.read(beside), tag.artwork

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

    def word(self, page: str = "") -> str:
        """What the box to confirm stands for, on a page or on the one there is now."""
        (found,) = re.findall(r'name="allowed" value="(\w+)"', page or self.page())
        return str(found)

    def edited(self) -> str:
        """The hash of the one sound in the track that was edited in mph."""
        (file,) = (self.library.lib.renders / TRACK).glob("*/report.json")
        kit = json.loads(file.read_text("utf-8"))["kit"]
        return next(str(entry["hash"]) for entry in kit if entry["voice"] == "ohh")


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
    assert found["goes:stems/chh.wav"] == "out"  # rendered only for someone who wants them
    assert "cover_from" not in found  # it has to be said
    said = words(desk.page())
    for value in (
        "Title from its score",
        "Artist from [release] in your config",
        "Genre from [release] in its project",
        "Label as in your last release",
        "Year from the day it was rendered",
        "take renoise , or supercollider , synth-kit",
    ):
        assert value in said, value
    assert "Finalized" not in said and "The finished track" not in said


@pytest.mark.req("REQ-REL-02")
@pytest.mark.req("REQ-REL-03")
def test_the_text_for_its_page_is_there_to_read_first(desk: Desk) -> None:
    text = desk.form()["text"]
    assert text.startswith("A made-up 16-bar track, and the two blocks cut from it.\n\nHouse, ")
    # its labels: its folder's role, and analysis's form (the demo's kit is analysed)
    assert '- Kick: "demo kick" from Demo Kit, kick one-shot' in text.splitlines()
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


# --- what goes into the bundle ---------------------------------------------------------------

SONG = f"goes:{TRACK}.xrns"
HATS, KICK = "goes:stems/chh.wav", "goes:stems/kick.wav"  # one plays a synth, one a recording
RECORDED = "goes:samples/kick/demo kick.wav"


@dataclass(frozen=True)
class Row:
    """A row of the table of what goes into a release."""

    group: str
    name: str  # of its choice in the form
    only: str  # the version that it goes with, unless that is both
    kind: str  # "private", "fixed", "cover" or ""
    chosen: str  # "in", "out", or "" when there is nothing to choose
    said: str


def table(page: str) -> dict[str, Row]:
    """The rows of the form's table, by the names of their choices."""
    start = page.index("data-contents>")
    found: dict[str, Row] = {}
    for only, body in re.findall(
        r'<tbody(?: data-only="(\w+)")?>(.*?)</tbody>',
        page[start : page.index("</table>", start)],
        re.S,
    ):
        group = words(re.findall(r"<summary>(.*?)<span", body, re.S)[0]).strip()
        for marks, row in re.findall(r"<tr (data-row=[^>]*)>(.*?)</tr>", body, re.S):
            (name,) = re.findall(r'data-row="([^"]*)"', marks)
            kind = "".join(re.findall(r" data-(private|fixed|cover)", marks))
            chosen = "".join(re.findall(r'value="(in|out)" checked', row))
            head = row.partition("</th>")[0]
            found[unescape(name)] = Row(
                group, unescape(name), only, kind, chosen, words(head).strip()
            )
    return found


def bundle_of(made: Path) -> list[str]:
    """The names of the files in a zip, without its folder's."""
    with zipfile.ZipFile(made) as whole:
        return [name.partition("/")[2] for name in whole.namelist()]


@pytest.mark.req("REQ-REL-11")
def test_one_table_says_what_goes_into_the_bundle_and_what_doesnt(desk: Desk) -> None:
    rows = table(desk.page())
    groups = [
        *("The track", "What it came from", "What made it", "Stems", "Recordings"),
    ]
    assert list(dict.fromkeys(row.group for row in rows.values())) == groups
    render = {name: row for name, row in rows.items() if row.only != "own"}
    fixed = {name for name, row in render.items() if row.kind == "fixed"}
    assert fixed == {f"goes:{TITLE} (Club master).aiff", "goes:README.md"}
    assert [name for name, row in render.items() if row.chosen == "in"] == [
        *("goes:Bandcamp.md", "goes:Cover.jpg", "goes:master.wav"),
        *("goes:sounds/", "goes:report.json", "goes:project/"),
    ]
    # Everything private starts out, and so do the stems.
    out = [name for name, row in render.items() if row.chosen == "out"]
    assert [name for name in out if render[name].kind != "private"] == [HATS]
    assert {row.chosen for row in render.values() if row.kind == "private"} == {"out"}
    assert [row.said for row in render.values() if row.group == "Recordings"] == [
        "demo kick from Demo Kit private plays Kick · own recording",
        "demo clap from Demo Kit private plays Clap · own recording",
        "demo hat open, 0 to 0.2 s from Demo Kit private plays Open hats (ohh) · own recording",
        "demo hat open from Demo Kit private what mph made the sound of Open hats (ohh) from ·"
        " own recording",
    ]
    assert render[SONG].said.endswith("the Renoise song, which has 3 recordings inside")
    assert render[KICK].said.endswith('has inside: "demo kick" from Demo Kit, own recording')
    assert render[HATS].said == "Hats (chh) plays Surge XT"
    # A version of the user's own has what it came from in place of what mph made of the take.
    assert {row.group for row in rows.values() if row.only == "own"} == {"What it came from"}
    made = {row.group for row in rows.values() if row.only == "render"}
    assert made == {"What made it", "Stems"}


@pytest.mark.req("REQ-REL-11")
def test_a_take_that_was_never_rendered_says_what_is_listed_later(desk: Desk) -> None:
    desk.take = "supercollider"
    rows = table(desk.page())
    stems = rows["goes:stems/"]
    assert stems.said == "Its stems a stem for each voice that plays no recording"
    assert (stems.kind, stems.chosen) == ("", "out") and "Recordings" not in desk.page()
    said = words(desk.page())
    assert "What made it and the recordings that it plays are listed here once it is" in said
    desk.press("save", **{"goes:stems/": "in"})
    assert desk.typed.with_stems and table(desk.page())["goes:stems/"].chosen == "in"
    desk.take = "renoise"  # and there it is every stem that isn't private
    rows = table(desk.page())
    assert (rows[HATS].chosen, rows[KICK].chosen) == ("in", "out")


@pytest.mark.req("REQ-REL-11")
def test_what_is_chosen_goes_in_and_is_there_the_next_time(desk: Desk) -> None:
    chosen = {HATS: "in", "goes:master.wav": "out", "goes:project/": "out"}
    assert desk.press("save", **chosen).status_code == 200
    kept = desk.typed
    assert (kept.with_stems, kept.left_out) == (True, ("master.wav", "project/"))
    rows = table(desk.page())
    assert {name: rows[name].chosen for name in chosen} == chosen
    assert not desk.finalized(cover_from="none").failed
    asked = [word for word in desk.asked() if word.startswith(("--stems", "--in", "--ex"))]
    assert asked == ["--stems", "--exclude=master.wav", "--exclude=project/"]
    inside = bundle_of(*desk.zips())
    assert "stems/chh.wav" in inside and "master.wav" not in inside
    assert not [name for name in inside if name.startswith("project/")]
    desk.press("save", **{**dict.fromkeys(chosen, "in"), HATS: "out"})
    kept = desk.typed
    assert (kept.with_stems, kept.left_out) == (False, ())  # as mph would have it


@pytest.mark.req("REQ-REL-13")
def test_something_private_goes_in_once_the_user_says_that_they_may_pass_it_on(desk: Desk) -> None:
    page = desk.page()
    assert re.search(r"<div class=\"allow\" data-allow hidden>", page)  # nothing to say yet
    assert shares.WORD in words(page) and "allowed" not in desk.form()
    answer = desk.press("finalize", cover_from="none", **{RECORDED: "in", KICK: "in"})
    wanted = "Say that you may pass on what is private in it, or exclude that"
    assert wanted in words(answer.text) and 'href="#finalize-allowed"' in answer.text
    assert 'id="finalize-allowed-wrong"' in answer.text
    assert desk.booth.desk.jobs.look(("release", TRACK)) is None and desk.zips() == []
    # What is to be confirmed is named, and only that.
    (box,) = re.findall(r'<div class="allow" data-allow>(.*?)</div>', answer.text, re.S)
    named = [words(one).strip() for one in re.findall(r"<li [^>]*[^n]>(.*?)</li>", box)]
    assert named == ["the stem of Kick", "demo kick"]

    done = desk.finalized(allowed=desk.word(answer.text))
    assert not done.failed, done.said
    inside = bundle_of(*desk.zips())
    assert {"stems/kick.wav", "samples/kick/demo kick.wav"} <= set(inside)
    assert not [name for name in inside if name.startswith("samples/clap")]
    assert [word for word in desk.asked() if word.startswith("--agree=")]
    said = words(desk.page())
    assert re.search(r"In it because you said, on .+, that you may pass it on: the stem of", said)
    assert "that you may pass it on: the stem of Kick, demo kick." in said
    with desk.library.lib.connect() as conn:
        kept = shares.passed(conn)
    assert {one.thing.name for one in kept} == {"stems/kick.wav", "samples/kick/demo kick.wav"}
    assert {(one.benchmark_id, one.take, one.terms) for one in kept} == {
        (TRACK, "renoise", shares.WORD)
    }
    assert {one.release for one in kept} == {str(desk.zips()[0])}


@pytest.mark.req("REQ-REL-13")
def test_every_release_asks_for_the_word_again(desk: Desk) -> None:
    chosen = {RECORDED: "in", "cover_from": "none"}
    assert not desk.finalized(**chosen, allowed=desk.word()).failed
    form = desk.form()  # what goes in is as it was, and the tick isn't
    assert form[RECORDED] == "in" and "allowed" not in form
    assert "Before it can be finalized" in words(desk.press("finalize").text)
    assert len(desk.zips()) == 1
    desk.finalized(allowed=desk.word())
    assert len(desk.zips()) == 2
    with desk.library.lib.connect() as conn:
        assert len({one.release for one in shares.passed(conn)}) == 2
    assert not (desk.folder / releases.FILE).read_text("utf-8").count("allowed")


@pytest.mark.req("REQ-REL-13")
def test_a_word_is_for_what_the_page_showed(desk: Desk) -> None:
    before = desk.word()
    with desk.library.lib.connect() as conn:  # a sound is marked meanwhile: one thing fewer
        shares.agree(conn, desk.edited())
    answer = desk.press("finalize", cover_from="none", allowed=before, **{RECORDED: "in"})
    assert "What is private in it has changed since you said so" in words(answer.text)
    assert "allowed" not in forms.filled(answer.text, "finalize") and desk.zips() == []
    # Nothing in it is private, so the box counts for nothing, and neither does an old word.
    assert not desk.finalized(allowed=before, **{RECORDED: "out"}).failed
    assert not [word for word in desk.asked() if word.startswith("--agree")]


@pytest.mark.req("REQ-REL-13")
def test_a_word_stays_while_something_else_keeps_a_release_from_starting(desk: Desk) -> None:
    answer = desk.press("finalize", allowed=desk.word(), **{RECORDED: "in"})
    assert "Say where its cover comes from" in words(answer.text)
    assert "or exclude that" not in words(answer.text)
    assert forms.filled(answer.text, "finalize")["allowed"] == desk.word()
    assert "allowed" not in desk.form()  # but not on a page that is opened anew


@pytest.mark.req("REQ-CAT-13")
@pytest.mark.req("REQ-REL-11")
def test_a_sound_marked_as_ones_own_isnt_private_in_the_table(desk: Desk) -> None:
    slap = next(name for name in table(desk.page()) if name.startswith("goes:samples/ohh/"))
    with desk.library.lib.connect() as conn:
        shares.agree(conn, desk.edited())
    rows = table(desk.page())
    assert (rows[slap].kind, rows[slap].chosen) == ("", "in")
    assert (rows["goes:stems/ohh.wav"].kind, rows["goes:stems/ohh.wav"].chosen) == ("", "out")
    assert rows["goes:samples/ohh/from/demo hat open.wav"].kind == "private"
    assert not desk.finalized(cover_from="none").failed  # with nothing to say
    inside = bundle_of(*desk.zips())
    assert slap.removeprefix("goes:") in inside and "stems/ohh.wav" not in inside


@pytest.mark.req("REQ-REL-10")
@pytest.mark.req("REQ-REL-13")
def test_a_version_of_ones_own_has_its_own_rows(desk: Desk) -> None:
    song = desk.library.home / "Music" / f"{TRACK}.xrns"  # by the name of mph's own, too
    song.parent.mkdir(parents=True)
    with zipfile.ZipFile(song, "w") as made:
        made.writestr("Song.xml", "<RenoiseSong/>")
        made.writestr("SampleData/Instrument00 (kick)/Sample00.flac", "fLaC")
    desk.press("choose:own", version="own")
    came = f"came:{TRACK}.xrns"
    page = desk.press("save", project_file=f"~/Music/{TRACK}.xrns").text
    rows = table(page)
    assert (rows[came].only, rows[came].kind, rows[came].chosen) == ("own", "private", "out")
    assert rows[SONG].only == "render" and rows["came:started-from/"].chosen == "in"
    answer = desk.press("finalize", cover_from="none", **{came: "in", SONG: "out"})
    assert "Say that you may pass on what is private in it" in words(answer.text)
    done = desk.finalized(allowed=desk.word())
    assert not done.failed, done.said
    inside = bundle_of(*desk.zips())
    assert f"{TRACK}.xrns" in inside and "started-from/README.md" in inside
    assert not [name for name in inside if name.startswith(("stems/", "sounds/"))]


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
    for other in ("9", "²", "nine"):  # not drawn, a digit that isn't a number, and a word
        assert desk.client.get(f"{ADDRESS}/covers/{other}").status_code == 404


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


@pytest.mark.req("REQ-APP-25")
@pytest.mark.req("REQ-MST-12")
def test_the_cover_that_was_chosen_is_in_the_tags_too(desk: Desk) -> None:
    """Dean, 2026-12-30: "The incorrect cover art makes it into the track metadata"."""
    desk.with_covers()
    assert not desk.finalized(cover="3").failed
    assert desk.artwork() == (picture(SIDE, "3"), picture(jpeg.SIDE, "3"))
    mine = picture(jpeg.SMALLEST, "mine")
    desk.press("save", ("holiday.jpg", mine), cover_from="own")
    assert not desk.finalized().failed
    assert desk.artwork() == (mine, picture(jpeg.SIDE, "mine"))


@pytest.mark.req("REQ-APP-25")
def test_whoever_has_ffmpeg_can_use_any_picture_in_the_demo(desk: Desk) -> None:
    made, theirs = picture(jpeg.SIDE, "by their ffmpeg"), ("holiday.png", b"\x89PNG")
    mac = FakeRunner({"ffmpeg": "/usr/bin/ffmpeg"}, {"ffmpeg": Result(0, data=made)})
    desk.tools.mac = mac
    assert desk.press("save", theirs, cover_from="own").status_code == 200
    assert (desk.folder / covers.GIVEN).read_bytes() == made
    assert [call[0] for call, _ in mac.calls] == ["ffmpeg"]
    mac.on_path.clear()
    refused = desk.press("save", theirs, cover_from="own")
    assert refused.status_code == 422 and NO_FFMPEG in words(refused.text)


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
        client.post(f"/benchmarks/{TRACK}/renoise", data={"take": "renoise"}, headers=FROM_A_PAGE)
        (*renoise, song), _ = mac.calls[-1]
        assert renoise == ["open", "-a", bridge.APP] and zipfile.is_zipfile(song)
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
    assert "4 recordings, 4 stems and 1 song. This list is for you alone, and isn't in" in said
    assert f'<a href="{PULL}" target="_blank" rel="noreferrer">' in whole.text
    (made,) = desk.zips()
    with zipfile.ZipFile(made) as packed:
        inside = {name.partition("/")[2] for name in packed.namelist()}
        text = packed.read("Rain (Club master)/Bandcamp.md").decode()
    assert {"Rain (Club master).aiff", "Bandcamp.md", "Cover.jpg", "sounds/chh.wav"} <= inside
    assert sorted(p.name for p in made.parent.iterdir()) == [made.name]  # and no playlist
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
    assert "They are rendered first, which takes a while." in words(desk.page())
    desk.finalized(**{HATS: "in"})  # a second one never takes the first one's place
    assert len(desk.zips()) == 2 and stems() == ["chh.wav"] and "--stems" in desk.asked()
    said = words(desk.page())
    assert "4 recordings, 3 stems and 1 song. This list is for you alone" in said
    assert "They are rendered first" not in said
    assert desk.form()[HATS] == "in" and desk.typed.with_stems  # as for the next one
    desk.press("choose:own", version="own")
    desk.finalized()  # it has none
    assert stems() == [] and "--stems" not in desk.asked()


def left_out(page: str) -> list[list[str]]:
    """The rows of the table of what a release left out, a text for each cell."""
    start = page.index('<table class="left-out"')
    rows = re.findall(r"<tr>(.*?)</tr>", page[start : page.index("</table>", start)], re.S)
    cells = [re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S) for row in rows]
    return [[words(cell).strip() for cell in row] for row in cells if len(row) == 4][1:]


@pytest.mark.req("REQ-REL-12")
def test_what_was_left_out_is_a_table_with_places_to_copy_and_show(desk: Desk) -> None:
    assert "Excluded from the bundle" not in desk.page()  # there is no release yet
    desk.finalized(cover_from="none", **{HATS: "in", "goes:report.json": "out"})
    page, home = desk.page(), desk.library.home
    rows = {row[0]: row[1:] for row in left_out(page)}
    assert list(rows) == [
        *("BM-DEMOT-05.xrns", "report.json", "Kick", "Clap", "Open hats (ohh)"),
        *("demo kick from Demo Kit", "demo clap from Demo Kit"),
        *("demo hat open, 0 to 0.2 s from Demo Kit", "demo hat open from Demo Kit"),
    ]
    what, licence, where = rows["demo kick from Demo Kit"]
    assert (what, licence) == ("plays Kick", "own recording")
    assert where.endswith("demo kick.wav Show in Finder")
    done = delivery.last_delivery(desk.library.cfg.data_dir, TRACK)
    assert done is not None
    for one in done.excluded:  # each cell can be copied, and each place shown
        assert f'data-copy="{escape(one.where)}"' in page and Path(one.where).exists()
        assert f'value="show:{escape(one.name)}"' in page
    song = next(one for one in done.excluded if one.name.endswith(".xrns"))
    answer = desk.client.post(desk.address, data={"do": f"show:{song.name}"}, headers=HTMX)
    assert f"Showing {TRACK}.xrns in the Finder." in words(answer.text)
    shown = ("open", "-R", song.where)
    assert desk.library.runner.calls.count(shown) == 1
    assert not song.where.startswith(str(home / "Downloads"))  # it is where it was

    Path(song.where).unlink()
    assert "It isn't there any more" in left_out(desk.page())[0][3]
    for name in (song.name, "nope"):
        answer = desk.client.post(desk.address, data={"do": f"show:{name}"}, headers=HTMX)
        assert "isn't" in words(answer.text) and desk.library.runner.calls.count(shown) == 1


@pytest.mark.req("REQ-REL-12")
def test_the_audio_that_was_left_out_can_be_downloaded_as_a_playlist(desk: Desk) -> None:
    address = f"{ADDRESS}/playlist?take=renoise"
    assert desk.client.get(address).status_code == 404  # there is no release yet
    desk.finalized(cover_from="none")
    name = f"{TITLE} (Club master), excluded.m3u8"
    assert f'href="{address}" download="{name}"' in unescape(desk.page())
    answer = desk.client.get(address)
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "audio/x-mpegurl; charset=utf-8"
    assert "attachment" in answer.headers["content-disposition"]
    files = [Path(line) for line in m3u.files(answer.text)]
    assert len(files) == 8 and all(file.is_file() for file in files)  # recordings and stems
    for file in files:
        file.unlink()
    assert "Download the playlist" not in desk.page()  # there is nothing to play
    assert desk.client.get(address).status_code == 404


def test_a_release_that_cant_be_made_says_why(desk: Desk, tmp_path: Path) -> None:
    done = desk.finalized(cover_from="none", to=str(tmp_path / "elsewhere"))
    assert done.failed and not (tmp_path / "elsewhere").exists()
    assert "Not finalized: the demo saves only in its own folder" in words(desk.page())
    assert f"not delivered: {done.last}" == OUTSIDE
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
    button = '<button type="submit" name="do" value="show">Show in Finder</button>'
    assert button in desk.page()
    made.unlink()
    assert button not in desk.page()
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

    def and_wait(jobs: Jobs, key: Key, steps: Sequence[Step], about: About | None = None) -> bool:
        started = start(jobs, key, steps, about)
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
