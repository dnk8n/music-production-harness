# Mastering and delivery

**Status:** draft (REQ-MST-01's Maximizer and REQ-MST-04 to REQ-MST-07 built; REQ-MST-02
and REQ-MST-03 in step 4)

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
sounds as it does in the master. SuperCollider takes leave it out. A loud
master shouldn't ask the Maximizer for all of its loudness: the mix and the
strip's EQ clean the low end first, and a gentle bus compressor or clipper
before the Maximizer is to come (issue #91).
- **Why:** Dean wants Renoise as the last creative tool, and an external
  stage only when it earns its place. Every mastering source checked for
  REQ-MST-06 says to share the work before the limiter, and none gives a
  number for it (docs/research/club-mastering.md, 2026-12-12). Dean asked for the free remix to be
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
table: the integrated loudness (LUFS) the take is mastered to. It may set
`true_peak` too: the most its true peaks may reach as delivered (dBTP, from
-6 to 0; -1 if it sets none). A Renoise take of it passes only if its
integrated loudness as delivered is within 0.5 LU of that, after the
delivery's trim, if any, that keeps true peaks at or under that limit. The
trim is measured at the rate the file is delivered at, 4x oversampled,
since changing the rate can move true peaks. The check's note says which
way to move the boost, by about how much, and when the trim asks for a
lower ceiling. An excerpt doesn't check loudness: a few bars of a track
aren't the track.
- **Why:** Dean chose -14 LUFS with true peaks under -1 dB for the free
  remix, for streaming (2026-12-12): streaming services play louder masters
  turned down to about -14 LUFS anyway, so a louder master would only lose
  its punch. The config's -8 LUFS default is a club level, which Dean didn't
  pick for this track. The trim moved to the delivery rate with the club
  master's -0.3 dBTP limit (REQ-MST-06), which leaves too little room for
  a rate change to move peaks unseen (2026-12-12).
- **Verify:** test

### REQ-MST-06: A club master beside the streaming one
A track that will be played out has two masters, made from the same score:
- the **streaming master**, the score's own `[master]`: -14 LUFS, true
  peaks at or under -1 dBTP;
- the **club master**, a variant with `engine = "renoise"` whose `master`
  table replaces the Maximizer, the loudness and the true-peak limit, like
  `master = { maximizer = { boost = 11, ceiling = -1.2 }, loudness = -8,
  true_peak = -0.3 }`: -8 LUFS, true peaks at or under -0.3 dBTP.

The club master plays every part as written, through the score's own master
strip; it needs the score's `[master]` to have a Maximizer to replace. Both
are delivered as REQ-AUD-03 says (48 kHz / 24-bit AIFF) and checked on
their own (REQ-MST-05). Each is a render of its own, so a voice that plays
by chance plays a little differently in each, and REQ-RET-08 keeps both
files. The config's `[master]` holds the two masters' targets.
- **Why:** Dean asked for club mastering claims to be checked and applied
  (2026-12-12); docs/research/club-mastering.md has each claim, its
  verdict and its sources. DJs' players don't even out loudness, so a club
  master has to arrive at its own: dance releases measure about -8.3 LUFS
  on average (iZotope, 2024 charts), and club guides say -6 to -9.
  Streaming services turn louder masters down to about -14 LUFS, and
  Spotify asks a master louder than that for true peaks under -2 dBTP, so
  one loud master would lose its punch there for nothing. Club files go
  out lossless, with no codec to overshoot, so their true peaks may come
  within a fraction of a dB of full scale; -0.3 dBTP is the middle of the
  -0.5 to -0.1 dBTP that mastering engineers use.
- **Verify:** test

### REQ-MST-07: A master's shape in its report
Every take's report gives, beside its integrated loudness and true peak,
the loudness of its loudest three seconds (short-term, EBU Tech 3341) and
its loudness range (LRA, EBU Tech 3342). A club master's range, held
against its streaming master's, shows whether the Maximizer is pressing
the breakdowns and the drops together, and its loudest three seconds much
past -6 LUFS is where a master starts to clip. Both are for Dean's ear to
judge, not checks that fail.
- **Why:** the sources agree on keeping the contrast between a track's
  quiet and loud sections, and its transients, as a master gets louder, and
  give no line to fail on. Mastering The Mix puts a loud master's loudest
  section at about -6 LUFS short-term, and a dynamic one at -9 to -11;
  iZotope measured chart masters' loudest three seconds at 2 to 4 LU over
  their integrated loudness (docs/research/club-mastering.md).
- **Verify:** test

### REQ-MST-04: Licence marker
Every delivered file's report carries `licence:clear` if every ingredient
asset has a publishable licence, and `licence:private` otherwise.
- **Why:** private use is fine, but Dean wants to know which tracks *could*
  be published.
- **Verify:** test
