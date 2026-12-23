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
