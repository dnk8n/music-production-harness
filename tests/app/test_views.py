"""Booth's view models, against the demo library: what each view shows, as
plain data, with every fact from the domain modules (REQ-APP-02)."""

from __future__ import annotations

import json
import shutil
from datetime import UTC, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest

from mph.app import demo, views
from mph.bench import feedback, listening, ratings

pytestmark = pytest.mark.req("REQ-APP-23")


def bench(
    library: demo.Demo, benchmark_id: str, take: str = "", **kw: object
) -> views.BenchmarkView:
    found = views.benchmark_view(library.lib, benchmark_id, take, **kw)  # type: ignore[arg-type]
    assert found is not None
    return found


def rendered(library: demo.Demo, benchmark_id: str, take: str) -> tuple[dict[str, Any], Path]:
    """A take's newest report, and its render's folder."""
    report = feedback.latest(library.lib.renders, benchmark_id, take)
    assert report is not None
    return report, library.lib.renders / benchmark_id / str(report["score_hash"])


@pytest.mark.req("REQ-UX-02")
def test_projects_lists_each_project_with_how_its_takes_stand(library: demo.Demo) -> None:
    found = views.projects_view(library.lib)
    assert [(p.name, p.benchmarks) for p in found.projects] == [
        ("Demo drums", 3),
        ("Demo track", 3),
    ]
    drums = found.projects[0]
    assert drums.href == "/projects/demo-drums"
    assert (
        drums.standing.words == "1 resolved, 1 unresolved, 3 to rate, 1 rendered again since rated"
    )
    assert [b.label for b in drums.standing.badges] == [
        "5 of 10 takes rendered",
        drums.standing.words,
        "1 take fail measurements",
    ]
    assert drums.ideas == 1  # the benchmark idea in it
    assert found.elsewhere is not None and found.elsewhere.name == "Not in this checkout"
    assert found.elsewhere.standing.rendered == 1
    assert [i.title for i in found.ideas] == ["Demo breaks"]
    assert found.frame.page_title == "Projects · Booth"


@pytest.mark.req("REQ-UX-02")
def test_a_tracks_blocks_are_listed_under_it_in_bar_order(library: demo.Demo) -> None:
    found = views.project_view(library.lib, "demo-track")
    assert found is not None
    assert [(b.id, b.bars, b.block) for b in found.benchmarks] == [
        ("BM-DEMOT-05", "", False),
        ("BM-DEMOT-01", "Bars 1 to 8", True),
        ("BM-DEMOT-02", "Bars 9 to 16", True),
    ]
    assert found.frame.crumbs == (views.Crumb("Projects", "/projects"),)
    assert views.project_view(library.lib, "no-such-project") is None


@pytest.mark.req("REQ-UX-02")
def test_a_project_shows_its_benchmark_ideas(library: demo.Demo) -> None:
    found = views.project_view(library.lib, "demo-drums")
    assert found is not None
    assert [b.id for b in found.benchmarks] == ["BM-DEMO-01", "BM-DEMO-02", "BM-DEMO-03"]
    assert [i.title for i in found.ideas] == ["Half-time shuffle"]
    assert found.benchmarks[2].standing.badges[0].label == "0 of 3 takes rendered"


@pytest.mark.req("REQ-UX-03")
def test_a_benchmark_has_a_tab_per_take_with_its_stars_and_standing(library: demo.Demo) -> None:
    found = bench(library, "BM-DEMO-01")
    assert found.frame.page_title == "BM-DEMO-01 Four on the floor · Booth"
    assert [c.label for c in found.frame.crumbs] == ["Projects", "Demo drums"]
    assert [(t.name, t.stars, t.rendered, t.chosen) for t in found.tabs] == [
        ("renoise", 4, True, True),
        ("supercollider", 2, True, False),
        ("synth-kit", None, True, False),
        ("fresh-take", None, False, False),
    ]
    assert found.tabs[1].href == "/benchmarks/BM-DEMO-01?take=supercollider"
    labels = {t.name: [b.label for b in t.badges] for t in found.tabs}
    assert labels["supercollider"] == [
        "unresolved by its stars",
        "rendered again since rated",
        "measurements pass",
    ]
    assert labels["synth-kit"] == ["to rate", "measurements fail"]
    assert labels["fresh-take"] == ["not rendered"]


@pytest.mark.req("REQ-UX-03")
def test_every_takes_measurements_are_side_by_side(library: demo.Demo) -> None:
    table = bench(library, "BM-DEMO-01").measurements
    assert table.takes == ("renoise", "supercollider", "synth-kit")
    timing = next(r for r in table.rows if r.name.startswith("timing"))
    assert timing.limit == "<= 5.0"
    assert [c.passed for c in timing.cells if c] == [True, True, False]
    assert timing.cells[2] is not None and timing.cells[2].value == "7.9"


@pytest.mark.req("REQ-FBK-01")
def test_each_take_plays_at_the_quietest_takes_loudness(library: demo.Demo) -> None:
    found = bench(library, "BM-DEMO-01")
    plays = [t.play for t in found.tabs if t.play]
    assert all(0 < p.matched <= 1 and p.plain == 1 for p in plays)
    assert {p.group for p in plays} == {"BM-DEMO-01"}

    quietest = listening.quietest(feedback.newest_reports(library.lib.renders))
    report = feedback.latest(library.lib.renders, "BM-DEMO-01", "renoise")
    assert report is not None
    assert plays[0].matched == listening.volume(report, quietest)


@pytest.mark.req("REQ-UX-03")
def test_the_chosen_take_shows_its_sounds_links_and_rating_form(library: demo.Demo) -> None:
    panel = bench(library, "BM-DEMO-01").chosen
    assert panel is not None and panel.name == "renoise"
    assert panel.made_from == "from 5eed0dd on main"
    assert panel.engine == "Renoise"
    assert panel.licence == "every sound free to share"
    assert views.licence_words("licence:private") == "has sounds that aren't free to share"
    assert panel.renoise == "BM-DEMO-01.xrns"
    assert [s.voice for s in panel.sounds] == ["kick", "clap", "chh", "ohh"]
    kick = panel.sounds[0]
    assert kick.alone is not None and kick.alone.src.startswith("/audio/sounds/")
    assert kick.stem is not None and kick.stem.src.endswith("/stems/kick.wav")
    # A part is on its take's timeline, so it keeps the playhead; a sound on
    # its own isn't.
    assert (kick.stem.group, kick.stem.key) == ("BM-DEMO-01", "renoise/kick")
    assert kick.alone.group == ""
    assert len({s.stem.key for s in panel.sounds if s.stem} | {"renoise"}) == 5
    assert panel.saved is not None and panel.saved.bundle.endswith("/bundle.zip")
    assert panel.saved.bundle_as == "BM-DEMO-01 Four on the floor (in Renoise).zip"
    form = panel.form
    assert form is not None and (form.stars, form.status, form.clears) == (4, None, True)
    assert form.meaning.text == ratings.meaning(4, None, clears=True)
    assert form.meanings["0:"].text == ratings.CLEARS
    assert [line.notes for line in panel.history] == [
        "Tight. The open hat could be a touch quieter."
    ]


@pytest.mark.req("REQ-UX-06")
def test_a_link_names_the_take_to_show(library: demo.Demo) -> None:
    found = bench(library, "BM-DEMO-01", "synth-kit")
    assert found.chosen is not None and found.chosen.name == "synth-kit"
    assert found.chosen.form is not None and found.chosen.form.meaning.savable is False
    wrong = bench(library, "BM-DEMO-01", "no-such-take")
    assert wrong.asked_take == "no-such-take"
    assert wrong.chosen is not None and wrong.chosen.name == "renoise"


@pytest.mark.req("REQ-UX-06")
def test_a_benchmark_that_doesnt_exist_says_where_to_go(library: demo.Demo) -> None:
    assert views.benchmark_view(library.lib, "BM-DEMO-99") is None
    missing = views.missing_benchmark("BM-DEMO-99")
    assert "no benchmark called BM-DEMO-99" in missing.said
    assert missing.links == (views.Crumb("Projects", "/projects"),)


@pytest.mark.req("REQ-UX-06")
def test_a_take_only_another_branch_rendered_shows_as_the_query_channel_lists_it(
    library: demo.Demo,
) -> None:
    found = bench(library, "BM-DEMOX-01")
    assert not found.in_checkout and found.project == "Not in this checkout"
    assert found.whole is None  # rated only where its score is
    assert found.tabs[0].badges[0].label == "elsewhere"


@pytest.mark.req("REQ-RET-06")
@pytest.mark.req("REQ-BEN-14")
def test_a_pruned_take_says_how_to_render_it_again(library: demo.Demo) -> None:
    """A plain render skips a take that was rendered and hasn't changed, so
    the command that makes its audio again forces it."""
    panel = bench(library, "BM-DEMO-02", "renoise").chosen
    assert panel is not None and panel.pruned and panel.play is None and panel.saved is None
    assert panel.missing == views.Gone(
        views.RENDER,
        "Its audio was pruned to save space. Render it again here, or in the terminal:",
        "mph bench render BM-DEMO-02 --variant renoise --force-rerender",
    )
    # Its parts are off, and tied to that note: it already says to render it.
    assert [(s.voice, s.stem_gone) for s in panel.sounds if s.stem is None] == [
        ("kick", True),
        ("chh", True),
        ("ohh", True),
    ]
    assert panel.gone == ()
    never = bench(library, "BM-DEMO-03").chosen
    assert never is not None and not never.rendered
    assert never.missing == views.Gone(
        views.RENDER,
        "Not rendered yet. Render it here, or in the terminal:",
        "mph bench render BM-DEMO-03 --variant renoise",
    )


@pytest.mark.req("REQ-UX-03")
def test_each_sound_on_its_own_is_the_one_the_take_played(library: demo.Demo) -> None:
    """A sample is the catalogue's; a synth's one-shot and a plug-in's hit are
    the render's own, since a plug-in voice's hash names its patch, which the
    catalogue doesn't have (Dean, 2026-12-19: BM-LTFS-05's "sound" didn't
    play)."""
    renoise = bench(library, "BM-DEMO-01", "renoise").chosen
    assert renoise is not None
    alone = {s.voice: s.alone for s in renoise.sounds}
    assert alone["kick"] is not None and alone["kick"].src.startswith("/audio/sounds/")
    hat = alone["ohh"]
    assert hat is not None and hat.src.endswith("/sounds/ohh.wav")
    assert hat.src.startswith("/audio/renders/BM-DEMO-01/")
    assert hat.label == "Surge XT: patches_demo/Demo hat open.fxp on its own"
    assert renoise.gone == ()
    synths = bench(library, "BM-DEMO-01", "supercollider").chosen
    assert synths is not None
    assert all(s.alone and s.alone.src.endswith(f"/sounds/{s.voice}.wav") for s in synths.sounds)


@pytest.mark.req("REQ-UX-03")
def test_a_sound_or_part_that_isnt_on_disk_says_what_makes_it_again(
    library: demo.Demo,
) -> None:
    _, folder = rendered(library, "BM-DEMO-01", "renoise")
    (folder / "sounds" / "ohh.wav").unlink()
    (folder / "stems" / "clap.wav").unlink()
    (folder / "stems" / "kick.wav").unlink()
    panel = bench(library, "BM-DEMO-01", "renoise").chosen
    assert panel is not None and panel.play is not None and panel.missing is None
    rows = {s.voice: s for s in panel.sounds}
    assert rows["ohh"].alone is None and rows["ohh"].alone_gone == views.RENDER
    assert rows["kick"].stem is None and rows["kick"].stem_gone
    assert rows["chh"].stem is not None and not rows["chh"].stem_gone
    assert panel.gone == (
        views.Gone(
            views.RENDER,
            "A sound and 2 parts aren't on disk now. Render the take again to make them:",
            "mph bench render BM-DEMO-01 --variant renoise --stems --force-rerender",
        ),
    )
    _, synths = rendered(library, "BM-DEMO-02", "supercollider")
    (synths / "sounds" / "chh.wav").unlink()
    one = bench(library, "BM-DEMO-02", "supercollider").chosen
    assert one is not None
    assert one.gone[0].said == "A sound isn't on disk now. Render the take again to make it:"


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-BEN-26")
def test_a_trial_says_how_to_hear_its_parts(library: demo.Demo) -> None:
    """Its master was all that was rendered, so nothing of it is missing."""
    report, folder = rendered(library, "BM-DEMO-01", "supercollider")
    report["trial"] = True
    report["files"].pop("stems")
    report["files"].pop("sounds", None)
    report.pop("on_disk")
    (folder / "report.json").write_text(json.dumps(report), "utf-8")
    shutil.rmtree(folder / "stems")
    shutil.rmtree(folder / "sounds")
    panel = bench(library, "BM-DEMO-01", "supercollider").chosen
    assert panel is not None and panel.play is not None and panel.missing is None
    assert "trial" in [badge.label for badge in panel.badges]
    assert not any(row.stem or row.stem_gone for row in panel.sounds)
    assert panel.gone == (
        views.Gone(
            views.RENDER,
            "This is a trial: its master alone. Render its parts too:",
            "mph bench render BM-DEMO-01 --variant supercollider --stems",
        ),
    )


@pytest.mark.req("REQ-UX-03")
@pytest.mark.req("REQ-RET-08")
def test_a_take_that_plays_by_chance_says_to_save_a_copy_first(library: demo.Demo) -> None:
    """Rendering it again makes another performance, in place of the one kept."""
    report, folder = rendered(library, "BM-DEMO-01", "renoise")
    for entry in report["kit"]:
        entry["chance"] = entry["voice"] == "ohh"
    report.pop("on_disk")
    (folder / "report.json").write_text(json.dumps(report), "utf-8")
    shutil.rmtree(folder / "stems")  # pruned, keeping its delivered file (REQ-RET-08)
    shutil.rmtree(folder / "sounds")
    panel = bench(library, "BM-DEMO-01", "renoise").chosen
    assert panel is not None and panel.play is not None and panel.missing is None
    assert panel.gone[0].said == (
        "A sound and 4 parts aren't on disk now. The ohh voice plays by chance, so a new"
        " render is a new performance, in place of this one: save a copy first to keep it."
        " Render the take again to make them:"
    )


@pytest.mark.req("REQ-UX-03")
def test_a_sample_that_isnt_on_disk_says_how_to_find_it(library: demo.Demo) -> None:
    """A sample from the library: a scan finds it if it moved. A sound mph
    downloaded or made: a refresh makes it again. Neither needs a render."""
    report, _ = rendered(library, "BM-DEMO-01", "renoise")
    digest = next(k["hash"] for k in report["kit"] if k["voice"] == "kick")
    (library.root / "sounds" / "Demo Kit" / "demo kick.wav").unlink()
    panel = bench(library, "BM-DEMO-01", "renoise").chosen
    assert panel is not None
    kick = panel.sounds[0]
    assert kick.alone is None and kick.alone_gone == views.SCAN
    assert panel.gone == (
        views.Gone(
            views.SCAN,
            "A sample from your library isn't where the catalogue last saw it. If it moved,"
            " scan the library again:",
            "mph catalogue scan",
        ),
    )
    with library.lib.connect() as conn, conn:
        conn.execute("UPDATE asset SET origin = 'derivative' WHERE hash = ?", (digest,))
    made = bench(library, "BM-DEMO-01", "renoise").chosen
    assert made is not None and made.sounds[0].alone_gone == views.REFRESH
    assert made.gone == (
        views.Gone(
            views.REFRESH,
            "A sound mph downloaded or made isn't on disk now. Make it again:",
            "mph catalogue refresh",
        ),
    )


@pytest.mark.req("REQ-UX-03")
def test_a_take_this_checkout_cant_render_says_so(library: demo.Demo) -> None:
    """Its score is on another branch, so no command here makes it again."""
    _, folder = rendered(library, "BM-DEMOX-01", "renoise")
    (folder / "BM-DEMOX-01.wav").unlink()
    panel = bench(library, "BM-DEMOX-01").chosen
    assert panel is not None and panel.pruned
    assert panel.missing == views.Gone(
        views.RENDER,
        "Its audio was pruned to save space. This checkout can't render it.",
        "",
    )


@pytest.mark.req("REQ-UX-05")
def test_rate_every_take_starts_empty_and_names_how_many_it_covers(library: demo.Demo) -> None:
    whole = bench(library, "BM-DEMO-01").whole
    assert whole is not None
    assert (whole.scope, whole.stars, whole.status) == ("all", 0, None)
    assert whole.label == "Save rating for every take (3)"
    assert not whole.meaning.savable
    track = bench(library, "BM-DEMOT-05")
    assert [line.about for line in track.whole_history] == [("for renoise",)]


@pytest.mark.req("REQ-APP-13")
def test_a_failed_save_keeps_what_dean_entered_and_says_why(library: demo.Demo) -> None:
    went = views.Outcome(error="something broke", notes="0:42 hats", stars=2, status="resolved")
    form = bench(library, "BM-DEMO-01", "renoise", outcomes={"renoise": went}).chosen.form  # type: ignore[union-attr]
    assert form is not None
    assert (form.stars, form.status, form.notes, form.error) == (
        2,
        "resolved",
        "0:42 hats",
        "something broke",
    )
    said = views.Outcome(said="Saved.")
    form = bench(library, "BM-DEMO-01", "renoise", outcomes={"renoise": said}).chosen.form  # type: ignore[union-attr]
    assert form is not None and (form.said, form.stars, form.notes) == ("Saved.", 4, "")


@pytest.mark.req("REQ-APP-07")
def test_search_opens_an_exact_id_and_lists_the_rest_by_kind(library: demo.Demo) -> None:
    assert views.search_view(library.lib, "bm-demo-02").exact == "/benchmarks/BM-DEMO-02"
    assert views.search_view(library.lib, "Demo drums").exact == "/projects/demo-drums"
    found = views.search_view(library.lib, "demo")
    assert [kind for kind, _ in found.groups] == ["Benchmark", "Project", "Idea"]
    assert found.groups[0][1][0].label == "BM-DEMO-01 Four on the floor"
    ideas_found = [hit.label for hit in found.groups[2][1]]  # by title or id (REQ-UX-10)
    assert ideas_found == ["Demo breaks (demo-breaks)", "Half-time shuffle (BM-DEMO-04)"]
    assert views.search_view(library.lib, "nothing like this").hits == ()
    assert views.search_view(library.lib, "  ").frame.title == "Search"


def test_times_are_shown_in_the_macs_time_zone() -> None:
    assert views.when("2026-12-18T16:05:00Z", UTC) == "18 Dec 2026, 16:05"
    berlin = timezone(timedelta(hours=1))
    assert views.when("2026-12-18T16:05:00Z", berlin) == "18 Dec 2026, 17:05"
    assert views.when("not a time", UTC) == "not a time"
    assert views.number(1.2300) == "1.23" and views.number(float("nan")) == "n/a"


@pytest.mark.req("REQ-APP-15")
def test_a_long_list_is_paged_with_the_page_in_the_address() -> None:
    items = list(range(120))
    shown, paging = views.paged(items, 2, lambda n: views.with_page("/x?q=a", n))
    assert shown == tuple(range(50, 100))
    assert paging == views.Paging(2, 3, "51 to 100 of 120", "/x?q=a", "/x?q=a&page=3")
    last, paging = views.paged(items, 99, lambda n: views.with_page("/x", n))
    assert last == tuple(range(100, 120)) and paging is not None and paging.number == 3
    assert paging.previous == "/x?page=2" and paging.following == ""
    assert views.paged(items[:50], 1, str) == (tuple(range(50)), None)
    many, paging = views.paged(range(4102), 83, str)  # a count reads as it does elsewhere
    assert many == (4100, 4101) and paging is not None
    assert paging.shown == "4,101 to 4,102 of 4,102"
    assert views.newest(range(4102))[1] == "The newest 50 of 4,102"


@pytest.mark.req("REQ-APP-15")
def test_a_project_with_many_benchmarks_is_paged(big: demo.Demo) -> None:
    first = views.project_view(big.lib, "demo-many-benchmarks")
    assert first is not None and len(first.benchmarks) == views.PAGE_SIZE
    assert first.paging is not None and first.paging.shown == "1 to 50 of 51"
    assert first.paging.following == "/projects/demo-many-benchmarks?page=2"
    second = views.project_view(big.lib, "demo-many-benchmarks", page=2)
    assert second is not None and [b.id for b in second.benchmarks] == ["BM-DEMOB-01"]
    found = views.search_view(big.lib, "made-up pattern", page=2)
    assert found.paging is not None and found.paging.previous == "/search?q=made-up+pattern"
    assert len(found.hits) == 1
