# Level 1, grade 2: Listen, compare and rate

Hear takes side by side at the same loudness, read their measurements,
rate them, save copies and add ideas. Your ear is the last check on every
take, and your ratings decide what mph renders again and what agents work
on next.

**You need:** at least one rendered take ([grade 1](grade-01-first-track.md)).
To learn the app without your own renders, open it on a made-up library:
`uv run mph app --demo`.

Booth, mph's companion app, is where you do this. It's being built in six
slices (issue #31): today it has your Inbox, projects, sounds and ideas, and
mph's health. Its spec says what each slice adds
([Built so far](../../../spec/components/companion-app.md#built-so-far)).

## 1. Open Booth

```sh
uv run mph app
```

Booth opens in your browser at `http://127.0.0.1:8765/`, on the Inbox.
Ctrl-C in the terminal stops it. `--port` picks another port, `--no-open`
only prints the address, and a view's address opens it straight away:

```sh
uv run mph app /benchmarks/BM-LTFS-05
```

Booth listens only on your own computer, calls no AI model and loads
nothing from the internet, so it works offline (REQ-APP-03, REQ-APP-16).

The Inbox is what needs you now. First the takes waiting for your ear: those
rendered again since you rated them, then those you haven't rated, newest
first; a link opens the take, chosen. Then the long work: renders and
releases that run or wait, and what has ended, until you open it or take it
off. Then how many ideas are open and how many problems the doctor found,
and the takes you rated unresolved, which an agent works on. Everything works
from the keyboard: Tab reaches the first take, Enter opens it, Space plays
it, and the arrow keys move between stars.

![Booth's Inbox, with the demo library](../../images/booth-inbox.png)

**Health**, in the main menu, shows what `uv run mph doctor` checks, each
problem with the command that puts it right, your config files, the data
folder and the disk renders use. The doctor checks while Booth starts, so the
page opens at once; **Check again** checks anew. Health changes nothing:
fixes run in the terminal.

More: the journeys REQ-UX-01, REQ-UX-07 and REQ-UX-15 in
[companion-app.md](../../../spec/components/companion-app.md#req-ux-01-see-what-needs-me).

## 2. Find a benchmark

Choose a project, then a benchmark; the breadcrumbs lead back. Or press `/`
to jump to the search box, type an id such as `BM-DRUM-02` and press
Enter. Each project shows how many of its takes are resolved, unresolved
and still to rate.

More: the journey REQ-UX-02 in
[companion-app.md](../../../spec/components/companion-app.md#req-ux-02-find-a-benchmark),
written as the steps you take.

## 3. Compare takes

A benchmark's page shows what to hear, a tab for each take, and every
take's measurements side by side, each with its limit and a pass or fail.
Play a take, then choose another while it plays.

What you need to know:
- Every take plays from the top at the loudness of the quietest, so a
  louder take can't win by being louder (REQ-FBK-01).
- With **Keep the playhead** on, switching takes keeps the moment, playing
  or paused, so you can compare one spot.
- No take is the main one: each is an equal way of making the benchmark
  (REQ-BEN-07).

More: REQ-UX-03 in [companion-app.md](../../../spec/components/companion-app.md#req-ux-03-compare-takes).

## 4. Hear the parts

Open **Sounds used** on a take. Each voice has its sound on its own, and,
for a take rendered in full, its part in the take (its stem), with why mph
chose that sound and the level it plays at. A part keeps the playhead too, so
you can hear the bass of one take against the bass of another.

A trial has no parts to play, only its master (REQ-BEN-26). **Render stems**
makes them, there and then: the page says how far it is, you can go on listening
and rating meanwhile, and the parts' buttons come on when it is done. When the
take has changed since they were made, the button says **Render stems again**. On
the command line, add `--stems` to its render. A button whose sound isn't on disk
any more is off, and says the command that makes it again: usually a forced
render, since mph keeps only the newest render of each take.

A take whose audio was pruned, or that was never rendered, has **Render**:
it renders the take's master, as its page shows for the terminal. Renders,
those of stems too, wait in one line with the rest of Booth's long work, one at
a time; the take shows its place, with **Take off** while it waits, then how
the render goes, and the header of every view says what runs. When it is done
the take plays, with no reload. **Play** on a pruned take renders it first and
plays it when it is ready (REQ-UX-08).

## 5. Rate a take

On the chosen take, pick 0 to 5 stars, and click **Resolved** or
**Unresolved** if you want to say so. Write notes, and **+ time** adds the
playhead's time ("0:42") so the note points at a moment. **Rate every
take** at the bottom gives one rating to every take rendered now; a take
you rate on its own keeps its own.

What the choices mean:
- 3 stars or more is a pass ([ADR-0012](../../../spec/decisions/ADR-0012-star-ratings.md)).
- **Resolved** means nothing more is wanted: the take renders again only
  when forced. **Unresolved** means it needs work: it renders again once
  something that shapes it changes, and agents find it in their work queue
  ([level 3, grade 3](../level-3/grade-03-the-feedback-loop.md)). If you
  click neither, the stars decide: a pass is resolved, 1 or 2 stars
  unresolved (REQ-FBK-06).
- A take you passed keeps the sounds you heard, even when a better search
  would pick others (REQ-BEN-15).
- Saving 0 stars with neither status takes your rating back.

Your ratings live in the catalogue, `catalogue.sqlite` in mph's data
folder, and nowhere else: back that file up.

More: REQ-UX-04 and REQ-UX-05 in
[companion-app.md](../../../spec/components/companion-app.md#req-ux-04-rate-a-take),
and what a rating is, REQ-FBK-02 in
[feedback.md](../../../spec/components/feedback.md#req-fbk-02-ratings-are-recorded).

## 6. Save a copy from the page

**Save a copy**, beside the player, saves the take as a bundle, one zip
named for the benchmark and take; **audio only** saves just its AIFF. In
Chrome or Edge it asks where to save it; Safari and Firefox download it.
It is the same bundle as `uv run mph bench export` makes
([grade 1](grade-01-first-track.md#6-look-inside-the-bundle)). A whole track that is
mastered has **Finalize** beside it, which makes a release of it
([grade 6](grade-06-a-whole-track.md#8-release-it)).

## 7. Add an idea

An idea is a project, benchmark or take you'd like, written in your own
words, which an agent can later build as spec and score. Add it where it
would go: **+ Project idea** on Projects, **+ Benchmark idea** on a
project's page, **+ Variant idea** on a benchmark's page. Give it a title and
say what you want; leave the id empty and mph fills one in. What you type is
kept until you save it or discard it, even if you close the page.

**Drop** takes an idea away, with the ideas under it, and **Undo** in its
place brings them back. **Ideas**, in the main menu, lists every idea by
project, open, built and dropped; a built one links to what it became. The
search box finds an idea by its id or title.

More: REQ-UX-10 in [companion-app.md](../../../spec/components/companion-app.md#req-ux-10-add-and-drop-ideas),
and what an idea is, REQ-FBK-08 in [feedback.md](../../../spec/components/feedback.md#req-fbk-08-ideas-from-the-page).

## 8. Send a link to a take

Every view has its own address, and the address names the take you chose,
for example `http://127.0.0.1:8765/benchmarks/BM-DRUM-02?take=supercollider`.
Back, Forward and Reload work, and a link someone sends you opens the same
take with its rating form ready (REQ-APP-05, REQ-UX-06). Agents send you
links like these when a take needs your ear.

Booth's Sounds view, for your sample library, is in [grade 4](grade-04-your-sounds.md).
**Coming** in Booth (issue #31): knobs and briefs.

## You can now

- open Booth on what needs you, find any benchmark and compare its takes
  fairly
- rate takes, and know what each rating makes mph do next
- render a take from its page, save a copy, add an idea, and share a link to
  a take

Next: [grade 3, tour the example projects](grade-03-the-examples.md).
