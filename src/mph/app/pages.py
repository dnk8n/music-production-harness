"""Booth's pages: view models laid out as HTML (spec/components/companion-app.md,
REQ-APP-02, REQ-APP-11).

The only module that imports Jinja2. Templates live in ``templates/``: one
per view, each extending the frame in ``frame.html``, and every component
(buttons, badges, stars, take tabs, forms, lists, empty and error states) is
a macro in ``components.html``, so each is made one way everywhere.
Everything is escaped, and an undefined name is an error rather than an
empty string, so a template can't quietly show nothing.
"""

from __future__ import annotations

from typing import Any

import jinja2

from mph import __version__
from mph.app import views

_ENV = jinja2.Environment(
    loader=jinja2.PackageLoader("mph.app", "templates"),
    autoescape=True,
    undefined=jinja2.StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
_ENV.globals.update(nav=views.NAV, version=__version__, app=views.APP)
_ENV.filters.update(stars=views.stars_text, star_words=views.star_words)


def render(template: str, **context: Any) -> str:
    """The page ``template`` makes of ``context``."""
    return _ENV.get_template(template).render(**context)
