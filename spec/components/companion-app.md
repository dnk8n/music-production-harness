# Booth, the companion app

**Status:** draft (ADR-0015; built in slices under issue #31)

Booth is mph's local companion app: one web app on Dean's Mac for
everything mph shows Dean and asks of Dean. It lists what needs Dean's ear,
plays and rates takes, finds and plays sounds, takes ideas, renders on
demand and shows health, and with issue #79 it will take briefs and turn
knobs. It replaces
the sample browser and the listening page (spec/components/browser.md,
spec/components/feedback.md) and keeps their rules: those files say what
searches, ratings and ideas mean, and this one says where everything is and
how it behaves. Its stack and layers are ADR-0015's, and so is its name,
which Dean chose on 2026-12-05. This file mostly calls it "the app". Its
north star, for later, is a pre-DAW that takes a person from zero to their own
DAW (spec/vision.md): what is built now is kept and repurposed for it.
Implementation: `src/mph/app/`, tests in `tests/app/`; built in slices, and
"Built so far" at the end says what is.

## Views

| View | Address | For |
|---|---|---|
| Inbox | `/` | What needs Dean now: takes to hear, renders, ideas, health |
| Projects | `/projects` | Every project and how its takes stand, with project ideas |
| Project | `/projects/<id>` | One project's benchmarks, or a track's blocks, with benchmark ideas |
| Benchmark | `/benchmarks/<id>?take=<variant>` | Hear, compare and rate a benchmark's takes |
| Finalize | `/benchmarks/<id>/finalize?take=<variant>` | Make a mastered track into a release: its tags, cover, Bandcamp text and zip |
| Sounds | `/sounds?q=<words>&role=...` | Search the catalogue and audition what it finds |
| Sound | `/sounds/<hash>` | One sound: what mph knows, its lineage, the takes that used it |
| Made by mph | `/made` | Everything mph made, newest first |
| Ideas | `/ideas` | Every idea: open, built and dropped |
| Health | `/health` | Doctor's findings, disk use, the config in use |
| Briefs | `/briefs` | Briefs and the intake form, with #79 |
| Components | `/components` | Every component in every state, from demo data |
| API | `/api/...` | JSON for scripts and agent loops (REQ-API-01) |

## Shape

### REQ-APP-01: One app, one command
`mph app` starts the app on 127.0.0.1, port 8765 unless `--port` says
otherwise, and opens the browser at the Inbox, or at the view named after it
(`mph app /benchmarks/BM-DRUM-02`). `--no-open` only prints the address.
When the app is already running on that port, the command opens the view
there instead of failing; when another program holds the port, it says so
and suggests `--port`. `mph catalogue browse` and `mph bench serve` open
the Sounds and Projects views. Ctrl-C stops the app and frees its port at
once: `mph app` starts again straight away, while the browser's connections
to the old one are still closing.
- **Why:** Dean opens one thing for everything mph shows. Until now two
  commands opened one page at two tabs. Opening a view by its address lets
  an agent hand Dean a link or a command that lands where the work is.
  Dean, 2026-12-19: started again right after Ctrl-C, the app sometimes
  said the port was in use, because those connections held it.
- **Verify:** test

### REQ-APP-02: Layers, each with one job
The app is built in four layers (ADR-0015):
1. domain modules (`mph.catalogue`, `mph.bench`, `mph.query`) hold every
   rule: search, ratings and standings, ideas, renders, the query tools;
2. view models (`mph.app.views`, and beside it a module for each bigger
   group of views, such as `mph.app.sounds` and `mph.app.finalize`) turn
   domain data into what one view shows, as plain data, with no HTTP and no
   HTML;
3. routes render a view model as a page or as JSON (REQ-API-01), and turn a
   form into one domain call;
4. the browser shows the pages, and its scripts handle sound and input.

Templates lay out what a view model holds and compute nothing. Browser
scripts compute no domain fact: the level a take plays at to match
loudness, for one, is a number the view model gives. A fact the app shows
comes from the same function the CLI and the query channel use
(REQ-QRY-03). Domain modules never import the app; only the server module
imports Starlette and uvicorn, and only the pages module imports Jinja2.
- **Why:** ADR-0013's rule, that the page only shows what Python works out,
  made part of the structure, so the pages, the API, the CLI and the query
  channel can't disagree and each layer is tested on its own. The old page
  worked out loudness matching and how takes stand in JavaScript that no
  test covered.
- **Verify:** test

### REQ-APP-03: The app never calls a model
The app makes no model call and no network request beyond answering the
browser on 127.0.0.1, whatever a brief's level (#79). It imports no HTTP
client and not mph's network module, and its pages load nothing from
another origin (REQ-APP-18). Level 2 and 3 work runs outside the app, in
#79's commands, and reaches the tools through the API (REQ-API-02). Drawing a
cover and offering it to Setart do need the network: they run outside the app
too, in `mph cover`, started only by the button that says so (REQ-REL-08,
REQ-REL-09), and still call no model.
- **Why:** Dean, 2026-12-04: AI in the loop should be "minimal to
  non-existent", so #31's scope (2026-12-05) has the whole site work at
  level 1. A page that called a model would spend tokens out of sight, and
  one that fetched from the Internet would break offline.
- **Verify:** test

### REQ-APP-04: Decisions are kept by mph, not the browser
What Dean decides (ratings, ideas, and with #79 briefs and kept knob
settings) is saved by mph, in the catalogue or in files, never only in the
browser. The browser keeps only how Dean likes to see things, in its local
storage under the app's own keys: the player's switches, the selection,
which sections are open, and drafts of forms not yet saved.
- **Why:** clearing the browser must never lose a decision, and agents read
  decisions through the query channel. Drafts kept in the browser mean
  typing is never lost before a save (REQ-APP-12).
- **Verify:** test

## Finding the way

### REQ-APP-05: Every view has an address
Each view, and each state of one worth coming back to, has its own URL: a
search and its filters, the take chosen on a benchmark, the page of a long
list. Back and Forward move between them, Reload shows the same thing, and
an address pasted in or sent by an agent opens it. The addresses are the
ones in the Views table, so an agent can write a link to any take:
`http://127.0.0.1:8765/benchmarks/BM-DRUM-02?take=renoise`.
- **Why:** the old page had one address, so Back left it, nothing could be
  linked, and an agent could only describe where to click. Dean asked for
  the site to be "a lot more easy to navigate" (2026-12-05); a link straight
  to the take that needs hearing is the shortest way from an agent's work to
  Dean's rating.
- **Verify:** test

### REQ-APP-06: The same frame on every view
Every view has the same frame: a header with the name Booth, the main
navigation (Inbox, Projects, Sounds, Ideas, Health, and Briefs once #79 adds
them) with the current section marked, and the search box (REQ-APP-07);
breadcrumbs inside a project or a sound (Projects › Drum patterns ›
BM-DRUM-02); the view itself; and the player bar along the bottom
(REQ-APP-08). Each view's title names what it shows, then the app
("BM-DRUM-02 Jersey garage shuffle · Booth"). An address that matches
nothing gets a page that says so, with links back.
- **Why:** a frame that never moves is what makes an app easy to find one's
  way round: where am I, where can I go, how do I get back. Titles name each
  entry in the browser's history and tabs.
- **Verify:** test

### REQ-APP-07: One search box finds anything
The header's search box (`/` jumps to it) finds projects, benchmarks and
ideas by id or title, and sounds by words (REQ-CAT-05), and lists them by
kind, best first. An exact id, such as `BM-DRUM-02`, a project's id or the
first 8 or more characters of a sound's hash, opens that thing on Enter.
Ideas can share an id, since a take's is only its benchmark's own: then the
only open one opens, and otherwise they are listed. The Sounds view keeps the
full search with its filters (REQ-BRW-02).
- **Why:** Dean often knows the name already, from an agent's message, and
  one box that jumps there is the standard way; opening one of several would
  hide the others. Filters stay where they help: on Sounds.
- **Verify:** test

### REQ-APP-08: The player stays
One player bar plays everything: sounds, takes and stems. It shows what is
playing with a link to it, the time and a seek bar, and keeps playing while
Dean moves between views. "Match loudness" and "Keep the playhead"
(REQ-FBK-01) are its switches, and hold wherever takes play. Space plays
and pauses (on Sounds, the marked hit) unless a text box or a control has
focus; Escape stops everything, layered playback included.
- **Why:** listening goes on while Dean looks something up, as in any music
  app. The old player lived on a page that couldn't be left.
- **Verify:** test

## Standard UI

### REQ-APP-09: Accessible to WCAG 2.2 AA
Every view meets WCAG 2.2 level AA: landmarks, and headings in order; a
link that skips to the content; a label on every control; focus always
visible and in a sensible order; colour never the only sign, so every badge
has words; contrast of at least 4.5 to 1 for text and 3 to 1 for controls
and focus rings, in light and dark; targets at least 24 by 24 pixels.
axe-core finds no violation of its WCAG 2.2 A and AA rules on any view or
component state, light and dark, at desktop and phone widths.
- **Why:** standard practice, and what makes an app work as well by
  keyboard and screen reader as by mouse. The old page's stars and folds
  were made for the mouse.
- **Verify:** test

### REQ-APP-10: Everything works from the keyboard
Every journey (REQ-UX-01 onwards) can be done with the keyboard alone, with
the platform's keys: Tab moves, Enter and Space act, arrows move within
stars, tabs and lists, Escape closes what opened. The old shortcuts stay
(`/` search, Space play or pause, ↑ and ↓ move through a list, `a` adds to
the selection, `l` shows lineage, Escape stops). They never act while a
text box has focus, never take Space or Enter from a focused control, and
`?` lists them. A link has no use for Space, so Space plays and pauses on
one too: on the take tab just chosen, say. In a list of sounds, ↑ and ↓ mark
the next or the one before and move the focus to its play button, so Space
or Enter plays it; `a` adds the marked sound to the selection, or takes it
out again, as its + button does; `l` opens its page at its lineage. They
leave a slider's or a list box's arrows alone.
- **Why:** Dean works fast from the keyboard while listening. A shortcut
  that fired while typing would play, or worse rate, by accident. Choosing
  a take with the mouse leaves its tab focused, and Space there scrolled
  the page instead of playing the take.
- **Verify:** test

### REQ-APP-11: One way to make each component
Buttons, badges, stars, take tabs, forms, lists, and empty, loading and
error states are each made one way, by one template macro or one custom
element, and look and behave the same on every view. The Components view
shows each in each of its states, from demo data (REQ-APP-25), and the
tests scan it (REQ-APP-09). Its markup is whole, so that no browser has to
mend it. A count is written one way too, as 4,102.
- **Why:** consistency makes an interface learnable, and one implementation
  per component keeps it consistent. The Components view lets Dean judge the
  look without reading code (spec/vision.md, goal 3). A browser ends a
  paragraph where a form begins, so a button inside one lost its place in
  the line.
- **Verify:** test

### REQ-APP-12: Nothing is lost, and nothing moves by itself
- Text typed into a form (a rating's notes, an idea, a brief) is kept as it
  is typed, and is there again after leaving the view, a reload or a
  restart, until it is saved or discarded.
- A save, a finished render or any other update the app makes changes only
  what changed: the scroll position, open sections, focus and playing audio
  stay as they were. When what had the focus is gone, such as the button that
  was pressed, the part of the page that held it has the focus, so Tab goes on
  from there.
- A section opens or closes only when clicked, and stays as Dean left it
  across saves, renders and reloads, however soon after the click the page is
  left; one that hides a field to put right opens to show it.
- Dropping something offers Undo instead of asking first (REQ-FBK-08).
- **Why:** Dean's rule for the old page's folds (REQ-FBK-01), kept for the
  new layout: the page must never jump while Dean is listening and writing.
  A lost note is a lost listen. On Dean's Mac a form opened, typed in and
  reloaded at once came back folded over its words (2026-12-30): a browser may
  put off the event that says a section has turned, so Booth goes by the click.
- **Verify:** test

### REQ-APP-13: Every action says how it went
A button that starts something shows at once that it is working and can't
be pressed twice. On success the view shows the result in place, with a
short message in a status area that screen readers announce, the same words
said again included. On failure it says what went wrong and what to do, next
to where Dean acted, and keeps what Dean entered. A wait longer than a second
shows progress. The message stays until something else is said or another view
opens, so a question that Booth asks by itself (REQ-APP-26) never clears it,
and the next one takes its place with nothing moved (REQ-APP-12). When Booth
stops answering it says so once, and says when it answers again.
- **Why:** standard practice. A silent button reads as broken, and a form
  that forgets its input on an error punishes the person, not the fault. The
  status area's line was emptied for a moment before each message, for screen
  readers: the player bar dropped by a line and came up again, so a click just
  above it was lost (WebKit on GitHub, 2026-12-30), and a page scrolled to its
  end jumped by that line.
- **Verify:** test

### REQ-APP-14: Any window, light or dark
Every view works from 360 pixels wide, a phone's width, to a wide screen,
without sideways scrolling, however long a name in it is: one with nowhere
to break, such as a sound's file or a link in a note, breaks where it must.
A long one stays beside its buttons, or beside the mark that says how it
went. Only a wide table scrolls, in a box of its own. Every view follows the
system's light or dark setting and its reduced motion setting. It works in
Chrome, Firefox and Safari: it is tested in all three engines (REQ-APP-23),
and uses only web features that are Baseline widely available.
- **Why:** the app is used on whatever screen is at hand, and the old page's
  dark mode and narrow layout are kept. Baseline features keep the app off
  anything one browser alone supports. Sample packs join a file's name with
  underscores, which no browser breaks: on Dean's library (2026-12-30) that
  made four views up to 96 pixels wider than a phone, where the demo's names,
  with their spaces, had fitted.
- **Verify:** test

### REQ-APP-15: Quick with a big library
With five times the library Dean had on 2026-11-21 (20,000 sounds) and 100
benchmarks of 4 takes each, every view is ready within one second on Dean's
Mac. Lists longer than 50 items are paged by the server, the page in the
address. One that only backs up its view (the takes waiting for an agent,
what mph made from a sound) shows its newest 50 and says how many there are.
- **Why:** the library grows (4,060 sounds on 2026-11-21,
  docs/reference-mac.md), and the old page drew every benchmark at once.
- **Verify:** test (the demo library at that size, timed by
  `scripts/mac-check` on the Mac)

## Safe and sturdy

### REQ-APP-16: Local only
The app listens on 127.0.0.1 only and never on another interface, whatever
it is asked. It answers only requests whose Host is `127.0.0.1` or
`localhost` with its port (REQ-BRW-01, REQ-FBK-05).
- **Why:** nothing on the network may read Dean's library or ratings, and a
  web page elsewhere must not reach the app through a domain name it
  controls (DNS rebinding). Chrome now asks before a public site reaches
  localhost (Local Network Access), but not every browser does, so the app
  checks for itself.
- **Verify:** test

### REQ-APP-17: Only the app's own pages change what Dean decides
GET and HEAD never change anything. Any other request that a browser marks
as coming from another site is refused: a `Sec-Fetch-Site` other than
`same-origin`, or an `Origin` that isn't the app's own. The pages' own
changes (ratings, ideas, renders, opening Renoise) also need the browser's
word that they came from the app: `Sec-Fetch-Site: same-origin`, or, from a
browser too old to send it, the app's own `Origin`. A request with neither
comes from a program, not a page, and may only use the API (REQ-API-03,
REQ-API-04). Beside `Sec-Fetch-Site`, `Origin: null` counts as no `Origin`:
it is how a browser says that a page keeps its address to itself, which the
app's own pages do (`Referrer-Policy: no-referrer`, REQ-APP-18). Firefox sends
it with every change, and any browser with a form that the page's script didn't
send.
- **Why:** this stops another website from rating a take or starting a
  render in Dean's name (cross-site request forgery) without a token in
  every form: every major browser has sent Fetch Metadata since 2023, and
  Go's standard library guards the same way since Go 1.25. A program on the
  Mac could fake the headers, as it could write the catalogue's file
  directly; the rule keeps scripts and agents to the API, whose writes are
  capabilities Dean turns on. Dean, 2026-12-23, in Firefox: "when I tried to
  choose a location for the export it went to a blank or another page". The app
  had taken that `null` for another site, and refused each of its own buttons.
- **Verify:** test

### REQ-APP-18: Headers and errors that give nothing away
Every response carries a Content-Security-Policy that allows only the app's
own scripts, styles, media and connections, with no inline script and no
`eval` (`default-src 'self'; object-src 'none'; base-uri 'none';
frame-ancestors 'none'; form-action 'self'`), and `X-Content-Type-Options:
nosniff`, `Referrer-Policy: no-referrer`, and `Cross-Origin-Opener-Policy`
and `Cross-Origin-Resource-Policy` set to `same-origin`. An error says what
went wrong in plain words, as a page or as problem details (REQ-API-01),
and never shows a stack trace, a secret or a file path, but for a path Dean
gave and what a command of mph's own says of its work (REQ-APP-26). The full
error goes to `data_dir/logs/app.log`, which keeps at most three files of
10 MB.
- **Why:** issue #31's security review: a page that can't run injected
  script or be framed by another site, and errors that don't map Dean's disk
  for anyone reading them.
- **Verify:** test

### REQ-APP-19: Bounded requests and memory
A request body is at most 64 KB (a brief's, 256 KB; the Finalize form's,
1 MB and a picture of up to 25 MB), a query string at most 4 KB, and a page
of a list at most 200 items. Audio is served only for sounds the catalogue
knows by hash, files a render's report lists, and the sound alone a render
made for each voice of its kit (REQ-BRW-01, REQ-FBK-05), and a picture only
when it is the cover of a track or one to choose from. A file the browser
plays as stored is streamed from disk with byte ranges, never read whole
into memory. AIFF decodes (REQ-BRW-03), which have to be made in memory, are
kept up to a total size, 512 MB unless `[app] decode_cache_mb` says
otherwise, least recently played first out; a decode bigger than that serves
its request and isn't kept.
- **Why:** the old server read a file whole for every request, which for a
  long take's 96 kHz float stems is hundreds of megabytes each time the
  player seeks, and kept up to eight decodes whatever their size, on a Mac
  with 16 GB. Limits keep a runaway page or script from filling memory.
- **Verify:** test

### REQ-APP-20: Renders wait in a queue
Renders asked for in the app (REQ-RET-06, and knobs with #79) join a queue:
one runs at a time, the others wait in order, and one that hasn't started
can be taken off. The queue is the line long work waits in (REQ-APP-26): a
render runs as `mph bench render` with the take's id and variant, the command
the take's page shows for the terminal, so it renders the take's master
alone (REQ-BEN-26), and a take that is asked for twice waits once. A take
whose stems are asked for (REQ-UX-03) is rendered in full instead: a render of
its master that still waits leaves the queue. A take that is there when its
turn comes, rendered meanwhile, isn't rendered again. The Inbox shows the
queue and the running render's progress, and a render that failed waits there
with its error (REQ-APP-26); the header shows that something is rendering; and
views update by themselves when a render ends (REQ-APP-12).
- **Why:** the old page refused a second render while one ran, so asking
  for several meant waiting by the screen (issue #31). One at a time keeps
  the Mac usable, and a release and a render at once would both slow down.
  Rendering a take's master alone once it is there would take its stems away
  (REQ-BEN-26) and, for one that plays by chance, the performance it kept
  (REQ-RET-08).
- **Verify:** test

### REQ-APP-26: Long work runs beside the app
What takes longer than a page may (finalizing a track, drawing covers, rendering a take or
its stems) runs as an `mph` command of its own, started by the app and never twice at once:
the next one waits. The page asks every second how it goes and shows the command's own
words. Leaving the page stops nothing. What came of it is read from the files the command
leaves, in `data_dir/releases/` or as the take's render, so it is there after the app starts
again, and a take that rendered but fails a check is rendered, though its command ends as it
does for one that it couldn't render (REQ-CLI-03). A page looks at whether the work goes on
before it reads those files: work can end while a page is made, and what the page shows must
never be older than what it says of the work. While work goes on, the header of every view
says what it is, such as "Finalizing Acid clave", and how many more wait, linking to it.
When it ends, the app notes what it was, whether it failed and why, in
`data_dir/booth/ended.jsonl`, and the header says that it is ready or has failed, linking to
it, until the user opens it from there or from the Inbox, or takes it off (REQ-UX-01). Why
is what the command said last of that work, or of what went wrong with it, and not simply
its last words, which can be of something else. A failed one can be tried again: the same
commands join the line once more.
- **Why:** a release may render 38 parts and draws at full size, which takes minutes, and a
  page that hangs looks broken. The same command in a terminal does the same, so there is
  one way to release a track. Dean, 2026-12-23 (#112): "As such finalization could take
  some time, the form should be instant and a job happens in the background with
  notification in inbox when ready." Work that takes minutes can only be left alone when
  something says that it has ended. The page of a render that failed gave where to listen as
  the reason, the last line of its command, until one failed on a real library (2026-12-30):
  the demo's command had ended with the reason.
- **Verify:** test

### REQ-APP-21: Third-party files are pinned
htmx, and any other third-party file the app serves, is kept in the repo as
text with its version, licence and SHA-256 in a manifest beside it, and a
test checks the files against the manifest. Nothing is loaded from a CDN.
An upgrade is a pull request that says what changed upstream.
- **Why:** Dependabot can't see a file copied into the repo, so the manifest
  shows its version and the test checks its bytes. Serving it from the app
  keeps the app working offline and the CSP strict (REQ-APP-18).
- **Verify:** test

## Journeys

A journey is a task Dean does in the app, as numbered steps: what Dean does
and what the app shows. Each has one end-to-end test that follows the steps
in order, in a real browser, against the demo library (REQ-APP-22). A
journey changes here first, and its test changes with it.

### REQ-UX-01: See what needs me
1. Opening the app shows the Inbox.
2. It lists the takes waiting for Dean's ear, newest first: those rendered
   again since they were rated (REQ-FBK-06), then those never rated, each
   naming its project, benchmark and take, and linking to the benchmark
   with that take chosen.
3. It shows the renders and other long work running or waiting, with
   progress, each waiting one with "Take off".
4. It lists the long work that ended (REQ-APP-26), newest first, until Dean
   opens it or takes it off: a release, with "Show in Finder"; covers
   drawn; a render, linking to its take. One that failed says why, with
   "Try again".
5. It counts the open ideas and doctor's problems, linking to Ideas and
   Health, and lists the unresolved takes waiting for an agent
   (REQ-QRY-12) under a heading of their own, so Dean sees what is being
   worked on.
6. With nothing waiting, it says so.
- **Why:** Dean comes to the app to hear what changed and rate it. The old
  page opened on a search form, with the takes to hear inside folds. Long
  work ends while Dean is elsewhere, so the Inbox is where it says so
  (#112).
- **Verify:** test

### REQ-UX-02: Find a benchmark
1. Projects lists every project by name, each with how many of its takes are
   resolved, unresolved and still to rate, and the open project ideas among
   them. Benchmarks only another branch rendered come last, under "Not in
   this checkout" (REQ-QRY-09).
2. Choosing a project shows its benchmarks, or a track's blocks in bar
   order, each with badges: rendered or not, measurements passing or not,
   how its takes stand.
3. Choosing a benchmark opens its page, and the breadcrumbs lead back.
4. Typing a benchmark's id into the search box and pressing Enter opens it.
- **Why:** the old page folded every project and benchmark into one long
  list, so finding one meant scrolling and unfolding.
- **Verify:** test

### REQ-UX-03: Compare takes
1. A benchmark's page shows its title and id; its tempo and what to hear,
   which are the chosen take's where that has its own (REQ-BEN-07); a tab for
   each take, with its stars and standing, in as many rows as they need; and
   one table of every take's measurements side by side, each with its value,
   limit and pass or fail.
2. Playing a take plays it from the top, at matched loudness (REQ-FBK-01).
3. Choosing another take while one plays switches to it from the top, or at
   the same moment when "Keep the playhead" is on; the address names the
   take. With that switch on, a paused take hands on its moment too: the
   chosen take waits in the player at that moment, and Play or Space plays
   it from there. After a take played to its end, the next starts from the
   top.
4. The chosen take shows its sounds, each playable alone and as the take's
   part (its stem); the commit and branch it was rendered from; its Render
   and "Open in Renoise" buttons where they apply; its rating form; and its
   ratings so far. Parts are on their take's timeline: with "Keep the
   playhead" on, moving between a benchmark's takes and their parts keeps
   the moment, as switching takes does, and choosing another take leaves a
   part playing, to compare it with the same part of that take. A sound on
   its own starts from the top. It is the sound the take played: the
   catalogue's sample, or for a synth or plug-in voice the one its render
   made (`sounds/<voice>.wav`).
5. A take, sound or part that isn't on disk says so, with the command that
   makes it again: a forced render (`--force-rerender`) for what the render
   made, a scan for a sample that moved, a refresh for a sound mph downloaded
   or made. Its play button is off, and says the same when pressed. A take that
   plays by chance says to save a copy first. Coming back to Booth, to its
   window or its tab, looks again, and turns each button on once its sound is
   there, changing nothing else (REQ-APP-12). What goes from disk while its
   page is open says so when it is played, and its button turns off; once it is
   back, it plays.
6. Where its parts are listed, a take has "Render stems" while it is a trial
   (REQ-BEN-26), "Render stems again" when what shapes it has changed since they
   were made (REQ-BEN-14) or one of them isn't on disk, and neither when they are
   all there. It renders the take in full beside the page, which shows its place
   in the queue and how it goes (REQ-APP-20), turns the parts' buttons on when it
   is done, and says why when it failed (REQ-APP-26).
- **Why:** judging is comparing takes by ear (REQ-FBK-01). A tab per take
  keeps one take's details on screen instead of every take's at once, and a
  measurements table compares them better than lists opened one by one.
  Comparing one spot means pausing on it and switching, between takes or
  into one part (Dean, 2026-12-19: the switch kept the moment only while a
  take played, unlike the old page, and a part always started from the
  top). Dean, 2026-12-19: BM-LTFS-05's "sound" buttons did nothing, because
  a plug-in voice's hash names its Surge XT patch, which the catalogue
  doesn't have; "If there is no sound deactivate button and offer a command
  to re-render it, and when sound becomes available re-activate button".
  Over BM-DRUM-09's jungle takes, which play at 165 BPM, the page said 130
  and what to hear in the others (found 2027-01-02).
  A plain render skips a take that hasn't changed (REQ-BEN-14), so only a
  forced one makes its files again, and a forced render of a take that
  plays by chance replaces the performance it kept (REQ-RET-08). Dean,
  2026-12-23, on stems: "make a little button 'render stems' as a placeholder
  where the stems currently show up, or re-render stems if there has been a
  change since last render".
- **Verify:** test

### REQ-UX-04: Rate a take
1. On the chosen take, Dean picks 0 to 5 stars, and may click Resolved or
   Unresolved; the form says what the choice means ("4 stars: a pass,
   resolved by its stars, so it renders again only when forced").
2. The notes take free text, and "+ time" adds the playhead's time ("0:42").
3. Saving shows the new rating on the take's tab and at the top of its
   ratings, with a message, while the page stays where it was and the take
   keeps playing.
4. Saving 0 stars with neither status clears the take's own rating
   (REQ-FBK-02); with nothing to clear, the form says there is nothing to
   save.
- **Why:** rating is what the app is mostly for, and its rules are
  REQ-FBK-02 and REQ-FBK-06. Saving mid-listen must not stop the music or
  lose the place.
- **Verify:** test

### REQ-UX-05: Rate every take at once
1. "Rate every take" on a benchmark's page saves one rating for every take
   rendered now (REQ-FBK-02).
2. A take rated on its own keeps its own rating, and the page says which
   takes each rating covers.
- **Why:** Dean rates a benchmark as a whole and singles out the takes that
  differ (REQ-FBK-02).
- **Verify:** test

### REQ-UX-06: Follow a link to a take
1. Opening `/benchmarks/<id>?take=<variant>` shows that benchmark with that
   take chosen and its rating form ready.
2. A benchmark or take that doesn't exist, or no longer does, gets a page
   that says so and links to its project or benchmark where those exist. A
   take only another branch rendered shows as REQ-QRY-09 lists it.
- **Why:** agents point Dean at the take they want heard (REQ-APP-05), and a
  stale link should still lead somewhere useful.
- **Verify:** test

### REQ-UX-07: Rate a take by keyboard alone
1. From the Inbox, Tab reaches the first waiting take and Enter opens it.
2. Space plays it, the arrow keys move between stars, Tab reaches Resolved,
   the notes and Save, and Enter saves.
3. Focus stays on the form, which says it saved.
- **Why:** REQ-APP-10, made concrete for the journey Dean does most.
- **Verify:** test

### REQ-UX-08: Render on demand
1. A take whose audio was pruned, or never made, shows Render; pressing it
   puts the render in the queue (REQ-APP-20).
2. While it waits the take shows its place in the queue, with "Take off",
   then the render's progress.
3. When it is done the take can play, without a reload; if it failed, the
   take shows why, until it has been rendered.
4. Playing a pruned take queues its render and plays it when it is ready
   (REQ-RET-06).
- **Why:** with only fresh renders kept, revisiting a take must not need the
  terminal (REQ-RET-06).
- **Verify:** test

### REQ-UX-09: Open a take in Renoise
1. A take whose render saved a Renoise song shows "Open in Renoise".
2. Pressing it opens that song in Renoise (REQ-REN-07) and says so, or says
   why it couldn't.
- **Why:** the take is a starting point Dean can change by hand (ADR-0009).
- **Verify:** test

### REQ-UX-10: Add and drop ideas
1. "+ Project idea" on Projects, "+ Benchmark idea" on a project's page and
   "+ Variant idea" on a benchmark's page each open a form: title, notes and
   an optional id. What is typed is kept until it is saved or discarded
   (REQ-APP-12).
2. Saving with no id fills one in (REQ-FBK-08) and shows the idea where it
   would go. A typed id that is taken or malformed is refused, with the
   reason next to the field, and nothing typed is lost.
3. Drop removes an open idea and the open ideas under it, and offers Undo,
   which brings back just those.
4. Ideas lists every idea, open, built and dropped, by project, each
   built one linking to what it became; the header's search finds an idea
   by its id or title (REQ-APP-07).
- **Why:** ideas come while listening, and the page is where Dean is then
  (REQ-FBK-08).
- **Verify:** test

### REQ-UX-11: Search the catalogue
1. On Sounds, Dean searches by words and filters (role, BPM, key, form,
   length and loudness, each of those two from and to), and the address
   holds the search. With nothing asked, it lists every sound by its folder
   and name. A filter that can't be read, such as the key "purple", is named
   beside its field, which keeps what was typed, and nothing is searched
   (REQ-APP-13).
2. Each hit shows its name, its folders (with its pack) or the site it was
   fetched from, its labels, why it matched, its licence and a play button;
   ↑ and ↓ move through the hits, and Space plays the one marked. A hit whose
   file isn't where the catalogue last saw it says so, its play button off,
   with the scan that finds it again (REQ-UX-03).
3. Long results come in pages.
4. With no catalogue yet, Sounds says to run `mph catalogue scan`.
- **Why:** choosing samples is done by ear (REQ-BRW-02), quickly.
- **Verify:** test

### REQ-UX-12: Layer a selection
1. Dean adds hits to the selection, with + or `a`. It shows beside the
   list on Sounds, on a sound's page and on Made by mph, and outlasts a
   reload. A sound's + is pressed while it is in the selection, and pressing
   it again takes it out. However many sounds it holds, they scroll under
   its buttons, which stay in sight.
2. "Play in order" plays them one after another. "Play together" starts
   them at once from a common start, each at its own level, looping if
   asked. The player bar says what plays, and its button pauses and plays
   them all. A sound that has gone from disk since it was added is named: in
   order, the next one plays instead, and together, none does.
3. Stop stops them all, and Clear empties the selection.
- **Why:** layering candidates is how to hear whether they fit
  (REQ-BRW-02). A sound's page and Made by mph are where a sound mph made
  is found, since a search lists only what the library has. With nine
  sounds, "Play in order" was behind the player bar.
- **Verify:** test

### REQ-UX-13: Trace a sound
1. A sound's page shows its files, its labels and where each came from, its
   analysis, what the file says about itself (REQ-CAT-12), licence and
   stashes, and the renders that used it, linking to their takes: a row for
   each take, newest first, with how many of its renders used the sound. It
   is the `sound` answer of `mph catalogue sound` and the query channel
   (REQ-CAT-09), laid out. The licence is the one a render records, which
   for a sound mph made is that of the file it came from (REQ-TRK-05), and
   the page says what it allows: free to share; fine in a track, though not
   by itself, as a sample pack's is; or not for a release (REQ-REL-03).
2. Its lineage tree has a play button on every step back to the source, and
   the sounds mph made from it are listed below it.
3. A sound that isn't on disk says so, its play button off, with the command
   that makes it again: a scan for a sample that moved, a refresh for a
   sound mph downloaded or made (REQ-UX-03).
4. One that was edited in mph can be marked there as the user's to share,
   once they agree to the terms, or have its mark taken back (REQ-CAT-13).
- **Why:** where a sound came from decides its licence, and so whether a
  track can be marked `licence:clear` (REQ-MST-04) or released at all; the
  renders that used it say where it has been heard. A take is rendered many
  times, so a row for each render would bury the takes. The page shows all
  there is to go by when a person judges whether an edit made a sound their
  own: what it was made from, what was done to it, and how both sound.
- **Verify:** test

### REQ-UX-14: See what mph made
1. Made by mph lists every derivative, newest first, with its recipe, what
   it was made from, its length, when it was made and the stashes keeping
   it, each playable and linking to its sound page. A recipe's settings show
   as they were given: a number as a number, and a word, such as the Demucs
   model or the part of a song, as a word.
2. One that isn't on disk, because the cache was emptied and no stash keeps
   it, says so, its play button off, with `mph catalogue refresh`, which
   makes it again (REQ-CAT-06).
- **Why:** the old page's tab for it didn't open (#63): it wrote every
  setting as a number, and a song's stems are named by words. A purged cache
  is normal (REQ-CAT-06), so a sound that is gone is a state to show, not a
  fault.
- **Verify:** test

### REQ-UX-15: Check health
1. Health shows doctor's findings, each problem with its fix as a command to
   copy; the config files in use and the data folder; and the disk renders
   use with what `mph prune` would free (REQ-RET-07).
2. The doctor checks beside the page, from when the app starts: the page
   opens at once with the last check and when it was made, says while it
   checks, and "Check again" checks anew.
3. It changes nothing: fixes run in the terminal.
- **Why:** Dean sees whether mph is ready without opening the terminal; the
  page stays read-only, as `mph doctor` is. The doctor starts each tool to
  see that it works, which takes seconds, and a view must be ready within
  one (REQ-APP-15).
- **Verify:** test

### REQ-UX-16: Write a brief
Built with #79's intake form (its slice 7).
1. Briefs lists the briefs; "New brief" opens the intake form.
2. Dean first chooses the level: 1, no LLM; 2, a local LLM; 3, Claude; each
   with a line on what it means.
3. The form's fields come from the brief's schema in #79's spec, so a field
   added there appears here with no change to the app.
4. Check runs the same validation as `mph brief check` and lists what the
   part registry can't supply, beside the fields concerned.
5. Save writes the brief file where #79's spec keeps briefs, and the form
   makes no model call at any level (REQ-APP-03).
- **Why:** Dean, 2026-12-05: briefs come in through an intake form on the
  rebuilt app, at three levels. A form drawn from the schema leaves the
  brief's spec as the one place its fields are defined.
- **Verify:** test

### REQ-UX-17: Turn a knob
Built with #79's knobs (its slice 6).
1. A take whose parts declare parameters shows a knob for each, with its
   name, value, range and unit.
2. Turning one and letting go queues a render of the take with that value
   (REQ-APP-20), with no agent.
3. When it is done, the new render plays from the same moment, and Dean can
   switch between it and the one before, as between takes.
4. Dean keeps the value or goes back with one press; where a kept value is
   saved is #79's to say.
- **Why:** #79: parts declare their parameters, and the rebuilt site shows
  them and renders again on a change, with no agent.
- **Verify:** test

### REQ-UX-18: Finalize a track
1. A mastered take has "Finalize" beside "Save a copy", at any time, and a block or an
   excerpt of a track has it for its whole track.
2. It opens a form at an address of its own, filled in with what mph knows and what was
   typed before (REQ-REL-05). Each field says where its value comes from: the score, the
   project, the user's config, or their last release.
3. "On a DJ's player" holds the fields a CDJ shows (REQ-MST-12): title, mix, artist, genre,
   key, tempo and year, and behind "More" the rest.
4. "Cover" asks for one of three: draw one now, use my own picture, or none. "Draw covers"
   says what it fetches the first time and from where (REQ-REL-08), draws six from the
   track, and shows each as soon as it is done; the user picks one, or asks for six more.
5. "On Bandcamp" holds the text for the page, as mph wrote it (REQ-REL-02), to change or to
   go back to, and Bandcamp's tags and credits.
6. "What to export" says which version: mph's own render or a file the user finished
   (REQ-REL-10).
7. "What goes into the bundle" is one table with a row for everything that the release can
   hold (REQ-REL-11), under a heading for each group: the track, what made it, stems and
   recordings. A row says what the thing is, what it plays or has inside, and whose it
   is with its licence and page, and is either "In the bundle" or "Excluded". A heading says
   how many of its rows are in, folds them away, and has buttons for all, none, or all that
   isn't private. A take that was never rendered has one row for its stems, and says that
   the rest is listed once it is. The table says when stems have to be rendered first. As
   soon as something private is put in, the words to confirm stand under the table with a box
   to tick (REQ-REL-13).
8. "Save it in" says into which folder. On a Mac, "Choose" opens the system's own window for
   a folder or a file, at once and in front of the browser, one that fills the screen too,
   and the page says to choose there. "Finalize" saves the form and starts. A field that
   can't be used is named beside it and gets the focus, and nothing starts. While it runs the
   page says what mph is doing, also after it is closed and opened again, and a second
   release waits its turn.
9. When it is done the page shows where the zip is, with "Show in Finder"; the text, the tags
   and the credits, each with "Copy"; what a club player would refuse, if anything; the pull
   request to Setart, or why there is none; and "Excluded from the bundle", a table of all
   that isn't in it (REQ-REL-12): what each thing is, its licence and where it is. Every cell
   has "Copy", every place "Show in Finder", and with audio among them there is a button to
   download the playlist. What went in on the user's word is named, with when they gave it.
- **Why:** Dean, 2026-12-23: build it "into Booth app as part of a finalization workflow (an
  extended workflow to the shorter export a copy)": "A user at any point in the process can
  export a copy of the full project 'finalized' and it takes them to a form where they can
  enter all appropriate tags fit for a DJ". The table is how Dean asked to see it
  (2026-12-30, REQ-REL-11): before that the stems, the recordings and the sounds to share each
  had a part of their own.
- **Verify:** test

## API

| Method and address | Answers |
|---|---|
| `GET /api/openapi.json` | The OpenAPI 3.1 description of everything below |
| `GET /api/tools` | The query tools: name, title, description, input schema |
| `POST /api/tools/<name>` | One tool's answer, as `mph mcp call` prints it |
| `GET /api/renders` | The render queue, the running render's progress, recent results |
| `POST /api/renders` | Queue a render (capability `render`) |
| `DELETE /api/renders/<n>` | Take a waiting render off the queue (capability `render`) |
| `GET /api/events` | Server-sent events: renders starting, progressing and ending |

Choosing sounds with a model, recording a pick with its reasons and the
model and prompt behind it, and a budget per run (issue #31, section 4) are
level 2 and 3 work, specified with #79's agent loop; this API is their way
to the tools.

### REQ-API-01: One API, described by OpenAPI
The app serves JSON under `/api/`, described by an OpenAPI 3.1 document at
`/api/openapi.json` that the app generates from the same registries its
routes come from, so the two can't drift apart. Every answer and error is in
it. Errors are problem details (RFC 9457) whose reason a person or a model
can act on (REQ-QRY-06).
- **Why:** scripts and agent loops need a contract they can read, and one
  generated from the code is never out of date. Problem details are HTTP's
  standard shape for errors.
- **Verify:** test

### REQ-API-02: The query tools over HTTP
`GET /api/tools` lists the query channel's tools as MCP's `tools/list` does.
`POST /api/tools/<name>`, with the arguments as a JSON object, answers with
exactly what `mph mcp call` prints for them (REQ-QRY-08), with the same
argument checks, limits (REQ-QRY-05) and read-only guarantees (REQ-QRY-02).
A tool error is a 422 with its reason, and an unknown tool a 404.
- **Why:** #31 asked for one set of tools with three ways in: MCP, HTTP, and
  tool use inside the Claude API or Ollama, which describe tools in the same
  shape. Level 2's local agent loop (#79) explores the catalogue this way.
- **Verify:** test

### REQ-API-03: Writes are capabilities, off by default
Besides reading, the API offers the writes a script or agent loop may need,
each a named capability: `render` first, and #79's runs later. A capability
is off until Dean turns it on in config (`[app] api_writes = ["render"]`),
and a call to one that is off is refused, saying how to turn it on. The
app's own pages need no capability: what they do, Dean does
(REQ-APP-17). Every write, from the API or from the pages, is added to
`data_dir/logs/app-writes.jsonl` with its time, where it came from (page or
API), its capability, its arguments and its outcome.
- **Why:** issue #31: reading stays open, each write is a capability the
  caller asks for, and every write is logged. Any program on the Mac can
  reach 127.0.0.1, as it can read the catalogue's file, so writes are
  guarded by Dean's config rather than by a key, and the log says who
  changed what.
- **Verify:** test

### REQ-API-04: Dean's judgements stay Dean's
No API call, with any capability turned on, can rate a take, resolve one, add
or drop an idea, or mark a sound as Dean's to share (REQ-CAT-13). Those are
saved only from the app's own pages (REQ-APP-17).
- **Why:** ratings are Dean's ear, the human gate every change passes
  (ADR-0006). An agent must never be able to rate its own work, or agree to
  terms for Dean.
- **Verify:** test

## Tests

### REQ-APP-22: Each journey has its end-to-end test
Each journey (REQ-UX) has an end-to-end test that follows its steps in
order, in a real browser, against the app serving the demo library,
marked `e2e` (in a file whose `pytestmark` includes it) and linked by the
journey's ID with `@pytest.mark.req`. `mph spec check` fails a journey in a
built spec file that no `e2e` test links.
- **Why:** Dean, 2026-12-05: the value is in the spec, and end-to-end tests
  match the user experience it codifies. A link the spec gate checks is what
  keeps the two from drifting.
- **Verify:** test

### REQ-APP-23: Tests at every layer
- Unit tests for view models, the request checks, the OpenAPI document,
  capabilities and the write log.
- Functional tests of every route through Starlette's test client: status,
  headers, the page's structure (landmarks, headings, labels), JSON against
  the OpenAPI document, and the refusals of REQ-APP-16 to REQ-APP-19.
- Component tests of each custom element and each partial page update, on
  its own in a real browser, through the roles and names a screen reader
  would use.
- End-to-end tests of the journeys (REQ-APP-22), and the accessibility scan
  (REQ-APP-09).

All are pytest tests linked to their requirements (REQ-PRC-02), run in CI on
Linux (browser tests in jobs of their own, on the pinned image of
REQ-ENG-06) and on the Mac by `scripts/mac-check`, and the Python layers
count towards coverage (REQ-ENG-01). Browser tests drive Google Chrome where
it is installed and Playwright's Chromium elsewhere; `mph doctor` says how
to get one when neither is there. CI runs them in Firefox and in WebKit,
Safari's engine, as well: `MPH_BROWSER=firefox` or `webkit` does the same
elsewhere, once `uv run playwright install` has fetched that browser.
- **Why:** Dean, 2026-12-05: equal attention to unit and functional tests in
  the backend and the frontend. One test runner keeps every test traceable
  to the spec. The app opens in its user's own browser, and Dean's is Firefox:
  a fault that only Firefox showed (REQ-APP-17) passed every test in Chrome.
- **Verify:** inspect (the test suite and CI)

### REQ-APP-24: A clean browser console
A browser test fails if the page logs an error or a warning to the console,
fails to load a resource, or breaks its Content-Security-Policy.
- **Why:** a script error or a blocked resource can leave a page
  half-working with nothing on screen to say so. The console is where it
  shows.
- **Verify:** test

### REQ-APP-25: A demo library
`mph app --demo` serves a made-up library from a temporary folder: sounds,
projects, takes with renders and reports, ratings and ideas, and a fake
renderer and Renoise. The tests, the Components view and the pictures in the
docs use it. It never reads or writes the real catalogue, data folder or
sources.

What it says is so. A person who tries it has their own computer's windows to
choose in and to see a file in, and a track that they finalize is saved where
they say, for them to keep. So the files hold up in their hands:
- The cover beside a release is the one in its audio file's tags. The person's
  own ffmpeg makes it smaller. Without one, the demo draws its own pictures
  again at that size, and says that it can't read any other.
- A take's Renoise song is a small real one, with the demo's sounds and notes
  in it. Renoise opens it, from Booth too, and plays it as the take sounds.

What isn't real says so: the pull request it "opened" is at `example.org`.
Only the tests have somebody made up who chooses, and a home folder of the
demo's own.
- **Why:** journeys need the same known data every run, and pictures for the
  docs must never show Dean's own files or ratings (the `cloud-checks`
  skill). A new user can see the app before scanning a library. Dean reviewed
  Finalize in the demo (2026-12-30): "the finder window not opening", and "the
  bundle was no where to be found despite saying it was done". It was in the
  demo's own home folder, which goes when the demo stops. Once the bundle was
  Dean's to open, what had stood in for its parts showed: "The incorrect cover
  art makes it into the track metadata", and "when I try open the renoise
  project it crashes Renoise". The tag had another made-up picture, and the
  song was an empty one. Renoise makes a real take's song itself, and so it is
  sure to open (REQ-REN-01). mph writes the demo's, which has to work without
  Renoise, so it is opened in the real one before a change to it is merged.
- **Verify:** test; `scripts/renoise-check` for the song

## When this is built

The slice that replaces the old page also:
- rewrites the layout parts of REQ-FBK-01 (the Benchmarks tab, folded
  projects and benchmarks) and REQ-BRW-02 (tabs) to point at the views
  here, keeping their rules, and sets browser.md and feedback.md to built
  with this file;
- makes `mph catalogue browse` and `mph bench serve` open the Sounds and
  Projects views (REQ-APP-01). Slice 1 already added `mph app` to
  REQ-CLI-01, the `[app]` settings `port` and `decode_cache_mb` to
  spec/components/config.md (`api_writes` comes with the API), and the
  `browser` and `e2e` test markers to REQ-ENG-06;
- replaces the old page's pictures in `docs/images/` with the demo
  library's, and updates the guides and skills that name the old commands.

## Built so far

Slices 1 to 3 of issue #31 (in order: 1 the frame with Projects, Project and
Benchmark; 2 Sounds, Sound and Made by mph; 3 Inbox, Ideas, Health and the
render queue; 4 the API; 5 the old page goes; 6 knobs and briefs, with #79):
- `mph app` (REQ-APP-01), `--demo` (REQ-APP-25), and the `[app]` settings
  `port` and `decode_cache_mb` (REQ-CFG-09). `/` opens the Inbox, and the
  main navigation lists the Inbox, Projects, Sounds, Ideas and Health; `mph
  catalogue browse` and `mph bench serve` still open the old page, whose
  made list now shows a stem's settings as words (#63).
- The frame (REQ-APP-05, REQ-APP-06, REQ-APP-08), the search box over
  projects, benchmarks, ideas and sounds, where the start of a sound's hash
  opens its page (REQ-APP-07), the Components view (REQ-APP-11), and the
  Inbox, Projects, Project, Benchmark, Sounds, Sound, Made by mph, Ideas and
  Health views with paging (REQ-APP-15). The demo library has a sound of
  every kind the sound views show: found, fetched, made, kept in a stash,
  emptied from the cache, and moved (REQ-APP-25).
- The line of long work (REQ-APP-20, REQ-APP-26): a take's render asked for
  from its page, alone or with its stems, Finalize's work, the header's line
  on every view, and what ended, kept in `data_dir/booth/ended.jsonl` until
  it is opened. The doctor checks beside the app from when it starts
  (REQ-UX-15).
- Every request check and header (REQ-APP-16 to REQ-APP-19), the pinned
  htmx (REQ-APP-21), and the layers (REQ-APP-02 to REQ-APP-04).
- Journeys REQ-UX-01 to REQ-UX-15 and REQ-UX-18 (Finalize, with REQ-APP-26,
  out of its turn at Dean's word, 2026-12-23), each with its end-to-end test.
- The tests of REQ-APP-22 to REQ-APP-24, and the CI job that runs the
  browser tests.

What a rating means and the level a take plays at are worked out in
`mph.bench.ratings` and `mph.bench.listening`, which the CLI and the query
channel can use too (REQ-APP-02).
