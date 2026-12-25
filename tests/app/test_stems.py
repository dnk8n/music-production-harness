"""A take's stems on its page (spec/components/companion-app.md, REQ-UX-03, step 6): why its
parts can't all be heard, the button that renders them, and how that goes (REQ-APP-26)."""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from html import unescape
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from mph.app import demo, server, stems, views
from mph.app.jobs import Progress
from mph.app.views import Stems, TakePanel
from mph.bench import feedback
from mph.renoise import bridge
from tests.app.conftest import FROM_A_PAGE

pytestmark = [pytest.mark.req("REQ-UX-03"), pytest.mark.req("REQ-BEN-26")]

TRIAL = ("BM-DEMO-02", "supercollider")
TRIAL_SAID = "This is a trial: its master alone."
ANEW = (
    "Its score, engine, audio settings or render code changed, so its master is rendered anew too."
)
HTMX = {**FROM_A_PAGE, "HX-Request": "true"}


def panel(booth: server.Booth, benchmark_id: str, take: str) -> TakePanel:
    """The take as its page shows it."""
    page = views.benchmark_view(booth.lib, benchmark_id, take)
    assert page is not None
    found = stems.on_page(booth.desk, page, booth.desk.jobs.every(stems.KIND)).chosen
    assert found is not None and found.name == take
    return found


def folder_of(library: demo.Demo, benchmark_id: str, take: str) -> Path:
    made = feedback.latest(library.lib.renders, benchmark_id, take)
    assert made is not None
    return library.lib.renders / benchmark_id / str(made["score_hash"])


def said(folder: Path, **more: Any) -> None:
    """Has the render's report say something else."""
    path = folder / "report.json"
    path.write_text(json.dumps(json.loads(path.read_text("utf-8")) | more), "utf-8")


# --- what the page says ----------------------------------------------------------------------


@pytest.mark.req("REQ-BEN-14")
def test_a_take_has_the_button_only_when_its_stems_arent_there(booth: server.Booth) -> None:
    trial = panel(booth, *TRIAL)
    assert trial.stems == Stems(TRIAL_SAID, "Render stems") and trial.gone == ()
    assert "trial" in [badge.label for badge in trial.badges]
    assert not any(row.stem or row.stem_gone for row in trial.sounds)
    whole = panel(booth, "BM-DEMO-01", "renoise")
    assert whole.stems is None and all(row.stem for row in whole.sounds)
    changed = panel(booth, "BM-DEMO-01", "synth-kit")  # they are an older render's
    assert changed.stems == Stems(ANEW, "Render stems again")
    assert all(row.stem for row in changed.sounds)  # and can be heard
    assert panel(booth, "BM-DEMO-03", "renoise").stems is None  # never rendered


def test_what_the_render_made_and_isnt_there_is_made_by_the_one_button(
    booth: server.Booth, library: demo.Demo
) -> None:
    folder = folder_of(library, "BM-DEMO-01", "renoise")
    (folder / "sounds" / "ohh.wav").unlink()
    sounds_only = panel(booth, "BM-DEMO-01", "renoise")  # nothing is to be said of its stems
    assert sounds_only.stems is None and sounds_only.gone == (
        views.Gone(
            views.RENDER,
            "A sound isn't on disk now. Render the take again to make it:",
            "mph bench render BM-DEMO-01 --variant renoise --stems --force-rerender",
        ),
    )
    (folder / "stems" / "clap.wav").unlink()
    (folder / "stems" / "kick.wav").unlink()
    found = panel(booth, "BM-DEMO-01", "renoise")
    assert found.play is not None and found.missing is None and found.gone == ()
    words = "A sound and 2 parts aren't on disk now."
    assert found.stems == Stems(words, "Render stems again")
    rows = {row.voice: row for row in found.sounds}
    assert rows["ohh"].alone is None and rows["ohh"].alone_gone == views.STEMS
    assert rows["kick"].stem is None and rows["kick"].stem_gone
    assert rows["chh"].stem is not None and not rows["chh"].stem_gone
    pruned = panel(booth, "BM-DEMO-02", "renoise")
    assert pruned.missing is not None and pruned.stems is not None
    assert pruned.stems.said == "3 parts aren't on disk now."


@pytest.mark.req("REQ-RET-08")
def test_a_take_that_plays_by_chance_says_to_save_a_copy_first(
    booth: server.Booth, library: demo.Demo
) -> None:
    """Rendering it again makes another performance, in place of the one kept."""
    folder = folder_of(library, "BM-DEMO-01", "renoise")
    kit = json.loads((folder / "report.json").read_text("utf-8"))["kit"]
    said(folder, kit=[one | {"chance": one["voice"] == "ohh"} for one in kit])
    shutil.rmtree(folder / "stems")  # pruned, keeping its delivered file
    shutil.rmtree(folder / "sounds")
    chance = (
        "The ohh voice plays by chance, so a new render is a new performance, in place of this"
        " one: save a copy first to keep it."
    )
    found = panel(booth, "BM-DEMO-01", "renoise")
    assert found.stems is not None
    assert found.stems.said == f"A sound and 4 parts aren't on disk now. {chance}"
    (folder / "BM-DEMO-01.wav").unlink()  # nothing is left to save
    found = panel(booth, "BM-DEMO-01", "renoise")
    assert found.stems is not None and "by chance" not in found.stems.said


def test_a_take_that_cant_render_here_says_why_and_has_no_button(
    booth: server.Booth, library: demo.Demo
) -> None:
    elsewhere = folder_of(library, "BM-DEMOX-01", "renoise")
    assert panel(booth, "BM-DEMOX-01", "renoise").stems is None  # all there
    shutil.rmtree(elsewhere / "stems")
    said(elsewhere, trial=True, files={"stems": [], "delivery": "BM-DEMOX-01.wav"})
    found = panel(booth, "BM-DEMOX-01", "renoise")
    assert found.stems == Stems(f"{TRIAL_SAID} This checkout can't render it.")
    tool = bridge.tools_folder(library.home)
    assert tool is not None
    shutil.rmtree(tool)
    found = panel(booth, "BM-DEMO-02", "renoise")
    assert found.stems is not None and not found.stems.button
    assert "Renoise can't render yet: run `mph renoise install`" in found.stems.said


# --- the button ------------------------------------------------------------------------------


def words(page: str) -> str:
    """What a page says, without its marks."""
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", page)))


def ended(booth: server.Booth) -> Progress:
    deadline = time.monotonic() + 20
    while (found := booth.desk.jobs.look((stems.KIND, " ".join(TRIAL)))) is None or not found.ended:
        assert time.monotonic() < deadline, found
        time.sleep(0.01)
    return found


ADDRESS = f"/benchmarks/{TRIAL[0]}"
ASKS = f"{ADDRESS}/stems?take={TRIAL[1]}"


@pytest.mark.req("REQ-APP-26")
def test_the_button_renders_them_beside_the_page_which_says_how_it_goes(
    client: TestClient, booth: server.Booth, library: demo.Demo, held: threading.Semaphore
) -> None:
    page = client.get(f"{ADDRESS}?take={TRIAL[1]}").text
    assert f'action="{ADDRESS}/stems"' in page and "Render stems" in page
    answer = client.post(f"{ADDRESS}/stems", data={"take": TRIAL[1]}, headers=HTMX)
    assert answer.status_code == 200
    assert "Rendering the stems of BM-DEMO-02 supercollider." in words(answer.text)
    assert f'hx-get="{ASKS}"' in answer.text and f'action="{ADDRESS}/stems"' not in answer.text
    part = client.get(ASKS).text
    assert "Rendering the stems of BM-DEMO-02 supercollider…" in part and "<html" not in part
    again = client.post(f"{ADDRESS}/stems", data={"take": TRIAL[1]}, headers=HTMX)  # never twice
    assert f'hx-get="{ASKS}"' in again.text
    assert f'hx-get="{ASKS}"' in client.get(f"{ADDRESS}?take={TRIAL[1]}").text  # and come back to
    held.release(10)
    assert not ended(booth).failed
    whole = client.get(ASKS)
    assert whole.headers["HX-Reswap"] == "outerMorph" and "<html" in whole.text
    assert "The stems of BM-DEMO-02 supercollider are rendered." in words(whole.text)
    assert "Play the kick part of supercollider" in whole.text
    assert "Render stems" not in whole.text and "trial" not in words(whole.text)
    asked = [call for call in library.runner.calls if "bench" in call]
    assert [call[call.index("bench") :] for call in asked] == [
        ("bench", "render", *TRIAL[:1], f"--variant={TRIAL[1]}", "--stems")
    ]


@pytest.mark.req("REQ-APP-26")
@pytest.mark.req("REQ-APP-13")
def test_a_render_that_fails_says_why_and_the_button_stays(
    client: TestClient, booth: server.Booth, library: demo.Demo
) -> None:
    assert library.runner.tools is not None
    library.runner.tools.breaks = "SuperCollider isn't installed"
    client.post(f"{ADDRESS}/stems", data={"take": TRIAL[1]}, headers=HTMX)
    assert ended(booth).failed
    whole = client.get(ASKS)
    why = "The stems of BM-DEMO-02 supercollider weren't rendered: SuperCollider isn't installed"
    assert why in words(whole.text)
    alert = re.search(r'role="alert">([^<]+)', whole.text)
    assert alert is not None and "rendered: SuperCollider isn&#39;t installed" in alert[1]
    assert f'action="{ADDRESS}/stems"' in whole.text
    library.runner.tools.breaks = ""
    client.post(f"{ADDRESS}/stems", data={"take": TRIAL[1]}, headers=HTMX)
    assert not ended(booth).failed
    assert "weren" not in words(client.get(f"{ADDRESS}?take={TRIAL[1]}").text)


def test_nothing_is_rendered_for_stems_that_are_there_or_for_no_take(
    client: TestClient, library: demo.Demo
) -> None:
    for benchmark_id, take in (
        ("BM-DEMO-01", "renoise"),  # they are all there
        ("BM-DEMO-03", "renoise"),  # never rendered
        ("BM-DEMO-01", "--all"),
        ("BM-NOPE", "renoise"),
    ):
        answer = client.post(f"/benchmarks/{benchmark_id}/stems", data={"take": take}, headers=HTMX)
        assert answer.status_code == (404 if benchmark_id == "BM-NOPE" else 200)
        assert "Rendering" not in words(answer.text)
    assert not [call for call in library.runner.calls if "bench" in call]


def test_without_scripts_the_button_leads_back_to_the_take(
    client: TestClient, booth: server.Booth
) -> None:
    answer = client.post(f"{ADDRESS}/stems", data={"take": TRIAL[1]}, headers=FROM_A_PAGE)
    assert answer.status_code == 303
    assert answer.headers["location"] == f"{ADDRESS}?take={TRIAL[1]}"
    assert not ended(booth).failed
