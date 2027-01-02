# Rave roots

**Status:** built (first masters 2026-12-26; Dean gave both 5 stars on 2027-01-01)

Whole tracks made the way the rave records of 1988 to 1994 were. They began as
two drum patterns, the jungle chop of BM-DRUM-09 and BM-DRUM-11's tech house
(issue #49), which Dean heard on their own on 2026-12-26: "These don't cut it.
Look into rave history from late 80s and early 90s for their techniques. Combine
with sub base and other sounds that combine. Don't optimize for a phone, keep to
the club. Do a mastered sample so I can hear it in its fullness." Research:
[How rave records were made](../../docs/research/rave-production.md) (this spec
wins where they differ).

## Rave roots

Two tracks of about three minutes, one for each pattern. Both keep to what the
makers of those records say they did:

1. **The bass is written first, and nothing shares its place.** One sine
   (`mph_sub`, REQ-BEN-28) on the key's lowest note a club's boxes play well: F1
   (44 Hz) and A1 (55 Hz). Under 80 Hz only the kick sounds with it, the break's own
   included, and the sub ducks where a kick lands on every beat (REQ-BEN-12).
2. **The drop is a gap, then one note.** Everything stops for a moment, and the sub
   falls two octaves on to its note, alone for a bar. Its line starts in the next one.
3. **The break is an instrument.** A drummer's own recording is cut to pads from
   anywhere in it, played again at another tempo and tuned by ear or to the kick's
   note (REQ-BEN-27), with strokes at the strength a drummer gives them.
4. **One chord, sampled.** A recording of a whole chord (or of one note, stacked)
   moves up and down as one shape. A stab may leave the key as it moves, as the
   records do; a soft, held chord goes only to roots where it fits.
5. **Real players first**, and one of mph's rave synths where there is no recording.
   Every recording is free to use, and everyone who made one is named in the project's
   README.
6. **Something changes every eight bars**, mostly by a part leaving, and a crash marks
   where a section starts.
7. **Mastered for a club** (REQ-MST-06): -8 LUFS, true peaks at or under -0.3 dBTP,
   mono under 120 Hz. Nothing is added to be heard on a phone.

Without its recordings each track still renders, with the same notes in the same key, and
passes its checks, on mph's own synths (REQ-BEN-05, REQ-BEN-25).

- **Why:** each is in the research with its sources. Two were learnt by measuring drafts.
  Two notes of one pitch at once partly cancel, so the falling note over the line's own
  first note was up to 5 dB weaker than either: hence a bar alone. And a sampled minor
  seventh chord moved to F and G over an A minor bass clashed, where D and E don't.
  Dean on the master: "Don't optimize for a phone, keep to the club."
- **Verify:** measure, listen

### BM-RAVE-01: All night long: jungle techno, the whole track
160 BPM, 16th swing 53%, F minor, 128 bars (3:13).

| Bars | Section | What plays |
|---|---|---|
| 1-8 | outside | the party through a wall: a crowd, and the break, the kick and the sub behind a closed filter; a singer far off |
| 9-16 | doors | the filter opens, the chord's rhythm comes through it, and all of it stops half a bar early |
| 17-24 | drop | the sub falls into 17 alone, and its line starts at 18; two live breaks at once, a kick under them |
| 25-32 | stabs | the chord joins: a real JX-3P, a real piano and an organ as one sound |
| 33-48 | all night | the voice, thrown into the echo at the end of its lines |
| 49-56 | lights | no drums: piano chords, the crowd and a cello |
| 57-64 | strings | violins, long sub notes, and the second break coming back through a filter |
| 65-80 | hoover | a kick on every beat under the break, the sub between them, and a real Juno-2 opening up over sixteen bars |
| 81-96 | hands up | the piano, the strings and the voice over that beat |
| 97-112 | dub | half the speed: a new sub line with a reese an octave over it, a reggae chop on the piano, a siren into the echo |
| 113-128 | out | the drums, the chop and the sub, until only the crowd is left |

The main break is a funk drummer on a ride cymbal at 97.5 BPM, cut to sixteen
pads and written as sixteen bars that don't repeat inside themselves. Tuned 4.3
semitones up from where it was played (`tune = -4.24`, REQ-BEN-27), its kick sounds
F2. The second break, from the same drummer without a kick, plays at its own speed on
the other side. Of the last sixteenths of a phrase some are pitched, rolled or
reversed, never in two phrases running.

Hear: the drums sound played, not looped, and loud without being harsh. The sub is
felt at 0:24 before it is heard as a tune, and it moves at half the drums' speed.
Every eight bars something enters or leaves. The hoover at 1:36 is the biggest
moment, and the piano at 2:00 the happiest.
- **Why:** Dean's idea 15 as a record would have had it: jungle techno of 1991 to
  1993, between hardcore's piano and hoover and jungle's bass. It is the first track
  to use `cuts`, `soft` and `tune` (REQ-BEN-27) and the synths of REQ-BEN-28, all but
  the hoover, which is a real one.
- **Verify:** measure, listen

### BM-RAVE-02: It's a beat: bleep and bass on tech house drums, the whole track
127 BPM, 16th swing 60%, A minor, 88 bars (2:47).

| Bars | Section | What plays |
|---|---|---|
| 1-4 | drums | BM-DRUM-11's kick and closed hat, and a conga played by hand |
| 5-8 | in | the clap, more of the conga, and a Rhodes chord behind a filter |
| 9-24 | bass | the sub falls into 9 alone, and its line starts at 10 with a live break under the kit; from 17 a bleep answers it |
| 25-40 | voice | "it's a beat", and the open hat |
| 41-48 | strings | no kick: a cello and violins, the Rhodes held, long sub notes, a quiet bleep |
| 49-56 | back in | the kick behind a filter, then the break and the hats |
| 57-72 | roll | everything, with a reese an octave over the sub |
| 73-80 | full | the strings over it |
| 81-88 | out | the drums, the bass until 85, and the Rhodes closing |

The bass is a tune of four bars, A1 A1 C2 A1, G1 G1 A1, A1 A1 C2 D2 and E2 D2 C2 G1,
and the bleep plays its rhythm four octaves up, as the bleep records copied their
basslines. The conga's five strokes come from one take of a player, laid on
BM-DRUM-11's two-bar clave with quiet touches between. The strings' chords change
every two bars, Am9, Fmaj7, Dm9 and Em7, under one held E.

Hear: BM-DRUM-11's skip and swing, and a bass you follow as the tune. The bleep
says the same thing far above it. Dry, deep and patient: the drums hardly change,
and the parts over them do.
- **Why:** Dean's idea 16 as a record: the bleep and bass of Leeds, Bradford and
  Sheffield, 1988 to 1991, which put a sub that shakes the room under almost nothing,
  on the drums London's tech house played later in the decade.
- **Verify:** measure, listen
