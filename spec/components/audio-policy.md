# Audio policy

**Status:** accepted (rules), enforcement lands with step 3

Dean's rule: no pointless conversions and no empty bytes. Production runs
at higher quality, and delivery is 48 kHz / 24-bit, the highest the final
output needs (ADR-0003).

### REQ-AUD-01: Sources are never format-converted on disk
No resampled or re-encoded copies of source audio get made just to
normalise format. A 44.1 kHz / 16-bit sample or vocal enters the project
exactly as stored.
- **Why:** every conversion costs quality and disk, and the engine resamples
  on playback anyway.
- **Verify:** test

### REQ-AUD-02: Intermediates are 32-bit float at the production rate
Synth stems, processed derivatives and the Renoise master render are 32-bit
float WAV at `audio.production_sample_rate` (default 96 kHz), or at a
track's own rate (REQ-TRK-06). Derivatives of a sample (trims, chops,
separated stems) keep the sample's native rate.
- **Why:** float has headroom (no clipping between stages) and needs no
  dither. A higher rate pushes synth aliasing out of the audible band.
- **Verify:** measure

### REQ-AUD-03: One SRC and one dither, at delivery only
The delivery step converts the master to `delivery_sample_rate` with
libsoxr at very high quality (linear phase), then applies TPDF dither once
while reducing to `delivery_bit_depth`. No other stage changes bit depth or
rate on purpose.
- **Why:** truncating or dithering more than once accumulates noise, and SRC
  belongs where its filter can be verified once.
- **Verify:** measure

### REQ-AUD-04: Synths oversample where aliasing matters
Non-linear synthesis (the 303 filter, distortion, waveshaping) runs
oversampled or uses band-limited oscillators, whatever the production rate.
- **Why:** aliasing from non-linear stages is audible as harsh inharmonic
  tones, and it's the main quality gap between cheap and pro synth renders.
- **Verify:** measure

### REQ-AUD-05: Repeatable renders, unless a voice plays by chance
Rendering the same score, config and sources twice gives bit-identical
stems from SuperCollider NRT. For Renoise renders, the null test of two
renders is below -120 dBFS. A mastered take's two renders for it leave the
Maximizer off (REQ-MST-01), so the test holds the mix before the limiter,
and its note says so; a SuperCollider take mastered by mph's limiter
(REQ-MST-08) compares its master from before the limiter, and says so too. A
score's own chance (REQ-BEN-20) and its humanised velocities are drawn from its
seed, so they repeat too.

A synth's noise repeats wherever it plays: each hit and each note seeds a random
generator that no other sound uses until it has died away. Rain has another seed at
every stroke (REQ-BEN-30), by how many of its voice's came before it, so it repeats from
render to render and not within one.

A voice whose sound plays by chance that can't be seeded (a plug-in that
seeds its randomness from the clock, say, REQ-REN-15) may still be used when it is the
better sound, and nothing is steadied to pass this check: the comparison
leaves that voice out (muted in both renders), its entry in the report's kit
says `chance`, and the check names it. A render with such a voice keeps its
fresh audio (REQ-RET-08).
- **Why:** repeatable renders make the system debuggable and an A/B
  meaningful: a difference between two versions is the change, not chance.
  But repeatability is welcome only as long as it costs no options (Dean,
  2026-12-12, ADR-0016): Surge XT seeds its chance from the clock, so a
  patch with any in it never renders a note the same way twice, and the
  rest of the take can still be held to the null test. A limiter working
  hard turns differences far under the test's limit into larger ones: with
  the same parts, the free remix's whole track nulled at -130.5 dBFS
  through the streaming master's Maximizer (boost 5.2 dB), with 906,406
  samples differing, and at -60.4 dBFS through the club master's (boost
  12 dB), with 1,196,495 (Dean's Mac, 2026-12-12). What the test is for,
  that a difference between two versions is the change, is the mix's to
  keep; Renoise's Maximizer is the same device in every take. Two synths on
  one random generator each get every other number, so neither sounds as it
  does alone: drum hits shared 64 between them, and in Acid clave, whose 38
  voices start 64 sounds in about a second, shaker hits drew from the ride's
  and the rain's before those had died away. They no longer matched their
  template: one was 0.78 of its level off (2026-12-23).
- **Verify:** measure (and a test that a mastered take's null renders leave
  the Maximizer off, and one that no hit shares a generator with a sound that
  still rings)

### REQ-AUD-06: No empty bytes
Deliverables carry no padding beyond the spec. A render starts at the first
musical event (no more than 10 ms lead-in), ends after the declared tail, and
is never zero-padded to a fixed length.
- **Why:** silent padding wastes space and breaks DJ cueing.
- **Verify:** measure
