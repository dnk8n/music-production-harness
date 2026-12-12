# ADR-0016: Repeatable by default, never at the cost of options

**Status:** accepted
**Date:** 2026-12-12

## Context

mph was built on renders that repeat: SuperCollider bit for bit, Renoise
below -120 dBFS (REQ-AUD-05). That made A/B feedback and the measurements
trustworthy, and it let mph throw renders away and make them again whenever
they were needed (ADR-0010, REQ-RET-06), and skip a render that couldn't come
out different (REQ-BEN-14, ADR-0012).

The rule had started to hold sounds back. Surge XT seeds its randomness from
the clock, so a patch with any chance in it (oscillators that aren't
retriggered, drift, noise) never plays a note the same way twice, and the
free remix kept such voices only by leaving them out of its checks. And the
scores had no way to make a part less regular: every bar of a pattern played
exactly as the one before. Dean found the free remix's Bells take "too
regular", and asked for crashes, chaos and sizzling highs. Dean, 2026-12-12:
"Repeatability is great, but not at the cost of options. If it is getting in
the way, we should relax this constraint across the entire project, lets aim
for some reproducibility if possible but don't let it be a dealbreaker." And
in the same breath: lean into syncopation, "even missing certain notes,
double tapping or fumbling certain notes for musical effect".

## Decision

- **Repeatable by default.** The same score, config and sources render the
  same audio, bit for bit where the tools allow it (REQ-AUD-05).
- **A score's own chance repeats.** Notes that go missing, double up, fumble
  or drift, and humanised velocities, are drawn from the score's seed, the
  voice and the note's place in the track (REQ-BEN-20). A render plays the
  same roll every time, every check knows where each note went, and another
  roll is a change of seed that anyone can see and undo.
- **Chance that can't be seeded is allowed when it is the better choice.** A
  sound or a tool that plays by chance of its own (a plug-in that seeds its
  randomness from the clock, Renoise's maybe-trigger, a random modulator) is
  used as it is. The report names each voice that plays by chance, and the
  checks that need a repeat (the second render's null test, matching notes
  against a voice's sound rendered alone) leave it out and say so. Nothing is
  steadied just to pass a check.
- **What can't be made again is kept.** A render with a voice that plays by
  chance keeps its delivered file when it is pruned, for the newest few such
  renders of each take (`retention.keep_chance`, REQ-RET-08), whatever
  `mph prune` is told. Its stems, master and work files go as before, and
  every render keeps its report.
- **Another performance is asked for, not stumbled on.** With nothing
  changed, a take still doesn't render again (REQ-BEN-14):
  `--force-rerender` asks for another performance of a take that plays by
  chance, and a new seed gives a new roll that repeats.

## Alternatives considered

- *Keep the strict rule and steady every sound:* it cost the free remix's
  Surge XT voices part of the character Dean picked them for, and it rules
  out whole families of sounds and tools for the sake of a check.
- *Drop repeatability altogether:* every A/B would mix the change with
  chance, and the timing and level checks couldn't know where each note was
  meant to be. Seeded chance gives the variation and keeps both.
- *Roll chance afresh on every render, writing the seed into the report:*
  every render would be a new performance, so a fix could never be heard
  apart from the dice. A new seed in the score does the same on purpose.
- *Keep every render that plays by chance, whole:* a whole track's stems and
  master at the production rate run to gigabytes, and the delivered file is
  enough to hear a performance again.

## Consequences

- REQ-AUD-05, BM-MST-02, the vision's goal 2 and the architecture say
  "repeatable by default"; ADR-0010 and ADR-0012 point here.
- Scores gain ghost, maybe, double-tapped and fumbled notes, chances for any
  voice and nudges (REQ-BEN-20), and every report says how syncopated each
  part is (REQ-BEN-21), so agents can lean into syncopation with a number to
  look at.
- A Renoise song whose notes chance moved or doubled may run at more lines
  per beat, so each note keeps a line of its own (REQ-REN-06).
- Renoise's own maybe-trigger (`Yxx`), which would keep a song alive when
  Dean plays it live, can come later on the same terms: its voice plays by
  chance and is named as such.
- A render that played by chance can't be made again exactly, even from its
  commit, and a forced render of the same score replaces its performance.
  That's accepted: the newest few keep their delivered files, every report
  keeps what was measured, and the page plays the newest render.
