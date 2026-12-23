# ADR-0003: Produce at 96 kHz float, deliver once to 48 kHz / 24-bit

**Status:** accepted (settled by BM-MST-03, 2026-12-23)
**Date:** 2026-11-08

## Context
Dean: no pointless conversions, higher quality during production, and
48 kHz / 24-bit as the highest output needed. The library is mostly
44.1 kHz / 16-bit.

## Decision
- Synthesis and stems: 32-bit float at 96 kHz (configurable).
- Samples are never converted on disk. Renoise resamples them on playback
  with its sinc interpolation, which is one conversion per sample, unavoidable.
- Renoise renders the master at 96 kHz / 32-bit float.
- Delivery does exactly one SRC (libsoxr, very high quality, linear phase)
  and one TPDF dither to 48 kHz / 24-bit.

## Alternatives considered
- *Renoise renders 48 kHz / 24-bit directly:* one fewer tool, but we can't
  control its SRC/dither quality, and true peak must be measured after SRC anyway.
- *Run everything at 48 kHz:* simplest, but synth aliasing rises and there's
  no headroom for pitch-shifting.

## Evidence
BM-MST-03 rendered one Renoise song, BM-MST-01's club master, both ways on
Dean's Mac (`scripts/delivery_paths.py`, 2026-12-23):

| | through mph | straight from Renoise |
|---|---|---|
| integrated loudness | -8.19 LUFS | -8.18 LUFS |
| loudest three seconds | -6.77 LUFS | -6.77 LUFS |
| true peak | -0.30 dBTP | +0.37 dBTP |
| each octave from 31 Hz to 8 kHz | | the same to 0.02 dB |
| the octave at 16 kHz | | 0.29 dB lower |

One taken from the other leaves -28 dB: next to nothing in the bass and more
with every octave, up to -10 dB in the top one, since filters and a limiter
that run at 48 kHz don't move quite as they do at 96. Two renders of the
same song leave -151 dB. So the two files differ, and two numbers favour the way
through mph, neither of them likely to be heard. Its true peaks are 0.7 dB lower
(0.2 dB on the same master with 3 dB less boost), as a limiter at 96 kHz sees more of
what lies between the samples of the finished file. And Renoise's own 24 bits
come out 15 steps away from its float render at the same rate (-115 dBFS), where two
float renders differ by a hundredth of one and mph's dither adds half.

What settles it is the rest of the way out:

- mph's own part in a Renoise master needs the master in float: the low end in
  mono (REQ-MST-09), the middle of the wave back on zero (REQ-MST-01) and the
  turn-down to the true-peak limit (REQ-MST-05). On a 24-bit file from Renoise it
  would round everything twice.
- A Renoise take and a SuperCollider take leave by the same step, so an A/B
  between them compares the engines and not two converters.
- A whole track renders in float at 48 kHz already (REQ-TRK-06), in half the
  time, and only the dither is left to do. That a 48 kHz render measures like a
  96 kHz one, but for those true peaks, is this comparison's other finding.

The blind listen stays open: `--pair FOLDER` writes both files at one loudness, in
an order drawn by chance, and a preference of Dean's would reopen this.

## Consequences
More CPU and disk during production (fine on the M1 Pro for 13-minute
tracks).

The delivery step is `mph.deliver`: the `soxr` Python binding of libsoxr
(LGPL, already installed with librosa) at its VHQ setting, then seeded TPDF
dither in numpy, written by soundfile. Step 3 benchmarks are the first users.
SuperCollider plays catalogue samples at their native rate (`BufRateScale`),
which, like Renoise, is one unavoidable resampling on playback, never on disk.
