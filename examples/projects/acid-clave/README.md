# Acid clave

A track mph made from a brief, and the one that shows what mph's
SuperCollider takes can do: an electro beat with Afro house hand percussion,
a 303 that plays in the clave's rhythm with every knob on the move, a
question spoken by a woman on Freesound, a robot that sings it back, and a
thumb piano and a choir that each play on one recorded note. 60 bars at 128
BPM (#79, slice 3).

[brief.toml](brief.toml) says which styles and sections, which recordings,
and which knob turns when. `mph assemble` chose the rest from
[parts](../../../parts/README.md), fitted them to each other and wrote the
scores, with no AI model. How it does is in
[spec/components/briefs.md](../../../spec/components/briefs.md) (REQ-ASM-01
to REQ-ASM-13).

| Benchmark | What it is |
|---|---|
| BM-ACL-01 | bars 17-48, from where the 303 comes in to twelve bars after the drop: the 32-bar block to get right first (REQ-ASM-08) |
| BM-ACL-05 | the whole track: 60 bars, 1:52 |

## Where to hear each thing

The times are the whole track's; the block starts at 0:30.

| Listen for | Bars | At | How it is written |
|---|---|---|---|
| **Voices** | | | |
| a woman asks whether you remember your dreams, and one word of it echoes away | 17, 45, 53 | 0:30, 1:22, 1:37 | a recording, and `throws` (REQ-MIX-07) |
| her longer question, over the breakdown | 33 | 1:00 | the same |
| the question's last word, chopped shorter and shorter, then climbing an octave | 25-32 | 0:45 | `start`, and its `seconds` and `rate` turning (REQ-BEN-24) |
| a robot sings the question, and answers itself | 37-44 | 1:07 | mph's own vocoder: two phrases, in turn (REQ-BEN-19, REQ-TRK-08) |
| a low "hey" just before a bar turns | 34-52 | 1:03 | a recording |
| **Tunes on one recorded note** | | | |
| the thumb piano, which wanders from left to right in the drop | 9-24, 37-60 | 0:15, 1:07 | `root` and `cents` (REQ-BEN-25), and its pan turning |
| a choir of minor chords that glide | 33-36 | 1:00 | the same, looped, with a chord on every note (REQ-BEN-18) |
| **The 303** | | | |
| it wakes up: the filter opens | 17-24 | 0:30 | `[knobs.acid.acid]` in the brief (REQ-ASM-13) |
| the filter climbs, the wave turns square, and overdrive comes in | 25-32 | 0:45 | `[knobs.climb.acid]` |
| the filter closes while its echo takes over | 33-36 | 1:00 | `[knobs.air.acid]` |
| every knob at once, and its last notes thrown into the echo every four bars | 37-44 | 1:07 | `[knobs.drop.acid]` |
| square and saw by turns, into the drive, then the phaser | 45-52 | 1:22 | `[knobs.twist.acid]` |
| **Effects** | | | |
| echoes that pile up, then bend up into the drop | 29-36 | 0:52 | `feedback` and `beats` turning (REQ-MIX-06) |
| what is thrown in bends down, then up | 40, 44 | 1:14, 1:22 | the same |
| a hall whose tail grows from 2 to 7 seconds | 25-32 | 0:45 | `decay_s` turning |
| the phaser, slow, over the choir and the bell, then the break and the 303 | 33-36, 45-52 | 1:00, 1:22 | a `phaser` send (REQ-MIX-06) |
| the chopped word and the heys, rough at the edges | 25-52 | 0:45 | a `drive` send |
| the low end lifted out, and dropped back in | 29-37 | 0:52 | the master's high-pass turning (REQ-MIX-03) |
| **Drums** | | | |
| a live drum kit, chopped, with one slice played twice | 45-52 | 1:22 | a recording's `slices` (BM-DRUM-09) |
| triplets, on a bell pattern from West Africa | 33-36 | 1:00 | a voice on a grid of its own (REQ-BEN-13) |
| a tom every three sixteenths, across the bar | 25-32 | 0:45 | `pulse` |
| a snare roll that grows | 32 | 0:58 | `ramp` |
| the closed hat cutting off the open one | 45-52 | 1:22 | `chokes` |
| shaker, conga, hats and tom played, not programmed | all through | | chances (REQ-BEN-20, REQ-ASM-10) |
| **Under it all** | | | |
| the kick ducking the 303 by 24 dB | 17-32, 37-52 | 0:30 | `[sidechain]` (REQ-BEN-12) |
| the master, as loud as it goes without flattening | all through | | REQ-MST-06, REQ-MST-08 |

What isn't in it, and why:

| Left out | Why |
|---|---|
| whole bars of a song (`clips`, REQ-TRK-02) | they need somebody's record, and everything here is free to publish |
| remix 1's horn, organ, stabs, strings and 909 | nothing in it comes from remix 1: Dean heard the free remix in the first example |
| Renoise and Surge XT | only SuperCollider plays turning knobs, a tune on a recording, the phaser and the drive so far |
| djembe and dunun, and the uneven feel of jembe drumming | they are in the north star's [BM-AFRO-02](../north-star/BM-AFRO-02.toml) |
| a heavy swing | these patterns play nearly straight (0.514); [BM-DRUM-02](../drum-patterns/BM-DRUM-02.toml) shuffles |

## What is in it

| Role | Notes from | Sound from |
|---|---|---|
| kick | BM-DRUM-04, an electro beat | BM-DRUM-01's synth kit |
| snare | BM-DRUM-03 | the same take's synth kit |
| closed hat | BM-DRUM-04, then BM-DRUM-12 | BM-DRUM-04 |
| open hat | BM-DRUM-12 | BM-DRUM-02's synth kit |
| shaker, conga, clave | BM-DRUM-08, and BM-AFRO-01's shaker in the breakdown | BM-DRUM-08's synth kit |
| bell | BM-AFRO-01 | the same project's fresh take |
| tom | BM-DRUM-07 | the same take's synth kit |
| break | BM-DRUM-09 | a recording |
| 303 | BM-BASS-01, in the rhythm of BM-DRUM-08's clave | BM-BASS-01, turned by the brief |
| spoken line, chopped word, hey, thumb piano, choir | new | recordings |
| robot, snare roll | new | mph's own synths |

The 303's line is new. It plays the notes of BM-BASS-01 in their order, each
with its accent, where the clave would play if it came in an eighth note
later, which keeps it out of the kick's way; every fourth bar turns the
rhythm again (REQ-ASM-12). The thumb piano answers in the sixteenths the two
leave free.

What is new here was made for this track by an agent at level 3, as parts
([patterns](../../../parts/pattern), [sounds](../../../parts/sound) and the
mix, [electro/twisted-echoes](../../../parts/mix/electro/twisted-echoes.toml)),
so the next brief can use any of it with no model.

### The recordings

All are CC0, which lets anyone use them and asks for no credit. Here it is
all the same:

| Sound | On Freesound |
|---|---|
| the spoken questions, and the chopped word | "Dream Female Spoken Word" by Sample_Me ([610528](https://freesound.org/s/610528/), [610527](https://freesound.org/s/610527/)) |
| the hey | "HEY VERY LOW 4" by metrostock99 ([345083](https://freesound.org/s/345083/)) |
| the thumb piano | "Sansula" by cabled_mess ([380731](https://freesound.org/s/380731/)) |
| the choir's note | "Female vocal D#" by bevibeldesign ([315849](https://freesound.org/s/315849/)) |
| the drum break | "Tama_2_breaks" by Snapper4298 ([200422](https://freesound.org/s/200422/)), the uploader's own kit and playing |

Sample_Me asks that the spoken samples aren't passed on as they are. The repo
holds no recording, only each one's hash and number, and `mph projects fill`
fetches it from Freesound. The seven "CC0" drum breaks tried first turned out
to be cut from famous records, so this one is a drummer's own.

## How to hear it

```sh
uv run mph projects fill acid-clave --yes   # once: its recordings, from Freesound
uv run mph bench render BM-ACL-01 --variant supercollider
uv run mph app                              # listen, and rate it
```

The first command needs Freesound's keys
([grade 4 of the tutorials](../../../docs/tutorials/level-1/grade-04-your-sounds.md)
sets them up). Without the recordings the track still renders and passes its
checks: mph's own synths shout for the voices, and play the thumb piano, the
choir and the break.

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

In SuperCollider, in a cloud copy (2026-12-22), both pass every check:

| | BM-ACL-01 | BM-ACL-05 |
|---|---|---|
| hits, all on time | 1,413 | 2,320 |
| the 303 under the kick | 24 dB down in 3 ms | the same |
| the whole mix 100 to 200 ms after the kick | -3.2 dB | -3.0 dB |
| the 303's overdrive, energy between its harmonics | -63.1 dB | the same |
| loudness as delivered | -16.7 LUFS (a block isn't mastered) | -10.2 LUFS |
| true peaks as delivered | -1.0 dBTP | -0.3 dBTP |

That copy plays Freesound's previews. On Dean's Mac, with the original
recordings, both pass too (the same day), and a data folder with nothing in
it fetched the six recordings and rendered the block bit for bit the same.
The whole track is delivered at -11.4 LUFS there: one closed hat in bar 46
has a true peak 1.4 dB over any other, and mph turns the whole file down for
it ([#105](https://github.com/dnk8n/music-production-harness/issues/105)).

The take it is closest to is BM-DRUM-04, which plays 3 of its 18 parts: the
kick, the snare and the closed hat.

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
  this repo" and get "more twisty with the effects and acid knobs". This
  version is the answer.
- The robot is one to judge first. Dean took mph's synthesised voices out of
  the free remix until they convince (2026-11-29); this one is meant to sound
  like a machine.

Dean hasn't rated this version yet. Slice 3 is right when the block earns 3
stars or more from Dean (REQ-ASM-08).
