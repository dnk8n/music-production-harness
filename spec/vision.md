# Vision

**Status:** accepted

## Problem

Dean wants to make club-ready electronic music with a system that is easy to read,
tweak and rebuild. The system should not hand over a finished artefact from
a black box. The value is in the specification and a toolchain of classic
tools, where every sound traces back to a sample, a synth patch or a
pattern that a human could have programmed by hand, chance included.

## Goals

1. **Spec as source of truth.** A senior engineer can regenerate the whole
   codebase from `spec/` in one pass, and judge alignment by reading both.
2. **Repeatable by default, never at the cost of options.** The same spec,
   config and sources render to the same audio, bit for bit where the tools
   allow it, and a score's own chance is seeded so it repeats too. A sound
   that plays by chance is still used when it is the better sound, and the
   render says so (ADR-0016).
3. **Judge by ear, not by code.** Every capability ships with a listening
   benchmark plus objective measurements, so Dean can give feedback without
   reading Python.
4. **Hands on.** The final project is an editable Renoise song that Dean can
   perform live from a laptop keyboard, and later from MIDI controllers.
5. **Pro delivery.** 48 kHz / 24-bit AIFF, mastered for an underground club
   system, at any length (13 minutes for the first track).
6. **Free first.** Free and open-source tools by default. Paid services plug
   in through config, and local fallbacks always exist.

## Non-goals

- Generating music with neural audio models (Suno-style). Neural tools are
  only allowed for analysis and source separation (Demucs), never to create
  the musical content.
- Publishing. Tracks are for private performance. Tracks whose every
  ingredient is cleanly licensed get the `licence:clear` marker so they
  *could* be published.
- Supporting operating systems other than macOS (Apple Silicon) at runtime.
  CI runs the platform-independent parts on Linux.

## Principles

- **Sources are sacred.** Source folders are read-only. Everything derived
  lives in `data_dir` and can be rebuilt from sources.
- **Bounded and pre-declared.** Inspired by the architect's notes: pipelines
  declare their resources (voices, stems, durations) up front and fail fast
  when limits are exceeded, rather than growing without bound.
- **Cheapest check first.** Deterministic checks first, then advisory AI,
  then a human.
- **Benchmarks before tracks.** No track spec is written until the benchmark
  kit passes Dean's ear (see [components/benchmarks.md](components/benchmarks.md)).

## North star: Booth as a pre-DAW

Dean, 2026-12-25, for later. Booth grows into a "pre-DAW": an app that can host
all of mph's workflows, with music's structures and theory built in, that takes a
person from zero to advanced use of a DAW. It walks them through hard steps with
pictures and other aids, one new thing at a time inside something they already
understand (a form of comprehensible input), so that they can make what they
imagine. Out of the box it gives a starter kit with little direction. It can also
take a longer journey, more directed, iterated and controlled, before it hands
over a DAW project that they carry on with outside mph. mph has succeeded when it
is no longer needed: when going straight into the DAW is more satisfying.

- Nothing built is thrown away: every part of mph is repurposed for it.
- It fits the levels (REQ-BRF-04). The research proposes that all of it works
  at level 1, and that levels 2 and 3 add conversation and new lessons, which
  become reuse (REQ-PRC-08). One feature of it, much later, is an assistant that
  makes suggestions while a person reviews snippets (REQ-FBK-04).
- Dean's answers, the same day: it is for people like Dean first, with little
  music background and a passion for music, who learn by seeing or in more than
  one way at once. Its ways in include tapping, humming and a rhythm drawn on a
  circle, each matched to well-established structure and theory for context;
  drum machines and MIDI controllers come later, a small piece at a time. It
  hands over to Renoise and SuperCollider first, then SunVox (#68, #92). It runs
  on macOS with Apple silicon, as the non-goals say, and if a web app limits it,
  the architecture is discussed with Dean before it changes.
- It comes after the work already in order ([docs/roadmap.md](../docs/roadmap.md)),
  and no requirement asks for it yet. The research and a proposal are in
  [docs/research/pre-daw-learning-platform.md](../docs/research/pre-daw-learning-platform.md),
  and issue #114 keeps the work.
- **Why:** Dean, 2026-12-25: "the aim is to bridge from zero to advanced DAW
  usage", and success is getting people "to a state where dropping straight into
  the DAW is more satisfying". Every sound mph makes is one a person could have
  programmed by hand (the problem above), so mph can teach a person to make it
  themselves, and the hands-on project of goal 4 becomes theirs to carry on.
