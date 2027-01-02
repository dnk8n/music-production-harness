# Drum patterns

Twelve drum patterns, each a benchmark: BM-DRUM-01 to BM-DRUM-12. What
each should sound like, and how it is measured, is in
[spec/components/benchmarks.md](../../../spec/components/benchmarks.md)
(section "Drum patterns"). Every pattern has a Renoise take, a SuperCollider
take, a synth-kit take where it has sampled voices, and a fresh take with
sounds an agent picked from Dean's catalogue by hash (REQ-BEN-16).
BM-DRUM-12 plays its hats and rim like a person (REQ-BEN-20), and has two
takes of its own to compare with: `tight`, as programmed, and `wild`, a
looser player. BM-DRUM-09 has two jungle takes too, `jungle` in Renoise and
`jungle-supercollider`: the same break at 165 BPM, chopped on sixteenths,
with slices pitched, reversed and rolled, and a dub echo (REQ-BEN-27).
BM-DRUM-02 has two that change from bar to bar, `phrase` in Renoise and
`phrase-supercollider`. Those four are written out whole: each has a swing, a
mix and instruments of its own, and nothing in the rest of the file changes
them (REQ-BEN-07).

```sh
uv run mph projects fill drum-patterns          # what your catalogue lacks
uv run mph bench render BM-DRUM-02              # every take of one pattern
uv run mph bench serve                          # listen and rate
```

Without a sample library every drum falls back to a SuperCollider synth.
BM-DRUM-09 cuts a breakbeat to single strokes: until your catalogue has a break
loop with a known tempo, mph's own drums play its slices in SuperCollider, and its
Renoise take waits for the loop (REQ-BEN-05). The fresh takes pin sounds
from Dean's packs; elsewhere they search the catalogue instead and say so in
the report.

## What Dean thought

- 2026-11-09: one hat, BHG2_Analogue_Hat_17, made seven patterns jarring.
  It rings at a few pitches instead of hissing, so the kit now passes over
  tonal hats, shakers and cymbals (REQ-BEN-05).
- 2026-11-13: 45 of 46 takes resolved. BM-DRUM-04's synth-kit take stayed
  unresolved because it was identical to its other takes (the pattern is
  all synths), so all-synth scores no longer get a synth-kit take.
  BM-DRUM-03's synth-kit take was "too mechanical": Dean wants breakbeat
  or chopped samples in patterns like it later.
- 2026-11-13: Dean asked for a fresh take of every benchmark, choosing
  sounds with the newest tools. All of them passed their measurements.
- Open ideas: a jungle take of BM-DRUM-09 and an eleventh pattern,
  oldskool tech house (issue #49). The spec gets its benchmark first.
  Built in #49: the jungle takes, which chop the Think break the other
  takes play (idea 15), and BM-DRUM-11, the Tech house roller (idea 16),
  whose Why says how it differs from BM-DRUM-01, 02, 06, 10 and 12.
- 2026-12-12: Dean asked to lean into syncopation, and into missed,
  double-tapped and fumbled notes, across the board, and to let
  repeatability give way when it costs options (#88). BM-DRUM-12 is where
  that is heard first. Once PR #89 was merged, Dean rendered every
  benchmark, listened and rated them all 5 stars, BM-DRUM-12's played,
  tight and wild takes included. The Mac checks passed on main.
- 2026-12-26: Dean asked to hear BM-DRUM-11 and the jungle take before the
  Mac could render them, and got them as MP3s made in the cloud: the roller
  on mph's own drums, and the jungle take chopping Acid clave's live kit
  instead of the Think break.
- 2026-12-26, having heard both: "These don't cut it." Dean asked for the
  history first, then sub bass and other sounds with them, for a club, and
  mastered. Both ideas were made again as whole tracks, in
  [Rave roots](../rave-roots/README.md). Here they stay patterns, to learn
  the chop and the shuffle from.
- 2027-01-01: Dean rated these in Booth, in the evening of the day the rave
  tracks got their 5 stars.
  - BM-DRUM-09's two jungle takes, chopping the Think break on Dean's Mac:
    5 stars each. Its three older takes: 2 each. "Given the Jungle results, I
    think we can do better with current capabilities."
  - BM-DRUM-11, all four takes: 3 stars. "Good."
  - Dean's own version of BM-DRUM-02, the Jersey garage shuffle, with more swing:
    2 stars for every take. "Not enough swing or groove or syncopation, which is
    what makes the Jersey Shuffle interesting. Don't repeat the same bar over and
    over for a phrase, make some variation." BM-DRUM-02 itself keeps the 4 and 5
    stars of its takes, but it is one bar over and over too.

  The jungle takes and the roller became parts, so that briefs can use them. What
  Dean said of the shuffle became rules for the drums of every brief: they turn at
  the end of a phrase (REQ-ASM-21) and swing as their style does (REQ-ASM-09). And
  breakbeat got chops of its own, so that its briefs no longer play the one with 2
  stars.
- 2027-01-02: what followed here. Dean hasn't heard it yet.
  - BM-DRUM-09's three older takes are another beat now: the break cut to single
    strokes, as on a sampler's pads, and played again over eight bars that differ,
    with soft snares between the loud ones and a drum machine's kick and snare under
    it. The fresh take plays it from a second break, a funk one. The jungle takes are
    as they were, with their stars.
  - BM-DRUM-02's `phrase` takes are the shuffle over two phrases of four bars: more
    swing, hats that lean on the late sixteenth, a rim and soft snares round the
    claps, a kick that pushes, and a fourth bar that turns. Its four takes of one bar
    are as they were.
