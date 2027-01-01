"""Booth in a real browser (spec/components/companion-app.md, REQ-APP-23): Google Chrome
where it is installed and Playwright's Chromium elsewhere, or the browser that MPH_BROWSER
names, and the console check each browser test ends with (REQ-APP-24)."""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Literal

from playwright.sync_api import (
    Browser,
    ConsoleMessage,
    Page,
    Playwright,
    Request,
    Response,
    ViewportSize,
)
from playwright.sync_api import Error as PlaywrightError

CHROME, FIREFOX, WEBKIT = "chrome", "firefox", "webkit"  # WebKit is Safari's engine
NAMED = os.environ.get("MPH_BROWSER", CHROME)
HOW = {
    CHROME: "install Google Chrome, or run `uv run playwright install chromium`",
    FIREFOX: "run `uv run playwright install firefox`",
    WEBKIT: "run `uv run playwright install webkit`",
}
CHANNELS: tuple[str | None, ...] = ("chrome", None)  # Google Chrome, then Playwright's Chromium
# The player plays at once, as it does after Dean's click, in a browser with no one at it,
# and a test may read what a button copied.
CHROME_ARGS = ("--autoplay-policy=no-user-gesture-required",)
FIREFOX_PREFS: dict[str, str | float | bool] = {
    "media.autoplay.default": 0,
    "media.autoplay.blocking_policy": 0,
    "dom.events.testing.asyncClipboard": True,
}
CLIPBOARD = {CHROME: ("clipboard-read", "clipboard-write"), WEBKIT: ("clipboard-read",)}
# A media load that the player stopped, in each browser's words.
STOPPED = frozenset({"net::ERR_ABORTED", "NS_BINDING_ABORTED", "Load request cancelled"})
# WebKit's remark that a page which asks to be alone could also use shared memory.
REMARK = re.compile(r"^console warning: This document is not cross-origin isolated")
DESKTOP: ViewportSize = {"width": 1280, "height": 800}
PHONE: ViewportSize = {"width": 360, "height": 740}
Scheme = Literal["light", "dark"]


def launched(playwright: Playwright) -> Browser | None:
    """The browser to test in, or None when it isn't installed."""
    chromium = partial(playwright.chromium.launch, args=CHROME_ARGS)
    ways: Mapping[str, Sequence[Callable[[], Browser]]] = {
        CHROME: [partial(chromium, channel=channel) for channel in CHANNELS],
        FIREFOX: [partial(playwright.firefox.launch, firefox_user_prefs=FIREFOX_PREFS)],
        WEBKIT: [playwright.webkit.launch],
    }
    for launch in ways[NAMED]:
        try:
            return launch()
        except PlaywrightError:
            continue
    return None


def may_copy(page: Page, url: str) -> None:
    """Lets a test read what Booth copies, where the browser asks its user first."""
    if NAMED in CLIPBOARD:
        page.context.grant_permissions(CLIPBOARD[NAMED], origin=url)


def copied(page: Page) -> str:
    return str(page.evaluate("navigator.clipboard.readText()"))


@dataclass(frozen=True)
class Said:
    """What the status area held after one change of it (REQ-APP-13)."""

    announced: str  # what a screen reader finds
    shown: str  # what the eye sees
    height: int  # of the bar at the bottom of the window, which it is the top of


def listen(page: Page) -> Callable[[], list[Said]]:
    """Keeps what the status area says from now on, for the call it returns."""
    page.evaluate(
        """() => { const status = document.getElementById('status');
                   const words = (nodes) => nodes.map((one) => one.textContent).join('').trim();
                   window.said = [];
                   new MutationObserver(() => window.said.push({
                     announced: words([...status.childNodes].filter((one) => !one.ariaHidden)),
                     shown: words([status]), height: status.parentElement.offsetHeight,
                   })).observe(status, {childList: true, characterData: true, subtree: true}); }"""
    )
    return lambda: [Said(**one) for one in page.evaluate("window.said")]


@dataclass
class Console:
    """What a page logged that it shouldn't have (REQ-APP-24): errors and
    warnings, script errors, resources that failed to load, and breaks of
    its Content-Security-Policy, which the browser logs as errors."""

    problems: list[str] = field(default_factory=list)
    allowed: list[re.Pattern[str]] = field(default_factory=lambda: [REMARK])

    def watch(self, page: Page) -> Console:
        page.on("console", self._console)
        page.on("pageerror", lambda error: self.problems.append(f"script error: {error}"))
        page.on("requestfailed", self._failed)
        page.on("response", self._response)
        return self

    def allow(self, pattern: str) -> None:
        """A problem the test causes on purpose, such as a page that isn't there."""
        self.allowed.append(re.compile(pattern))

    def _console(self, message: ConsoleMessage) -> None:
        if message.type in ("error", "warning"):
            self.problems.append(f"console {message.type}: {message.text}")

    def _failed(self, request: Request) -> None:
        if request.failure not in STOPPED:
            self.problems.append(f"failed to load {request.url}: {request.failure}")

    def _response(self, response: Response) -> None:
        if response.status >= 400:
            self.problems.append(f"{response.status} for {response.url}")

    def unexpected(self) -> list[str]:
        return [p for p in self.problems if not any(a.search(p) for a in self.allowed)]
