# ADR-0017: Projects assembled from a brief, at three levels

**Status:** accepted
**Date:** 2026-12-19

## Context

Dean, 2026-12-04: "We need to design a system where AI in the loop is
minimal to non-existent." The platform's usage records for 18 of the
project's threads (8 November to 4 December) showed that about three
quarters of the tokens paid for context: agents storing their conversation
and reading all of it again on every call. Two remix threads used 60%. The
tokens went on music work done by hand in long conversations: writing
scores, picking sounds, driving Dean's Mac and turning ratings into changes
(issue #79).

Most of mph already runs without a model: the catalogue, the scores, the
renders and their checks, mastering, Booth. What still needs an agent is
deciding what to play. The `new-track` skill (REQ-PRJ-08) has an agent
research a genre and write a whole project by hand, every time, and what one
track teaches reaches the next only if a later agent reads it.

Dean's decisions on #79:
- 2026-12-05: finish a first version of the free remix, then build Booth
  (#31) as a prerequisite, then this. Parts are data files in the repo.
  Briefs come in through an intake form in Booth.
- 2026-12-05: three levels. Level 1 has "zero agent/LLM in the loop",
  reusing "already established patterns and templates" with local
  intelligence that is neither Claude nor a local LLM (statistics, data
  science, machine learning, the Mac's neural cores, evolutionary and other
  optimisation). Level 2 adds local LLMs in a local agent loop. Level 3 is
  Claude, "more useful to explore limits not yet explored, and focus is on
  codifying new knowledge into reuse by 1 and 2."
- 2026-12-05: at levels 1 and 2, neural models only analyse, choose and fit.
  New notes come from statistics, evolutionary search, templates, or scores
  an LLM writes as agents do now, so the vision stays as it is.
- 2026-12-12: explore decision models such as Jev, starting with Surge XT
  sound design.

The free remix taught how a track gets made with Dean
([docs/lessons-free-remix.md](../../docs/lessons-free-remix.md)): a block
before the whole track, measurements first and Dean's ear last, repeatable
by default (ADR-0016), every part played and syncopated by its class, Surge
XT voices built from Init Saw.

## Decision

- **A brief says what to make.** It is a short TOML file in the folder of
  the project it makes: styles and their weights, tempo, key, form, length,
  sounds, engines, master, a seed and its level. Every field but the level
  and the styles (or a song to remix) has mph's defaults.
- **Parts are what mph already knows**, as files in the repo: patterns,
  sounds, mixes and forms, each written the way a score writes it, with its
  styles, tags, the take it came from and that take's stars. A take Dean
  passes becomes parts.
- **`mph assemble` writes the project from the brief and the parts**, with
  no model call, at every level. It picks parts by style, stars and tags,
  fits them to the tempo, key and form, and writes the scores. The same
  brief, seed and parts give the same files. It says why it chose each
  part, and what it couldn't fill is a gap with a stand-in.
- **A brief's level says who may fill a gap:** at level 1 nobody (the gap is
  reported), at level 2 a local model in a local agent loop, at level 3
  Claude. Models add parts; they never write the project around them.
- **What an agent makes becomes reuse.** A choice an agent makes twice
  becomes a part, a rule, a knob or a level-1 method (REQ-PRC-08).
- **Booth writes briefs and turns knobs**, with no model call (REQ-APP-03,
  REQ-UX-16, REQ-UX-17).

## Alternatives considered

- *An agent writes every project, as `new-track` does today:* each track
  costs a long conversation, and the next track starts from nothing unless
  an agent reads what the last one learned.
- *A model generates the music:* the vision rules out neural audio, and Dean
  chose models that only analyse, choose and fit at levels 1 and 2.
- *Parts in the catalogue database on Dean's Mac:* not reviewable, not
  versioned and not in a fresh clone. Dean chose files in the repo.
- *Briefs in a folder of their own (`briefs/`, #79's first draft):* a brief
  belongs with the project it makes, so it lives in that project's folder,
  Dean's example or the user's own, and is turned on or off with it.
- *Let a model write the whole project at level 2 or 3, with parts as
  hints:* each level would make projects of a different shape, and what a
  model made would stay inside one project instead of serving the next
  brief.

## Consequences

- A new component, [briefs.md](../components/briefs.md) (REQ-BRF, REQ-PRT,
  REQ-ASM), is built in slices under #79, and REQ-PRC-08 joins the agent
  workflow.
- The `new-track` skill starts from a brief once `mph assemble` is built
  (REQ-BRF-06), and writes by hand only what the gap report lists.
- Passed takes are backfilled into parts on Dean's Mac, where the ratings
  are (REQ-PRT-03).
- Booth's intake form (REQ-UX-16) takes its fields from the brief's schema,
  and a knob Dean keeps (REQ-UX-17) is saved in the brief.
- A runner on Dean's Mac for routine checks and renders, gap reports as
  issues, decision models such as Jev as level-2 choosers, and a Surge XT
  search over every parameter from neutral (#87) come later in #79, each
  with its own spec items.
