# Mastering and delivery

**Status:** draft (REQ-MST-01's Maximizer and REQ-MST-04 to REQ-MST-08 built; REQ-MST-02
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
master strip (REQ-REN-03), and so are the null test's two renders, which
keep the strip (REQ-AUD-05). An excerpt keeps its track's Maximizer, so it
sounds as it does in the master. A SuperCollider take has no Maximizer:
mph's own limiter masters it instead (REQ-MST-08). A loud master shouldn't ask the Maximizer for all of its loudness: the mix and the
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
-6 to 0; -1 if it sets none). A Renoise take of it, and a SuperCollider take
mastered by mph's limiter (REQ-MST-08), passes only if its
integrated loudness as delivered is within 0.5 LU of that, after the
delivery's trim, if any, that keeps true peaks at or under that limit; a
master that may settle passes under it too (REQ-MST-08). The loudness and
the trim are measured at the rate the file is delivered at, peaks 4x
oversampled, and so are every report's levels: changing the rate takes out
what only a higher one holds, and can move true peaks. The check's note says which
way to move the boost, by about how much, and when the trim asks for a
lower ceiling. An excerpt doesn't check loudness: a few bars of a track
aren't the track.
- **Why:** a master is made to a loudness, and the boost that reaches it is
  found by measuring, so the check says how far off a take is and which way
  to go. Dean first chose -14 LUFS with true peaks under -1 dB for the free
  remix, for streaming (2026-12-12): streaming services play louder masters
  turned down to about -14 LUFS anyway, so a louder master would only lose
  its punch. Dean then made the club master a track's main master
  (REQ-MST-06), and once Dean had heard both, the free remix's too
  (2026-12-13). The trim moved to the delivery rate with the club master's
  -0.3 dBTP limit, which leaves too little room for a rate change to move
  peaks unseen (2026-12-12). The loudness followed with the first track to
  be mastered at 96 kHz, a trial of the first one made from a brief: the hiss
  of its hats went on above 24 kHz, where nobody hears it but a meter counts
  it, so its master read 0.38 LU louder than the file it became (2026-12-22).
- **Verify:** test

### REQ-MST-06: A track is mastered for the club
A track's main master is its club master, made for a competent DJ who plays
it out on club gear: players like Pioneer DJ's CDJ-2000 and later ones, into
an analogue mixer like Allen & Heath's Xone:92. It is the score's own
`[master]`, at the config's club targets: `loudness = -8` and no louder,
`true_peak = -0.3` (dBTP). It reaches that loudness without pressing the
track's dynamics together: when its loudest three seconds go much past
-6 LUFS short-term at -8 (REQ-MST-07), or the Maximizer's true peaks
overshoot its ceiling by more than the dB REQ-MST-01 allows on the way, it
settles at `loudness = -9` instead, with the ceiling lowered to hold its
true peaks, and a DJ's trim makes up the dB. If the Maximizer saturates
before that, so that a dB more boost adds a third of a LU or less and
only true peaks, the master stays at the boost where it began to, its
ceiling lowered to hold its true peaks, and takes the loudness it reaches
there; more loudness needs a compressor or clipper before the Maximizer
(issue #91). It is delivered as REQ-AUD-03 says, 48 kHz / 24-bit
AIFF, which every CDJ from the 2000 on plays as it comes.

A streaming master is optional, for a track that goes to streaming
services: a variant with `engine = "renoise"` whose `master` table replaces
the Maximizer, the loudness and the true-peak limit, like `master = {
maximizer = { boost = 5, ceiling = -2 }, loudness = -14, true_peak = -1 }`.
A variant's master needs the score's `[master]` to have a Maximizer to
replace, and it plays the score's own parts, with their chances, through
the score's own master strip. Each master is checked on its own
(REQ-MST-05) and is a render of its own, so a voice that plays by chance
plays a little differently in each, and REQ-RET-08 keeps both files. The
config's `[master]` holds the club master's targets, then the streaming
master's.

The free remix of Love Train was mastered for streaming first, then for the
club, and keeps both (Dean, 2026-12-12). Once Dean had heard both, the club
master "sounds far superior to the Streaming one" (2026-12-13), so it is the
score's own `[master]`, and the streaming master its `streaming` variant. Its
Maximizer saturated: at boost 12 dB and ceiling -1.2 dB the master came to
-9.90 LUFS with true peaks 1.64 dB over the ceiling, and at 14.8 dB and
-2.1 dB to -9.87 LUFS with 2.26 dB (Dean's Mac, 2026-12-12). So its club
master stays at boost 12 with the ceiling at -2.1 dB: -10.81 LUFS, -0.37 dBTP
before the trim.
- **Why:** Dean, 2026-12-12: "in future we should opt for syncopated and
  whatever mastering stays true to the final dynamic range and quality
  output when played by a knowledgable and competent DJ at club through
  gear such as CDJ-2000 and Xone:92 MK2. De-emphasis the need for the track
  to be optimized for streaming." A competent DJ levels tracks as streaming
  services do: the Xone:92's guide says to set a channel's LEVEL so its
  average lights 0 on the meter and its loudest peaks +6, and Pioneer DJ
  says to set trims by ear. So loudness bought with limiting buys nothing
  in the booth, and costs the punch the limiting took. Players don't even
  out loudness themselves, though, so a club master still has to arrive
  near a set's level: dance releases measure about -8.3 LUFS (iZotope, 2024
  charts), and at -8 LUFS with true peaks at -0.3 dBTP a master's peaks sit
  7.7 dB over its loudness, close to the meters' 6 dB. A much more open
  master lights the top LEDs before it reaches the set's loudness, and a
  DJ reading the meters turns it down, so -9 (8.7 dB) is as far as it
  opens. The Xone:92 MK2 has 22 dB of headroom in its channels, so the
  mixer asks for no squashed master; it is analogue, so the player's
  converter is the only one before the mixer's output, and club files go
  out lossless, with no codec to overshoot: -0.3 dBTP is the middle of the
  -0.5 to -0.1 dBTP that mastering engineers use. The original CDJ-2000
  plays WAV and AIFF up to 48 kHz / 24-bit; 96 kHz came with the
  CDJ-2000NXS2. Streaming services turn louder masters down to about
  -14 LUFS, and Spotify asks a master louder than that for true peaks under
  -2 dBTP, so a track that goes there gets a master of its own
  (docs/research/club-mastering.md). Dean, 2026-12-13, having heard the
  free remix's two: "the Club mastering sounds far superior to the
  Streaming one. That should be the default option going forward."
- **Verify:** test, listen

### REQ-MST-07: A master's shape in its report
Every take's report gives, beside its integrated loudness and true peak,
the loudness of its loudest three seconds (short-term, EBU Tech 3341) and
its loudness range (LRA, EBU Tech 3342). A master's range shows whether
the Maximizer is pressing the breakdowns and the drops together (a club
master's held against its streaming master's, where a track has both), and
its loudest three seconds much past -6 LUFS is where a master starts to
clip: a club master then settles at -9 LUFS (REQ-MST-06). Both are for
Dean's ear to judge, not checks that fail.
- **Why:** the sources agree on keeping the contrast between a track's
  quiet and loud sections, and its transients, as a master gets louder, and
  give no line to fail on. Mastering The Mix puts a loud master's loudest
  section at about -6 LUFS short-term, and a dynamic one at -9 to -11;
  iZotope measured chart masters' loudest three seconds at 2 to 4 LU over
  their integrated loudness (docs/research/club-mastering.md).
- **Verify:** test

### REQ-MST-08: SuperCollider takes are mastered too
A SuperCollider take of a whole track whose `[master]` sets a `loudness` is
mastered by mph's own limiter, since SuperCollider has no Maximizer. It
holds the master's sample peaks at the Maximizer's `ceiling`, looking 5 ms
ahead with both channels linked, and lets go with a 20 ms release; mph turns
its boost, from -18 to 18 dB, until the take as delivered is within 0.05 LU
of the loudness, counting the delivery's true-peak trim (REQ-MST-05), whose
check then holds it to 0.5 LU. A track that is still too quiet at 18 dB keeps
that boost, and its check says to ask for less. The stems are left as they
were, and the null test compares the master from before the limiter
(REQ-AUD-05). A score with no `loudness` isn't limited, and nor is an
excerpt: its boost would come from the whole track's search, which a block
doesn't run, so a SuperCollider block plays unmastered where a Renoise block
keeps its track's Maximizer (REQ-MST-01).

A master may let the limiter stop short of its loudness where it saturates,
as REQ-MST-06 has a club master do: `settle = true` in `[master]`, beside
its `loudness`. The boost is then the least whole dB at which a dB more
would add a third of a LU or less to what leaves the limiter, when that
comes before the loudness; the delivery's trim, which a single peak sets,
has no say in it. The check passes there, its limit reading "up to", and
says why the take is quieter than it asked for. Every track `mph assemble` makes settles
(REQ-ASM-11). A Renoise take isn't changed by it, since the Maximizer's
boost is the score's.
- **Why:** Dean, 2026-12-13: a new user without a Renoise licence should
  get a free remix "as close to identical as the club mastered, syncopated
  final result as is practical, without adding complexity or limiting
  musical options". Unmastered, the free remix's SuperCollider take came to
  -15.9 LUFS with true peaks at +0.75 dBTP, delivered at -17.6 LUFS after
  the trim: 6.8 LU under the club master. A limiter of mph's own is a few
  dozen lines of numpy, where an external one would be another install. Its
  release was picked on that take, aimed at -11 LUFS: at 100 ms it needed
  15.3 dB of boost and pressed the take's loudness range from 5.1 to 2.2 LU;
  at 20 ms, 8.4 dB and 2.6 LU, with true peaks about 1.9 dB over its ceiling,
  as the Maximizer's went 1.7 to 1.8 dB over; at 3 ms, 7.3 dB and 2.8 LU, little more
  range for a release that shapes each cycle of the bass. Rendered from a
  fresh clone, the take came to -10.95 LUFS as delivered, true peaks at
  -0.3 dBTP after a 0.11 dB trim, its loudest 3 s at -9.67 LUFS and a range
  of 2.6 LU; the Renoise club master has -10.81, -8.57 and 5.0, so the
  SuperCollider take is the flatter of the two (2026-12-13).
  A person sets each of those masters by ear and measurement, but nobody
  does for an assembled track, and at the club's -8 LUFS the limiter only
  pressed it flat. The first one, Detroit Jersey groove, was -15.9 LUFS
  before the limiter. The first dB of boost added 0.90 LU, the sixth 0.66 and
  the eleventh 0.30, and the last 8 dB of the 18 added 1.6 LU between them.
  So it settled at 10 dB, -9.6 LUFS, which its trim made -10.9 as delivered
  (a cloud copy, 2026-12-22).
- **Verify:** test, listen

### REQ-MST-04: Licence marker
Every delivered file's report carries `licence:clear` if every ingredient
asset has a publishable licence, and `licence:private` otherwise.
- **Why:** private use is fine, but Dean wants to know which tracks *could*
  be published.
- **Verify:** test
