# ADR-0015: Booth, the companion app: Starlette, pages made on the server, htmx

**Status:** accepted
**Date:** 2026-12-05

## Context

Dean asked on 2026-12-05 for the catalogue and benchmark site to become
mph's local companion app: "a lot more easy to navigate", with a robust
software architecture and standard UI practice, its user experience written
into the spec and matched by end-to-end tests, and as much care for unit and
functional tests in the frontend as in the backend. It is a prerequisite
for issue #79: it will hold the brief intake form, at three levels (no LLM,
a local LLM, Claude), and the knobs that render a take again with no agent.
ADR-0013 kept Python and left the site's stack to issue #31. This is that
choice.

Today one page is both the sample browser and the listening page
(spec/components/browser.md, spec/components/feedback.md): about 860 lines
of HTML and inline JavaScript, whose JavaScript has no tests, served by
about 390 lines of hand-written server on the standard library's
`http.server`. What it gets wrong:

- **One address for everything.** Tabs and folds stand in for pages, so
  nothing can be linked, the browser's Back button leaves the page, and an
  agent can't send Dean to the take it wants heard. An open benchmark shows
  every take's rating form at once, one under another.
- **Panels in the wrong place.** The search form sits above every tab, the
  selection and lineage panels show beside the benchmarks, and the "Made by
  mph" tab doesn't open (#63).
- **Rules in the browser.** The page works out loudness matching and how
  takes stand in JavaScript that no test covers, against ADR-0013's rule
  that the page only shows what Python works out.
- **A server mph shouldn't have to write.** It reads a file whole for every
  request, ranges included, which for a long take's 96 kHz float stems is
  hundreds of megabytes each time the player seeks, and keeps up to eight
  AIFF decodes in memory whatever their size. Headers, limits and error text
  are written by hand, and Python's documentation warns that `http.server`
  "only implements basic security checks".

## Decision

Rebuild it as one app that mph serves on 127.0.0.1, with pages made on the
server and a little JavaScript where HTML can't do the job.
spec/components/companion-app.md holds its views, journeys, rules and API.

### Stack

- **Server: Starlette 1.x on uvicorn.** A small, typed ASGI toolkit, stable
  since 1.0 (March 2026). It brings, tested by others, what the hand-written
  server lacks: routing; files streamed from disk with byte ranges (one or
  several, and `If-Range`); a Host allow-list and a request body limit;
  streamed responses, for server-sent events that report render progress;
  and a test client that drives the app without opening a socket.
- **Pages: Jinja2 templates**, autoescaped, one per view, sharing one layout
  and one macro per component.
- **In the browser: htmx 4 and a few custom elements, with no build step.**
  htmx makes links and forms update the page in place and keeps the address
  and the history right. Its morph swaps, built in since 4.0, change only
  what changed, so focus, typed text and playing audio survive an update
  (REQ-APP-12). Plain custom
  elements (web components, no framework) do what HTML can't: the player
  bar, layering with the Web Audio API, stars, knobs, keyboard shortcuts and
  form drafts. htmx is one file with no dependencies, under the 0BSD
  licence, about 13 KB compressed. It is kept in the repo unminified, as its
  ES module build, so an upgrade's diff can be read, and a test checks its
  version and hash (REQ-APP-21).
- **API: JSON over HTTP, described by OpenAPI 3.1**, generated from the
  query channel's tool registry (spec/components/query-channel.md). Its
  input schemas are JSON Schema, which OpenAPI 3.1 takes as it is.
- **Tests: pytest throughout**, so every test links its requirement
  (REQ-PRC-02): view models as unit tests; routes through Starlette's test
  client as functional tests; custom elements as component tests in a real
  browser; journeys end to end with Playwright for Python; every view and
  component scanned by axe-core (axe-playwright-python). Playwright drives
  Google Chrome where it is installed (CI's image has it), so nothing is
  downloaded there, and its own Chromium elsewhere. Since 2026-12-23 CI also
  runs them in Playwright's Firefox and WebKit (REQ-APP-23).

### Dependencies (REQ-ENG-05)

At runtime, ten packages, all pure Python apart from MarkupSafe's optional
speed-ups: starlette (with anyio, idna and typing-extensions), uvicorn (with
click and h11), jinja2 (with MarkupSafe), and python-multipart, which
Starlette needs to read forms. Each is imported only by the app module that
needs it, checked by the same architecture test that keeps numpy and
librosa in their modules. For tests only: playwright, pytest-playwright,
axe-playwright-python and httpx. No Node.js, npm or bundler, on the Mac or
in CI.

### Layers

1. Domain modules (`mph.catalogue`, `mph.bench`, `mph.query`) keep every
   rule, as they do now.
2. View models (`mph.app.views`) turn domain data into what one view shows,
   as plain data: no HTTP, no HTML.
3. Routes render a view model as a page or as JSON, and turn a form into one
   domain call.
4. The browser shows the pages. Its scripts handle sound and input, and
   compute no domain fact.

### Name

**Booth**, Dean's pick (2026-12-05): both the record shop's listening
booth, where takes are judged, and the DJ booth, with its knobs and, later,
live play. The other options were Crate, the working name (crate digging
through samples), Dubplate (a one-off cut played on the system before
release) and Desk (the mixing desk, and the desk a brief is written at).
The command is `mph app`, so a later rename would change only what the
pages say.

## Alternatives considered

- *Keep the standard-library server and plain JavaScript, split into tested
  modules.* No new dependencies, but mph would go on writing HTTP itself
  (ranges, streaming, headers, limits), plus a small framework of its own
  for routing and drawing pages in the browser: the code most likely to
  break, and the furthest from music.
- *FastAPI instead of Starlette.* It is built on Starlette and writes the
  OpenAPI document from pydantic models, but its validation would duplicate
  the tool registry's schemas, which already give the API its contract, and
  it adds pydantic with its compiled core, typing-inspection, annotated-doc
  and opentelemetry-api: seventeen packages for the same app instead of
  ten.
- *A single-page app in Svelte or Preact, built with Vite, in TypeScript.*
  The most common way to build a UI today, with typed components and plenty
  of testing tools. Set aside for three reasons. It needs Node and npm on the
  Mac and in CI, with hundreds of packages in the build, while npm keeps
  being hit by self-spreading malware: on 19 May 2026 one wave published 637
  malicious versions of 323 packages within an hour, planting a Claude Code
  SessionStart hook and a macOS LaunchAgent to stay
  ([Snyk](https://snyk.io/blog/mini-shai-hulud-antv-npm-supply-chain-attack/)).
  Rules would split between Python and TypeScript. And a build would stand
  between the checkout and the running app. Standard UI practice is about
  what Dean sees and does: pages with addresses, a Back button that works,
  accessible forms, and controls that behave the same everywhere. Pages
  made on the server give all of that with less code.
- *Web components and a JSON API, with routing in the browser.* No build
  step, but routing, state and drawing would again be a framework mph
  writes and maintains.
- *A Python UI framework (NiceGUI, Reflex, Streamlit).* One language, but
  heavy, with a page model of its own that end-to-end tests and a written
  user experience fit poorly; Reflex builds through Node.
- *htmx 2.* Supported indefinitely, but 4.0 (28 August 2026) is the current
  major, with fetch, explicit inheritance and morphing built in, and an app
  started on 2 would face that upgrade later.

## Consequences

- The old page and its server are replaced in slices, each a pull request
  with its views, journeys and tests. `mph catalogue browse` and
  `mph bench serve` open the new views. When the app replaces the page, the
  layout parts of browser.md and feedback.md (tabs, folds) move into
  companion-app.md, and both files keep their rules.
- CI gains a job for browser tests. `mph doctor` says how to get a browser
  for them where neither Chrome nor Playwright's Chromium is installed.
- Dependabot can't see a copied file, so htmx is upgraded by hand, and the
  test that checks its hash says which version is in.
- The app calls no model and makes no network request beyond answering the
  browser (#79's level 1). Agent loops at levels 2 and 3 reach the tools
  through its API.
- ADR-0011 left an HTTP API to issue #31; this is it, serving the same
  tools as `mph mcp`.
