"""The Mac's own windows, opened for a page (spec/components/companion-app.md, REQ-UX-18)."""

from __future__ import annotations

from pathlib import Path

import pytest

from mph.app import finder
from mph.proc import Result, SubprocessRunner
from tests.fakes import FakeRunner

pytestmark = pytest.mark.req("REQ-UX-18")

# Somebody who presses a button of the window a second after it opens. macOS lets no
# program press Open in it, so the window ends as it does for that button.
SOMEBODY = """ObjC.registerSubclass({name: "Somebody", methods: {"press:": {
    types: ["void", ["id"]], implementation: () => app.stopModalWithCode(BUTTON)}}});
  $.Somebody.alloc.init.performSelectorWithObjectAfterDelayInModes(
    "press:", $(), 1, $(["NSModalPanelRunLoopMode"]));
  """
OPEN, CANCEL = "1", "0"


def mac(answer: Result) -> FakeRunner:
    return FakeRunner(
        on_path={"osascript": "/usr/bin/osascript", "open": "/usr/bin/open"},
        responses={"osascript": answer, "open": answer},
    )


def test_the_window_opens_where_the_user_was_and_gives_the_whole_path(tmp_path: Path) -> None:
    runner = mac(Result(0, "/Users/somebody/My music/\n"))
    chosen = finder.choose(runner, "folder", "Which folder?", tmp_path / "not" / "there yet")
    assert chosen == Path("/Users/somebody/My music")
    ((asked, _),) = runner.calls
    said = ("folder", "Which folder?", str(tmp_path))
    assert asked == ("osascript", "-l", "JavaScript", "-e", finder.CHOOSE, *said)


def test_nothing_that_was_typed_is_read_as_a_script(tmp_path: Path) -> None:
    """A folder's name can hold quotes, so it reaches the script as an argument."""
    nasty = tmp_path / '" & (do shell script "say no") & "'
    nasty.mkdir()
    runner = mac(Result(0, "/x.wav\n"))
    finder.choose(runner, "file", "Which file?", nasty)
    ((asked, _),) = runner.calls
    assert asked[4] == finder.CHOOSE and asked[-1] == str(nasty)
    assert "shell" not in finder.CHOOSE.lower()


def test_closing_the_window_chooses_nothing(tmp_path: Path) -> None:
    assert finder.choose(mac(Result(0, "\n")), "file", "Which file?", tmp_path) is None


@pytest.mark.parametrize("why", ["execution error: Error: no window (-2700)", ""])
def test_a_window_that_wont_open_says_why(tmp_path: Path, why: str) -> None:
    """One that something else ended has no reason to show (Dean's Mac, 2026-12-30)."""
    with pytest.raises(finder.FinderError) as wrong:
        finder.choose(mac(Result(1, stderr=f"{why}\n")), "file", "Which file?", tmp_path)
    said = f": {why}" if why else ""
    assert str(wrong.value) == f"couldn't open the window to choose a file{said}"


@pytest.mark.macos
@pytest.mark.parametrize("button", [OPEN, CANCEL])
def test_macos_opens_the_window_and_says_what_was_chosen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, button: str
) -> None:
    waits = "const pressed = panel.runModal"
    assert waits in finder.CHOOSE
    somebody = SOMEBODY.replace("BUTTON", button)
    monkeypatch.setattr(finder, "CHOOSE", finder.CHOOSE.replace(waits, somebody + waits))
    music = tmp_path / "My music"
    music.mkdir()
    chosen = finder.choose(
        SubprocessRunner(), "folder", "A test of mph: it closes by itself", music
    )
    assert (chosen is not None and chosen.samefile(music)) == (button == OPEN)


def test_the_finder_shows_a_file_that_is_there(tmp_path: Path) -> None:
    file = tmp_path / "Made up (Club master).zip"
    with pytest.raises(finder.FinderError, match=r"isn't in .* any more"):
        finder.show(mac(Result(0)), file)
    file.touch()
    runner = mac(Result(0))
    finder.show(runner, file)
    assert runner.calls == [(("open", "-R", str(file)), False)]
    with pytest.raises(finder.FinderError, match="couldn't open the Finder"):
        finder.show(mac(Result(1)), file)


def test_only_a_mac_has_these_windows() -> None:
    assert finder.can_choose(mac(Result(0))) and finder.can_show(mac(Result(0)))
    assert not finder.can_choose(FakeRunner()) and not finder.can_show(FakeRunner())
