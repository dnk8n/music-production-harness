"""Health (spec/components/companion-app.md, REQ-UX-15): the doctor's findings, each problem
with its fix, the config and data folder, and the disk renders use (REQ-RET-07). The doctor
checks beside the app, so the page is ready at once."""

from __future__ import annotations

import html
import logging
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mph import config, doctor
from mph.app import demo, health, server
from mph.app.views import Badge
from tests.app.conftest import FROM_A_PAGE, ORIGIN, PORT

FINDINGS = (
    doctor.Finding(
        "component:renoise", doctor.Status.FAIL, "Renoise not found", "mph install renoise"
    ),
    doctor.Finding("secret:freesound", doctor.Status.WARN, "no key", "mph secrets set freesound"),
    doctor.Finding("component:ffmpeg", doctor.Status.OK, "ffmpeg 8.0", "never shown"),
    doctor.Finding("secrets", doctor.Status.SKIP, "Keychain only available on macOS"),
)
MB = 1000 * 1000  # decimal, as the Finder says sizes


def clock() -> datetime:
    return datetime(2026, 12, 25, 16, 5, tzinfo=UTC)


class Gated:
    """A check that goes on only when told to."""

    def __init__(self, freed: int = 300 * MB) -> None:
        self.go = threading.Semaphore(0)
        self.calls = 0
        self.freed = freed

    def __call__(self) -> tuple[doctor.Report, int, int]:
        self.calls += 1
        assert self.go.acquire(timeout=10)
        return doctor.Report(FINDINGS), 1200 * MB, self.freed


def settled(checkup: health.Checkup) -> health.Checked | None:
    deadline = time.monotonic() + 10
    while (found := checkup.look())[1]:
        assert time.monotonic() < deadline
        time.sleep(0.005)
    return found[0]


@pytest.mark.req("REQ-UX-15")
def test_the_doctor_checks_beside_the_page_one_check_at_a_time() -> None:
    check = Gated()
    checkup = health.Checkup(check, clock)
    assert checkup.look() == (None, False, "")
    assert checkup.start()
    assert not checkup.start()  # one at a time
    assert checkup.look()[1]  # checking
    check.go.release()
    last = settled(checkup)
    assert (
        last is not None and last.at == "2026-12-25T16:05:00Z" and last.report.findings == FINDINGS
    )
    assert checkup.start()  # and again, when asked
    assert checkup.look()[0] == last  # the last one shows while it checks
    check.go.release()
    settled(checkup)
    assert check.calls == 2


@pytest.mark.req("REQ-UX-15")
def test_a_check_that_breaks_says_so_and_the_log_has_the_rest(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken() -> tuple[doctor.Report, int, int]:
        raise OSError("the disk went away")

    checkup = health.Checkup(broken, clock)
    with caplog.at_level(logging.ERROR, logger="mph.app"):
        checkup.start()
        settled(checkup)
    last, going, broke = checkup.look()
    assert last is None and not going
    assert broke == "The check broke: the disk went away. The details are in data_dir/logs/app.log."
    assert "the doctor broke" in caplog.text


@pytest.mark.req("REQ-UX-15")
@pytest.mark.req("REQ-RET-07")
def test_health_shows_problems_with_their_fixes_the_config_and_the_disk(tmp_path: Path) -> None:
    home = tmp_path / "home"
    file = home / ".config" / "mph" / "config.toml"
    file.parent.mkdir(parents=True)
    file.write_text(f'[paths]\ndata_dir = "{home / "mph-data"}"\n')
    cfg = config.load(file)
    check = Gated()
    checkup = health.Checkup(check, clock)
    before = health.health_view(cfg, checkup, home, UTC)
    assert (before.checked, before.problems, before.renders, before.status) == ("", (), "", "")
    checkup.start()
    assert health.health_view(cfg, checkup, home, UTC).status == "Checking…"
    check.go.release()
    settled(checkup)
    view = health.health_view(cfg, checkup, home, UTC)
    assert (view.checked, view.checked_iso) == ("25 Dec 2026, 16:05", "2026-12-25T16:05:00Z")
    assert view.counts == "1 ok, 1 warning, 1 failure"
    assert [(f.check, f.badge, f.fix) for f in view.problems] == [
        ("component:renoise", Badge("bad", "failed"), "mph install renoise"),
        ("secret:freesound", Badge("mid", "warning"), "mph secrets set freesound"),
    ]
    assert [(f.check, f.fix) for f in view.fine] == [("component:ffmpeg", ""), ("secrets", "")]
    assert view.config == ("~/.config/mph/config.toml",)  # each file, the last one wins
    assert view.data_dir == "~/mph-data"
    assert view.renders == "Renders use 1.2 GB, and mph prune would free 300.0 MB."
    assert (view.doctor, view.prune) == ("mph doctor", "mph prune")  # it changes nothing


@pytest.mark.req("REQ-RET-07")
def test_the_disk_says_when_prune_has_nothing_to_free(tmp_path: Path) -> None:
    checkup = health.Checkup(Gated(freed=0), clock)
    checkup.start()
    checkup._check.go.release()  # type: ignore[attr-defined]
    settled(checkup)
    view = health.health_view(config.load(None), checkup, tmp_path)
    assert view.renders == "Renders use 1.2 GB, and mph prune has nothing to free."


def test_counts_name_each_kind_once() -> None:
    one = doctor.Report(FINDINGS[:1])
    assert health.counts(one) == "0 ok, 0 warnings, 1 failure"
    assert health.problems(doctor.Report(FINDINGS)) == 2
    assert health.unchecked() == (doctor.Report(()), 0, 0)


# --- through Booth's routes (REQ-APP-23) ------------------------------------------------------


@pytest.fixture
def gated(library: demo.Demo) -> Iterator[tuple[TestClient, Gated]]:
    """Booth, with a doctor that checks when a test says so."""
    check = Gated()
    held = server.Booth(
        library.lib, library.runner, PORT, library.cfg, home=library.home, check=check
    )
    with TestClient(server.create(held), base_url=ORIGIN, follow_redirects=False) as client:
        yield client, check
    check.go.release(100)


@pytest.mark.req("REQ-UX-15")
@pytest.mark.req("REQ-APP-26")
def test_health_opens_at_once_and_follows_the_check(gated: tuple[TestClient, Gated]) -> None:
    client, check = gated
    page = client.get("/health")  # the check started with Booth, and hasn't ended
    assert page.status_code == 200 and "Checking…" in page.text
    assert 'hx-get="/health/progress"' in page.text and 'aria-disabled="true"' in page.text
    part = client.get("/health/progress")
    assert "HX-Retarget" not in part.headers and "<html" not in part.text
    check.go.release()
    deadline = time.monotonic() + 10
    while "HX-Retarget" not in (done := client.get("/health/progress")).headers:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert "component:renoise" in done.text and "mph install renoise" in done.text
    again = client.post("/health", headers={**FROM_A_PAGE, "HX-Request": "true"})
    assert "Checking again…" in again.text
    twice = client.post("/health", headers={**FROM_A_PAGE, "HX-Request": "true"})
    assert "It is checking already." in twice.text
    plain = client.post("/health", headers=FROM_A_PAGE)
    assert plain.status_code == 303 and plain.headers["location"] == "/health"
    check.go.release(2)


@pytest.mark.req("REQ-UX-15")
def test_the_demo_shows_a_problem_with_its_fix(client: TestClient, booth: server.Booth) -> None:
    settled(booth.checkup)
    page = html.unescape(client.get("/health").text)
    assert "4 ok, 1 warning, 1 failure" in page
    assert "mph install renoise" in page and "mph secrets set freesound" in page
    assert "Check again" in page and "mph doctor" in page
