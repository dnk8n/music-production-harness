---
name: pick-sounds
description: Choose sounds from Dean's sample catalogue for a benchmark take or a remix part, with the read-only mph MCP tools on Dean's Mac. Covers the tools, what the labels and measurements can be trusted for, pinning a pick, and checking a change against Dean's library before merging.
---

# Pick sounds from Dean's catalogue

Dean's samples are on Dean's Mac and read-only (REQ-CAT-01). The catalogue, an
SQLite DB in mph's data folder, labels every sound and the stems and clips
derived from them (spec/components/catalogue.md). A cloud copy of the repo
can't see it: ask over Remote Control (the mac-work skill), where the `mph`
MCP tools are loaded, or run `uv run mph mcp call TOOL '{...}'` there
(spec/components/query-channel.md).

## The tools

All read-only: `overview`, `search_sounds`, `sound`, `labels`, `benchmarks`,
`benchmark`, `report`, `ratings`, `feedback`, `ideas`, `schema`, `sql` (a
guarded SELECT) and `doctor`. `feedback` lists Dean's unresolved ratings and
open ideas: the agents' work queue (REQ-QRY-12). Answers stop at 40,000
characters: `benchmarks` for every project passed that on 2026-11-21
(41,117), so ask one project at a time, `{"project": "Drum patterns"}`, as
`overview` names them. From a shell,
`uv run mph catalogue sound REF` (a hash, a prefix of 6 or more characters,
or a path) answers as `sound` does: every label with its origin and
confidence, the files, the analysis, any download and the renders that used
it.

## What to trust

- Names are hints. A filename (0.6) and its two nearest folders (0.5 and
  0.4) suggest a role, tempo or key. Genre names and artist credits ("bass
  house", "X presents") never give a role, however deep they sit.
- What was measured wins in search: the analysis gives form, tempo, key and
  onsets.
- What a file says about itself (REQ-CAT-12): an ACID chunk's tempo counts
  only when the file's beats at that tempo fill it to within 0.5%, because
  one big pack stamped 120 BPM on nearly every loop. Tags count for little
  (0.35).
- A hat, shaker or cymbal must sound like noise. One whose spectrum is
  tonal (flatness under 0.05, `kit.TONAL_FLATNESS`) whistles, and kit choice
  passes it over.
- Check the length: some one-shots in the library last only 10 to 15 ms.
- Dean's library has no 909 (2026-11-29): no path has "909", "TR9" or
  "TR-9". The closest to Detroit techno are Loopmasters' Deep & Raw Techno
  packs (2015 and 2016: kicks, distorted kicks, claps and snares, 808 and
  analogue hats, chord stabs, bass hits; no ride). Words are whole words,
  so "analog" doesn't find the library's "Analogue". Within a role most hits
  score the same (a filename's 0.6), so they come in path order: the
  ranking alone doesn't pick a sound, a measurement or an ear does.
- A sound can have two analysis rows, so a `sql` join on `analysis` can list
  it twice; use DISTINCT.

## A free sound from Freesound

Dean asked for these, for voices and for an instrument
(examples/projects/acid-clave, 2026-12-22). `mph catalogue fetch freesound
WORDS --clear-only` finds them on Dean's Mac, where the keys are; a cloud copy
hears their public previews once its network allows `cdn.freesound.org`.
- **A licence tag says what the uploader claimed, not what they own.** Seven
  "CC0" drum breaks fetched on 2026-12-22 were the Amen and the Apache, cut
  from commercial records. Take a break or a phrase only when its page says
  that the uploader played, sang or recorded it. Read the page for wishes
  too: one asks that the samples aren't passed on as they are, and mph never
  does (it keeps a hash and fetches).
- **Pin the original, and say where it is:** `hash`, `from = "freesound
  <id>"`, and in a part the `licence` and `credit` too (REQ-BEN-16,
  REQ-PRT-01). The preview is another file with another hash, and it plays
  where the original isn't. Where the sound's page says it is an MP3, pin the
  OGG preview: SuperCollider can't play the original, and `mph projects fill`
  fetches the preview of one (REQ-PRJ-05).
- **One good note is an instrument** (REQ-BEN-25). Look for a single clean
  note, soft or held, with little room on it, and measure it, since a name
  gives the note but not how far off it is:

  ```sh
  uv run python - note.wav 400 700 <<'PY'   # and the range to look in, in Hz
  import math, sys
  from mph.bench import audio
  data, rate = audio.read(sys.argv[1])
  held = data[rate // 10 : rate // 2]       # past its attack
  hz = audio.pitch_hz(held, rate, float(sys.argv[2]), float(sys.argv[3]))
  print(f"{69 + 12 * math.log2(hz / 440):.2f}")   # a MIDI note: 71.98 is C5, 2 cents flat
  PY
  ```

  A hundredth of that number is a cent: the nearest whole note is the `root`,
  and what is left over the `cents`.
- **A loop's tempo** is its beats over its length: 8 beats in 5.332 s is
  90.02 BPM. Write it as the sound's `bpm`, since the catalogue may read half
  or twice that. A break plays at the track's tempo as a sped-up record does,
  so at 128 BPM that one is 1.42 times as fast and six semitones higher.

## A break, cut to pads

`uv run python scripts/break_strokes.py HASH` lists every stroke of a break on Dean's Mac
(or of any file, with `--bpm`), and writes `cuts` for the sixteen pads of a `chop`
(REQ-BEN-27): 1, 6, 9 and 14 a kick, 3, 7, 11 and 15 a loud snare, 4, 10, 12 and 16 a soft
one, 2, 5, 8 and 13 a hat. Change what it guessed wrong:
- **Look for few good strokes, not for many.** The Think break has one clean kick, so it is
  on all four kick pads. A stroke with another one in its tail (a snare with a hat half way)
  is best where the chop plays something soon after it.
- **A pad needs its stroke's tail where a rest follows**, a fifth of a second or so, or the
  beat gaps. Two strokes in one pad are fine where the second is soft.
- **Tune it back up.** Slowed from 170 to 130 BPM a break is almost five semitones lower and
  sounds tired. `params = { tune = 3 }` takes most of that back, and the chop holds the time.
- **Keep all five decimals.** A stroke starts just before its hit and ends where it can be
  played backwards without a click, and two samples later that isn't so.
- **Check cuts you didn't make with it:** `--score FILE` says how far into its stroke each pad
  starts, and which run into the next one or click. The live breaks of the two rave tracks are cut 5 to 28 ms late, by a count of
  milliseconds that were 44 samples long. Dean gave both tracks 5 stars as they are, so
  they stay.

## Pin what you pick

A voice can pin one sound:
`sound = { role = "kick", hash = "<64 hex>", why = "..." }` (REQ-BEN-16).
The render plays exactly that sound, and its report shows the why as
"picked: ...". Write the why from what you heard or measured. A pin needs a
role and a why, and can't sit with a synth. If the pinned sound is missing
or unplayable, the voice falls back to its search and the report says so.

A take Dean rated a pass keeps its sounds when it renders again
(REQ-BEN-15), so a better search never swaps out what Dean heard.

## Before changing naming rules, search or kit choice

Try a rule on Dean's real paths over Remote Control before writing it, not
on guesses: a rule written from the cloud broke the Stab Bass pack and
missed the Loopmasters products, which sit two folders down (#42, fixed in
#45). Then run `scripts/kit-diff REF [BASE]` on the Mac. It lists the takes
that would pick other sounds and the sounds whose role, tempo, key or form
would change. Changed picks void Dean's verdicts on those takes, so say so
in the PR. A change to the name rules bumps `names.VERSION`, and a change to
what is read from inside files bumps `embedded.VERSION`: either makes the
next scan relabel every sound. A names bump does it silently, as the scan's
summary still counts those files as unchanged, so check a few sounds with
`mph catalogue sound` afterwards.
