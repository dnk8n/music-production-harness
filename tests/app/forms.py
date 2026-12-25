"""A form read out of a page, as a browser would send it: what the page fills in and the
server reads are then the same names, or a test fails."""

from __future__ import annotations

from html.parser import HTMLParser

UNSENT = ("submit", "button", "file")


class _Form(HTMLParser):
    def __init__(self, form_id: str) -> None:
        super().__init__()
        self.form_id = form_id
        self.inside = False
        self.box = ""  # the textarea or the select being read
        self.sent: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        found = {name: value or "" for name, value in attrs}
        if tag == "form":
            self.inside = found.get("id") == self.form_id
        if not self.inside:
            return
        if tag == "input" and found.get("type") not in UNSENT:
            choice = found.get("type") in ("radio", "checkbox")
            if not choice or "checked" in found:
                self.sent[found["name"]] = found.get("value", "on" if choice else "")
        elif tag in ("textarea", "select"):
            self.box = found["name"]
            self.sent[self.box] = ""
        elif tag == "option" and "selected" in found:
            self.sent[self.box] = found["value"]

    def handle_data(self, data: str) -> None:
        if self.inside and self.box and self.lasttag == "textarea":
            self.sent[self.box] += data

    def handle_endtag(self, tag: str) -> None:
        if self.inside and tag == "textarea":  # HTML drops the line it starts with
            self.sent[self.box] = self.sent[self.box].removeprefix("\n")
        if tag in ("textarea", "select"):
            self.box = ""
        if tag == "form":
            self.inside = False


def filled(page: str, form_id: str) -> dict[str, str]:
    """What the form holds, by the names of its fields."""
    form = _Form(form_id)
    form.feed(page)
    assert form.sent, f"the page has no form #{form_id}"
    return form.sent
