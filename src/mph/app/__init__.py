"""Booth, mph's local companion app (spec/components/companion-app.md, ADR-0015).

Four layers, each with one job (REQ-APP-02): the domain modules hold every
rule; ``views`` turns their data into what one view shows, as plain data;
``server`` answers requests, the only module that imports Starlette and
uvicorn, and ``pages`` lays view models out as HTML, the only one that
imports Jinja2. The browser's scripts in ``static/`` handle sound and input
and compute no domain fact. ``guard`` and ``audio`` hold the request checks
and the audio serving, as plain functions the server applies, and ``demo``
makes the made-up library the tests and pictures use (REQ-APP-25).
"""
