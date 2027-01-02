# Retention

**Status:** built

Renders repeat (REQ-AUD-05, BM-MST-02), so a render on disk is a
convenience, not a record. mph keeps what is fresh and makes the rest again
when it is needed (ADR-0010). A render with a voice that plays by chance
can't be made again, so it keeps its delivered file (REQ-RET-08, ADR-0016). The record is the report, the score and the
ratings, which are small and always kept.
Implementation: `src/mph/retention.py`, `src/mph/bench/jit.py`.

What mph may delete is only what it can make again or what is throwaway,
and only under `data_dir`: render audio, render work files, cached
derivatives, the private files of an older release (REQ-RET-09), Renoise job
files and Renoise scratch songs (REQ-REN-08). It never deletes sources,
stashes, downloads, the catalogue DB, compiled synthdefs, a render's
`report.json`, or anything outside `data_dir`.

### REQ-RET-01: Fresh renders
A render is fresh when it is one of the newest `retention.keep_renders`
(default 1) renders of its benchmark variant, by `rendered_at`. That is the
render the listening page plays. Every other render is superseded. With
`retention.prune_after_render` (default true), a finished render prunes the
superseded renders of its own benchmark variant straight away, and never
prunes itself, whatever `keep_renders` says.
A render of the `main` variant, from before takes were equal (REQ-BEN-07),
is superseded too, because no take plays it.
- **Why:** a 96 kHz float render with stems is hundreds of megabytes, and
  every tweak of a score makes a new one. The page only ever plays the newest
  of each variant, so older ones fill the disk without being heard.
- **Verify:** test

### REQ-RET-02: A pruned render keeps its report
Pruning a render deletes everything in its folder except `report.json`
(and, for a render that played by chance, its delivered file, REQ-RET-08). The
report keeps its measurements, kit, levels and rating link, and the page
marks it as "audio pruned" (`on_disk` false).
- **Why:** ratings point at a score hash (REQ-FBK-02), and what was measured
  and heard stays readable. The report is a few kilobytes.
- **Verify:** test

### REQ-RET-03: Work files go when a render finishes
A render's `work/` folder (repeat renders, templates, warm-up, solo
renders) is deleted as soon as its report is written, unless
`retention.keep_work` is true.
- **Why:** they are only needed to measure the render, and they are the
  biggest part of it: two full renders and a solo render per voice.
- **Verify:** test

### REQ-RET-04: Unused cache entries can go
A cached derivative (`cache/`, REQ-CAT-06) that no fresh render's kit uses
can be pruned, because `mph catalogue refresh` rebuilds it byte for byte.
One a fresh render uses is kept, so rendering it again picks the same sound.
Stashes are never pruned.
- **Why:** the kit picker only uses sounds that are on disk (REQ-BEN-05),
  so deleting a derivative a render used would quietly change its kit and
  its score hash.
- **Verify:** test

### REQ-RET-05: `mph prune` shows before it deletes
`mph prune` lists what it would delete, grouped by kind with sizes and a
total, and deletes nothing. `--list` names every item and why it can go.
`--yes` deletes exactly what the list shows. `--keep N` overrides
`retention.keep_renders` for this run; `--keep 0` prunes every render's audio
and relies on REQ-RET-06, but for the delivered files REQ-RET-08 keeps. It also
deletes the private files of releases that a newer one replaced (REQ-RET-09),
renders that never finished (no `report.json`), leftover Renoise job files, and Renoise scratch songs: copies
of songs Renoise had open, saved so it could close them without asking
(REQ-REN-08). A render keeps its own song in its folder. It leaves alone anything
changed in the last hour, so a render in progress is safe. It never follows a
link out of `data_dir`, and refuses to delete a path outside the folders it owns.
- **Why:** deleting is the one step that can't be undone, so Dean sees the
  list first. The guards make a mistake in the list harmless.
- **Verify:** test

### REQ-RET-06: The page renders on demand
On the listening page (`mph bench serve`), a take whose audio was pruned, or a
benchmark or variant that was never rendered, has a "Render" button.
Playing a pruned take renders it first, then plays it. It renders the take's
master alone (REQ-BEN-26). One render runs at a
time in the background, and the page shows its progress and any error. The
render is the current score's, so a take pruned because its score changed
comes back as the current version.
- **Why:** with only fresh renders on disk, revisiting something must not need
  the terminal. Repeatable rendering makes the new audio the same as the
  old whenever the score is the same. A render that played by chance keeps
  its audio instead (REQ-RET-08), so the page has it to play.
- **Verify:** test

### REQ-RET-07: Status shows disk use
`mph status` shows how much space renders and the private files of releases
(REQ-RET-09) use, and how much `mph prune` would free.
- **Why:** Dean sees the cost of keeping renders without hunting for it.
- **Verify:** test

### REQ-RET-08: A render that played by chance keeps its audio
A render plays by chance when an entry of its report's kit says so
(`chance`, REQ-AUD-05). Rendering it again would give another performance,
so pruning it keeps its delivered file as well as its report, for the newest
`retention.keep_chance` (default 3) such renders of each take; older ones
keep only their report, like any other. This holds whatever
`retention.keep_renders` or `--keep` say, and `mph prune` lists the files it
kept this way. Stems, the master and work files go as usual. A forced render
of the same score is another performance, and it replaces the one in its
folder (REQ-BEN-14). A score's own chance repeats (REQ-BEN-20), so it
doesn't count.
- **Why:** on 2026-12-12 the free remix's first Bells take, whose Surge XT
  patch plays by chance, was pruned within the hour, when the next take
  rendered, and Dean had liked it ("I like the first attempt"). Rendering it
  again would not give back what Dean heard. A delivered file is about 17 MB
  a minute, a small part of a render: the stems and master, at the
  production rate in 32-bit float, are what make one big, and they still go.
- **Verify:** test

### REQ-RET-09: A release keeps its private files
A release says where on this computer everything is that it excluded (REQ-REL-12).
Private recordings, stems and songs that mph may delete are kept in the release's
own folder, `data_dir/releases/<benchmark id>/private/<take>/<score hash>/`, so
they outlive the render or the cache entry they came from. A stem or a sound is
there as a hard link, a second name for the same bytes, which takes no room of
its own until the first one goes, or as a copy on a disk without such links. A
song is copied, since its user may go on changing the render's own. What isn't
private is in the user's own copies and renders again, so it isn't kept, and
neither are the stems of a release that has none.
- Nothing deletes them by itself. `mph prune` lists those of a release that a
  newer release of the same take replaced, and keeps the newest
  `retention.keep_renders` of each take, or `--keep N`. It says how much the kept
  ones take.
- A size counts what deleting frees: a file that has another name somewhere
  frees nothing until that one goes too.
- A take that renders again leaves them as they are: a stem that a release keeps
  loses its name in the render's folder first, so the render makes a new file.
- **Why:** a finished render prunes the one before (REQ-RET-01), and with it
  went the stems that a release had excluded. Dean asked for a list of
  "their final location" (2026-12-23), which has to be one that lasts. Acid
  clave's private stems are 3 GB, so they have to be on the list of what can go.
- **Verify:** test (the files are there after a newer render has pruned their
  own; a render made again in the same folder doesn't change them; `mph prune`
  lists an older release's, and only those)
