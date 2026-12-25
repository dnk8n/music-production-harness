# ADR-0018: Covers drawn by Setart, from the track itself

**Status:** accepted
**Date:** 2026-12-23

## Context

A finished track needs a cover: a small one that a CDJ shows, and a large one for its
Bandcamp page. Dean, 2026-12-23, asked for the release to include it: "I have another
Claude project on this computer, called Setart, can you integrate with it and render
matching album art?", as a choice beside a picture of the user's own, and "Anything created
with it should be submitted as a PR to the original or fork that is configured".

[Setart](https://github.com/dnk8n/setart) is Dean's framework for album art made of code.
An album there is a short Python file, and the same album and seed always give the same
picture. It is open source (MIT), needs numpy and Pillow, has its own tests, and never
keeps a rendered picture in its repository.

The same day Dean said how AI is used here: for code and text, never for music or audio.
A cover made by an image model would break that in the one place a listener looks first,
and Bandcamp turns away releases that are "wholly or in substantial part" made by AI.

## Decision

- **A cover is drawn from the track, by code.** mph writes down who plays in which bars,
  the title, tempo, key and sections, and Setart's track template draws that: one sheet of
  paper for each family of sounds, as high as the family is busy, with the rhythm of the
  clave (or of whatever leads) on the disc in the middle. No model runs.
- **mph sends facts and Setart decides how they look.** The JSON between them
  (Setart's `docs/TRACKS.md`) holds no colour, shape or size. Setart can look different
  next year without a change in mph, and other programs can use the same door.
- **Setart stays its own program.** mph runs it as a process, in a copy of the repository
  that mph owns and with that repository's own environment, never as a library in mph's.
- **The way back is a pull request from the user's own GitHub login**, through `git` and the
  GitHub CLI, so mph holds no token (ADR-0005). It carries the album (code and a brief) and no
  picture, by Setart's rules.
- **A release never depends on it.** A picture of one's own, or none, is as good a choice,
  and a cover that can't be drawn or offered costs the release nothing else.

## Alternatives considered

- *An image model:* costs money for each picture, gives another picture each time, and is
  what Dean's release says it isn't.
- *Drawing covers in mph:* a second place for artwork beside the one Dean already has, and
  Pillow in mph for one feature.
- *Setart as a dependency in mph's lock file:* a change of style would need a release of
  mph, and a fork of one's own could not be named in the config.
- *Sending the score itself:* Setart would have to know mph's scores, which change often. A
  track of names, families and steps is small enough to stay the same.
- *Colours chosen by mph, from the genre:* two programs would then share one design.

## Consequences

- A new component, [release.md](../components/release.md) (REQ-REL), and a section in the
  config, `[artwork]` (REQ-CFG-12).
- mph runs code from the repository the config names. It is the user's own choice, checked for
  its form when the config loads, and fetched only when the user asks for a cover.
- What becomes public when a cover is offered (title, tempo, key, and who plays in which
  bars) is said beside the switch that offers it (REQ-REL-09).
- Setart's `new --track` and `render` are now an interface: its tests cover them, and
  mph's use a stand-in that behaves the same (REQ-ENG-03).
