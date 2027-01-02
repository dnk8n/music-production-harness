# Mastering and delivery

**Status:** built

A mix becomes a master in stages, each asked for in the score's `[master]`
table and each left out unless it is. In the order the sound goes through
them:

| Stage | `[master]` | SuperCollider take | Renoise take |
|---|---|---|---|
| EQ and level | `highpass`, `lowpass`, `level` | the master strip (REQ-MIX-01) | devices on the master track (REQ-REN-10) |
| What is over 20 kHz, taken off | always | mph (REQ-MST-08) | none |
| Low end in mono | `mono_below` | mph (REQ-MST-09) | mph, on the finished render (REQ-MST-09) |
| Warmth | `warmth` | mph (REQ-MST-10) | none |
| Bus compressor | `glue`, `compressor` | mph, `glue` dB off the loudest part (REQ-MST-10) | Renoise's Bus Compressor, set as `compressor` says (REQ-MST-01) |
| Clipper | `clipper` | mph (REQ-MST-10) | none |
| Limiter | `maximizer`, `loudness`, `true_peak`, `settle` | mph (REQ-MST-08) | Renoise's Maximizer (REQ-MST-01) |
| Middle of the wave on zero | always | mph's limiter (REQ-MST-08) | mph, on the finished render (REQ-MST-01) |
| Trim, rate, dither | | the delivery (REQ-MST-05, REQ-AUD-03) | the same |
| Checks, tags, handing over | | `mph deliver` (REQ-MST-02, REQ-MST-03, REQ-MST-12) | the same |

### REQ-MST-01: Mastering in Renoise first
The master chain (EQ, bus compression, limiter) lives on Renoise's master
track, so it can be tweaked live. An external stage is added only if
BM-MST-01 can't be met in Renoise. The limiter is Renoise's Maximizer, last
on the master track after the master strip, when the score's `[master]`
table sets `maximizer = { boost = dB, ceiling = dB }`: the boost from 0 to
18 dB, the ceiling from -6 to 0 dB, its threshold and releases left at
Renoise's defaults. The boost is set from measurement: render, read the
integrated loudness, move the boost by about the difference, render again
(REQ-MST-05's check says by how much). `scripts/renoise_master.py ID` does that
search in one run: it renders the take's song through a row of compressors, each at
its own threshold, and a row of Maximizers, each with its own boost, one on at a
time, and prints the lines for `[master]`.

The ceiling turns the whole master down once the limiting is done: the Maximizer
holds sample peaks at full scale, its threshold, and then lowers everything by
the ceiling. Peaks between samples go over it, further the harder the Maximizer
works, so it sits under the true-peak limit by as much as they need and no
more, since a lower one only asks for more boost. Holding a kick, it moves the
middle of the wave off zero, as mph's own limiter does (REQ-MST-08), and the
strip's high-pass comes before it. So mph centres a master that Renoise has
finished in the same way, beside summing its low end (REQ-MST-09).

Stems are rendered without the Maximizer, as without the master strip
(REQ-REN-03), and so are the null test's two renders, which keep the strip
(REQ-AUD-05). An excerpt keeps its track's Maximizer, so it sounds as it does in
the master. A SuperCollider take has no Maximizer: mph's own limiter masters it
instead (REQ-MST-08).

A loud master shouldn't ask the Maximizer for all of its loudness: the mix
and the strip's EQ clean the low end first, and a gentle bus compressor can
take a little before it. `compressor = { threshold = dB }` puts Renoise's Bus
Compressor between the strip and the Maximizer, both channels turned down
alike. Beside its threshold (-60 to 0 dB) the table may set its `ratio` (to 1;
2 unless set), `attack_ms` (30), `release_ms` (250) and `makeup` (dB, 0); its
knee stays at Renoise's 10 dB. It is set from measurement, like the boost: 1
to 3 dB off the loudest part is glue, and more is an effect. A render in
full (REQ-BEN-26) reports what the Maximizer took off the three seconds that
were loudest going in (`held_db` in the report's `mastering`): its boost and its
ceiling, less how much louder they came out. So a master can be compared with
the compressor and without it.
- **Why:** Dean wants Renoise as the last creative tool, and an external
  stage only when it earns its place. Every mastering source checked for
  REQ-MST-06 says to share the work before the limiter, and none gives a
  number for it (docs/research/club-mastering.md, 2026-12-12); the ones read
  for warmth do: 2 to 1 or a little more, an attack of 30 to 50 ms that lets
  a hit through, a release of about 250 ms, and about 2 dB of reduction
  (docs/research/warmth-and-depth.md, 2026-12-23). Renoise 3.5.4's Bus
  Compressor shows its threshold from -60 to 0 dB, ratio 1 to 20 ("2.000 :1"),
  attack 0.1 to 1,000 ms, release 1 to 2,000 ms, makeup 0 to 30 dB and knee 0 to
  30 dB (Dean's Mac, 2026-12-23). Dean asked for the free remix to be
  finished with "some final mastering", ready to post (2026-12-12). Renoise
  3.5.4's Maximizer shows Boost 0 to 18 dB and Ceiling -6 to +3 dB, as
  renoise-check read it on Dean's Mac (2026-12-12); a ceiling over 0 dB
  would clip. At ceiling -1.5 dB the free remix's true peaks reached
  -0.66 dBTP, 0.84 dB over it, and the delivery had to turn it down
  (2026-12-12). That the ceiling is a turn-down showed on BM-MST-01: a master at
  a ceiling of -2 dB measured 0.5 dB under the one at -1.5 dB, in loudness and
  true peaks alike, at each of seven boosts from 0 to 18 dB. With no boost there
  was nothing to hold, and it came out quieter by its ceiling all the same.
  Behind a compressor its true peaks went 0.1 dB over the ceiling at a boost of
  6 dB, 0.4 at 12 and 0.7 at 18 (Dean's Mac, 2026-12-23). At 12 dB of boost it left
  BM-MST-01 with the middle of its wave at -52 dBFS, which failed REQ-MST-03 on
  an otherwise finished master. `held_db` looks where the
  mix was loudest going in, not coming out: the loudest part of what comes out
  moves as a track is pressed, and there a compressor at -24 dB seemed to take
  less than one at -20.
- **Verify:** test (the tool sets both devices as the score says, and a held kick
  leaves mph centred; renoise-check in real Renoise)

### REQ-MST-02: One command hands over a finished track
`mph deliver <benchmark id> [--variant TAKE] [--to FOLDER]` makes the copy of a
mastered take that leaves mph (`~/Documents` unless `--to` names a folder):
1. It takes the take's newest render when nothing has changed since, a trial too
   (REQ-BEN-26), and otherwise renders one. With `--stems`, or a stem that is
   named (REQ-REL-11), it takes only a render in full, and makes one when there is
   none. Stems go with a whole release of mph's own render, so they are refused
   with `--audio-only` and `--own`.
2. It stops, and says why, when the take can't be rendered, or names the checks that
   the take fails (REQ-MST-03). A trial has passed those that its master can answer.
   Those that only a stem can (each hit's time and level, what a duck does) aren't
   asked for, and mph says so.
3. It tags the delivered AIFF (REQ-MST-12), reads it back, and stops unless its
   sound is the render's, byte for byte.
4. It saves what its list says of the take's bundle (REQ-FBK-09, REQ-REL-11), with that
   file, named for its title (`Loco Motion (Club master).aiff`), in place of the render's
   own, and beside it the text for its Bandcamp page and its cover (REQ-REL-02, REQ-REL-06).
   `--zip` saves all of it as one compressed file (REQ-REL-01), and `--audio-only` the
   finished file alone.
5. It says what the file says about itself and where each value came from, what
   nobody has said yet, whether a CDJ can play it (REQ-MST-13), and what was excluded
   (REQ-REL-12).

The rate and the bit depth were changed once, when the take was rendered
(REQ-AUD-03), and nothing here changes a sample. Delivered again, the same take
goes into the folder it has, its file tagged afresh, so a new title needs no
render. A take with no `loudness` isn't mastered (a pattern, or a block of a
track), and is refused by name.
- **Why:** one well-tested place for the format change, and one command between
  a track Dean likes and a file Dean can play out. Dean, 2026-12-23: "except for
  final delivery don't render stems/parts because they are so time consuming", and later
  that day: stems are an option, "off by default, this way they are never unnecessarily
  rendered except when applicable at the right time". So a track that has just been heard
  is delivered without another render. What a listener or a club would hear wrong is
  measured on the master (REQ-MST-03); the checks on stems are there to find mistakes in a
  score or in mph, and `mph bench render --stems` still makes them. Booth shows what the
  command says last of the release (REQ-APP-26), so that has the reason in it: with Renoise
  open, "it didn't render" alone would leave Dean without the thing to do.
- **Verify:** test

### REQ-MST-03: What every master is checked for
Each render of a mastered take, a trial's too, measures the file it delivers and
fails unless
- its integrated loudness (ITU-R BS.1770-4) and true peak (4x oversampled) are
  what its score asks for (REQ-MST-05),
- no sample is at full scale, so nothing was clipped on the way out,
- its DC offset is under -60 dBFS,
- its two channels agree below 120 Hz (a correlation of 0.9 or more), and
- it starts within 10 ms (REQ-AUD-06).

Its range and loudest three seconds (REQ-MST-07) and its shape (REQ-MST-11) are
reported beside them.
- **Why:** the numbers mastering engineers check, applied every time, on the file
  itself. A soft curve that leans to one side makes DC (REQ-MST-10), and a wide
  bass is lost where a club sums it.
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
overshoot its ceiling by more than a dB on the way, it
settles at `loudness = -9` instead, with the ceiling lowered to hold its
true peaks, and a DJ's trim makes up the dB. If the Maximizer saturates
before that, so that a dB more boost adds a third of a LU or less and
only true peaks, the master stays at the boost where it began to, its
ceiling lowered to hold its true peaks, and takes the loudness it reaches
there. A compressor before it (REQ-MST-01) takes over some of its work, but
brings more loudness only while true peaks stay near the ceiling. The master is
delivered as REQ-AUD-03 says, 48 kHz / 24-bit AIFF, which every CDJ from the
2000 on plays as it comes.

A streaming master is optional, for a track that goes to streaming
services: a variant with `engine = "renoise"` whose `master` table replaces
the compressor, the Maximizer, the loudness and the true-peak limit, like
`master = { maximizer = { boost = 5, ceiling = -2 }, loudness = -14,
true_peak = -1 }`. The two devices are measured together (REQ-MST-01), so this
one has no compressor, whatever the score's own master has.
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
before the trim. (Part of that was the ceiling's own turn-down: at one ceiling,
3 dB more boost adds 0.96 LU, still under a third of a LU for each.) With a
compressor taking 2 dB off its loudest part first, the Maximizer holds about
2.6 dB there at -11 LUFS where it holds 3.5 alone, and the range comes to 4.4 LU
where it is 4.9. It is no louder for it: at a boost of 15 dB true peaks go 2.2 dB
over the ceiling with the compressor and 2.4 without, so held at -0.3 dBTP the
master comes to -10.9 LUFS with it and -10.5 without (Dean's Mac, 2026-12-23).
The compressed master is the `club-glued` take.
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
holds the master's true peaks at the score's `true_peak` (REQ-MST-05), read
4x oversampled at the rate the take is delivered at, looking 5 ms ahead with
both channels linked, and lets go with a 20 ms release. So nothing is left
for the delivery to turn down, and no single hit sets a track's level. (The
`ceiling` is the Maximizer's alone.) Holding a kick's peaks moves the middle of
its wave off zero, since it swings further one way than the other, so the
limiter centres the master again: it takes off the wave's own mean over the second
around each sample, which touches nothing that is heard. What is too high to hear
is taken off first of all: a filter that moves nothing in time keeps all that is
under 20 kHz and leaves nothing over 21.5 (90 dB down). mph turns
its boost, from -18 to 18 dB, until the take as delivered is within 0.05 LU
of the loudness, whose
check then holds it to 0.5 LU. A track that is still too quiet at 18 dB keeps
that boost, and its check says to ask for less. The stems are left as they
were, and the null test compares the master from before mph's mastering
(REQ-AUD-05). A score with no `loudness` isn't limited, and nor is an
excerpt: its boost would come from the whole track's search, which a block
doesn't run, so a SuperCollider block plays unmastered where a Renoise block
keeps its track's Maximizer (REQ-MST-01).

A master may let the limiter stop short of its loudness where it saturates,
as REQ-MST-06 has a club master do: `settle = true` in `[master]`, beside
its `loudness`. The boost is then the least whole dB at which a dB more
would add a third of a LU or less to what leaves the limiter, when that
comes before the loudness. The check passes there, its limit reading "up to", and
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
  Until 2026-12-23 the limiter held sample peaks, at the Maximizer's
  `ceiling`, and the delivery then turned the whole file down until its true
  peaks were under their limit too. A hat is noise, so what lies between its
  samples can go 2 dB and more over them: one closed hat in Acid clave's
  second version reached +2.27 dBTP, 1.4 dB over the next highest peak of the
  track, and cost all of it 2.57 dB, from -8.87 LUFS to -11.44 (issue #105).
  Held where it is, that hat costs the track nothing, and there is one limit
  instead of two. In a cloud copy the same take came to its -8 LUFS as delivered,
  true peaks at -0.3 dBTP and no trim, where it had come to -10.1 after one of
  1.3 dB. The free remix came to the same -11.0 LUFS with 6.6 dB of boost in
  place of 8.4, its loudest 3 s at -9.5 and its range at 3.6 LU, up from 2.6.
  BM-MST-01, where the kick leads, left the limiter with the middle of its wave at
  -62 dBFS, 2 dB from failing REQ-MST-03; centred, it is at -115 (2026-12-23).
  Hats and shakers made of noise are as loud at 22 kHz as at 14. Between samples, sound
  that close to half the rate makes peaks that depend on the filter that reads them:
  Acid clave, held at -0.3 dBTP by mph's meter, read +0.3 on ffmpeg's and +0.5 behind a
  filter like many converters', 6 dB down at half the rate. With what is over 20 kHz
  gone, five meters read it between -0.3 and -0.1, and the limiter holds 0.15 dB less.
  The free remix, whose hats play at half the rate, and every Renoise master measured
  read within 0.13 dB on all of them as they were (a cloud copy and Dean's Mac,
  2026-12-23).
- **Verify:** test (peaks held between samples too, a kick kept centred, nothing left
  over 21.5 kHz and a player's peaks under full scale, the loudness asked for reached),
  listen

### REQ-MST-09: The low end is mono
`mono_below` in `[master]` (20 to 300 Hz; 120 suits most club tracks) sums
everything under that frequency to mono. What the two channels share stays as
it was, sample for sample; what differs between them goes through a
24 dB-per-octave high-pass that runs both ways, so nothing moves in time. mph does
it in both engines: first of the stages of a SuperCollider take's mastering, and on
a Renoise take's finished render, because no device on Renoise's master
splits a mix by frequency (the saved song plays without it, and what little
it moves a peak, the delivery's trim holds). An excerpt keeps its track's,
and so does a variant with a master of its own, unless it sets another.
- **Why:** Dean, 2026-12-23: "Research on how more advanced producers inject
  warmth, fullness and soul that makes their tracks sound great at a club,
  e.g. summing low frequencies to mono." A club's subs are one source, fed the sum of
  both channels: where the channels differ, part of the bass cancels there
  and only there, out of the producer's hearing. Records were cut the same
  way, their lows summed below 75, 150 or 300 Hz so the needle stays in its
  groove (docs/research/warmth-and-depth.md). A detuned bass, a stereo
  recording or a wide reverb brings the difference in without anyone asking
  for it, so it is taken out once, on the master. On Acid clave's second
  version the difference between the channels fell from 31 dB under what they
  share to 55 under it at 30 to 60 Hz, and from 22 to 38 at 60 to 120 Hz.
- **Verify:** test (a bass on one side comes out of both, the sum keeps every
  sample, and 1 kHz stays where it was), listen

### REQ-MST-10: Warmth, glue and a clipper share the limiter's work
Before its limiter, a SuperCollider take's mastering can go through three
more stages. Each is asked for in dB, as what it takes off (0 to 6; 0, or
leaving it out, skips it):
- `warmth`: a soft curve bends what is under 3 kHz, as tape does, and takes
  that much off its highest peaks. The curve leans a little to one side, so it
  adds an octave (the second harmonic) beside the third, and it runs 4x
  oversampled (REQ-AUD-04). The top passes by it, clean.
- `glue`: a bus compressor turns both channels down alike, 2 to 1 with a soft
  knee, a 30 ms attack and a 250 ms release, by that much on average over the
  loudest three seconds. It listens from 100 Hz up, so the kick doesn't pump
  the rest.
- `clipper`: rounds off the highest peaks as they reach the limiter's ceiling,
  taking at most that much off each, 4x oversampled, and leaves the limiter
  what is left. It finds its place with the limiter: more boost, the more it
  has to round.

mph finds each stage's own setting (a drive, a threshold) by measuring the mix
that reaches it. The report's `mastering` gives what each did, with the
limiter's boost and what the limiter and the clipper took off the three seconds
that were loudest going in (`held_db`). They need a `loudness`, which is what turns mph's
mastering on, and like it they are the whole track's: an excerpt has none. A
Renoise take has none either: its Bus Compressor does `glue`'s part
(REQ-MST-01).
- **Why:** Dean, 2026-12-23: "In general the tracks sound cold, one dimensional
  and empty even though the beat is good." The sources agree that warmth is a fuller
  low end with harmonics above it and a soft top, made in small doses at
  several points, and that a limiter doing all of a master's work is what
  presses it flat (docs/research/warmth-and-depth.md). They are asked for as
  what they take off because a mix arrives at any level: one threshold does
  nothing to a quiet mix and squashes a loud one, and an assembled track has
  nobody to set it by ear.
  Tried on the mix of Acid clave's second version, aimed at -8 LUFS, the limiter
  alone needed 10 dB of boost and left a range of 2.3 LU; with the low end in
  mono, 1.5 dB of warmth, 2 dB of glue and 2 dB of clipper it was 2.9 to 3.0 LU.
  Warmth of 1.5 dB puts the second and third harmonics of a loud 100 Hz note 27 dB
  under it (2026-12-23).
- **Verify:** test (each takes off what it is asked to; warmth adds
  harmonics and no aliasing; the compressor leaves what is quiet alone, lets a
  hit through and doesn't follow the kick), listen

### REQ-MST-11: What a master is short of, in words
A mastered take's report also gives its `shape`: how its loudest minute is spread,
octave by octave from 30 Hz to 16 kHz. `mph bench render` and `mph bench report`
say it in a line, with a word for whatever is out of line:

| Number | Read from | Under | Over |
|---|---|---|---|
| lows | the tone at 30 to 120 Hz | -2 dB: thin | 8 dB: boomy |
| top | the tone at 4 to 16 kHz | -8 dB: dull | 3 dB: sharp |
| width | the sides against the middle, 250 Hz to 2 kHz | -12 dB: narrow | -4 dB: loose |
| gap | how far 60 Hz to 16 kHz falls between hits, octave by octave | 5 dB: dense | 20 dB: empty |

A tone is an octave's level against a line that falls 4.5 dB an octave, as
electronic music does on average. Each word comes with what usually helps. They
guide; none of them fails a take.
- **Why:** Dean, 2026-12-23: "In general the tracks sound cold, one dimensional and
  empty even though the beat is good." A track can pass every other check and be all
  three. The lines go round the masters Dean loves and a record Dean plays, with room
  to spare:

  | Master | lows | top | width | gap |
  |---|---|---|---|---|
  | the free remix in Renoise, the club master ("100%, I love it") | -0.6 | -3.4 | -5.4 | 15.0 |
  | the free remix in SuperCollider | 4.5 | 0 | -6.3 | 15.1 |
  | remix 1 in Renoise, 5 stars | 0.8 | 0.4 | -10.4 | 15.6 |
  | remix 1 in SuperCollider, 5 stars | 1.9 | -0.8 | -9.7 | 15.2 |
  | All night long in SuperCollider, 5 stars ("Amazing!", 2027-01-01) | 1.6 | -3.6 | -6.2 | 11.9 |
  | It's a beat in SuperCollider, 5 stars (the same) | 4.5 | -2.9 | -9.7 | 16.6 |
  | the Love Train record | 5 | -0.5 | -8 | 16.5 |
  | Acid clave's second version, heard as cold and empty | 0.5 | -4 | -11 | 22.8 |

  So the gap is what sets that version apart. The first lines (thin under 2, dull under
  -5, narrow under -10, a gap up to 2 kHz only) came from the second and fifth rows
  alone, and called the master Dean loves best thin (Dean's Mac and a cloud copy,
  2026-12-23, docs/research/warmth-and-depth.md).
- **Verify:** test (a sub, a hiss, a mono mix and a dry kick each get their word, the
  masters Dean loves get none, and the one heard as empty is called that)

### REQ-MST-12: A finished track says what it is
`mph deliver` writes what a DJ's player shows into the file, as an ID3v2.3 tag in the
AIFF's `ID3 ` chunk, after its sound. The values come from `[release]` tables, the
nearest to the track first: what was typed in Booth for it (REQ-REL-05), then
`[release.<benchmark id>]` in its `project.toml`, then `[release]` there, then `[release]`
in the user's config for all their music:

| Field | Frame | When nobody says |
|---|---|---|
| `title`, `mix` | TIT2, as `title (mix)` | the score's title; `Club master`, or `Streaming master` for one as quiet as the config's `streaming_lufs_integrated` |
| `artist`, `album`, `label`, `genre` | TPE1, TALB, TPUB, TCON | none |
| `artwork` | APIC | none |
| `key` | TKEY, as `Cm` | none |
| `bpm`, `year` | TBPM, TYER | the score's tempo, the year it was rendered |
| `comment` | COMM | which take it is, and that mph made it |
| `remixer`, `original_artist`, `original_title` | TPE4, TOPE, TOAL | none |
| `album_artist`, `track` | TPE2, TRCK | none |
| `about`, `tags`, `credits` | not in the file: for its Bandcamp page (REQ-REL-02) | the project's `about`; its genre; none |

An empty value says that the field doesn't apply, and a field without a value has no frame.
`artwork` is an image of any sort: its middle square becomes a baseline JPEG of
600 x 600 pixels, by ffmpeg. An assembled project's table is written from its brief,
which may hold a `[release]` of its own (REQ-BRF-02): the title is the brief's name, the
genre its heaviest style, the tags all of them and the key the track's (REQ-ASM-09). A
value a person sets always wins and outlives every render, since the file is tagged afresh each time. The
sound's bytes are copied as they are, and an older tag is replaced.
- **Why:** an export with no tags shows a CDJ's user a file name (issue #94). Nothing has a
  stand-in: Dean, 2026-12-23, "I don't want placeholders when the info is not applicable",
  so mph names what nobody has said instead of writing `Unknown Artist`. The tempo and the
  key are the score's, not an estimate. Version 2.3 with Latin-1 text is
  what the oldest player reads: the CDJ-2000's guide takes ID3 1.0 to 2.4, and rekordbox
  keeps title, artist, album, genre, comment, year, remixer, label, original artist, key and
  artwork from an AIFF (read 2026-12-23). mph writes the tag itself, in about 100 lines,
  because the library for it (mutagen) is GPL and mph isn't (ADR-0008 turned others down
  for that); the tests read each tag back with mutagen.
- **Verify:** test (another program reads every field; the sound's bytes don't change; a
  second tag replaces the first; an odd length is padded)

### REQ-MST-13: A finished track plays on any club player
`mph deliver` reads the finished file as a player would and says what would stop the
first CDJ-2000 or CDJ-900, or a later one, from playing it or showing its cover: a file
that isn't a plain AIFF (`AIFC`, float), a rate other than 44.1 or 48 kHz, a depth other
than 16 or 24 bits, a channel count other than two, or a cover that isn't a baseline
RGB JPEG of at most 800 x 800 pixels and 500 KB. Then it exits 3, with the file saved.
A tag that a player only leaves out is not a problem.
`mph deliver --check FILE` asks the same of any AIFF, and shows its tag.
- **Why:** these go wrong only in the booth. Dean, 2026-12-13, on tags: they must
  co-exist, and needn't all show, as long as nothing keeps the file from playing. The
  first players' guides give 16 or 24-bit uncompressed PCM at 44.1 or 48 kHz, and say
  pictures over 800 x 800 aren't shown (CDJ-2000 and CDJ-900, read 2026-12-23); that
  older players fail on progressive JPEGs is what DJs report.
- **Verify:** test

### REQ-MST-04: Licence marker
Every delivered file's report carries `licence:clear` if every ingredient
asset has a publishable licence, and `licence:private` otherwise.
- **Why:** private use is fine, but Dean wants to know which tracks *could*
  be published.
- **Verify:** test
