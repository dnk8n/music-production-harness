"""Booth's sound views, against the demo library (spec/components/companion-app.md):
Sounds (REQ-UX-11), a sound's page (REQ-UX-13), Made by mph (REQ-UX-14) and the
sounds the header's search finds (REQ-APP-07), as plain data (REQ-APP-02)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mph.app import demo, demo_sounds, sounds, views
from mph.bench import credits, projects
from mph.catalogue import provenance, shares

pytestmark = pytest.mark.req("REQ-APP-23")

EXTRAS = 45  # sounds with no file behind them: with the demo's 10, more than a page


@pytest.fixture(scope="module")
def many_made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("many-sounds")
    demo.make(root, sounds=EXTRAS)
    return root


@pytest.fixture
def many(many_made: Path) -> demo.Demo:
    made = demo.opened(many_made)  # only read, so not copied
    projects.use(made.settings)
    return made


def ask(library: demo.Demo, page: int = 1, **asked: str) -> sounds.SoundsView:
    return sounds.sounds_view(library.lib, asked, page)


def page_of(library: demo.Demo, digest: str, page: int = 1) -> sounds.SoundView:
    found = sounds.sound_view(library.lib, digest, page)
    assert found is not None
    return found


def named(found: sounds.SoundsView, name: str) -> sounds.SoundHit:
    return next(hit for hit in found.hits if hit.name == name)


# --- Sounds (REQ-UX-11) -----------------------------------------------------------------


@pytest.mark.req("REQ-UX-11")
def test_with_nothing_asked_it_lists_every_sound_by_its_folder_and_name(
    library: demo.Demo,
) -> None:
    found = ask(library)
    assert (found.asked, found.searched, found.catalogued, found.paging) == (
        False,
        True,
        True,
        None,
    )
    assert found.count == "10 sounds in the catalogue."
    assert found.status == ""  # nothing was asked, so the status area has nothing to say
    names = [hit.name for hit in found.hits]
    assert names[:3] == ["rain on a tin roof.wav", "demo clap.wav", "demo hat open.wav"]
    assert len(names) == 10  # what the library has: mph's own sounds are on Made by mph
    bass = named(found, "demo bass 124 Am.wav")  # a file's name, spelled as it is on disk
    assert (bass.folder, bass.licence, bass.why) == ("Demo Loops / Bass", "your own recording", "")
    assert bass.labels == ("bass", "124 BPM", "A minor", "loop", "1.94 s", "-12.7 LUFS")
    assert bass.href == f"/sounds/{bass.digest}"
    assert bass.play is not None
    assert (bass.play.src, bass.play.key) == (f"/audio/sounds/{bass.digest}", bass.digest)
    rain = named(found, "rain on a tin roof.wav")
    assert (rain.folder, rain.licence) == (
        "Fetched from freesound",
        "CC BY: free to use, with credit",
    )


@pytest.mark.req("REQ-UX-11")
def test_a_sound_that_moved_says_so_with_the_scan_that_finds_it(library: demo.Demo) -> None:
    shaker = named(ask(library), "demo shaker.wav")
    assert shaker.play is None
    assert shaker.gone is not None
    assert (shaker.gone.key, shaker.gone.command) == (views.SCAN, "mph catalogue scan")
    assert "isn't where the catalogue last saw it" in shaker.gone.said


@pytest.mark.req("REQ-UX-11")
def test_words_find_sounds_and_each_hit_says_where_they_are(library: demo.Demo) -> None:
    found = ask(library, q="demo 124")
    assert found.asked and found.count == "3 sounds match." == found.status
    assert {hit.name for hit in found.hits} == {
        "demo bass 124 Am.wav",
        "demo groove 124.wav",
        "The Made-Ups - Demo song.wav",
    }
    assert named(found, "demo groove 124.wav").why == "“demo” and “124” in its name"
    song = named(found, "The Made-Ups - Demo song.wav")
    assert song.why == "“demo” in its name; “124” in its labels"  # analysis measured it
    assert ask(library, q="drums").hits[0].why == "“drums” in its folders"
    nothing = ask(library, q="bagpipes")
    assert (nothing.hits, nothing.count, nothing.status) == (
        (),
        "No sound matches.",
        "No sound matches.",
    )


@pytest.mark.req("REQ-UX-11")
def test_filters_narrow_by_role_tempo_key_form_length_and_loudness(library: demo.Demo) -> None:
    def names(**asked: str) -> set[str]:
        return {hit.name for hit in sounds.sounds_view(library.lib, asked).hits}

    assert names(role="bass") == {"demo bass 124 Am.wav"}
    assert ask(library, role="bass").hits[0].why == "bass, from its folders, 50% sure"
    assert ask(library, key="Am", q="bass").hits[0].why == (
        "key A minor, from its file name; “bass” in its name"  # a label wins over analysis
    )
    assert {"demo bass 124 Am.wav", "demo groove 124.wav"} <= names(bpm="62")  # half time
    assert "demo bass 124 Am.wav" in names(key="Am")
    assert names(form="loop") >= {"demo groove 124.wav", "rain on a tin roof.wav"}
    assert names(form="loop").isdisjoint({"demo kick.wav", "demo clap.wav"})
    assert names(shortest="1", longest="2") == {
        "demo bass 124 Am.wav",
        "demo groove 124.wav",
        "rain on a tin roof.wav",
    }
    assert names(shortest="0,29", longest="0.31") == {"demo kick.wav"}  # a comma is a point
    quiet = ask(library, loudest="-20")
    assert {hit.name for hit in quiet.hits} == {
        "demo hat.wav",
        "demo rim.wav",
        "rain on a tin roof.wav",
    }
    assert quiet.note == (
        "1 sound isn't analysed yet, so a loudness filter leaves it out: "
        "`mph catalogue analyse` measures it."
    )


@pytest.mark.req("REQ-UX-11")
@pytest.mark.req("REQ-APP-13")
def test_a_filter_that_cant_be_read_is_named_beside_its_field_and_nothing_is_searched(
    library: demo.Demo,
) -> None:
    found = ask(library, key="purple", bpm="fast", shortest="1", longest="0.1", q="demo")
    assert (found.searched, found.hits, found.count) == (False, (), "")
    by_name = {f.name: f for f in found.filters}
    assert by_name["key"].error == "“purple” isn't a key."
    assert by_name["key"].value == "purple"  # what was typed stays in its field
    assert by_name["bpm"].error == "“fast” isn't a tempo. Type beats per minute, such as 124."
    assert by_name["longest"].error == "This is shorter than the shortest."
    assert by_name["q"].value == "demo" and not by_name["q"].error
    assert [(c.label, c.href) for c in found.wrong] == [
        ("Tempo (BPM)", "#find-bpm"),
        ("Key", "#find-key"),
        ("Longest (seconds)", "#find-longest"),
    ]
    assert found.status == "Not searched: check Tempo (BPM), Key and Longest (seconds)."
    assert (
        ask(library, form="spiral").filters[4].error
        == "“spiral” isn't a form. Choose one from the list."
    )
    assert ask(library, quietest="loud").filters[7].error == (
        "“loud” isn't a loudness. Type LUFS, such as -14."
    )


@pytest.mark.req("REQ-UX-11")
def test_a_value_the_lists_dont_hold_is_kept_as_one_of_their_choices(library: demo.Demo) -> None:
    role = ask(library, role="theremin").filters[1]
    assert ("theremin", "theremin") in role.choices and role.value == "theremin"
    assert ("bass", "bass") in role.choices and role.choices[0] == ("", "Any role")
    assert ask(library, role="theremin").hits == ()


@pytest.mark.req("REQ-UX-11")
def test_the_address_holds_only_what_was_asked(library: demo.Demo) -> None:
    asked = sounds.asked_of({"q": " kick ", "role": "", "bpm": "124", "other": "x"})
    assert asked["q"] == "kick" and set(asked) == set(sounds.FIELDS)
    assert sounds.address_of(asked) == "/sounds?q=kick&bpm=124"
    assert sounds.address_of(asked, 2) == "/sounds?q=kick&bpm=124&page=2"
    assert sounds.address_of(dict.fromkeys(sounds.FIELDS, "")) == "/sounds"
    assert len(sounds.asked_of({"q": "x" * 500})["q"]) == sounds.MOST_ASKED


@pytest.mark.req("REQ-UX-11")
def test_long_results_come_in_pages(many: demo.Demo) -> None:
    first = ask(many)
    assert first.paging is not None
    assert (first.paging.shown, first.paging.following) == ("1 to 50 of 55", "/sounds?page=2")
    second = ask(many, 2)
    assert second.paging is not None and second.paging.previous == "/sounds"
    assert len(second.hits) == 5
    assert {h.digest for h in first.hits}.isdisjoint(h.digest for h in second.hits)
    assert [h.digest for h in ask(many, 9).hits] == [h.digest for h in second.hits]  # the last
    kicks = ask(many, 2, role="kick")  # fits on a page: a page past it shows the first
    assert kicks.paging is None and kicks.hits
    assert all("kick" in hit.labels for hit in kicks.hits)


@pytest.mark.req("REQ-UX-11")
def test_with_no_catalogue_yet_it_says_to_scan(library: demo.Demo) -> None:
    with library.lib.connect() as conn, conn:
        conn.execute("DELETE FROM source_file")
    found = ask(library)
    assert (found.catalogued, found.hits, found.count) == (False, (), "")
    assert found.scan == "mph catalogue scan"


# --- the header's search (REQ-APP-07) ---------------------------------------------------


@pytest.mark.req("REQ-APP-07")
def test_the_headers_search_finds_sounds_too_each_to_play(library: demo.Demo) -> None:
    found = sounds.search_view(library.lib, "demo")
    groups = dict(found.groups)
    assert {"Project", "Benchmark", "Sound"} <= set(groups)
    heard = groups["Sound"]
    assert len(heard) == 9
    bass = next(hit for hit in heard if hit.label == "demo bass 124 Am.wav")
    assert bass.detail == "Demo Loops / Bass · bass, 124 BPM, A minor, loop, 1.94 s, -12.7 LUFS"
    assert bass.play is not None and bass.href.startswith("/sounds/")
    shaker = next(hit for hit in heard if hit.label == "demo shaker.wav")
    assert shaker.play is None and shaker.detail.endswith(" · not on disk now")
    assert found.more_sounds is None  # every one is shown
    assert (
        sounds.search_view(library.lib, "demo", page=2).groups
        == views.search_view(library.lib, "demo", page=2).groups
    )  # sounds come on the first page only


@pytest.mark.req("REQ-APP-07")
def test_the_headers_search_leads_to_every_sound_on_sounds(many: demo.Demo) -> None:
    found = sounds.search_view(many.lib, "extras")
    assert len(dict(found.groups)["Sound"]) == sounds.SHOWN_IN_SEARCH
    assert found.more_sounds is not None
    assert (found.more_sounds.label, found.more_sounds.href) == (
        "All 45 sounds that match, on Sounds",
        "/sounds?q=extras",
    )


@pytest.mark.req("REQ-APP-07")
def test_the_start_of_a_sounds_hash_opens_its_page(library: demo.Demo) -> None:
    bass = library.sounds().bass
    assert sounds.search_view(library.lib, bass[:8]).exact == f"/sounds/{bass}"
    assert sounds.search_view(library.lib, bass[:12].upper()).exact == f"/sounds/{bass}"
    assert sounds.search_view(library.lib, bass[:7]).exact == ""  # too short to be sure
    assert sounds.full_hash(library.lib, bass[:8]) == bass
    assert sounds.full_hash(library.lib, "0" * 8) == ""  # no sound's hash begins so
    assert sounds.full_hash(library.lib, "not-hex!") == ""


# --- a sound's page (REQ-UX-13) ---------------------------------------------------------


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-09")
def test_a_sounds_page_lays_out_everything_mph_knows_about_it(library: demo.Demo) -> None:
    bass = library.sounds().bass
    found = page_of(library, bass)
    assert found.name == "demo bass 124 Am.wav"
    assert [c.label for c in found.frame.crumbs] == ["Sounds"]
    assert found.described == "source, wav, 22050 Hz, 16-bit, 1 ch, 1.9 s"
    assert (found.short, found.kept, found.lineage, found.gone) == (bass[:12], "", None, None)
    assert found.play is not None
    assert (found.licence.short, found.licence.words, found.licence.badge) == (
        "own",
        "your own recording",
        sounds.FREE,
    )
    (row,) = found.files
    assert (row.source, row.path, row.licence, row.there) == (
        "demo",
        demo_sounds.BASS,
        "your own recording",
        True,
    )
    labels = [(r.name, r.value, r.origin, r.sure) for r in found.labels]
    assert ("Tempo", "124 BPM", "inside the file", "90%") in labels
    assert ("Key", "A minor", "its file name", "60%") in labels
    measured = {m.name: m.value for m in found.measures}
    assert measured["Length"] == "1.94 s" and measured["Loudness"] == "-12.7 LUFS"
    assert measured["Tempo"].startswith("124 BPM (") and measured["Key"] == "A minor"
    assert found.measured == "Analysed 17 Dec 2026, 15:11."
    assert ("Title", "Demo bass in A minor") in found.inside.tags
    assert found.inside.chunks[0] == "ACID: loop, 4 beats in 4/4 at 124 BPM, root A2 (45)"
    assert found.made_from_it == () and found.takes == ()
    assert found.used == "No render has played it yet."


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-06")
def test_a_sound_mph_made_shows_its_lineage_with_a_play_button_on_every_step(
    library: demo.Demo,
) -> None:
    made = library.sounds()
    found = page_of(library, made.beat)
    assert found.name == "0 to 0.484 s of the drums of The Made-Ups - Demo song.wav"
    assert [c.label for c in found.frame.crumbs] == ["Sounds", "Made by mph"]
    assert found.kept == demo_sounds.PICKS
    assert found.files == () and found.measured.startswith("Not analysed yet.")
    assert found.inside.said == "mph writes nothing inside the sounds it makes."
    here = found.lineage
    assert here is not None and here.here
    assert (here.recipe, here.play is not None) == ("trim(start=0, end=0.484)", True)
    (stem,) = here.inputs
    assert (stem.name, stem.recipe, stem.here) == (
        "The drums of The Made-Ups - Demo song.wav",
        "stems(model=htdemucs_ft, part=drums)",
        False,
    )
    assert stem.play is not None and stem.href == f"/sounds/{made.stems['drums']}"
    (song,) = stem.inputs
    assert (song.digest, song.recipe, song.inputs) == (made.song, "", ())
    assert song.play is not None


@pytest.mark.req("REQ-UX-13")
def test_a_sounds_page_lists_what_mph_made_from_it(library: demo.Demo) -> None:
    made = library.sounds()
    drums = page_of(library, made.stems["drums"])
    assert [row.digest for row in drums.made_from_it] == [made.beat]
    song = page_of(library, made.song)
    assert [row.name for row in song.made_from_it] == [  # the newest first
        "The vocals of The Made-Ups - Demo song.wav",
        "The other instruments of The Made-Ups - Demo song.wav",
        "The bass of The Made-Ups - Demo song.wav",
        "The drums of The Made-Ups - Demo song.wav",
    ]


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-TRK-05")
def test_a_sound_mph_made_has_the_licence_of_the_file_it_came_from(library: demo.Demo) -> None:
    made = library.sounds()
    assert page_of(library, made.song).licence.made_from is None  # the recording itself
    for stem_or_trim in (made.stems["drums"], made.beat):  # the beat is a trim of the stem
        licence = page_of(library, stem_or_trim).licence
        assert (licence.short, licence.badge) == ("own", sounds.FREE)
        assert licence.made_from is not None
        assert (licence.made_from.label, licence.made_from.href) == (
            "The Made-Ups - Demo song.wav",
            f"/sounds/{made.song}",
        )
    with library.lib.connect() as conn, conn:  # the trim of the groove, as if of the rain
        conn.execute(
            "UPDATE derivation SET inputs_json = ? WHERE output_hash = ?",
            (json.dumps([made.rain]), made.half),
        )
    licence = page_of(library, made.half).licence
    assert (licence.short, licence.title, licence.creator) == (
        "cc-by",
        "Rain on a tin roof",
        "A Made-Up Recordist",
    )
    assert licence.page.startswith("https://example.org/") and licence.terms
    assert licence.made_from is not None and licence.made_from.label == "rain on a tin roof.wav"


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-REL-03")
@pytest.mark.parametrize(
    ("licence", "badge"),
    [
        ("own", sounds.FREE),
        ("cc0", sounds.FREE),
        ("cc-by", sounds.FREE),
        ("commercial-pack", sounds.IN_A_TRACK),  # not by itself, but in a track that is released
        ("cc-by-nc", sounds.NOT_RELEASED),
        ("private", sounds.NOT_RELEASED),
        ("unknown", sounds.NOT_RELEASED),
    ],
)
def test_a_licence_says_what_it_allows_as_a_release_goes_by_it(
    library: demo.Demo, licence: str, badge: views.Badge
) -> None:
    with library.lib.connect() as conn, conn:
        conn.execute("UPDATE source SET licence = ? WHERE id = 'demo'", (licence,))
    made = library.sounds()
    assert page_of(library, made.groove).licence.badge == badge
    assert page_of(library, made.half).licence.badge == badge  # and a trim of it
    refused = credits.unreleasable([credits.Recording(("Drums",), "groove", licence=licence)])
    assert bool(refused) == (badge == sounds.NOT_RELEASED)  # what Finalize says of it


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-13")
def test_a_sound_edited_in_mph_can_be_marked_as_the_users_to_share(library: demo.Demo) -> None:
    made = library.sounds()
    before = page_of(library, made.beat).mark
    assert before == sounds.Mark(f"/sounds/{made.beat}/share", "", shares.TERMS)
    name = "0 to 0.484 s of the drums of The Made-Ups - Demo song.wav"
    assert sounds.mark(library.lib, made.beat, mine=True) == f"Yours to share: {name}."
    with library.lib.connect() as conn:
        (agreed,) = shares.standing(conn).values()
    marked = page_of(library, made.beat).mark
    assert marked is not None and marked.since == views.when(agreed.agreed_at, library.lib.tz)
    unmarked = page_of(library, made.stems["drums"]).mark  # what it was made from has none
    assert unmarked is not None and unmarked.since == ""
    assert sounds.mark(library.lib, made.beat, mine=False).startswith("Not yours to share any more")
    assert page_of(library, made.beat).mark == before
    assert page_of(library, made.groove).mark is None  # as it was found
    with pytest.raises(provenance.ProvenanceError, match="is as it was found"):
        sounds.mark(library.lib, made.groove, mine=True)


@pytest.mark.req("REQ-UX-13")
def test_a_sound_that_isnt_on_disk_says_how_to_make_it_again(library: demo.Demo) -> None:
    made = library.sounds()
    vocals = page_of(library, made.stems[demo_sounds.EMPTIED])
    assert vocals.play is None and vocals.gone is not None
    assert (vocals.gone.key, vocals.gone.command) == (views.REFRESH, "mph catalogue refresh")
    assert vocals.gone.said.startswith("mph made this sound. The cache was emptied")
    shaker = page_of(library, made.shaker)
    assert shaker.gone is not None and shaker.gone.command == "mph catalogue scan"
    assert [row.there for row in shaker.files] == [False]
    rain = library.lib.data_dir / "downloads" / demo_sounds.DOWNLOADS / demo_sounds.RAIN
    rain.unlink()
    gone = page_of(library, made.rain).gone
    assert gone is not None and gone.command == "mph catalogue refresh"
    assert gone.said == "mph downloaded this sound. It isn't on disk now:"


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-CAT-07")
def test_a_downloads_page_says_who_made_it_where_it_is_from_and_its_licence(
    library: demo.Demo,
) -> None:
    found = page_of(library, library.sounds().rain)
    licence = found.licence
    assert (licence.short, licence.badge) == ("cc-by", sounds.FREE)
    assert (licence.title, licence.creator) == ("Rain on a tin roof", "A Made-Up Recordist")
    assert licence.page.startswith("https://example.org/") and licence.terms
    assert licence.fetched == "17 Dec 2026, 14:30"
    assert [(f.source, f.licence) for f in found.files] == [("freesound", "each sound's own")]
    assert found.inside.said == "Nothing: the file says nothing about itself."


@pytest.mark.req("REQ-UX-13")
def test_the_takes_that_played_a_sound_are_listed_newest_first(library: demo.Demo) -> None:
    with library.lib.connect() as conn:
        (kick,) = conn.execute(
            "SELECT asset_hash FROM source_file WHERE rel_path = 'Demo Kit/demo kick.wav'"
        ).fetchone()
    found = page_of(library, kick)
    assert found.used == "4 renders of 4 takes played it."
    assert [t.label for t in found.takes] == [
        "BM-DEMOX-01 renoise",
        "BM-DEMOT-05 renoise",
        "BM-DEMO-02 renoise",
        "BM-DEMO-01 renoise",
    ]
    first = found.takes[0]
    assert (first.href, first.voices, first.renders, first.when) == (
        "/benchmarks/BM-DEMOX-01?take=renoise",
        "kick",
        "1 render",
        "18 Dec 2026, 09:40",
    )
    assert found.paging is None


@pytest.mark.req("REQ-UX-13")
@pytest.mark.req("REQ-APP-15")
def test_a_sounds_long_lists_are_held_to_a_page(
    library: demo.Demo, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = library.sounds()
    assert page_of(library, made.song).made_cut == ""
    monkeypatch.setattr(views, "PAGE_SIZE", 3)
    song = page_of(library, made.song)
    assert len(song.made_from_it) == 3 and song.made_cut == "The newest 3 of 4"
    with library.lib.connect() as conn:
        (kick,) = conn.execute(
            "SELECT asset_hash FROM source_file WHERE rel_path = 'Demo Kit/demo kick.wav'"
        ).fetchone()
    first, second = page_of(library, kick), page_of(library, kick, page=2)
    assert first.paging is not None and second.paging is not None
    assert first.paging.following == f"/sounds/{kick}?page=2#takes"  # not back to the top
    assert second.paging.previous == f"/sounds/{kick}#takes"
    assert [t.label for t in second.takes] == ["BM-DEMO-01 renoise"]


@pytest.mark.req("REQ-UX-13")
def test_a_hash_the_catalogue_doesnt_know_has_no_page(library: demo.Demo) -> None:
    assert sounds.sound_view(library.lib, "f" * 64) is None


@pytest.mark.req("REQ-UX-13")
def test_a_plain_file_name_keeps_its_spelling_and_mphs_steps_start_with_a_capital(
    library: demo.Demo,
) -> None:
    made = library.sounds()
    with library.lib.connect() as conn:
        assert sounds.name_of(conn, made.groove) == "demo groove 124.wav"
        assert sounds.name_of(conn, made.half) == "0 to 0.968 s of demo groove 124.wav"
        assert sounds.name_of(conn, made.stems["other"]) == (
            "The other instruments of The Made-Ups - Demo song.wav"
        )
        assert sounds.name_of(conn, "e" * 64) == "e" * 12  # nothing to call it by


# --- Made by mph (REQ-UX-14) ------------------------------------------------------------


@pytest.mark.req("REQ-UX-14")
def test_made_by_mph_lists_every_sound_mph_made_newest_first(library: demo.Demo) -> None:
    made = library.sounds()
    found = sounds.made_view(library.lib)
    assert found.said == "mph made 7 sounds." and found.paging is None
    assert [row.digest for row in found.made] == [
        made.cut,
        made.half,
        made.beat,
        *(made.stems[p] for p in ("vocals", "other", "bass", "drums")),
    ]
    half, beat, vocals = found.made[1:4]
    assert (half.recipe, half.length, half.when, half.stashes) == (
        "trim(start=0, end=0.968)",
        "0.97 s",
        "17 Dec 2026, 16:06",
        "",
    )
    assert [(c.label, c.href) for c in half.made_from] == [
        ("demo groove 124.wav", f"/sounds/{made.groove}")
    ]
    assert beat.stashes == demo_sounds.PICKS
    # #63: a stem's settings are words, shown as they were given
    assert vocals.recipe == "stems(model=htdemucs_ft, part=vocals)"
    assert vocals.play is None and vocals.gone is not None
    assert vocals.gone.command == "mph catalogue refresh"
    assert [c.label for c in found.frame.crumbs] == ["Sounds"]


@pytest.mark.req("REQ-UX-14")
def test_made_by_mph_says_how_to_make_a_sound_when_mph_has_made_none(
    library: demo.Demo,
) -> None:
    with library.lib.connect() as conn, conn:
        conn.execute("DELETE FROM derivation")
    found = sounds.made_view(library.lib)
    assert (found.made, found.count) == ((), 0)
    assert found.derive == "mph catalogue derive"


# --- the pages they share ---------------------------------------------------------------


def test_paging_holds_a_page_to_those_there_are() -> None:
    def href(n: int) -> str:
        return views.with_page("/x", n)

    assert views.paging(0, 3, href) == (1, None)
    assert views.paging(views.PAGE_SIZE, 1, href) == (1, None)
    number, found = views.paging(120, 9, href)
    assert number == 3 and found is not None
    assert (found.shown, found.previous, found.following) == ("101 to 120 of 120", "/x?page=2", "")
    number, found = views.paging(120, 0, href)
    assert number == 1 and found is not None and found.following == "/x?page=2"
