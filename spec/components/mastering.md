# Mastering and delivery

**Status:** draft (REQ-MST-01's Maximizer, REQ-MST-04 and REQ-MST-05 built; the rest in
step 4)

### REQ-MST-01: Mastering in Renoise first
The master chain (EQ, bus compression, limiter) lives on Renoise's master
track, so it can be tweaked live. An external stage is added only if
BM-MST-01 can't be met in Renoise. The limiter is Renoise's Maximizer, last
on the master track after the master strip, when the score's `[master]`
table sets `maximizer = { boost = dB, ceiling = dB }`: the boost from 0 to
18 dB, the ceiling from -6 to 0 dB, its threshold and releases left at
Renoise's defaults. The boost is set from measurement: render, read the
integrated loudness, move the boost by about the difference, render again
(REQ-MST-05's check says by how much). The ceiling sits about a dB under
the true-peak limit (-2 dB for -1 dBTP), since the Maximizer holds sample
peaks, not true peaks. Stems are rendered without it, as without the
master strip (REQ-REN-03). An excerpt keeps its track's Maximizer, so it
sounds as it does in the master. SuperCollider takes leave it out.
- **Why:** Dean wants Renoise as the last creative tool, and an external
  stage only when it earns its place. Dean asked for the free remix to be
  finished with "some final mastering", ready to post (2026-12-12). Renoise
  3.5.4's Maximizer shows Boost 0 to 18 dB and Ceiling -6 to +3 dB, as
  renoise-check read it on Dean's Mac (2026-12-12); a ceiling over 0 dB
  would clip. At ceiling -1.5 dB the free remix's true peaks reached
  -0.66 dBTP, 0.84 dB over it, and the delivery had to turn it down
  (2026-12-12).
- **Verify:** test (the tool sets the Maximizer as the score says; renoise-check
  in real Renoise)

### REQ-MST-02: Delivery step
`mph deliver` takes the 32-bit float master, applies REQ-AUD-03 (one SRC,
one TPDF dither), writes AIFF with metadata (title, artist, BPM, key), and
then measures it.
- **Why:** one well-tested place for the format change.
- **Verify:** test

### REQ-MST-03: Loudness and peak QA
Delivery measures integrated loudness (ITU-R BS.1770-4 / EBU R128), LRA,
true peak (4x oversampled), clipping, DC offset and low-end correlation.
It fails if outside config targets.
- **Why:** the numbers mastering engineers check, applied every time.
- **Verify:** test

### REQ-MST-05: A mastered track's loudness
A score whose master has a Maximizer may set `loudness` in its `[master]`
table: the integrated loudness (LUFS) the take is mastered to. A Renoise take
of it passes only if its integrated loudness as delivered is within 0.5 LU of
that, after the delivery's trim, if any, that keeps true peaks at or under
-1 dBTP. The check's note says which way to move the boost, by about how
much, and when the trim asks for a lower ceiling. An excerpt doesn't check
loudness: a few bars of a track aren't the track.
- **Why:** Dean chose -14 LUFS with true peaks under -1 dB for the free
  remix, for streaming (2026-12-12): streaming services play louder masters
  turned down to about -14 LUFS anyway, so a louder master would only lose
  its punch. The config's -8 LUFS default is a club level, which Dean didn't
  pick for this track.
- **Verify:** test

### REQ-MST-04: Licence marker
Every delivered file's report carries `licence:clear` if every ingredient
asset has a publishable licence, and `licence:private` otherwise.
- **Why:** private use is fine, but Dean wants to know which tracks *could*
  be published.
- **Verify:** test
