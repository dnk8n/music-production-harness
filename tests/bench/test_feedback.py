from __future__ import annotations

import io
import json
import zipfile
from contextlib import closing
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from mph import config
from mph.bench import commands, feedback, ratings, score
from mph.catalogue import browse, db
from mph.catalogue import commands as catalogue_commands
from mph.proc import Result
from tests.bench.test_render import cfg_for, run_cli
from tests.bench.test_score import spec_sections, specced
from tests.fakes import FakeRunner

PORT = 8765
ORIGIN = f"http://127.0.0.1:{PORT}"
LOCAL = {"Host": f"127.0.0.1:{PORT}"}
POST = {**LOCAL, "Origin": ORIGIN, "Content-Type": "application/json"}
HASH = "0123456789abcdef"


def fake_render(
    data: Path,
    benchmark_id: str = "BM-DRUM-02",
    *,
    variant: str = "renoise",
    render_hash: str = HASH,
    at: str = "2026-11-08T21:00:00Z",
    inputs: str | None = None,
) -> Path:
    folder = data / "renders" / benchmark_id / render_hash
    (folder / "variants").mkdir(parents=True)
    (folder / "stems").mkdir()
    (folder / "stems" / "kick.wav").write_bytes(b"RIFF....stem")
    (folder / f"{benchmark_id}.aiff").write_bytes(b"FORM....aiff")
    (folder / "variants" / "x-low.wav").write_bytes(b"RIFF....wav")
    (folder / "secret.txt").write_text("not listed")
    report = {
        "id": benchmark_id,
        "score_hash": render_hash,
        "rendered_at": at,
        "passed": True,
        "files": {"delivery": f"{benchmark_id}.aiff", "stems": ["stems/kick.wav"]},
        "variants": [{"name": "low", "file": "variants/x-low.wav"}],
    }
    if variant:  # "" writes a render from before variants existed
        report["variant"] = variant
    if inputs is not None:  # what shaped it (REQ-BEN-14); renders before that have none
        report["inputs"] = inputs
    (folder / "report.json").write_text(json.dumps(report))
    return folder


@pytest.fixture
def app(tmp_path: Path) -> browse.App:
    data = tmp_path / "data"
    fake_render(data)
    runner = FakeRunner(responses={"ffmpeg": Result(0, data=b"RIFF....decoded")})
    return browse.App(data / db.FILENAME, data, runner, PORT)


def post(
    app: browse.App, payload: object, headers: dict[str, str] = POST, path: str = "/api/rating"
) -> browse.Response:
    return app.handle_post(path, headers, json.dumps(payload).encode())


@pytest.mark.req("REQ-FBK-01")
def test_listing_shows_every_benchmark_with_its_latest_render(app: browse.App) -> None:
    listed = json.loads(app.handle("/api/bench", LOCAL).body)
    assert sorted(b["id"] for b in listed) == score.available()
    shuffle = next(b for b in listed if b["id"] == "BM-DRUM-02")
    takes = {t["name"]: t for t in shuffle["takes"]}
    assert list(takes)[:4] == ["renoise", "supercollider", "synth-kit", "fresh-take"]  # no main
    assert takes["renoise"]["report"]["score_hash"] == HASH
    assert takes["supercollider"]["report"] is None
    assert shuffle["hear"].startswith("the same four-on-the-floor")
    detroit = next(b for b in listed if b["id"] == "BM-DRUM-01")
    assert all(t["report"] is None for t in detroit["takes"])


@pytest.mark.req("REQ-BEN-11")
@pytest.mark.req("REQ-FBK-01")
def test_benchmarks_are_listed_by_project(app: browse.App) -> None:
    listed = json.loads(app.handle("/api/bench", LOCAL).body)
    projects = [b["project"] for b in listed]
    assert projects == sorted(projects)  # grouped, projects by name
    assert {"Bass", "Drum patterns"} <= set(projects)
    page = (Path(browse.__file__).parent / "browse.html").read_text("utf-8")
    assert '"mph.folds"' in page  # remembers what was folded away, across saves and reloads
    assert "fold(`benchmark:${b.id}`, false" in page  # each benchmark starts folded


@pytest.mark.req("REQ-FBK-01")
@pytest.mark.req("REQ-FBK-05")
def test_only_listed_render_files_are_served(app: browse.App) -> None:
    aiff = app.handle(f"/bench/BM-DRUM-02/{HASH}/BM-DRUM-02.aiff", LOCAL)
    assert aiff.status == HTTPStatus.OK and aiff.body == b"RIFF....decoded"
    variant = app.handle(
        f"/bench/BM-DRUM-02/{HASH}/variants/x-low.wav", {**LOCAL, "Range": "bytes=0-3"}
    )
    assert variant.status == HTTPStatus.PARTIAL_CONTENT and variant.body == b"RIFF"
    stem = app.handle(f"/bench/BM-DRUM-02/{HASH}/stems/kick.wav", LOCAL)
    assert stem.status == HTTPStatus.OK and stem.body == b"RIFF....stem"
    for path in (
        f"/bench/BM-DRUM-02/{HASH}/secret.txt",
        f"/bench/BM-DRUM-02/{HASH}/report.json",
        f"/bench/BM-DRUM-02/{HASH}/../../../catalogue.db",
        "/bench/BM-NOPE/0123456789abcdef/x.aiff",
        "/bench/BM-DRUM-02/nothex/BM-DRUM-02.aiff",
        f"/bench/BM-DRUM-01/{HASH}/BM-DRUM-01.aiff",
        "/bench/BM-DRUM-02",
    ):
        assert app.handle(path, LOCAL).status == HTTPStatus.NOT_FOUND, path


@pytest.mark.req("REQ-FBK-05")
def test_a_renders_own_sound_for_each_voice_of_its_kit_can_be_served(tmp_path: Path) -> None:
    """A synth's one-shot or a plug-in's hit, as the render kept it: only for a
    voice of its kit, and only by a name that is safe as a file name."""
    folder = fake_render(tmp_path)
    report = json.loads((folder / "report.json").read_text())
    report["kit"] = [{"voice": "kick"}, {"voice": "../secret"}, {"voice": "hat\n"}, {}]
    (folder / "report.json").write_text(json.dumps(report))
    (folder / "sounds").mkdir()
    for name in ("kick", "snare"):
        (folder / "sounds" / f"{name}.wav").write_bytes(b"RIFF....sound")
    assert feedback.made_sounds(report) == ["sounds/kick.wav"]
    renders = tmp_path / "renders"
    kick = feedback.playable(renders, "BM-DRUM-02", HASH, "sounds/kick.wav")
    assert kick == folder / "sounds" / "kick.wav"
    for name in ("sounds/snare.wav", "sounds/../secret.wav", "sounds/hat\n.wav", "sounds/.wav"):
        assert feedback.playable(renders, "BM-DRUM-02", HASH, name) is None, name
    assert feedback.kept(renders, report, "sounds/kick.wav")
    (folder / "sounds" / "kick.wav").unlink()
    assert feedback.playable(renders, "BM-DRUM-02", HASH, "sounds/kick.wav") is None
    assert not feedback.kept(renders, report, "sounds/kick.wav")


def test_undecodable_render_is_explained(tmp_path: Path) -> None:
    data = tmp_path / "data"
    fake_render(data)
    app = browse.App(data / db.FILENAME, data, FakeRunner(responses={"ffmpeg": Result(1)}), PORT)
    response = app.handle(f"/bench/BM-DRUM-02/{HASH}/BM-DRUM-02.aiff", LOCAL)
    assert response.status == HTTPStatus.UNSUPPORTED_MEDIA_TYPE


@pytest.mark.req("REQ-FBK-02")
def test_ratings_are_stored_against_the_render(app: browse.App, tmp_path: Path) -> None:
    saved = post(
        app,
        {"id": "BM-DRUM-02", "score_hash": HASH, "stars": 2, "notes": " 0:42 hats too loud "},
    )  # scope "take" is the default
    assert saved.status == HTTPStatus.OK
    body = json.loads(saved.body)
    assert (body["notes"], body["stars"], body["state"]) == ("0:42 hats too loud", 2, "unresolved")
    listed = json.loads(app.handle("/api/bench", LOCAL).body)
    shuffle = next(b for b in listed if b["id"] == "BM-DRUM-02")
    given = shuffle["ratings"][0]
    assert (given["stars"], given["status"], given["score_hash"]) == (2, None, HASH)
    assert (given["take"], given["via"], given["passed"]) == ("renoise", "page", False)
    conn = db.connect(tmp_path / "data" / db.FILENAME)
    assert conn.execute("SELECT count(*) FROM rating").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM verdict").fetchone()[0] == 0  # never written
    conn.close()


@pytest.mark.req("REQ-FBK-02")
@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ({"id": "BM-DRUM-02", "score_hash": HASH, "stars": "great"}, "stars must be a whole"),
        ({"id": "BM-DRUM-02", "score_hash": HASH, "stars": 6}, "from 0 to 5"),
        ({"id": "BM-DRUM-02", "score_hash": HASH, "stars": True}, "stars must be"),
        ({"id": "BM-DRUM-02", "score_hash": HASH}, "stars must be"),
        ({"id": "BM-DRUM-02", "score_hash": HASH, "stars": 3, "status": "maybe"},
         "status must be resolved, unresolved"),
        ({"id": "BM-DRUM-02", "score_hash": "ffffffffffffffff", "stars": 4}, "no such render"),
        ({"id": "BM-DRUM-02", "score_hash": HASH, "stars": 4, "notes": "x" * 5000}, "limited"),
        ({"id": "BM-DRUM-02", "scope": "some", "stars": 4}, "scope must be"),
        ({"id": "BM-NOPE", "scope": "all", "stars": 4}, "no benchmark"),
        ({"id": "BM-DRUM-01", "scope": "all", "stars": 4}, "no take has been rendered"),
        ({"id": "BM-DRUM-02", "score_hash": HASH, "stars": 0}, "0 stars with neither"),
        ({"id": "BM-DRUM-02", "scope": "all", "stars": 0, "status": None}, "is no rating"),
    ],
)  # fmt: skip
def test_bad_ratings_are_refused(app: browse.App, payload: dict[str, str], message: str) -> None:
    response = post(app, payload)
    assert response.status == HTTPStatus.BAD_REQUEST and message in response.body.decode()


@pytest.mark.req("REQ-FBK-05")
def test_only_this_page_can_post(app: browse.App) -> None:
    ok = {"id": "BM-DRUM-02", "score_hash": HASH, "stars": 4}
    idea = {"kind": "project", "title": "Tribal percussion"}
    for path, payload in (("/api/rating", ok), ("/api/idea", idea), ("/api/idea-drop", {})):
        evil_host = {**POST, "Host": "evil.example"}
        assert post(app, payload, evil_host, path).status == HTTPStatus.FORBIDDEN
        evil_origin = {**POST, "Origin": "https://evil.example"}
        assert post(app, payload, evil_origin, path).status == HTTPStatus.FORBIDDEN
        plain = {**POST, "Content-Type": "text/plain"}
        assert post(app, payload, plain, path).status == HTTPStatus.UNSUPPORTED_MEDIA_TYPE
        assert app.handle_post(path, POST, b"{not json").status == HTTPStatus.BAD_REQUEST
        assert app.handle_post(path, POST, b"[1]").status == HTTPStatus.BAD_REQUEST
    assert app.handle_post("/api/other", POST, b"{}").status == HTTPStatus.NOT_FOUND
    assert post(app, ok, path="/api/verdict").status == HTTPStatus.NOT_FOUND  # retired


def test_listing_without_a_catalogue_and_with_broken_reports(tmp_path: Path) -> None:
    folder = fake_render(tmp_path)
    (folder.parent / "broken").mkdir()
    (folder.parent / "broken" / "report.json").write_text("{nope")
    assert feedback.reports(tmp_path / "renders", "BM-DRUM-02")[0]["score_hash"] == HASH
    assert ratings.history(None, "BM-DRUM-02") == []
    (folder / "report.json").write_text("{nope")
    assert feedback.playable(tmp_path / "renders", "BM-DRUM-02", HASH, "BM-DRUM-02.aiff") is None


@pytest.mark.req("REQ-FBK-01")
def test_bench_serve_opens_the_benchmarks_tab(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    opened: list[str] = []

    class Server:
        def __enter__(self) -> Server:
            return self

        def __exit__(self, *_: object) -> None:
            return None

        def serve_forever(self) -> None:
            raise KeyboardInterrupt

    original = catalogue_commands.cmd_browse

    def browse_with_fake_server(*args: object, **kwargs: object) -> int:
        return original(*args, serve=lambda app, port: Server(), **kwargs)  # type: ignore[arg-type,return-value]

    monkeypatch.setattr(catalogue_commands, "cmd_browse", browse_with_fake_server)
    fake = FakeRunner(on_path={"open": "/usr/bin/open"})
    assert run_cli(tmp_path, "serve", fake=fake) == 0
    assert "listening page at http://127.0.0.1:8765/#bench" in capsys.readouterr().out
    opened = [call[0][1] for call in fake.calls]
    assert opened == ["http://127.0.0.1:8765/#bench"]
    assert commands.latest_reports(cfg_for(tmp_path), "BM-DRUM-01") == []


@pytest.mark.req("REQ-BEN-02")
@pytest.mark.parametrize("benchmark_id", specced())
def test_the_page_shows_the_spec_description(benchmark_id: str) -> None:
    section = " ".join(spec_sections()[benchmark_id].split())
    loaded = score.load(benchmark_id)
    for take in score.all_variants(loaded):  # one can have its own (REQ-BEN-07)
        assert f"Hear: {score.told(loaded, take)['hear']}" in section


@pytest.mark.req("REQ-REN-07")
def test_open_in_renoise_opens_only_the_song_a_report_lists(tmp_path: Path) -> None:
    data = tmp_path / "data"
    folder = fake_render(data)
    runner = FakeRunner()
    app = browse.App(data / db.FILENAME, data, runner, PORT)

    def open_project(payload: object, headers: dict[str, str] = POST) -> browse.Response:
        return app.handle_post("/api/open-project", headers, json.dumps(payload).encode())

    ask = {"id": "BM-DRUM-02", "score_hash": HASH}
    assert open_project(ask).status == HTTPStatus.NOT_FOUND  # this render has no song
    report = json.loads((folder / "report.json").read_text())
    report["files"]["project"] = "BM-DRUM-02.xrns"
    (folder / "report.json").write_text(json.dumps(report))
    assert open_project(ask).status == HTTPStatus.NOT_FOUND  # listed, but not on disk
    (folder / "BM-DRUM-02.xrns").write_bytes(b"xrns")
    assert (
        open_project(ask, {**POST, "Origin": "https://evil.example"}).status == HTTPStatus.FORBIDDEN
    )
    assert runner.calls == []
    opened = open_project(ask)
    assert opened.status == HTTPStatus.OK
    assert json.loads(opened.body) == {"opened": "BM-DRUM-02.xrns"}
    assert runner.calls == [
        (("open", "-a", "/Applications/Renoise.app", str(folder / "BM-DRUM-02.xrns")), False)
    ]
    assert (
        open_project({"id": "BM-DRUM-02", "score_hash": "../../etc"}).status == HTTPStatus.NOT_FOUND
    )
    report["files"]["project"] = "secret.txt"
    (folder / "report.json").write_text(json.dumps(report))
    assert open_project(ask).status == HTTPStatus.NOT_FOUND  # only a Renoise song
    report["files"]["project"] = "BM-DRUM-02.xrns"
    (folder / "report.json").write_text(json.dumps(report))
    failing = browse.App(
        data / db.FILENAME, data, FakeRunner(responses={"open": Result(1, stderr="no app")}), PORT
    )
    refused = failing.handle_post("/api/open-project", POST, json.dumps(ask).encode())
    assert refused.status == HTTPStatus.BAD_GATEWAY and b"no app" in refused.body


@pytest.mark.req("REQ-FBK-01")
def test_the_page_matches_loudness_and_starts_takes_from_the_top() -> None:
    # The player logic runs in the browser; this pins the switches and their defaults.
    page = (Path(browse.__file__).parent / "browse.html").read_text("utf-8")
    assert "{ match: true, keep: false }" in page  # loudness matched, playhead not kept
    assert "Match loudness" in page and "Keep the playhead when switching takes" in page
    assert "10 ** ((quietest - lufs) / 20)" in page  # turned down to the quietest take
    assert "Math.min(1," in page  # never louder than the file
    # The loudness of what plays: a delivered file trimmed under the ceiling is that
    # much quieter than its master (REQ-BEN-06), and a stem isn't trimmed at all.
    assert "value + trimOf(r)" in page
    assert "matchedVolume(r) * 10 ** (trimOf(r) / 20)" in page


def takes_of(app: browse.App, benchmark_id: str = "BM-DRUM-02") -> dict[str, dict[str, Any]]:
    listed = json.loads(app.handle("/api/bench", LOCAL).body)
    found = next(b for b in listed if b["id"] == benchmark_id)
    return {t["name"]: t for t in found["takes"]}


def stars(take: dict[str, Any]) -> int | None:
    return None if take["rating"] is None else int(take["rating"]["stars"])


def three_takes(tmp_path: Path) -> browse.App:
    data = tmp_path / "data"
    fake_render(data)  # renoise
    fake_render(data, variant="supercollider", render_hash="1" * 16)
    fake_render(data, variant="synth-kit", render_hash="2" * 16)
    return browse.App(data / db.FILENAME, data, FakeRunner(), PORT)


@pytest.mark.req("REQ-FBK-02")
def test_a_rating_on_the_whole_benchmark_covers_every_take_but_one_rated_alone(
    tmp_path: Path,
) -> None:
    app = three_takes(tmp_path)
    alone = {"id": "BM-DRUM-02", "scope": "take", "score_hash": "2" * 16, "stars": 1}
    assert post(app, alone).status == HTTPStatus.OK
    whole = post(app, {"id": "BM-DRUM-02", "scope": "all", "stars": 4, "notes": "lovely"})
    assert whole.status == HTTPStatus.OK
    assert sorted(json.loads(whole.body)["score_hashes"]) == [HASH, "1" * 16, "2" * 16]
    takes = takes_of(app)
    assert stars(takes["renoise"]) == 4 and stars(takes["supercollider"]) == 4
    assert takes["renoise"]["rating"]["scope"] == "all"
    assert stars(takes["synth-kit"]) == 1  # rated on its own before: that rating stands
    assert post(app, {**alone, "score_hash": HASH, "stars": 5}).status == HTTPStatus.OK
    assert stars(takes_of(app)["renoise"]) == 5  # and after, too
    fake_render(
        tmp_path / "data", variant="supercollider", render_hash="3" * 16, at="2026-11-09T09:00Z"
    )
    new = takes_of(app)["supercollider"]
    assert new["rating"] is None and new["state"] == "unrated"  # a new render is heard afresh


@pytest.mark.req("REQ-FBK-02")
def test_a_rating_on_an_old_main_render_counts_for_the_takes_rendered_by_then(
    tmp_path: Path,
) -> None:
    data = tmp_path / "data"
    fake_render(data, variant="", render_hash="9" * 16, at="2026-11-08T20:00:00Z")
    fake_render(data)  # renoise, rendered 21:00
    app = browse.App(data / db.FILENAME, data, FakeRunner(), PORT)
    main = {"id": "BM-DRUM-02", "score_hash": "9" * 16, "stars": 3}
    assert post(app, main).status == HTTPStatus.OK  # given now, after both renders
    assert stars(takes_of(app)["renoise"]) == 3
    assert "main" not in takes_of(app)  # an old main render isn't a take
    listed = json.loads(app.handle("/api/bench", LOCAL).body)
    shuffle = next(b for b in listed if b["id"] == "BM-DRUM-02")
    assert shuffle["ratings"][0]["legacy"] is True
    assert shuffle["ratings"][0]["take"] == "main"
    fake_render(data, variant="supercollider", render_hash="1" * 16, at="2099-01-01T00:00:00Z")
    assert takes_of(app)["supercollider"]["rating"] is None  # rendered after the rating


@pytest.mark.req("REQ-FBK-02")
def test_zero_stars_with_neither_status_clears_a_takes_own_rating(tmp_path: Path) -> None:
    app = three_takes(tmp_path)
    assert post(app, {"id": "BM-DRUM-02", "scope": "all", "stars": 2}).status == HTTPStatus.OK
    own = {"id": "BM-DRUM-02", "score_hash": HASH, "stars": 5}
    assert post(app, own).status == HTTPStatus.OK
    assert stars(takes_of(app)["renoise"]) == 5
    cleared = post(app, {**own, "stars": 0})
    assert cleared.status == HTTPStatus.OK and json.loads(cleared.body)["state"] == "unrated"
    back = takes_of(app)["renoise"]
    assert (stars(back), back["rating"]["scope"]) == (2, "all")  # the whole one again
    refused = post(app, {**own, "stars": 0})  # nothing of its own left to clear
    assert refused.status == HTTPStatus.BAD_REQUEST and "no rating" in refused.body.decode()
    alone = {"id": "BM-DRUM-01", "score_hash": "4" * 16, "stars": 0}
    fake_render(tmp_path / "data", "BM-DRUM-01", variant="supercollider", render_hash="4" * 16)
    assert post(app, alone).status == HTTPStatus.BAD_REQUEST  # unrated: nothing to clear
    assert post(app, {**alone, "status": "resolved"}).status == HTTPStatus.OK  # sucks, but fine
    resolved = takes_of(app, "BM-DRUM-01")["supercollider"]
    assert (stars(resolved), resolved["state"]) == (0, "resolved")


@pytest.mark.req("REQ-FBK-06")
@pytest.mark.parametrize(
    ("asked", "state", "status_from"),
    [
        ({"stars": 4}, "resolved", "stars"),  # a pass, resolved by its stars
        ({"stars": 3}, "resolved", "stars"),
        ({"stars": 2}, "unresolved", "stars"),  # a fail needs work
        ({"stars": 1}, "unresolved", "stars"),
        ({"stars": 5, "status": "unresolved"}, "unresolved", "you"),  # good, still wanted more
        ({"stars": 1, "status": "resolved"}, "resolved", "you"),  # meets the spec, lower rated
        ({"stars": 0, "status": "unresolved"}, "unresolved", "you"),  # sucks: fix it
        ({"stars": 0, "status": "resolved"}, "resolved", "you"),  # sucks, not a priority
    ],
)
def test_resolved_or_unresolved_is_clicked_or_follows_the_stars(
    app: browse.App, asked: dict[str, object], state: str, status_from: str
) -> None:
    saved = post(app, {"id": "BM-DRUM-02", "score_hash": HASH, **asked})
    assert saved.status == HTTPStatus.OK and json.loads(saved.body)["state"] == state
    take = takes_of(app)["renoise"]
    assert take["state"] == state
    assert (take["rating"]["state"], take["rating"]["status_from"]) == (state, status_from)
    assert take["rating"]["passed"] is (int(asked["stars"]) >= 3)  # type: ignore[call-overload]


@pytest.mark.req("REQ-FBK-06")
def test_a_take_rendered_again_since_it_was_rated_says_so(tmp_path: Path) -> None:
    data = tmp_path / "data"
    fake_render(data, inputs="a" * 16)
    app = browse.App(data / db.FILENAME, data, FakeRunner(), PORT)
    assert post(app, {"id": "BM-DRUM-02", "score_hash": HASH, "stars": 2}).status == HTTPStatus.OK
    assert takes_of(app)["renoise"]["rating"]["rendered_again"] is False
    report = json.loads((data / "renders" / "BM-DRUM-02" / HASH / "report.json").read_text())
    report.update(inputs="b" * 16, rendered_at="2026-11-13T10:00:00Z")  # new code, same render
    (data / "renders" / "BM-DRUM-02" / HASH / "report.json").write_text(json.dumps(report))
    again = takes_of(app)["renoise"]
    assert (again["rating"]["rendered_again"], again["state"]) == (True, "unresolved")
    with closing(db.connect(data / db.FILENAME)) as conn:
        given = ratings.history(conn, "BM-DRUM-02")[0]
    assert given.inputs == "a" * 16  # what was rated, kept with the rating
    carried = ratings.Rating(1, "BM-DRUM-02", HASH, "take", 1, None, "", "2026-11-10T00:00:00Z")
    assert ratings.rendered_again(carried, report)  # no inputs: rendered after it, so yes
    assert not ratings.rendered_again(carried, {**report, "rendered_at": "2026-11-09T00:00:00Z"})


@pytest.mark.req("REQ-FBK-07")
def test_every_rating_is_kept_and_the_newest_stands(tmp_path: Path) -> None:
    app = three_takes(tmp_path)
    take = {"id": "BM-DRUM-02", "score_hash": HASH}
    for given in ({"stars": 1, "notes": "kick too soft"}, {"stars": 3}, {"stars": 4}):
        assert post(app, {**take, **given}).status == HTTPStatus.OK
    listed = json.loads(app.handle("/api/bench", LOCAL).body)
    shuffle = next(b for b in listed if b["id"] == "BM-DRUM-02")
    assert [r["stars"] for r in shuffle["ratings"]] == [4, 3, 1]  # newest first, none lost
    assert shuffle["ratings"][2]["notes"] == "kick too soft"
    assert stars(takes_of(app)["renoise"]) == 4


@pytest.mark.req("REQ-FBK-01")
@pytest.mark.req("REQ-FBK-06")
@pytest.mark.req("REQ-FBK-08")
def test_the_page_rates_with_stars_and_status_and_takes_ideas() -> None:
    # The forms run in the browser; this pins what they send and say.
    page = (Path(browse.__file__).parent / "browse.html").read_text("utf-8")
    assert 'post("/api/rating"' in page and 'post("/api/idea"' in page
    assert 'post("/api/idea-drop", { idea: idea.id, undo: true })' in page
    assert '["resolved", "nothing more wanted' in page and '["unresolved", "needs work' in page
    assert "Click again to let the stars decide." in page  # a status is clicked, not assumed
    assert "rendered again since you rated it" in page
    assert "saving clears this take's own rating" in page
    assert 'fetch("/api/ideas")' in page
    assert "/api/verdict" not in page


@pytest.mark.req("REQ-FBK-09")
def test_a_take_is_saved_as_it_was_made_and_named_for_it(app: browse.App) -> None:
    name = "BM-DRUM-02 (renoise).aiff"  # no title in this report, so the id and take
    assert takes_of(app)["renoise"]["audio_as"] == name
    assert takes_of(app)["renoise"]["saved_as"] == "BM-DRUM-02 (renoise).zip"  # its bundle
    saved = app.handle(f"/bench/BM-DRUM-02/{HASH}/BM-DRUM-02.aiff?save=1", LOCAL)
    assert saved.status == HTTPStatus.OK and saved.stream is not None  # sent as it is read
    out = io.BytesIO()
    saved.stream(out)
    assert out.getvalue() == b"FORM....aiff" and saved.length == len(out.getvalue())  # as made
    assert saved.headers["Content-Disposition"] == (
        f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"
    )
    for path in (
        f"/bench/BM-DRUM-02/{HASH}/stems/kick.wav?save=1",  # only the delivered file
        f"/bench/BM-DRUM-02/{HASH}/report.json?save=1",
        "/bench/BM-DRUM-02/nothex/BM-DRUM-02.aiff?save=1",
        f"/bench/BM-NOPE/{HASH}/BM-NOPE.aiff?save=1",
        "/bench/BM-DRUM-02?save=1",
    ):
        assert app.handle(path, LOCAL).status == HTTPStatus.NOT_FOUND, path
    page = (Path(browse.__file__).parent / "browse.html").read_text("utf-8")
    assert "showSaveFilePicker({ suggestedName: name })" in page  # Dean picks the folder
    assert "download: t.saved_as" in page  # elsewhere the link downloads it
    assert "/bundle.zip?save=1" in page and "download: t.audio_as" in page  # or just the audio
    assert 'response.headers.get("Content-Length")' in page  # it says how far along it is


@pytest.mark.req("REQ-FBK-09")
def test_a_file_that_changes_length_while_it_is_sent_stops_the_send(tmp_path: Path) -> None:
    path = tmp_path / "take.aiff"
    path.write_bytes(b"FORM....aiff")
    out = io.BytesIO()
    browse.send_file(path, 12, out)
    assert out.getvalue() == b"FORM....aiff"
    for promised in (20, 8):  # the headers promised more, or less
        cut = io.BytesIO()
        with pytest.raises(OSError, match="changed while it was being sent"):
            browse.send_file(path, promised, cut)
        assert len(cut.getvalue()) < promised  # short: the save fails


@pytest.mark.req("REQ-FBK-09")
def test_a_take_is_saved_as_its_bundle_in_one_zip(app: browse.App, tmp_path: Path) -> None:
    saved = app.handle(f"/bench/BM-DRUM-02/{HASH}/bundle.zip?save=1", LOCAL)
    name = "BM-DRUM-02 (renoise)"
    assert (saved.status, saved.content_type) == (HTTPStatus.OK, "application/zip")
    assert saved.headers["Content-Disposition"] == (
        f"attachment; filename=\"{name}.zip\"; filename*=UTF-8''{quote(name)}.zip"
    )
    assert saved.stream is not None and saved.body == b""  # written as it is sent
    out = io.BytesIO()
    saved.stream(out)
    assert len(out.getvalue()) == saved.length
    with zipfile.ZipFile(out) as zipped:
        inside = {n.removeprefix(f"{name}/") for n in zipped.namelist()}
        assert {"README.md", "report.json", "BM-DRUM-02.aiff", "stems/kick.wav"} <= inside
        assert "project/BM-DRUM-02.toml" in inside
        assert zipped.read(f"{name}/BM-DRUM-02.aiff") == b"FORM....aiff"
    (tmp_path / "data" / "renders" / "BM-DRUM-02" / HASH / "BM-DRUM-02.aiff").unlink()
    for path in (
        f"/bench/BM-DRUM-02/{HASH}/bundle.zip?save=1",  # pruned: nothing to hear
        "/bench/BM-DRUM-02/fedcba9876543210/bundle.zip?save=1",
        f"/bench/BM-NOPE/{HASH}/bundle.zip?save=1",
    ):
        assert app.handle(path, LOCAL).status == HTTPStatus.NOT_FOUND, path


@pytest.mark.req("REQ-FBK-09")
def test_the_page_sends_a_bundle_as_it_writes_it(tmp_path: Path) -> None:
    import http.client  # noqa: PLC0415
    import threading  # noqa: PLC0415

    data = tmp_path / "data"
    fake_render(data)
    server = browse.serve(browse.App(data / db.FILENAME, data, FakeRunner(), PORT), 0)
    port = server.server_address[1]
    real = browse.App(data / db.FILENAME, data, FakeRunner(), port)
    server.RequestHandlerClass = browse.make_handler(real)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        client.request("HEAD", f"/bench/BM-DRUM-02/{HASH}/bundle.zip?save=1")
        head = client.getresponse()
        assert (head.status, head.read()) == (200, b"")
        client.request("GET", f"/bench/BM-DRUM-02/{HASH}/bundle.zip?save=1")
        got = client.getresponse()
        body = got.read()
        assert got.getheader("Content-Length") == head.getheader("Content-Length") == str(len(body))
        with zipfile.ZipFile(io.BytesIO(body)) as zipped:
            assert zipped.testzip() is None
        # Just the delivered file, sent as it is read: HEAD has its length, GET the file.
        client.request("HEAD", f"/bench/BM-DRUM-02/{HASH}/BM-DRUM-02.aiff?save=1")
        head = client.getresponse()
        assert (head.status, head.read(), head.getheader("Content-Length")) == (200, b"", "12")
        client.request("GET", f"/bench/BM-DRUM-02/{HASH}/BM-DRUM-02.aiff?save=1")
        assert client.getresponse().read() == b"FORM....aiff"
        client.close()
    finally:
        server.shutdown()
        server.server_close()


@pytest.mark.req("REQ-FBK-09")
def test_a_saved_name_holds_the_title_and_take_as_a_file_name_can() -> None:
    report = {"id": "BM-X-01", "title": 'A "mix": dub/vocal?', "variant_title": "in Renoise"}
    assert feedback.saved_name(report, ".aiff") == "BM-X-01 A -mix- dub-vocal- (in Renoise).aiff"


@pytest.mark.req("REQ-FBK-09")
def test_export_saves_each_takes_newest_bundle(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    fake_render(data)
    fake_render(data, variant="supercollider", render_hash="fedcba9876543210")
    to = tmp_path / "Documents"
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--to", str(to)) == 0
    renoise, sc = to / "BM-DRUM-02 (renoise)", to / "BM-DRUM-02 (supercollider)"
    assert sorted(to.iterdir()) == [renoise, sc]
    assert (renoise / "BM-DRUM-02.aiff").read_bytes() == b"FORM....aiff"
    assert (renoise / "stems" / "kick.wav").read_bytes() == b"RIFF....stem"
    assert (renoise / "project" / "BM-DRUM-02.toml").is_file()
    assert (renoise / "README.md").read_text().startswith("# BM-DRUM-02 (renoise)\n")
    assert capsys.readouterr().out.splitlines() == [str(renoise), str(sc)]
    one = tmp_path / "one"
    assert (
        run_cli(tmp_path, "export", "BM-DRUM-02", "--variant", "supercollider", "--to", str(one))
        == 0
    )
    assert [p.name for p in one.iterdir()] == [sc.name]
    # A bundle kept before is never overwritten; the same take isn't saved twice.
    report = data / "renders" / "BM-DRUM-02" / HASH / "report.json"
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--to", str(to)) == 0
    assert len(list(to.iterdir())) == 2
    report.write_text(report.read_text().replace("21:00:00", "22:00:00"))  # rendered again
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--to", str(to)) == 0
    assert (to / "BM-DRUM-02 (renoise) 2" / "report.json").read_text() == report.read_text()
    assert len(list(to.iterdir())) == 3


@pytest.mark.req("REQ-FBK-09")
def test_export_saves_just_the_audio_when_asked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    fake_render(data)
    to = tmp_path / "Documents"
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--audio-only", "--to", str(to)) == 0
    renoise = to / "BM-DRUM-02 (renoise).aiff"
    assert [p.name for p in to.iterdir()] == [renoise.name]
    assert renoise.read_bytes() == b"FORM....aiff"
    (data / "renders" / "BM-DRUM-02" / HASH / "BM-DRUM-02.aiff").write_bytes(b"FORM....new")
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--audio-only", "--to", str(to)) == 0
    assert renoise.read_bytes() == b"FORM....aiff"
    assert (to / "BM-DRUM-02 (renoise) 2.aiff").read_bytes() == b"FORM....new"
    assert capsys.readouterr().out.splitlines() == [
        str(renoise),
        str(to / "BM-DRUM-02 (renoise) 2.aiff"),
    ]


@pytest.mark.req("REQ-FBK-09")
def test_export_saves_any_render_still_kept_by_its_hash(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    fake_render(data)
    fake_render(data, variant="club", render_hash="fa83e074c4069c8b")  # a retired take's
    to = tmp_path / "Downloads"
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--to", str(to)) == 0
    assert [p.name for p in to.iterdir()] == ["BM-DRUM-02 (renoise)"]  # only the takes it has
    assert (
        run_cli(tmp_path, "export", "BM-DRUM-02", "--render", "fa83e074c4069c8b", "--to", str(to))
        == 0
    )
    assert (to / "BM-DRUM-02 (club)" / "BM-DRUM-02.aiff").is_file()
    capsys.readouterr()
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--render", "0000000000000000") == 1
    assert "no render 0000000000000000 is kept" in capsys.readouterr().out
    # A render named by hash is one take already: naming a take as well is refused.
    with pytest.raises(SystemExit):
        run_cli(tmp_path, "export", "BM-DRUM-02", "--render", "fa83e074c4069c8b", "--variant", "x")
    assert "not allowed with argument" in capsys.readouterr().err


@pytest.mark.req("REQ-FBK-09")
@pytest.mark.req("REQ-CAT-01")
def test_export_says_what_to_render_and_never_writes_into_a_source(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    out = tmp_path / "out"
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--to", str(out)) == 1
    assert "nothing rendered yet: run `mph bench render BM-DRUM-02`" in capsys.readouterr().out
    folder = fake_render(tmp_path / "data")
    (folder / "BM-DRUM-02.aiff").unlink()  # pruned (REQ-RET-01)
    assert run_cli(tmp_path, "export", "BM-DRUM-02", "--to", str(out)) == 1
    said = "pruned: run `mph bench render BM-DRUM-02 --variant renoise --force-rerender`"
    assert said in capsys.readouterr().out  # a plain render skips it (REQ-BEN-14)
    assert not out.exists()
    assert run_cli(tmp_path, "export", "BM-NOPE", "--to", str(out)) == 2
    library = tmp_path / "library"
    library.mkdir()
    raw = config.deep_merge(
        config.defaults(),
        {
            "paths": {"data_dir": str(tmp_path / "data")},
            "sources": [{"id": "lib", "kind": "local", "path": str(library)}],
        },
    )
    into = library / "mixes"
    asked = commands.Export(to=into)
    assert commands.cmd_export(config.parse(raw), FakeRunner(), ["BM-DRUM-02"], asked) == 2
    assert "in the source lib, which mph never writes to" in capsys.readouterr().err
    assert not into.exists()
