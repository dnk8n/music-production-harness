"""Booth in a real browser (spec/components/companion-app.md, REQ-APP-23):
Google Chrome where it is installed, Playwright's Chromium elsewhere, and
the console check each browser test ends with (REQ-APP-24)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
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

# The player plays at once, as it does after Dean's click, in a browser with
# no one at it.
ARGS = ("--autoplay-policy=no-user-gesture-required",)
CHOICES: tuple[str | None, ...] = ("chrome", None)  # Google Chrome, then Playwright's Chromium
HOW = (
    "no browser for Booth's browser tests: install Google Chrome, or run "
    "`uv run playwright install chromium`"
)
DESKTOP: ViewportSize = {"width": 1280, "height": 800}
PHONE: ViewportSize = {"width": 360, "height": 740}
Scheme = Literal["light", "dark"]


def launched(playwright: Playwright) -> Browser | None:
    for channel in CHOICES:
        try:
            return playwright.chromium.launch(args=list(ARGS), channel=channel)
        except PlaywrightError:
            continue
    return None


@dataclass
class Console:
    """What a page logged that it shouldn't have (REQ-APP-24): errors and
    warnings, script errors, resources that failed to load, and breaks of
    its Content-Security-Policy, which the browser logs as errors."""

    problems: list[str] = field(default_factory=list)
    allowed: list[re.Pattern[str]] = field(default_factory=list)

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
        if request.failure != "net::ERR_ABORTED":  # a media load the player stopped
            self.problems.append(f"failed to load {request.url}: {request.failure}")

    def _response(self, response: Response) -> None:
        if response.status >= 400:
            self.problems.append(f"{response.status} for {response.url}")

    def unexpected(self) -> list[str]:
        return [p for p in self.problems if not any(a.search(p) for a in self.allowed)]
