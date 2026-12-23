# Delivery and professional QA

BM-MST-01: two minutes of music at 128 BPM, made to test the last step of a
track rather than to be one. A swung drum pattern, an acid line, two pads on
either side and a spoken question build, break and drop, and are mastered as a
real track is. Its description and measurements are in
[spec/components/benchmarks.md](../../../spec/components/benchmarks.md#bm-mst-01-mastered-delivery),
and the rules it checks in
[mastering.md](../../../spec/components/mastering.md).

| Take | What it is |
|---|---|
| `supercollider` | the club master, by mph's own stages: a mono low end, warmth, glue, a clipper and the limiter (REQ-MST-08 to REQ-MST-10) |
| `renoise` | the club master, by Renoise's own Bus Compressor and Maximizer (REQ-MST-01) |
| `streaming` | the streaming master, in Renoise: -14 LUFS, for services that turn a louder one down |

```sh
uv run mph projects fill delivery-and-professional-qa --yes   # once: its spoken line, from Freesound
uv run mph bench render BM-MST-01                             # each master, to listen to
uv run mph deliver BM-MST-01 --variant supercollider          # the finished file, every check run
```

The spoken line is "Dream Female Spoken Word" by Sample_Me
([610528](https://freesound.org/s/610528/), CC0). Without it, one of mph's synths plays
its part.

## What to listen for

- The kick in the last bars against the kick in the first: a master that is
  pressed too hard loses its snap by the drop.
- The voice in the drop against the voice in the break: the pads are at the sides
  so that the middle is the voice's.
- The bass on one speaker alone: everything under 120 Hz is the same on both.

## What was measured

On Dean's Mac, with drums mph picked from Dean's library (2026-12-23):

| Take | as delivered | true peak | loudest 3 s | range | held off its loudest part |
|---|---|---|---|---|---|
| `supercollider` | -8.0 LUFS | -0.3 dBTP | -6.9 LUFS | 1.5 LU | 1.6 dB |
| `renoise` | -8.3 LUFS | -0.4 dBTP | -6.9 LUFS | 2.7 LU | 3.4 dB |
| `streaming` | -14.0 LUFS | -1.1 dBTP | -12.6 LUFS | 2.4 LU | next to nothing |

Every check passes in each. Two renders of one Renoise song, before its Maximizer, leave
-136 dBFS or less when one is taken from the other, and the SuperCollider take is the
same bit for bit (BM-MST-02).

**The Renoise masters' settings** came from one run of `scripts/renoise_master.py`. A
compressor at -16 dB takes about 2 dB off the loudest part. After it, and without it,
the Maximizer gave, with its ceiling at -1.5 dB:

| boost | compressed: loudness | range | true peak | not compressed: loudness | range | true peak |
|---|---|---|---|---|---|---|
| 0 dB | -17.8 LUFS | 1.7 LU | -5.1 dBTP | -15.9 LUFS | 2.5 LU | -2.2 dBTP |
| 6 dB | -12.2 LUFS | 1.8 LU | -1.4 dBTP | -11.2 LUFS | 2.3 LU | -1.3 dBTP |
| 12 dB | -9.0 LUFS | 2.7 LU | -1.1 dBTP | -8.6 LUFS | 3.3 LU | -1.0 dBTP |
| 18 dB | -7.4 LUFS | 2.9 LU | -0.8 dBTP | -7.3 LUFS | 2.9 LU | -0.7 dBTP |

From 12 dB on, a dB more boost adds about a quarter of a LU, so the club master stops there,
its ceiling raised to where the true peaks just fit. The streaming master isn't pushed,
so it has no compressor.

**What it found in mph.** A hard-limited kick left mph's own limiter with the middle of
its wave off zero, at -62 dBFS, and Renoise's Maximizer at -52; mph centres both
now (REQ-MST-01, REQ-MST-08). Renoise shows a compressor's ratio as "2.000 :1", which the
bridge couldn't read. The Maximizer's ceiling only turns the master down, and mph had
counted it as limiting. And a variant's master took the score's compressor without
being asked to.

**Two ways out of Renoise** (BM-MST-03, `scripts/delivery_paths.py`): through mph and
straight from Renoise the club master comes to the same loudness, and to the same tone up
to 11 kHz, with true peaks 0.7 dB lower through mph. That settled
[ADR-0003](../../../spec/decisions/ADR-0003-sample-rate-and-dither.md): tracks leave
through mph. `--pair FOLDER` writes both for a blind listen.

## What Dean thought

Nothing yet: Dean hasn't heard it.
