"""Ideas in Booth (spec/components/companion-app.md, REQ-UX-10; spec/components/feedback.md,
REQ-FBK-08): added where they would go, refused with the reason beside the field, dropped
with Undo, and listed by project."""

from __future__ import annotations

import html

import httpx2 as httpx
import pytest
from starlette.testclient import TestClient

from mph.app import demo, ideas, views
from mph.bench import ideas as found_ideas
from tests.app import forms
from tests.app.conftest import FROM_A_PAGE


def sent(
    kind: str, parent: str = "", title: str = "", ref: str = "", notes: str = ""
) -> dict[str, str]:
    return {"kind": kind, "parent": parent, "title": title, "ref": ref, "notes": notes}


@pytest.mark.req("REQ-UX-10")
@pytest.mark.req("REQ-FBK-08")
def test_saving_with_no_id_fills_one_in_and_says_where_it_went(library: demo.Demo) -> None:
    went = ideas.add(library.lib, sent("benchmark", "demo-drums", "Rolling toms"))
    assert not went.refused and went.added
    assert went.said == "Added the benchmark idea “Rolling toms”, BM-DEMO-05 in Demo drums."
    project = views.project_view(library.lib, "demo-drums", went=went)
    assert project is not None
    added = next(i for i in project.ideas if i.title == "Rolling toms")
    assert (added.ref, added.where, added.just_added) == (
        "BM-DEMO-05",
        "A new benchmark in Demo drums",
        True,
    )
    assert project.status == went.said
    variant = ideas.add(library.lib, sent("variant", "BM-DEMO-01", "Shaker on top"))
    assert variant.said == "Added the variant idea “Shaker on top”, shaker-on-top in BM-DEMO-01."
    named = ideas.add(library.lib, sent("project", "", "Dub techno", "dub-techno-sketches"))
    assert named.said == "Added the project idea “Dub techno”, dub-techno-sketches."


@pytest.mark.req("REQ-UX-10")
def test_a_typed_id_that_is_taken_or_malformed_is_refused_beside_the_field(
    library: demo.Demo,
) -> None:
    typed = sent("benchmark", "demo-drums", "Half-time", "drums 1", "The kick on one.")
    went = ideas.add(library.lib, typed)
    assert went.refused and went.errors.keys() == {"ref"}
    assert went.said.startswith("Not saved: An id here looks like BM-DRUM-01")
    form = views.idea_form("benchmark", "demo-drums", "/projects/demo-drums", went)
    assert form.refused and form.ref.error == went.errors["ref"]
    assert (form.title.value, form.notes.value, form.ref.value) == (
        "Half-time",
        "The kick on one.",
        "drums 1",
    )  # nothing typed is lost
    other = views.idea_form("project", "", "/projects", went)  # another form on the page
    assert not other.refused and other.title.value == "" and other.ref.error == ""
    taken = ideas.add(library.lib, sent("benchmark", "demo-drums", "Again", "BM-DEMO-01"))
    assert taken.refused and "BM-DEMO-01" in taken.errors["ref"]
    untitled = ideas.add(library.lib, sent("project", "", "  "))
    assert untitled.refused and untitled.errors.keys() == {"title"}


@pytest.mark.req("REQ-UX-10")
@pytest.mark.req("REQ-APP-12")
def test_drop_takes_the_ideas_under_it_and_undo_brings_back_just_those(
    library: demo.Demo,
) -> None:
    project = ideas.add(library.lib, sent("project", "", "Rolling hats"))
    under = ideas.add(library.lib, sent("benchmark", "rolling-hats", "First pattern"))
    assert not under.refused
    went = ideas.drop(library.lib, project.added)
    assert went.said == "Dropped “Rolling hats”, and 1 idea under it." and went.dropped
    projects = views.projects_view(library.lib, went)
    dropped = next(i for i in projects.ideas if i.n == project.added)
    assert dropped.just_dropped and dropped.undo  # Undo, in its place
    back = ideas.drop(library.lib, project.added, undo=True)
    assert back.said == "Brought back “Rolling hats”, and 1 idea under it."
    again = ideas.drop(library.lib, project.added, undo=True)
    assert again.refused and again.said.startswith("Not brought back: ")
    unknown = ideas.drop(library.lib, 999)
    assert unknown.refused and unknown.said.startswith("Not dropped: ")


@pytest.mark.req("REQ-UX-10")
def test_ideas_lists_every_idea_by_project_built_ones_linking_to_what_they_became(
    library: demo.Demo,
) -> None:
    with library.lib.connect() as conn, conn:  # an idea that was built since: its take is here
        built = conn.execute(
            "INSERT INTO idea (kind, ref, parent, title, notes, ref_given, created_at) "
            "VALUES ('variant', 'synth-kit', 'BM-DEMO-01', 'In the synth kit', '', 1, '')"
        ).lastrowid
    ideas.drop(library.lib, ideas.add(library.lib, sent("project", "", "Ambient")).added)
    view = ideas.ideas_view(library.lib)
    assert [p.name for p in view.projects] == ["Ambient", "Demo breaks", "Demo drums"]
    drums = view.projects[2]
    assert drums.href == "/projects/demo-drums"  # it exists
    assert [(i.kind, i.title, i.badge.label) for i in drums.ideas] == [
        ("benchmark", "Half-time shuffle", "open"),
        ("variant", "Dub chords on the offbeat", "open"),
        ("variant", "In the synth kit", "built"),
    ]
    became = next(i for i in drums.ideas if i.n == built)
    assert became.href == "/benchmarks/BM-DEMO-01?take=synth-kit" and not became.drop
    ambient = view.projects[0].ideas[0]
    assert ambient.badge.label == "dropped" and ambient.undo and not ambient.drop
    assert view.projects[0].href == ""  # never built
    assert view.counts == "3 open, 1 built, 1 dropped"
    assert ideas.page_of(library.lib, built or 0) == 1 and ideas.page_of(library.lib, 999) == 0


def test_an_empty_list_says_so(library: demo.Demo) -> None:
    with library.lib.connect() as conn, conn:
        conn.execute("DELETE FROM idea")
    view = ideas.ideas_view(library.lib)
    assert view.projects == () and view.counts == "No ideas yet"


@pytest.mark.req("REQ-UX-10")
def test_the_idea_forms_are_where_their_ideas_would_go(library: demo.Demo) -> None:
    projects = views.projects_view(library.lib)
    assert (projects.idea_form.kind, projects.idea_form.summary) == ("project", "+ Project idea")
    project = views.project_view(library.lib, "demo-drums")
    assert project is not None and project.idea_form.parent == "demo-drums"
    assert "BM-DEMO-05" in project.idea_form.ref.hint  # the id mph would fill in
    bench = views.benchmark_view(library.lib, "BM-DEMO-01", "renoise")
    assert bench is not None and bench.idea_form is not None
    assert (bench.idea_form.kind, bench.idea_form.back) == (
        "variant",
        "/benchmarks/BM-DEMO-01?take=renoise",
    )
    assert bench.idea_form.draft == "idea:variant:BM-DEMO-01"  # what is typed is kept
    elsewhere = views.benchmark_view(library.lib, "BM-DEMOX-01")
    assert elsewhere is not None and elsewhere.idea_form is None  # its score isn't here


def test_a_reason_reads_as_a_sentence() -> None:
    assert ideas.sentence(" no idea 3 is open ") == "No idea 3 is open."
    assert ideas.sentence("Done.") == "Done."
    with pytest.raises(found_ideas.IdeaError) as raised:
        raise found_ideas.IdeaError("bad", "ref")
    assert raised.value.field == "ref"


# --- through Booth's routes (REQ-APP-23) ------------------------------------------------------

HTMX = {**FROM_A_PAGE, "HX-Request": "true"}


def post(client: TestClient, address: str, script: bool = True, **sent: str) -> httpx.Response:
    return client.post(address, data=sent, headers=HTMX if script else FROM_A_PAGE)


@pytest.mark.req("REQ-UX-10")
@pytest.mark.req("REQ-APP-12")
def test_an_idea_saved_from_a_project_shows_there_with_what_was_said(client: TestClient) -> None:
    back = "/projects/demo-drums"
    answer = post(client, "/ideas", kind="benchmark", parent="demo-drums", title="Toms", back=back)
    assert answer.status_code == 200
    assert "Added the benchmark idea “Toms”, BM-DEMO-05 in Demo drums." in html.unescape(
        answer.text
    )
    assert "<h1>Demo drums</h1>" in answer.text and 'class="idea just"' in answer.text
    plain = post(client, "/ideas", False, kind="project", title="Dub", back="/projects")
    assert plain.status_code == 303 and plain.headers["location"] == "/projects"  # POST, then GET
    elsewhere = post(
        client, "/ideas", False, kind="project", title="Ska", back="https://example.com"
    )
    assert elsewhere.headers["location"] == "/ideas"  # only Booth's own views


@pytest.mark.req("REQ-UX-10")
@pytest.mark.req("REQ-APP-07")
@pytest.mark.parametrize("script", [True, False])
def test_a_refused_idea_comes_back_with_the_reason_and_what_was_typed(
    client: TestClient, script: bool
) -> None:
    sent = {"kind": "benchmark", "parent": "demo-drums", "title": "Toms", "ref": "toms 1"}
    answer = post(
        client, "/ideas", script, **sent, notes="Low and high.", back="/projects/demo-drums"
    )
    assert answer.status_code == 422
    found = forms.filled(answer.text, "idea-benchmark")
    assert (found["title"], found["notes"], found["ref"]) == ("Toms", "Low and high.", "toms 1")
    assert 'aria-invalid="true"' in answer.text and "An id here looks like" in answer.text


@pytest.mark.req("REQ-UX-10")
@pytest.mark.req("REQ-APP-12")
def test_drop_offers_undo_in_its_place_and_undo_brings_it_back(client: TestClient) -> None:
    dropped = post(client, "/ideas/1/drop", back="/ideas")
    assert dropped.status_code == 200 and "Dropped “Demo breaks”." in html.unescape(dropped.text)
    assert 'action="/ideas/1/undo"' in dropped.text
    back = post(client, "/ideas/1/undo", back="/ideas")
    assert "Brought back “Demo breaks”." in html.unescape(back.text)
    again = post(client, "/ideas/1/undo", back="/ideas")
    assert again.status_code == 422 and "Not brought back: " in html.unescape(again.text)
    odd = post(client, "/ideas/1/undo", back="/ideas?page=²")  # a digit, though not a number
    assert odd.status_code == 422 and 'id="idea-1"' in odd.text
    plain = post(client, "/ideas/1/drop", False, back="/ideas?page=1")
    assert plain.status_code == 303 and plain.headers["location"] == "/ideas?page=1"


@pytest.mark.req("REQ-UX-10")
def test_a_link_to_an_idea_opens_the_page_that_shows_it(client: TestClient) -> None:
    found = client.get("/ideas?idea=2")
    assert found.status_code == 303 and found.headers["location"] == "/ideas#idea-2"
    page = client.get("/ideas").text
    assert 'id="idea-2"' in page and "3 open" in page
    for asked in ("99", "two", "²"):  # a digit, though not a number
        missing = client.get(f"/ideas?idea={asked}")
        assert missing.status_code == 404 and "No such idea" in missing.text


@pytest.mark.req("REQ-APP-07")
@pytest.mark.req("REQ-UX-10")
def test_search_opens_the_idea_an_id_names_and_lists_them_when_it_names_more(
    library: demo.Demo,
) -> None:
    def asked() -> views.SearchView:
        return views.search_view(library.lib, "Rolling-Toms")

    first, second = (  # a take's id is its benchmark's own, so another may have it too
        ideas.add(library.lib, sent("variant", parent, "Toms", "rolling-toms")).added
        for parent in ("BM-DEMO-01", "BM-DEMO-02")
    )
    both = [views.ideas_href(first), views.ideas_href(second)]
    assert asked().exact == "" and [hit.href for hit in asked().hits] == both
    ideas.drop(library.lib, first)
    assert asked().exact == both[1]  # the open one
    ideas.drop(library.lib, second)
    assert asked().exact == "" and [hit.href for hit in asked().hits] == both
