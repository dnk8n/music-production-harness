# Acid clave

A track mph made from a brief: an electro beat with a broken kick, Afro
house hand percussion and a 303 that plays in the clave's rhythm, at 128 BPM
(#79, slice 3). [brief.toml](brief.toml) says which styles, which sections
and how far the 303's filter opens in each. `mph assemble` chose the rest
from [parts](../../../parts/README.md), nearly all of them from takes Dean
passed, fitted them to each other and wrote the scores, with no AI model.
How it chooses and fits is in
[spec/components/briefs.md](../../../spec/components/briefs.md) (REQ-ASM-01
to REQ-ASM-12).

| Benchmark | What it is |
|---|---|
| BM-ACL-01 | bars 17-48, from where the 303 comes in to twelve bars into the drop: the 32-bar block to get right first (REQ-ASM-08) |
| BM-ACL-05 | the whole track: 60 bars, 1:52 |

## What is in it

| Role | Notes from | Sound from |
|---|---|---|
| kick | BM-DRUM-04, an electro beat | BM-DRUM-01's synth kit |
| snare | BM-DRUM-03 | the same take's synth kit |
| closed hat | BM-DRUM-04 | the same take |
| shaker, conga, clave | BM-DRUM-08 | the same take's synth kit |
| 303 | BM-BASS-01, in the rhythm of BM-DRUM-08's clave | BM-BASS-01 |

The 303's line is new. It plays the notes of BM-BASS-01 in their order, each
with its accent, where the clave would play if it came in an eighth note
later, which keeps it out of the kick's way; every fourth bar turns the
rhythm again (REQ-ASM-12). The shaker, the conga and the closed hat play
with the feel of BM-DRUM-12, so no two bars are quite alike.

The mix is the one part made for this track, by an agent at level 3:
[mix/electro/room-and-echo](../../../parts/mix/electro/room-and-echo.toml),
hand drums left and right in a short room, a ping-pong echo on the 303, and
the 24 dB duck Dean chose for production. It is a part like any other now,
for the next brief to use.

[assembled.toml](assembled.toml) records every part by its hash, and this
says why each was picked, what else might have been, and which take the track
is closest to:

```sh
uv run mph assemble acid-clave --explain
```

## How to hear it

Every sound is synthesised, so a fresh clone renders it with no samples and
no config:

```sh
uv run mph bench render BM-ACL-01 --variant supercollider
uv run mph app                            # listen, and rate it
```

For another one, change the brief (another `seed`, a pinned part, a knob)
and run `uv run mph assemble acid-clave`. Level 1's
[grade 7](../../../docs/tutorials/level-1/grade-07-briefs-and-parts.md) goes
through it step by step.

## What was measured

In SuperCollider, in a cloud copy (2026-12-22), both pass every check:

| | BM-ACL-01 | BM-ACL-05 |
|---|---|---|
| hits, all on time | 1,253 | 2,122 |
| the 303 under the kick | 24 dB down in 3 ms | the same |
| the whole mix 100 to 200 ms after the kick | -2.8 dB | -2.8 dB |
| loudness as delivered | -17.0 LUFS (a block isn't mastered) | -11.6 LUFS |
| true peaks as delivered | -1.0 dBTP | -0.3 dBTP |

It shares no part with remix 1, in either of its versions. Bar by bar, what
the two have in common is a hit on 2 and 4 (a snare here, a clap there) and
some bars of plain eighth notes (closed hats here, the ride there). The take
it is closest to is BM-DRUM-04, which plays 3 of its 7 parts: the kick, the
snare and the closed hat.

## What Dean thought

Dean hasn't rated it yet. Slice 3 is right when the block earns 3 stars or
more from Dean (REQ-ASM-08).

It takes the place of the first track made from a brief, Detroit Jersey
groove, whose block Dean heard on 2026-12-22: "The mp3 sample sounds too
similar to the free remix, use parts completely differently for a new
example". Its bass line and sound, its mix and four of its other six
patterns were the remix's. Since then a bass line plays in a rhythm of its
own, and mph says when a track is mostly one take's (REQ-ASM-12).
