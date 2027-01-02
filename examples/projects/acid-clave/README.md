# Acid clave

One night, from dusk to a blackbird at dawn. An electro beat with a broken kick
and Afro house hand percussion, a 303 that plays in the clave's rhythm, a woman
who asks whether you remember your dreams, and real players round them, all
from Freesound: strings, an upright bass, a soprano sax, an electric piano,
congas, a tambourine, a lullaby somebody hums. 176 bars at 128 BPM, 5:30 (#79,
slice 3).

mph made it from a brief. [brief.toml](brief.toml) says which styles and
sections, which recordings, and which knob turns when. `mph assemble` chose the
rest from [parts](../../../parts/README.md), fitted them to each other and wrote
the scores, with no AI model. How it does is in
[spec/components/briefs.md](../../../spec/components/briefs.md) (REQ-ASM-01
to REQ-ASM-14).

| Benchmark | What it is |
|---|---|
| BM-ACL-05 | the whole track: 176 bars, 5:30, mastered for the club |
| BM-ACL-01 | bars 81-112 of it, the strings' bloom and the sax: the 32-bar block to judge first (REQ-ASM-08) |

## The story

| At | Section | What happens |
|---|---|---|
| 0:00 | dusk | Rain on a street, a train far off, an old record's crackle. A woman hums a lullaby, one cello note holds, and another asks: do you remember your dreams? |
| 0:15 | pulse | The kick, broken in the middle of its bar, the snare and the shaker. The rain goes on outside, further off |
| 0:30 | hands | Congas played by hand, a clave, a thumb piano, and a sub that you feel rather than hear. The kick takes a breath at the end |
| 1:00 | acid | The 303 wakes up: its filter opens over sixteen bars. The upright bass joins it halfway |
| 1:30 | wonder | The rain stops, and strings come up from under the floor. At 1:52 she asks again, a longer question |
| 2:00 | air | The drums stop. The rain is back with the lullaby, the shaker and a bell turn to triplets, the 303 closes its eyes, and from 2:15 the violins have the tune. Three bass notes lead back in |
| 2:30 | bloom | Everything returns, and now the bass moves: C, A flat, F, B flat, two bars each, under strings that change once in eight bars and an electric piano off the beat |
| 3:00 | sax | A soprano sax calls, and answers itself. A drummer's kit comes in under it |
| 3:30 | turn | The floor empties to the upright, the electric piano and the cello. A whisper: your life is just a dream. The drummer alone brings the beat back |
| 3:45 | flight | Every knob of the 303 at once: saw to square, overdrive, and its last notes thrown into the echo. The drummer goes to the ride |
| 4:15 | fly | The violins' tune with the lullaby under it, then from 4:33 the sax over the violins |
| 4:45 | ebb | One by one they leave. Birds, before the beat has stopped |
| 5:15 | dawn | A blackbird in a garden, the crackle, the lullaby, and the question one last time |

There is no riser, no snare roll and no voice pitched up into a drop. A section ends
with half a bar of the kick left out, a fill on the toms, or the drummer.

## Where the warmth comes from

From what the makers of rave classics say they did, and from measuring this track
beside records that sound right
([docs/research/warmth-and-depth.md](../../../docs/research/warmth-and-depth.md)):

| What | Where to hear it | How it is written |
|---|---|---|
| a low end in one place: a sub, the upright an octave over it, and the kick | from 1:15 | the `sub` and `bass` parts; everything under 120 Hz is mono (`mono_below`, REQ-MST-09) |
| a bass that moves under chords that hardly do | 2:30 | the `four-roots` patterns of the sub, the bass and the cello, under two string chords of four bars each |
| width in the mids | the strings, the electric piano, the thumb piano | the `chorus` send, a strip's `width` (REQ-MIX-08) |
| something held in every band, so it never falls silent between hits | from 1:30 | the strings, the cello, the tambourine, the ride |
| air around the hats while the floor is still bare | 0:15 to 1:30 | the rain behind them, and a `room` send on the hats and the shaker |
| room for the kick, with no pump | all through | a 9 dB duck, let go in 150 ms (`pumps = false`, REQ-BEN-12) |
| harmonics and a soft top | all through | 1.5 dB of `warmth` on the master (REQ-MST-10) |
| it moves as one thing | all through | 2 dB of `glue`, and 2 dB of `clipper` before the limiter (REQ-MST-10) |
| hands | all through | congas and tambourine as they were played, and chances on the drums (REQ-BEN-20, REQ-ASM-10); the brief's `swing = 0.53` for the rest |
| drums in key | the conga, the tom | tuned to C minor by the assembler (REQ-ASM-09) |

## Tricks worth stealing

| Listen for | At | How it is written |
|---|---|---|
| the 303's whole journey, asleep to screaming and back | 1:00 to 5:07 | `[knobs.<section>.acid]` in the brief (REQ-ASM-13) |
| one bowed note played as a section's chords | 1:30 | a recording's `root` and `cents` (REQ-BEN-25) |
| a sampled chord moved into key | 2:30, 3:00 | a recording's `rate` (REQ-BEN-24) |
| the last word thrown into an echo | 0:12, 1:27, 3:36 | `throws` (REQ-MIX-07) |
| triplets over a straight track | 2:00 | a voice on a grid of its own (REQ-BEN-13) |
| the hall that opens in the breakdown, from 3.6 to 5.5 seconds | 2:00 | `decay_s` turning (REQ-MIX-06) |
| a break cut into slices, one of them played twice | 3:00, 3:45 | `slices` (BM-DRUM-09) |
| the closed hat cutting off the open one | 1:45 | `chokes` |

What isn't in it, and why:

| Left out | Why |
|---|---|
| whole bars of a song (`clips`, REQ-TRK-02) | they need somebody's record, and everything here is free to publish |
| anything of remix 1's | Dean heard the free remix in the first example |
| mph's robot and its choir, a word that climbs into the drop, a snare roll | Dean turned them down (below) |
| Renoise and Surge XT | only SuperCollider plays turning knobs, a tune on a recording and the chorus so far |

## What is in it

31 parts. The nearest take is BM-DRUM-04, which plays 3 of them: the kick, the
snare and the closed hat.

| Role | Notes from | Sound from |
|---|---|---|
| kick | BM-DRUM-04, an electro beat | BM-DRUM-01's synth kit |
| snare | BM-DRUM-03 | the same take's synth kit |
| closed hat, open hat | BM-DRUM-04, BM-DRUM-12 | BM-DRUM-04, BM-DRUM-02's synth kit |
| shaker, conga, clave | BM-DRUM-08, and BM-AFRO-01's shaker in the breakdown | BM-DRUM-08's synth kit |
| bell | BM-AFRO-01 | the same project's fresh take |
| break | BM-DRUM-09 | a recording |
| tom | new | BM-DRUM-07's synth kit |
| 303 | BM-BASS-01, in the rhythm of BM-DRUM-08's clave (REQ-ASM-12) | BM-BASS-01, turned by the brief |
| sub, ride | new | mph's own synths |
| everything else | new | recordings |

What is new was made for this track by an agent at level 3, as parts
([patterns](../../../parts/pattern), [sounds](../../../parts/sound) and the mix,
[electro/warm-and-wide](../../../parts/mix/electro/warm-and-wide.toml)), so the
next brief can use any of it with no model.

### The recordings

All are CC0, which lets anyone use them and asks for no credit. Here it is all the
same:

| Sound | On Freesound |
|---|---|
| the questions about dreams | "Dream Female Spoken Word" by Sample_Me ([610528](https://freesound.org/s/610528/), [610527](https://freesound.org/s/610527/)) |
| the whisper | "Just a dream" by carmsie ([339625](https://freesound.org/s/339625/)) |
| the lullaby | "woman humming" by PSsoundproject ([183565](https://freesound.org/s/183565/)) |
| the strings: cello, viola and violin sections | "vibrato sustain" notes by sgossner ([372839](https://freesound.org/s/372839/), [374458](https://freesound.org/s/374458/), [374592](https://freesound.org/s/374592/)) |
| the upright bass | "Standup_Bass_Normal_G1" by pjcohen ([383707](https://freesound.org/s/383707/)) |
| the soprano sax | "08010701" by uauaua ([46683](https://freesound.org/s/46683/)) |
| the electric piano | "C_minor_prog" by LogicMoon ([214416](https://freesound.org/s/214416/)) |
| the thumb piano | "Sansula" by cabled_mess ([380731](https://freesound.org/s/380731/)) |
| the congas | "son" by njdunn ([148105](https://freesound.org/s/148105/)) |
| the tambourine | "Tambourine_Loop_120bpm" by radiopassiveboy ([219255](https://freesound.org/s/219255/)) |
| the drummer | "Tama_2_breaks" by Snapper4298 ([200422](https://freesound.org/s/200422/)), the uploader's own kit and playing |
| the hey | "HEY VERY LOW 4" by metrostock99 ([345083](https://freesound.org/s/345083/)) |
| the rain | "Light rain on street" by BonnyOrbit ([380651](https://freesound.org/s/380651/)) |
| the train | "Train in the distance" by Anarcovision ([815038](https://freesound.org/s/815038/)) |
| the crackle | "CRACKLE (7)" by DefySolipsis ([531437](https://freesound.org/s/531437/)) |
| the blackbird | "Blackbird singing in garden with rustling trees in background" by Cinetony ([565058](https://freesound.org/s/565058/)) |

Sample_Me asks that the spoken samples aren't passed on as they are. The repo
holds no recording, only each one's hash and number, and `mph projects fill`
fetches it from Freesound. The seven "CC0" drum breaks tried first turned out
to be cut from famous records, so this one is a drummer's own.

## How to hear it

```sh
uv run mph projects fill acid-clave --yes   # once: its recordings, from Freesound
uv run mph bench render BM-ACL-05 --variant supercollider   # its master, to try it
uv run mph app                              # listen, and rate it
uv run mph deliver BM-ACL-05                # the finished file, checked and tagged, with all that made it
```

The first command needs Freesound's keys
([grade 4 of the tutorials](../../../docs/tutorials/level-1/grade-04-your-sounds.md)
sets them up). Without the recordings the track still renders and passes its
checks: mph's own synths play every part.

The finished file says who made it, for a DJ's player. The artist is yours to set, in
`[release]` in your config, as
[grade 6](../../../docs/tutorials/level-1/grade-06-a-whole-track.md#7-deliver-it) shows. For
a release, with a cover drawn from the track and the text for its Bandcamp page, press
**Finalize** beside its take in Booth
([the step after](../../../docs/tutorials/level-1/grade-06-a-whole-track.md#8-release-it)).
Either way its recordings are left out, with the stems of the 24 voices that play them, and
mph lists where they are. You can put one in once you confirm that you may pass it on
(REQ-REL-11 to REQ-REL-13).

For another one, change the brief (another `seed`, a pinned part, a knob)
and run `uv run mph assemble acid-clave`. Level 1's
[grade 7](../../../docs/tutorials/level-1/grade-07-briefs-and-parts.md) goes
through it step by step. [assembled.toml](assembled.toml) records every part
by its hash, and this says why each was picked, what else might have been,
and which take the track is closest to:

```sh
uv run mph assemble acid-clave --explain
```

## What was measured

In SuperCollider, in a cloud copy (2026-12-23), the whole track passes every check a
master answers to (REQ-MST-03): -8.0 LUFS as delivered with true peaks at -0.3 dBTP,
nothing clipped, and its two channels 0.999 alike below 120 Hz. Five true-peak meters
read it between -0.3 and -0.1. Its loudness range is 5.4 LU, and its loudest three
seconds come late, in `fly`, where the story peaks.

Its loudest minute, beside what it was measured against. The last column is the one that
set the second version apart (REQ-MST-11):

| | lows | top | sides against the middle | how far it falls between hits |
|---|---|---|---|---|
| this version | +2.2 dB | -3.6 dB | -8.8 dB | 16.6 dB |
| the second version, which sounded cold | +0.5 | -4 | -11 | 22.8 |
| the free remix's club master, in Renoise | -0.6 | -3.4 | -5.4 | 15.0 |
| remix 1, in Renoise | +0.8 | +0.4 | -10.4 | 15.6 |
| the Love Train record | +5 | -0.5 | -8 | 16.5 |

That minute runs from 1:00, where the 303 wakes over little else. From 2:30 to 3:30, and
from 3:45 to 4:45, it falls 9 to 11 dB.

## What Dean thought

- 2026-12-22, the first track made from a brief, Detroit Jersey groove: "The
  mp3 sample sounds too similar to the free remix, use parts completely
  differently for a new example". Its bass line and sound, its mix and four
  of its other six patterns were the remix's. Since then a bass line plays in
  a rhythm of its own, and mph says when a track is mostly one take's
  (REQ-ASM-12). Acid clave took its place: this beat, its hand drums and its
  303, whose filter opened a little further in each section.
- 2026-12-22, the first Acid clave: "It's great", but it should have vocals
  and "a voice/instrument from freesounds", "demonstrate all the features of
  this repo" and get "more twisty with the effects and acid knobs".
- 2026-12-23, the second, 1:52 long, with a spoken question, a robot that sang
  it back, a choir and a thumb piano: "The core is there and approved". "In general
  the tracks sound cold, one dimensional and empty even though the beat is
  good." "The content of the track itself, I like it except the part where the
  voice loops and pitch goes up before a drop... to me its cheesey and I am
  looking for less EDM vibes and more timeless rave classic. I don't like the
  robot choir, rather focus on real samples, tell a story and extend the somg to
  at least 5 minutes."
- This version is the answer. The robot, the choir, the climbing word and the
  snare roll are gone from the track and from mph's parts, so no other track will
  draw them; players and places took their room; and what made it cold was measured,
  and changed for every track mph makes.

- 2026-12-23, this version: "I am happy with this, before I rate it 5 stars..." and then
  what a release of it needs, which is Finalize in Booth (REQ-UX-18).
- 2026-12-26, with its release ready: 5 stars. So other tracks can have its form, its
  mix and the lines that were made for it (REQ-PRT-05).

Slice 3 is right when the block earns 3 stars or more from Dean (REQ-ASM-08), and it did.
