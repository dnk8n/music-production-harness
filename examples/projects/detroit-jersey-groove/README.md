# Detroit Jersey groove

The first track mph made from a brief: Detroit techno with a splash of
Jersey garage, at 122 BPM (#79, slice 3). [brief.toml](brief.toml) is a
dozen lines, and all that was written by hand but this page. `mph assemble`
chose the rest from [parts](../../../parts/README.md) of the takes Dean
passed, fitted them to each other and wrote the scores, with no AI model.
How it chooses and fits is in
[spec/components/briefs.md](../../../spec/components/briefs.md) (REQ-ASM-01
to REQ-ASM-11).

| Benchmark | What it is |
|---|---|
| BM-DJG-01 | the groove, bars 9-40: the 32-bar block to get right first (REQ-ASM-08) |
| BM-DJG-05 | the whole track: 48 bars, 1:34 |

## What is in it

| Role | Notes from | Sound from |
|---|---|---|
| kick | BM-LTDJ-05 | the synth kit |
| clap | BM-DRUM-01 | the synth kit |
| closed hat | BM-DRUM-12's tight take | the synth kit |
| open hat | BM-DRUM-02 | the synth kit |
| rim | BM-DRUM-12 | the synth kit |
| shaker | BM-LTDJ-05 | the synth kit |
| bass | BM-LTDJ-05 | BM-LTDJ-05's own synth |

BM-LTDJ-05 is [Dean's remix 1](../love-train-remix-1-detroit-x-jersey/README.md),
and the mix is its too: the strips, the dub echo, the hall and the kick's
24 dB duck. The closed hat and the shaker play with the feel of BM-DRUM-12,
so no two bars are quite alike. [assembled.toml](assembled.toml) records
every part by its hash, and this says why each was picked and what else
might have been:

```sh
uv run mph assemble detroit-jersey-groove --explain
```

## How to hear it

Every sound is synthesised, so a fresh clone renders it with no samples and
no config:

```sh
uv run mph bench render BM-DJG-01 --variant supercollider
uv run mph bench serve                    # listen, and rate it
```

For another one, change the brief (another `seed`, a pinned part, a knob)
and run `uv run mph assemble detroit-jersey-groove`. Level 1's
[grade 7](../../../docs/tutorials/level-1/grade-07-briefs-and-parts.md) goes
through it step by step.

## What was measured

In SuperCollider, in a cloud copy (2026-12-22), both pass every check:

| | BM-DJG-01 | BM-DJG-05 |
|---|---|---|
| hits, all on time | 1,891 | 2,270 |
| the bass under the kick | 24 dB down in 3 ms | the same |
| the whole mix 100 to 200 ms after the kick | -2.2 dB | -2.2 dB |
| loudness as delivered | -16.5 LUFS (a block isn't mastered) | -10.9 LUFS |
| true peaks as delivered | -1.0 dBTP | -0.3 dBTP |

The track's master stopped at 10 dB of boost, where more would only squash
it (REQ-MST-08); the free remix's club master is as loud, -10.8 LUFS. Each
voice sits within 2 dB of the same one in the free remix's first block
(BM-LTFS-01), but for the open hat, 3 dB louder here, and the rim, 4 dB
quieter: the first things to turn, if they stand out or go missing.

## What Dean thought

Dean hasn't heard it yet. Slice 3 is right when the block earns 3 stars or
more from Dean (REQ-ASM-08).
