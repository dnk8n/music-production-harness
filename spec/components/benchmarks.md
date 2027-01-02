# Benchmarks

**Status:** draft (built in step 3; Dean's sign-off unlocks the first track spec)

Each benchmark is a short render (8 to 32 bars) with three parts:

1. **Description:** what Dean should hear, in plain words, written before rendering.
2. **Measurements:** automated checks that the render does what the score says.
3. **Rating:** Dean listens on the feedback page and gives each take 0 to 5
   stars (3 or more is a pass), resolved or unresolved, and his feedback
   (REQ-FBK-02).

A benchmark passes when the measurements pass *and* Dean passes it. Renders
are 48 kHz / 24-bit AIFF via the delivery path, so they also exercise
REQ-AUD-03.

## Shared measurements

### REQ-BEN-01: Timing accuracy
Detected onsets fall within ±1 ms of their scored position (after swing,
and after any nudge or fumble chance gave them, REQ-BEN-20), for every drum
hit in the benchmark, the second strike of a double tap included.
A hit is found by matching the voice's own sound, rendered alone, within
±5 ms of where the hit belongs. The match uses the sound from its start
through its loudest point (at least 20 ms, at most 250 ms, and never past a
short note's own end or into the voice's next note), and it compares shape,
not loudness. So a sound that swells in is found where it starts, not pulled
late toward its louder part.
Each sound is rendered alone, held as scored but for at most 0.75 s, and
the voice's next sound starts once its release has died away: 2 s later,
or later for a synth whose release is longer than 1.25 s. The check names
the hit that is furthest off.
A note that starts while the voice's note before it still sounds, held
into it or in its release (a legato line, or a pad's next chord), isn't
matched: the note before covers its start, and a steady pitch looks the
same one period later. A line's first note, and every note after a rest,
is. Nor is a hit of a recording that fades in for a quarter of a second or more
(its `attack`) while the voice's hit before it still plays, as a bed of rain that
crosses into itself does: the first of them is. Any other hit that is struck while the
one before may still ring is looked for twice, with that ring taken out of the stem,
which mph knows from the sound alone, and as the stem is, for a voice whose hits cut
each other: the closer match counts. A plug-in voice that plays by
chance (REQ-REN-15) isn't matched either: each of its notes starts at a point in
its cycle that no other render shares, so its sound rendered alone can't fit it
to the sample. The check names the voices it leaves out.
- **Why:** a quantised groove that drifts sounds sloppy. We need to know the
  pipeline is sample-accurate before blaming the music. On 2026-11-13,
  BM-DRUM-02's fresh take failed at 5 ms with every hit on time. Its kick
  takes 101 ms to reach its loudest. A match on the first 20 ms that
  favoured louder audio slid all 31 later hits to the edge of the search.
  On 2026-11-21, a legato vocoder line for the free version of remix 1
  matched one note 3.4 ms late, exactly one period of its D4, and 18% too
  loud, with every note on time, whatever its attack, release or scoop.
  On 2026-11-30 the free remix's strings (a 1.4 s release) and its horn
  (1.9 s) outlasted the 2 s: a strings chord held 0.75 s was still fading
  as the next began. On 2026-12-22 a 303 line held some notes of a pitch and
  cut others at half a step: a short one, matched with a long one's ring,
  read half as loud as it was. On 2026-12-23 Acid clave's rain, 15 s of it every
  8 bars and 2 s of each fading into the next, read 1.3 ms late and its blackbird
  three times as loud as they were: their first quarter of a second was the
  last one's end. On 2027-01-01 the quietest stroke of a conga, 150 ms of it every
  97 ms, read a quarter louder than it was played, in the first tech house track that a
  brief made; at the tempo and swing of Dean's own it had passed.
- **Verify:** measure, test

### REQ-BEN-02: Every benchmark has a written expectation
A benchmark can't render until its description, tempo, length and
measurements are in this file. The brief of a project that `mph assemble`
made is the expectation of its scores instead (REQ-PRC-01), and REQ-ASM-08
says what they must pass.
- **Why:** writing the expectation first is what makes the listening test honest.
- **Verify:** test

### REQ-BEN-03: Benchmark QA report
Each render writes `report.json` next to the audio: score hash, tool
versions, measurements with pass/fail, loudness, true peak, and the licence
marker. It also names the checkout it was rendered from, when that is a git
checkout: the commit, the branch, and whether it had uncommitted changes.
- **Why:** the feedback page and the AI reviewer read the report, not the
  code. Threads render from their own branches (REQ-QRY-09), so the commit
  says which code made what Dean heard, and links a rating to the change
  that answered it.
- **Verify:** test

### REQ-BEN-04: Scores are data checked against this file
Each benchmark's score is a TOML file in its project's folder, named by
its id (spec/components/projects.md; the benchmarks in this file are in
`examples/projects/`): tempo, swing and feel (REQ-BEN-13), bars, voices with
their grids, velocity rules and chances (REQ-BEN-20), and the seed that
humanising and chance are drawn from. More than capitals tells two voices'
names apart, because each voice's sounds are files named after it.
A test checks every score's tempo, swing and bar-1 grid against the grid
written here, so the score can't drift from the description, and that an
example made from a brief was made from the brief as it is now.
- **Why:** this file stays the source of truth (ADR-0001), and the renderer
  reads plain data, not prose. A Mac's disk keeps `piano_m.wav` and
  `piano_M.wav` as one file, where Linux keeps two: "All night long" had both
  voices, passed every check in a cloud copy and couldn't be rendered on Dean's
  Mac (2026-12-30).
- **Verify:** test

### REQ-BEN-05: Kits come from the catalogue, with synth fallback
A voice asks the catalogue for a sound by role and words (e.g. a `kick`
one-shot matching "909"), and takes the best match. For noise-like roles
(hats, shakers, cymbals) it passes over tonal sounds: those whose spectral
flatness from 2 to 16 kHz is under 0.05, so they ring at a few sharp pitches
rather than hiss. It takes a tonal one only when
nothing else matches, and the report says how many it passed over. A voice with no match,
or one the score marks as synth, uses a SuperCollider drum voice instead. A
voice can instead pin one exact catalogue sound by its hash (REQ-BEN-16). The
report names every sound used, with its hash and licence, and the score hash
covers those choices.

A break with no loop to chop plays mph's own drums: `mph_break` hits what a
funk break has on each of its eight slices, kicks on 1 and 6, snares on 3 and
7 and hats all through, so the score's order of slices is still heard. Only
SuperCollider does this: in Renoise a break is a recording cut at its slice
markers, so that take says it needs a loop and doesn't render.
- **Why:** benchmarks should use Dean's own sounds, but still render on a
  machine without his library (CI, a fresh install). Dean failed seven drum
  benchmarks for one jarring hat (BHG2_Analogue_Hat_17, flatness 0.009,
  sharp peaks at 7.6, 8.9 and 10.1 kHz), where real hats measured 0.11 to
  0.17. Level matching can't fix a whistle, and EQ can't turn one into a
  hiss, so the fix is in the choosing. An empty top reads as a whistle too:
  a real crash measured 0.17 up to 16 kHz, in its original and in its preview,
  but up to 24 kHz 0.028 and 0.007, so both Rave roots tracks lost their crash,
  first with the previews (2026-12-26) and again with the originals
  (2026-12-30). A break was the one drum with nothing
  to stand in for it, so without a sound library a score with one didn't
  render at all, and an assembled track couldn't have one (2026-12-22).
- **Verify:** test

### REQ-BEN-06: Render layout
`mph bench render BM-...` writes to `data_dir/renders/<id>/<score hash>/`:
a `master.wav` (32-bit float at the production rate, REQ-AUD-02), the
delivered `<id>.aiff` (48 kHz / 24-bit through the single SRC and dither,
REQ-AUD-03) and `report.json`; and when it is asked for `--stems`, one stem
per voice too (REQ-BEN-26). Benchmarks aren't mastered,
so if the master's true peak is above -1 dBTP, the delivered file is turned
down to it, and `report.json` gives that trim as `delivery_gain_db`. A
Renoise render (REQ-BEN-10)
also writes the song, `<id>.xrns`, with its samples inside, and a
SuperCollider render writes `supercollider/`, the take as SuperCollider
code (REQ-BEN-23). Each sound the take played from a file is listed in its
report's kit with the name it has in the take's bundle (REQ-FBK-09),
`samples/<voice>/<file name>`. Intermediate
files go in `work/`, which is deleted when the render finishes (REQ-RET-03).

Renders can run at once, two takes of one benchmark too: what a render makes
before its hash is known (the sounds whose levels are part of it, and mph's
synths, compiled by the first render that needs them) it makes in a folder of its
own, and puts in place whole.
- **Why:** the feedback page and the AI reviewer find everything for one
  render in one folder, keyed by exactly what was rendered. Agents render takes
  side by side to save time, and Booth can render while a terminal does. The
  first of two takes of BM-DRUM-09 to get its sounds cleared the other's away,
  which stopped with "System error" (2027-01-02), and two renders that both
  found no compiled synths wrote them over each other (#122).
- **Verify:** test (a take rendered whole while another makes its sounds; synths
  compiled while another render compiles them)

### REQ-BEN-26: A trial renders its master alone
`mph bench render` makes a trial: the take's master, delivered as any other,
with its report and the project that makes it (the Renoise song, or the
SuperCollider code). Besides the master, only each synth's sound is rendered,
once, since its level is set by it (REQ-BEN-09): no stems, no voice without its
duck and no second render to compare. A trial runs the checks its master can
answer, the lead-in (REQ-AUD-06) and the loudness (REQ-MST-05), and its report
says `trial`, as the command line, the listening page and the bundle's README
do.

`--stems` renders the take in full: every voice alone, and every check
(REQ-BEN-01 to REQ-BEN-03, REQ-AUD-05). That is what a delivery with its stems
needs (REQ-MST-02), and what a benchmark's measurements are (REQ-BEN-02), so a take
whose newest render is a trial renders again when its stems are asked for,
whatever its rating: the sound is the same. A trial isn't made in the place of
a render in full that is still current (REQ-BEN-14), and one that is forced
there takes the old stems away, since they are another render's. The listening
page's Render button makes trials (REQ-RET-06).

A track is tried out whole. Blocks cut from it (REQ-TRK-03) are for getting
one passage right, and are rendered when somebody wants to hear them.
- **Why:** Dean, 2026-12-23: "except for final delivery don't render
  stems/parts because they are so time consuming." A trial is there to be
  heard, and only the master is.
  Rendering Acid clave's 1:52 version in a cloud copy took 45 seconds as a trial
  and 3 minutes 12 in full (2026-12-23), and its report and master were the
  same but for the checks.
- **Verify:** test (a trial in each engine renders its master alone, keeps no
  stems and says so; its master is the one a render in full makes)

### REQ-BEN-07: Variants of a benchmark
A variant (a *take*) is one way of making a benchmark: an engine (Renoise
or SuperCollider), a sound recipe for each part, and levels. All variants
are equal alternatives: none is the "main" one. Every benchmark has these
standard variants:

| variant | what it is |
|---|---|
| `renoise` | the score as written, rendered in Renoise |
| `supercollider` | the score as written, rendered in SuperCollider (ADR-0009's fallback engine) |
| `synth-kit` | every part a SuperCollider synth voice (not for scores with a break, which mph's own drums only stand in for (REQ-BEN-05), nor for scores whose every part is a synth already) |

A benchmark with a melodic voice or a sidechain has only `supercollider` as
a standard variant, because it always renders there (REQ-BEN-10,
REQ-BEN-12) until #30 builds its Renoise take, and so does one with a mix
Renoise doesn't build yet (REQ-MIX-04). An
arranged track (a score with sections, REQ-TRK-04) has a `renoise` take
whatever it holds, because a track is a Renoise song: its synths, mix and
ducking are built the Renoise way (REQ-REN-09 to REQ-REN-11).

A score can add its own under `[variants.<name>]`: a title, an engine,
and per-voice changes to `sound` (role, words, `synth`, `pick`, the Nth
best catalogue match, or `hash`, one exact catalogue sound, with `why` it
was picked: REQ-BEN-16), `gain_db`, synth `params` (such as a filter
cutoff), a drum voice's `grid`, a break's `chop` rows in place of its
`slices` (REQ-BEN-27), and a voice's chances: `drop`, `double`,
`fumble`, `nudge_ms` and `maybe` (REQ-BEN-20). A score with a sidechain can
also change its `depth_db`, `attack_ms`, `hold_ms` and `release_ms`
(REQ-BEN-12), and any score its `feel` (REQ-BEN-13), its `seed` (another
roll of its chance and humanising), or `chance = false`, which plays every
note as written, in its place (REQ-BEN-20). A benchmark can also change its
`bpm`, unless it plays a recording's clips or phrases, which keep the
recording's own tempo, and one without a mix can have one of its own:
`sends`, and a voice's `mix` and `throws` (spec/components/mix.md).
`like = "<variant>"` starts from another declared variant's changes and
adds its own, so the same take can be made in each engine without writing
it twice. A declared variant with no engine uses
the engine REQ-BEN-10 picks.
`whole = true` says that a take is written out whole: its tables are all it
plays, with its own voices, swing, feel, chances, mix and sidechain, as a
score's are. From the benchmark's score it has only what that is about, where
it doesn't say so itself: the id, title, project, `hear`, tempo, bars, `seed`,
`tail_s`, styles, tags and key. So the other takes can change and it stays as
it was, and which engines can play it (REQ-BEN-10) follows from its own voices
and mix. A take `like` one that is whole is whole too. A mistake in it is
reported under the take's name. A track's takes share its sections, so a track
has none.
`mph bench render BM-...` renders every variant that has something new
(REQ-BEN-14); one whose engine isn't installed here is skipped with a note,
not counted as a failure. `--variant NAME` renders just that one, and fails
if it can't. Each variant renders into its own folder, with its own score
hash, measurements and report, which names the variant. A rating can cover
every take of a benchmark or just one (REQ-FBK-02).
No take repeats another: a standard take that would sound the same as one
already made isn't made. A standard take a score stops making keeps its
renders and ratings, and the query channel lists it as retired (REQ-QRY-09).
- **Why:** Dean wants to compare different productions of the same part by
  ear (Renoise against SuperCollider, one sound design against another) and
  rate each on its own, without one take being privileged as "main". The
  same mechanism lets a whole track be made in
  SuperCollider when asked, and carries the parameter A/B comparisons
  (filter, sidechain bypass) of the later benchmarks. BM-DRUM-04's score is
  all synths, so its synth-kit take was its renoise take over again. Dean,
  rating 156 (2026-11-13): it "ends up sounding exactly the same as the
  supercollider/renoise variants. Not much purpose even though I like it."
  Dean's idea 15 (2026-11-13) asks for a jungle take of BM-DRUM-09: the
  same break at jungle's tempo, chopped and echoed the jungle way, so a take
  needs its own tempo, rows and mix. Each piece of software gets a take of
  it (#30), and the second take is the first one in another engine.
  Dean gave those takes 5 stars, and BM-DRUM-09's three older ones 2: "Given
  the Jungle results, I think we can do better with current capabilities"
  (2027-01-01). Doing better gave the older three a drum machine's kick and
  snare, hats and a swing. A take that says only what it changes changes with
  all it doesn't say, so the jungle takes would have swung too. And a take of
  the Jersey garage shuffle with what that beat lacked has seven voices, where
  the takes Dean had rated have four (BM-DRUM-02).
- **Verify:** test

### REQ-BEN-09: Kit sounds are level-matched
Before a render, each sound's hit loudness is measured: the K-weighted power
(the ITU-R BS.1770 filter) of its loudest 100 ms, in dB. Its gain is then set
so that it lands on its role's target below, plus any `gain_db` the score
gives that voice. Gains are clamped to -30 dB to +12 dB and listed in the
report. Velocities and the measurements are unchanged, because the
templates get the same gain.

| role | target (dB) |
|---|---|
| kick | -12 |
| snare | -14 |
| clap | -14 |
| break | -14 |
| vocal | -15 |
| tom | -16 |
| dunun | -16 |
| conga | -17 |
| djembe | -17 |
| perc | -18 |
| bell | -19 |
| rim | -20 |
| clave | -20 |
| choir | -20 |
| hat_open | -21 |
| hat | -22 |
| kalimba | -22 |
| shaker | -24 |
| sub | -16 |
| sax | -19 |
| keys | -21 |
| strings | -24 |
| tambourine | -25 |
| place | -30 |

Roles not in the table aim for -18 dB. A synth of mph's own sounds loud
enough that its gain stays inside that range.
- **Why:** catalogue sounds arrive at whatever level their pack chose, so a
  hat can jump out of the kit (Dean, on BHG2_Analogue_Hat_17 in
  BM-DRUM-01). Matching by role gives a balanced starting mix, and the
  table is the one place to change it. A synth that needs more than +12 dB
  is held there and sits under its target in every mix: on 2026-11-21 the
  first singing synths needed 24 to 29 dB, and their lines sat 12 to 17 dB
  too quiet in the free remix's first block. A spoken line leads, so it sits
  just under the snare. A choir and a thumb piano ring for longer than a drum
  does, so at a drum's level they would cover the drums and fill the gaps the
  sidechain opens (REQ-BEN-12, 2026-12-22).
- **Verify:** test

### REQ-BEN-10: Renoise is the render engine
With Renoise and the bridge tool installed (REQ-REN-03), a benchmark renders
through Renoise (ADR-0009). The song has one track per voice. Synth voices
are first rendered once by SuperCollider into one-shot samples, and break
slices become Renoise slice markers. mph renders the song, again for
determinism, then each track alone for its stem. The templates for matching
come from a second small song with each voice's sounds spaced apart,
rendered once for each voice with the others muted, as its stem is, so no
other voice's sound reaches into its templates. Without Renoise, or with
`--engine supercollider`, the render runs in SuperCollider alone as
before. A benchmark with a melodic voice (glides, per-note filter
envelopes) renders in SuperCollider either way, and asking for Renoise is
refused with a plain reason. So does one with a sidechain (REQ-BEN-12) or a
mix Renoise doesn't build yet (REQ-MIX-04). An arranged track's `renoise` take renders all of them in Renoise
(REQ-REN-09 to REQ-REN-11), and its `supercollider` take in SuperCollider.
The report names the engine and its version.
- **Why:** the song Dean hears is the one Dean can open and change, while
  CI and machines without Renoise can still render and test every
  benchmark. The templates were once cut from one render of them all. On
  2026-11-30 the free remix's Renoise take measured its horn's one chord
  0.64 off its velocity, with the chord on time: the strings' last
  template was still fading into the horn's, and the fitted horn starts
  far off and very quiet, so the strings drowned its start.
- **Verify:** test

### REQ-BEN-11: Benchmarks belong to a project
Every score belongs to a `project`: the group it is judged with, named in
its folder's `project.toml` (REQ-PRJ-01). For the benchmarks in this file,
the project is the section heading it is written under (such as "Drum
patterns" or "Bass"), and a test checks that the two agree. A later piece
of work (a track, a set of experiments) can be its own project. The
listening page groups benchmarks by project (REQ-FBK-01).
- **Why:** the list keeps growing (Dean, 2026-11-10), and a project groups
  what is judged together, so the rest can be folded away.
- **Verify:** test

### REQ-BEN-12: Sidechain ducking
A score can sidechain voices to a trigger voice: `[sidechain]` names the
`trigger` (such as the kick), the `targets`, the `depth_db`, and the
`attack_ms`, `hold_ms` and `release_ms` of the dip. Every trigger hit in
the score starts the dip at that hit's exact sample, so the ducking follows the
pattern, not a detector listening to the kick (like a volume-shaper plugin
synced to the kick). The gain falls by the depth over the attack, stays
there for the hold (none unless the score sets one), then rises back along
a half-cosine curve over the release. Overlapping dips add up, but never
past the depth; in Renoise the deeper of the two wins (REQ-REN-11). A
declared variant can change the depth, attack, hold and
release, such as `sidechain = { depth_db = 24, release_ms = 430 }`.
A depth of 0 dB bypasses it. With `pumps = false` the sidechain is only there
to make room for its trigger, not to be heard: its targets are measured as any
others are, and the whole mix below isn't. In SuperCollider a ducker after each
target's synths applies the gain. In Renoise, a Gainer on each target's track is
automated at every hit (REQ-REN-11). Sidechained benchmarks render in
SuperCollider for now (asking for Renoise is refused with a plain reason);
an arranged track's `renoise` take ducks in Renoise.

To measure it, mph also renders the targets with the sidechain bypassed.
The note timing checks use that dry render, and two kinds of measurement
compare against it:
- **Each target.** The gain is the ratio of the ducked target to the dry
  one, in 0.5 ms windows. At every hit, the target dips by the depth
  (±1 dB) within 5 ms. That's counted from the hit, while the target
  sounds: a pad may fade in on the kick, and a shaker rest between the end
  of one stroke and the next. It is back within 0.5 dB of full level 10 ms after
  the release ends, or as soon as it sounds after that (a bass line can
  be between notes then). On the way back, from the dip's deepest point to
  its highest before the next dip starts to fall, the gain never changes by
  more than 0.5 dB from one window to the next. That check says where its biggest
  step is: after which hit and how long after it, the level on either side,
  and the dry target's own level there, so a step in the duck can be told
  from a note starting. A dip that the next hit cuts short,
  like one after a kick pushed onto the last eighth of a bar, is followed
  only up to that hit, so its recovery isn't checked. A hit that finds only the
  end of a note, gone before the gain is down, isn't measured. A target with no
  note held under any hit in the render is skipped: an excerpt can leave
  a target out, and a pad may only play where the kick rests. So is a
  target whose plug-in plays by chance (REQ-REN-15): its dry render parts
  from its stem at every note, so only the whole mix measures its dips,
  and that check says so.
- **The whole mix.** The ducked mix is compared with the same mix holding
  the dry targets, which is exactly what bypass sounds like. Both are
  K-weighted, as loudness is measured (ITU-R BS.1770). The comparison
  looks at two windows after every hit where a target sounds: under the
  kick (5 to 35 ms) and after it (100 to 200 ms). A whole track's intro,
  with no targets yet, has nothing to pump. Vocals that aren't targets
  are left out of both mixes: recordings, like a remix's vocals or a voice
  whose sound has the role `vocal`, and voices that sing (REQ-BEN-19), like
  the free remix's. They ride on top
  of the pump, so it's measured in the music under them. After the kick, the median over the hits must
  be at least 2 dB down. That's about twice the smallest change in level
  people notice, so it's heard as pumping. The window under the kick is
  reported alongside it.
- **Why:** pumping is a musical choice, so it should land exactly where the
  pattern says, every time, and repeat (REQ-AUD-05). Measuring
  against the same target without the ducking shows the envelope itself,
  whatever the pad or bass is playing. The envelope can pass while nothing
  is heard, so the mix is measured too, and as loudness: unweighted, the
  level under the kick even rose a little when the targets ducked, from
  low-end cancellation. Dean couldn't hear a 6 dB dip
  released over 200 ms (2026-11-11). It changed the mix by about 0.5 dB:
  the kick masks the first 100 ms after each hit, and by then the dip was
  nearly over. A hold keeps the dip at full depth before it swells back:
  within one beat, the release can't grow much longer before the next
  kick, so a hold is how a volume shaper makes the pump last longer. A dip
  can't be heard or measured in silence: on 2026-11-14 a string pad that
  faded in on the kick read 8 ms, with the dip in place from the hit. In
  remix 1's second version the vocals are close to half the mix's
  loudness, so the same pump in the music under them would measure about
  half as much with them in. The free remix's vocals are synths that sing,
  and they ride the same way: with its talk box lead counted as music
  (2026-11-22), the verse measured 0.6 to 1.9 dB, while the build, the same
  pump with no vocals, measured 2.5 to 3.6 dB. The kick has to die away for the pump to be
  heard: a kick that stays within 3 dB of its peak for 150 ms fills the
  window after the hit with its own body. Remix 1's first kick did that,
  and silencing every target outright would still only have measured -1.1
  to -1.9 dB. Measuring all 59 kick one-shots in Dean's library against the
  rendered blocks picked one down 18 dB by 150 ms, and every block then
  passed at -2.3 to -3.9 dB (2026-11-15). A kick for a pumping track should
  be down at least 12 dB 150 ms after it hits. The way back ends at its
  highest point because a dip can start to fall just before its hit, as
  Renoise draws it a tick early (REQ-REN-11), and that fall belongs to the
  next dip, whose speed is checked on its own. Counted as the last dip's way
  back, it failed the remix's Renoise takes at the kick pushed onto the last
  eighth: a 3.7 dB step half a millisecond before the next kick, with the
  bass's own level steady (2026-11-21). One blend of 66 failed for a bass note
  that ended on the kick: the last half millisecond of its tail, at -67 dBFS, read as
  a dip of 0 dB. Two others failed for a shaker: one stroke's tail ended as the gain
  came down, and the 11 ms of silence before the next counted as the dip's own
  (2026-12-26). Pumping stays Dean's production
  sound, and it isn't every track's: Dean wants Acid clave to have "less EDM
  vibes and more timeless rave classic" (2026-12-23), and producers name an
  obvious pump as what makes a track "sound like an EDM record"
  (docs/research/warmth-and-depth.md). Its kicks also come 350 to 470 ms apart,
  so 24 dB over 430 ms never let its bass back up: 24 of 120 dips ran their
  course. There only the low end ducks, by less and for as long as the kick
  lasts.
- **Verify:** test

### REQ-BEN-13: Triplet grids and feel
A drum voice's grid has 16 steps (sixteenths) or 12 (eighth-note triplets,
three to a beat). Both kinds can play in one score: their beats line up,
and their subdivisions don't. `swing` moves sixteenths only. The score's
`feel` places the triplets. It gives the lengths of a beat's three pulses as
shares of the beat, and is even (`[1, 1, 1]`) unless the score says
otherwise. Each triplet voice gets a feel check: the mean measured position
of its second and third pulses within their beat must be within 0.005 of a
beat of where the feel puts them. A declared variant can change a voice's
`grid` or the score's `feel`, for an A/B. In Renoise, a song with a triplet
voice runs at 12 lines per beat, so sixteenths fall every 3 lines and
triplets every 4. Both sit on whole lines, and only swing and an uneven
feel go in the delay column, where Dean can see and change them.
- **Why:** West African bell patterns, and the drums that play around them,
  are ternary, and techno is binary. Track 1 fuses the two, so a score has
  to hold both in one bar without rounding either into the other. Even
  triplets aren't the whole story either. In measured performances of
  Malian drumming, the three pulses of a beat are consistently unequal,
  long-short-short at about 41:31:28 (Polak and London, 2014). That lean is
  much of what makes an ensemble sound played rather than programmed.
- **Verify:** test, measure

### REQ-BEN-14: A pass is a pass
`mph bench render` (named benchmarks or `--all`) renders a take only when a
render could come out different and its rating (REQ-FBK-06) doesn't hold it:
- it has never been rendered, or its stems are asked for and its newest
  render is a trial (REQ-BEN-26);
- or it isn't resolved, and since its newest render something that shapes
  it has changed: the take's score, the engine, the audio settings, or the
  code that renders and measures it (every module a render runs but those
  that choose its sounds, rate it or decide whether it renders, with the
  SuperCollider synth definitions and the Renoise bridge), which each
  report records as one digest, `inputs`; or, for a take that chooses its
  sounds afresh (REQ-BEN-15), the sounds it would choose now. Comments,
  docstrings and formatting don't count as changes.

A resolved take is skipped whatever changed. The others are skipped when
nothing changed, and the output says why each was: resolved, unresolved and
waiting for a change, or waiting for a rating (not rated yet, or rendered
again since it was rated, REQ-FBK-06). A failed measurement or new
feedback doesn't render a take again on its own, because the render would
come out the same. `--force-rerender` renders the takes asked for anyway. A
report written before `inputs` existed has none, so its take renders once
more unless it is resolved. A take whose audio was pruned is still skipped,
and the page renders it again on demand (REQ-RET-06). Chance isn't a change:
a take with a voice that plays by chance (REQ-AUD-05) follows the same rule,
and `--force-rerender` is how to hear another performance of it.
- **Why:** Dean, 2026-11-12: "A pass is a pass". A benchmark he has passed
  is stable, and `mph bench render --all` must leave it alone. Dean,
  2026-11-13: a resolved take renders again only when forced, and an
  unresolved one when something changed; otherwise it "just NOPs out".
  Renders repeat (REQ-AUD-05), so rendering with nothing changed only
  spends minutes making the same file, or for a take that plays by chance,
  another performance nobody asked for (ADR-0016). Kit choice isn't in `inputs`,
  so for a take that chooses afresh mph compares the sounds it would pick
  now with the ones it used: a new sample or a better search still reaches
  a failed take. mph's own limiter (REQ-MST-08), Surge XT's patches and the
  SuperCollider mix were left out of `inputs` until 2026-12-13, so a change
  to them alone wouldn't have rendered a take again: a test now walks every
  module a render runs.
- **Verify:** test

### REQ-BEN-15: A passed take keeps its sounds
When a take whose standing rating is a pass (3 stars or more, REQ-FBK-02)
renders again, each voice keeps
the sound that render used if the voice still asks for the same thing (its
role, words, synth, pick and pinned hash, which every report now records)
and the sound is still on disk. A voice is chosen afresh (REQ-BEN-05) only when its
request changed or its sound is gone. A report from before requests were
recorded keeps its sounds. The report says which sounds were kept.
Failed (0 to 2 stars) and unrated takes choose afresh.
- **Why:** catalogue search keeps getting better (ranking, labels,
  analysis), and any improvement can change which sound wins. A pass is for
  the sounds Dean heard, so a better search must not swap them out from
  under his rating. The same sounds and the same inputs give the same
  score hash, so his rating still stands after a render. To try another
  sound, change the voice's request in the score, which is a change he can
  see and judge.
- **Verify:** test

### REQ-BEN-16: Fresh takes: sounds an agent picked
A voice's sound can pin one catalogue sound by its hash, with why it was
picked: `sound = { role = "kick", hash = "<its 64 hex digits>", why = "..." }`.
The render plays exactly that sound, and the report and the listening page
give the reason. If the sound isn't in the catalogue here, isn't on disk,
can't be played as it is, or rings rather than hisses where a noise-like
role wants a hiss (REQ-BEN-05), the voice searches by its role and words as
usual (or falls back to a synth), and the report says what happened to the
pick, and what is wrong with any other file of it that is here. After the
sounds, it names every voice whose pick didn't play. A pinned
sound names its role, for its level (REQ-BEN-09) and that
search, and gives its reason. A sound pins a hash or asks for a synth, not
both, and a synth can carry a `why` too. The `synth-kit` take ignores pins.
A score's hash covers its pins, not their reasons.

A pinned sound can say more about its recording:
- `from`: where it came from, as its source and its id there, such as
  `from = "freesound 331047"`. `mph projects fill` fetches it by that id
  (REQ-PRJ-05). When the exact file isn't here but another file of the same
  sound is, such as its public preview, that one plays before any search
  does, and the report says so. The score's hash leaves `from` out, as it
  does the reason, since neither is heard.
- `start`: how many seconds into the recording the sound starts, such as one
  word of a spoken line, or past the silence before a note. It fades in over
  1 ms so it doesn't click, its level is measured from there on, and a cymbal
  is judged by its hiss (REQ-BEN-05) from there too. A search that looks for
  something in its place never plays the same recording from its beginning,
  which is another sound.
- `end`: where in the recording a note on it stops at the latest, for a voice that
  plays notes on one phrase of a longer take (REQ-BEN-25).
- `bpm`: a break's own tempo, which its slices are cut by and sped up from,
  for a loop the catalogue hasn't measured or has read at half its speed.
- `root` and `cents`: the note it sounds at, for a voice that plays notes on
  it, and `chord`: the notes it holds, where it is a whole chord (REQ-BEN-25).
- `cuts`: the pieces of it a chop plays (REQ-BEN-27).

They are true of that recording alone, so a sound the search finds in its
place has none of them, and nor has one that a variant plays instead.

A benchmark's `fresh-take` is the score as written, with sounds an agent
picked by exploring the catalogue through the query channel (REQ-QRY-12)
rather than the first hit of the fixed search the other takes use. It
differs from the benchmark's other takes in at least one voice. Where a
synth suits a voice better (Dean preferred the synth shaker on BM-AFRO-01),
the fresh take asks for it, with why.
- **Why:** Dean's ideas 1 to 14 (2026-11-13), one per benchmark: "Exactly
  as before, but use the latest functionalities like MCP server, etc to
  make choices". A passed take keeps its sounds (REQ-BEN-15), so a better
  search never reaches the takes he has heard, and a fresh search alone
  changes little (no take would pick other sounds on his catalogue). Pinning
  by hash keeps renders repeatable (REQ-AUD-05): the choice is made once,
  saved in the score with its reason, and Dean hears it next to the takes he
  has rated. Issue #31 automates the picking later. A hash alone names a file
  that only one computer has. With where it came from, a fresh clone can
  fetch the sound and hear what Dean hears. A Freesound original and its
  preview are two files with two hashes, and the original needs a sign-in
  where the preview needs only a key, so either one counts (2026-12-22). What a
  score says of one is true of the other: 18 originals measured beside their
  previews start together to 0.02 ms and are as loud to 0.2 dB (2026-12-30). A
  crash 5.9 s into a drum fill was turned down as a whistle (REQ-BEN-05), and
  the search that followed found the same recording and played the fill from
  its beginning: Dean got both Rave roots tracks with no crash where their
  sections start (2026-12-26). The report had said so, at the end of one line of
  forty, and nobody read it, so what didn't play has a line of its own.
- **Verify:** test, listen

### REQ-BEN-17: Patterns longer than a bar
A voice's rows can hold several bars, separated by `|`: a drum grid, and a
melodic voice's `notes`, `gate`, `accent` and `slide`. Every bar of a row
has the same number of steps (16, or 12 for a triplet grid), and all of a
voice's rows have the same number of bars. The pattern repeats from its
first bar, counted from the score's bar 1, so bar *n* plays the pattern's
bar ((*n* - 1) mod its length) + 1, and an excerpt plays what its track
plays there (REQ-TRK-03). A one-bar row reads as before, with no `|`.
- **Why:** Love Train's harmony changes every bar (Cmaj7, then Fmaj7), so a
  bass line or a chord part needs at least two bars, and drum parts get
  their fills and turnarounds every four or eight bars. Counting from the
  track's bar 1 keeps a pattern in step with the harmony wherever a block
  starts.
- **Verify:** test

### REQ-BEN-18: Chords
A melodic voice can play a chord on every note: `chord = [0, 3, 7, 10]`
lists the chord's notes in semitones above each note of `notes`, so one
shape moves with the line. In SuperCollider every note of the chord is a
synth voice of its own, started, slid and released together, and an accent
accents the whole chord. The voice's level (REQ-BEN-09) is measured on the
whole chord, and the aliasing probe (BM-BASS-01) plays its first note alone.
- **Why:** Detroit stabs and strings move one chord shape in parallel, the
  "chord memory" BM-KEYS-01 describes, and remix 1's stabs and strings play
  Love Train's two chords that way. One synth per note is how SuperCollider
  users play chords, and it keeps each note's oscillators band-limited.
- **Verify:** test

### REQ-BEN-19: Sung syllables
A melodic voice can sing. A `syllables` row gives every note that starts
its syllable: a vowel (`a`, `e`, `i`, `o` or `u`), after a consonant (`h`,
`y`, `w`, `l`, `m`, `n`, `d` or `b`) or none, or `m` alone for a hum, with
`-` on every other step: `syllables = "- - - - o - ye - a - - - la - - -"`.
A note slid into keeps the syllable it glides from, so its step holds `-`.
The singing synths (`mph_singer`, a formant voice; `mph_vocoder`, a
vocoder whose modulator is that voice; and `mph_talkbox`, a talk box: a
synth through the same formants, a mouth opening into each vowel) shape
each note's vowel and consonant from it, and any other synth ignores it. A note on the same pitch
and accent with another syllable is another sound: it gets a template of
its own (REQ-BEN-01), and a sample and instrument of its own in Renoise
(REQ-REN-09).

A note's noise (its breath, a consonant's burst, a waver in its pitch) is
seeded as a drum hit's is, and every sounding note has a random generator
of its own, so every note of the same sound is the same and renders stay
bit-identical (REQ-AUD-05). The probes of BM-BASS-01 turn a singing voice's
breath, waver, hiss and vibrato off: the aliasing probe measures what is
between its harmonics, and the glide probe the pitch a slide lands on. The
aliasing probe's note also comes up in 50 ms, whatever the voice's `attack`,
because a slow swell spreads each harmonic and would read as aliasing.
- **Why:** the free version of remix 1 (issue #68) needs a soulful lead
  and group answers with no recording, and Dean asked for a formant lead
  and a vocoder lead (2026-11-15). Vowels are what make a synth line sound
  sung: a formant synth moves its formants from one to the next, and a
  consonant marks where a syllable starts. A wordless soul line (oh, yeah,
  la, ooh, a hum) uses only sounds these synths make clearly, and its
  vowels carry the soul phrasing without words that a synth would slur.
- **Verify:** test, measure

### REQ-BEN-20: Played, not programmed
A voice can play like a person rather than a machine: some notes missed,
some struck twice or fumbled, and every note a little early or late. A drum
grid takes four more symbols:

| symbol | what it plays |
|---|---|
| `g` | a ghost note: a hit at 45%, felt more than heard |
| `?` | a maybe note (80%): it plays in a share of its bars, `maybe`, which is half unless the voice says otherwise |
| `d` | a double tap (80%): the hit, then a second strike at 60% of it, half a step later |
| `f` | a fumble (80%): a hit at 70%, 10 to 30 ms late |

A voice can also give every note it plays a chance of being missed
(`drop`), double-tapped (`double`) or fumbled (`fumble`), each from 0 to 1,
and move every note up to `nudge_ms` early or late (10 at most). A melodic
voice's gate takes `?`, `d` (the note struck again and held on) and `f`, and
the same chances. A break and a clip take none.

Each roll is drawn from the score's seed, the voice's name and the note's
place in its track, never from the order the notes come in. So a take
repeats (REQ-AUD-05), an excerpt plays what its track plays in those bars
(REQ-TRK-03), and raising a chance only adds to what it already gave. A
voice's strikes keep their order, at least a 64th note or 25 ms apart,
whichever is longer: a nudge or a fumble stops short of the voice's next
note, and a second strike that wouldn't fit isn't played. A score's
`chance = false` leaves nothing to chance: every written note plays in its
place, the voices' chances do nothing, and a fumble is always 20 ms late.

The checks expect what chance gave. A missed note isn't looked for, a
second strike is timed like any hit (REQ-BEN-01) but its level isn't
checked, every strike of a voice that chokes another cuts it short
(BM-DRUM-06), and swing and feel
(REQ-BEN-13) are measured where the notes were written, before a nudge or a
fumble moved them. The report says, for each voice that plays by chance,
how many notes it played, missed, doubled and fumbled, and the furthest it
nudged one.
- **Why:** Dean, 2026-12-12: "lets lean into syncopation in music theory and
  even missing certain notes, double tapping or fumbling certain notes for
  musical effect", after hearing that the free remix's Bells take was still
  "too regular". Players miss, double and drag notes, and people who program
  patterns add them on purpose: Renoise has a command that plays a line by
  chance (`Yxx`) and one that strikes a note again (`Rxy`). Drawing each
  roll from the note's place is what lets an excerpt and its track play the
  same performance, and a roll that repeats keeps Dean's rating on what Dean
  heard (ADR-0016). Measuring swing where the notes were written keeps that
  check about the groove, not the dice. A second strike starts while the
  first still rings, and the level measure can't take the two apart: in real
  SuperCollider renders, a kick's second strike read 0.14 louder than scored
  and an acid note's 0.11 (a hit may be 0.1 off). A 64th note is one line at
  16 lines per beat, so the gap gives every strike a line of its own in
  Renoise (REQ-REN-06).
- **Verify:** test, listen

### REQ-BEN-21: How syncopated each part is
Each report gives the syncopation of every voice that plays notes on a
grid, and of the drums together, per bar on average over the bars each
plays in. It is Longuet-Higgins and Lee's measure. Every step of a bar has
a weight: the downbeat 0, the third beat -1, the second and fourth beats -2,
the eighth notes between them -3 and the sixteenths between those -4 (on a
triplet grid, the two triplets inside each beat are -3). A note syncopates
when no note starts on a heavier step before the voice's next note, by how
much heavier the heaviest such step is. A missed note is silence, and a
double tap's second strike and a note slid into aren't new notes. A pattern
wraps round from the take's last bar to its first. The drums together are
the sum of their parts' numbers. The number is reported, not judged: no take
passes or fails on it, and the query channel shows it with the rest of the
report.
- **Why:** Dean, 2026-12-12: "lets lean into syncopation in music theory".
  An agent can only lean into what it can see. Longuet-Higgins and Lee's
  measure (1984) is a standard one in rhythm research: Fitch and Rosenfeld
  (2007) graded rhythms with it, and listeners tended to lose the beat on
  the most syncopated. More isn't simply better: in Witek and colleagues' study
  (2014, PLOS ONE), medium syncopation made people want to move most, and
  pleased them most, and both low and high scored lower. So the number is
  for comparing takes and parts, and Dean's ear decides. A backbeat alone
  scores 3 a bar (each clap is followed by a silent beat that is heavier),
  so the number means most next to another take's. The drums heard as one
  rhythm would hardly ever score, because a steady kick and hats fill every
  strong step, so their parts are added instead: each pulls against the beat
  on its own.
- **Verify:** test

### REQ-BEN-22: Each part syncopates in its own way
A score that leans into syncopation, as Dean asks of every score (2026-12-12),
syncopates each part by its class and keeps one part steady for the rest to
pull against (docs/research/syncopation-by-instrument.md):
- **Kick:** the pulse. Four to the floor stays locked, with no chance on it;
  it syncopates only where a phrase turns, with a skip or a push in the
  phrase's last bar.
- **Backbeat** (clap or snare): stays on 2 and 4; a ghost note or a pickup
  leads into a new phrase.
- **Closed hats and shakers:** the sixteenths' motor. They syncopate by the
  steps they leave open (the backbeat for the clap, a beat at a phrase's
  end) and by where their accents fall, and they are the first parts to play
  by chance (REQ-BEN-20).
- **Open hats and cymbals:** the offbeats (an open hat on each "and" is
  house's own syncopation), or an uneven figure such as 3-3-2 against the
  kick's even pulse.
- **Percussion** (rim, toms, congas, cowbell): counter-figures against the
  kick from the clave family (3-3-2, the son and rumba claves), over one or
  two bars.
- **Bass:** answers the kick. It leaves the kick's strongest beats to it and
  plays the weak sixteenths between, and it pushes a chord change a
  sixteenth early, held over the bar line.
- **Chords and stabs:** on the offbeats around the backbeat, or the
  Charleston figure (the beat and the "and" of 2), not on every beat with the
  kick.
- **Pads and strings:** syncopate where they change: a chord pushed an
  eighth ahead of its bar and held across the bar line, or bowed again on
  the "and" of 2.
- **Lead, horn and melody:** anticipate: a phrase's last note, or the note of
  a strong beat, comes an eighth or a sixteenth early, and entries fall on
  weak beats.

A push is written only into a bar inside a section, such as the second bar
of a two-bar pattern whose sections start on odd bars: a note pushed out of
a section that leaves the part out isn't played, and the section's first
beat would be left empty. Each part's number (REQ-BEN-21) is read against
its class, not against the other parts: a bass between the kicks scores high
alone while the two together fill every sixteenth. Moderate, idiomatic
figures, not every note moved: a part that is already syncopated by its
class (an offbeat open hat, offbeat stabs, a clave) keeps its figure.

A beat made for Dean to hear is a phrase, not a bar: over four bars or eight, with a turn
at its end in the ways above, unless one bar is the point of it (REQ-BEN-29).

A track is played and syncopated by default: its masters (REQ-MST-06) are
rendered from its played parts, syncopated this way and with its players'
chances (REQ-BEN-20), and a take with every note as written
(`chance = false`) is kept only as a reference, as the free remix of Love
Train keeps its `as-written` take.
- **Why:** Dean, 2026-12-12: "include syncopation to all instruments
  (research how best to syncopate each class of instrument individually)",
  as method for every use of the repo. Low sounds carry the timing: listeners
  hear an early note in a low voice more clearly, and their tapping follows
  it (Hove and colleagues, 2014), and the bass drum is electronic dance
  music's source of metrical stability, with uneven figures such as 3+3+2
  set over it (Butler, 2001). In house tracks with the kick held steady, a
  bass line with notes on weak steps and rests on strong ones raised the
  urge to move, as long as its low end was strong (Duncan and Orgs, 2024).
  Moderate syncopation raised groove more than none or the most, and in a
  melody, anticipating a phrase's last note worked, where moving every note
  an eighth early did less (Sioros and colleagues, 2014); musicians making a
  melody groove put more notes on faster levels and syncopated them, and
  their micro-timing didn't predict groove (Madison and Sioros, 2014).
  Moderate syncopation increases groove "only for certain syncopation
  patterns", and pseudorandom syncopation did less than the originals
  (Sioros and colleagues, 2022), so parts take their class's idiomatic
  figures, not random shifts. A rock melody's syncopations are mostly
  anticipations of the beat a note belongs to (Temperley, 1999). The
  tresillo and claves are the maximally even patterns that dance music took
  from Afro-Cuban music (Toussaint, 2005). In disco, the piano and bass play
  "on the half beat either side of the drum hit", leaving the snare room
  (Attack Magazine, 2013). Having heard the free remix's block both ways,
  Dean: "Out of those two, I prefer 'Played' ... in future we should opt
  for syncopated" (2026-12-12). Dean's own version of BM-DRUM-02, one bar from start to end
  under sixteen hats all as loud, got 2 stars though it swings by 75%, the most there is:
  "Not enough swing or groove or syncopation, which is what makes the Jersey Shuffle
  interesting. Don't repeat the same bar over and over for a phrase, make some variation"
  (2027-01-01).
- **Verify:** test (the free remix of Love Train: every part syncopates,
  none less than in remix 1, the kick least, with four to the floor in three
  bars of four, the clap on 2 and 4, the bass off beats 1 and 3 with its push
  held over the bar line, the strings' second chord an eighth early; both
  its masters play by chance, and only its `as-written` take doesn't);
  measure (REQ-BEN-21 in every report); listen

### REQ-BEN-23: A SuperCollider take carries its code
A SuperCollider take's render folder holds `supercollider/`, the code that
renders the take in SuperCollider alone, without mph:
- `synthdefs.scd`: every synth, as rendered: mph's own `synthdefs.scd`,
  with two lines changed so that `<id>.scd` can load it into a running
  sclang. With `~mph_synthdefs` set, it writes the synths to that folder and
  leaves sclang running; run as mph runs it, it writes them to the folder
  it is given and exits. mph's own file stays as it is, since its text names
  the compiled synths' folder, and so every SuperCollider take's score hash.
- `score.scd`: the take's non-realtime score, a bundle a line, each an
  sclang array of its time in seconds and its OSC messages: every hit and
  note as a `/s_new` of its synth with its arguments, every release, choke
  and slide, and the mix's synths and automation. A sample file is named
  from the take's bundle, `samples/<voice>/<file name>`, and the synths'
  folder as `synthdefs`.
- `<id>.scd`: run it in SuperCollider, or as `sclang <id>.scd` in its own
  folder or from another. It compiles the synths into
  `supercollider/synthdefs`, reads the score, and renders it with scsynth's
  non-realtime mode and the options mph uses into `supercollider/mix.wav`.
  For a score with a mix that is the master before mph's limiter and
  delivery, the take's `master.wav`. For a score without one, scsynth writes
  each voice to its own pair of channels, into `supercollider/voices.wav`,
  and `mix.wav` is their sum, as mph's master is.

The score holds the master's own pass: for a mix, the second pass, which
renders the master alone (REQ-MIX-04). mph's limiter (REQ-MST-08) and
delivery (REQ-AUD-03) aren't code here: the bundle's README gives what they
did, from the take's report. sclang turns a time into an OSC time tag by
truncating it, where mph rounds it, so `<id>.scd` adds half a tag's unit to
each time rounded to its tag: the code's tags are mph's, for any time
written in the score.
- **Why:** Dean, 2026-12-13 (REQ-FBK-09): a take's bundle should let its user
  "run their take in respective software, and have full ability to make
  edits (e.g. In Renoise its a UI, in Supercollider its code referencing
  samples where applicable)". mph builds a SuperCollider render as OSC
  messages for scsynth (ADR-0002); written out as sclang, the same messages
  are code a SuperCollider user can read, change and run. One bundle a line
  keeps a whole track's score readable and quick to load: sclang compiles
  each line on its own.
- **Verify:** test (the score read back is mph's score, path for path;
  with the real SuperCollider, `sclang <id>.scd` renders a mixed take's
  `mix.wav` equal to its `master.wav`, sample for sample, and an unmixed
  take's voices equal to its stems, also when it plays a recording and is
  run in its own folder, where until 2026-12-22 it didn't find the recording
  and played silence; for a take mph's limiter mastered, the
  limiter at the take's settings turns `mix.wav` into its `master.wav` bit
  for bit, once rounded to 32-bit floats as mph writes it); measure (the
  free remix's code on Dean's Mac, 2026-12-13)

### REQ-BEN-24: Knobs that turn
A voice's `knobs` table turns its synth's controls over the track, as an
`automate` table moves its strip's (REQ-MIX-03):
`knobs = { cutoff = [[17, 300], [25, 2400]] }`. Each control it names gets a
list of `[bar, value]` points. A frequency (`cutoff`, `tone`, `low`, `high`,
`brass`, `shine` and a bell's `freq`) turns evenly in octaves, and everything
else evenly in its own units. Two points on one bar are a jump. An excerpt
(REQ-TRK-03) plays the turns of its own bars.

Each note starts with every knob where it stands on the note's step, and a
note that is slid into takes them where they stand there. While a note is held
its knobs keep still: what moves inside a long note is its strip. A control
the synth hasn't got is an error that lists those it has, unless the synth is
standing in for a recording that isn't here, which turns the ones it can. A
note's pitch, its level and what else mph sets on every note are no knobs. A
sample that is struck has its player's: `dur` (how many seconds of it play),
`rate` (how fast), `attack` and `release`. A break's slices and a song's clips
have none.

A struck sample's voice can also set `rate`, `attack` and `release` once, in
its `params`: a loop recorded at another tempo is on the beat at the track's
tempo over its own, and it plays that much higher or lower. A struck voice's
`seconds` is `dur` set once: the most that each of its hits plays. A synth keeps to
both as a recording does, whether it stands in for one or not, in either engine.

mph checks a turning voice as it checks any other (REQ-BEN-01). Every setting
a note starts at has a template of its own, rendered in a pass apart from the
other voices', since one line can have hundreds. Its accents and its level
are measured with the knobs at rest, at the score's `params`. A 303's `drive`
is probed for aliasing at the line's own highest note and as far as its knobs
go (REQ-AUD-04), beside the clean probe every synth has.

Only SuperCollider turns knobs so far, so such a score has no `renoise` take.
- **Why:** a 303 line is its knobs: the same sixteen notes are a different
  part with the filter shut, open or screaming. Until now a track could only
  move the filter after the synth, on its strip, so the acid itself stood
  still. Dean, 2026-12-22, on Acid clave's first version: "We can get more
  twisty with the effects and acid knobs too." Set note by note, the turns
  repeat exactly and every note has a setting its template can match. A
  sample's speed as a knob had to be written point by point for something that
  never turns: Acid clave plays a saxophone, a conga and a shaker that were
  each recorded at their own tempo (2026-12-23). Its electric piano's stabs last
  0.28 s, and for someone without the recording mph's own rang for 1.2 s, one
  chord over the next, until a synth kept to `seconds` too (2026-12-23).
- **Verify:** test (with the real SuperCollider: a 303 with every knob turning
  passes every check), listen

### REQ-BEN-25: A recording as an instrument
A melodic voice can play its notes on one recording. Its sound pins the file
(REQ-BEN-16) and gives its `root`, the note the recording sounds at, and its
`cents`, how far above that note it really is (up to 100, negative when it is
under it). SuperCollider plays the recording faster or slower for each note.
Its params are `attack`, `release`, `cutoff` and `resonance` (a low-pass
filter, open unless set), `accent`, `glide`, and `loop` (1 to go round for as
long as a note is held). A slide glides, and a chord plays one copy for each
of its notes. Where the sound says its `end`, a note lasts until the recording gets
there, however long it is held: sooner the higher it is, since it plays faster.

A recording of a whole chord says which notes it holds: `chord = [-5, 0, 3]` is a
minor triad with its fifth at the bottom, in semitones from its `root`. The
recording plays the same with it or without.

Without the recording, the voice plays its role's own synth. It isn't searched
for, because no label says which note a sound plays. Where the recording was a
chord, each note of the voice is that chord, a synth for each of its notes
(REQ-BEN-18), and a synth that is a chord by itself, such as mph's electric piano
or its rave stab, plays one note alone for each. It has no aliasing
probe: that looks for energy between one note's harmonics (REQ-AUD-04), and a
recording has plenty of its own. Only SuperCollider plays one so far, so such
a score has no `renoise` take.
- **Why:** Dean, 2026-12-22: "include some vocals and a voice/instrument from
  freesounds". A pack with a sample for every note is rare there, and one
  good note is easy to find: Acid clave's thumb piano is one soft C5, and its
  strings are one long note each of a cello, a viola and a violin section. An
  acoustic note is rarely in tune to the cent, and one that is 15 cents flat
  sounds wrong beside a synth, so its pitch is measured once and written down.
  A rave stab is a chord on a sampler: Rave roots plays recorded major and minor
  chords of a real piano (2026-12-26). In their place mph's electric piano played
  its own minor seventh for all of them, single notes too, so a major chord
  clashed for anyone without the recordings. One sung line is often a piece of a
  take with more of them: a third higher, All night long's would have gone on into the
  first word of the next one (2027-01-01).
- **Verify:** test (with the real SuperCollider: a recording 11 cents flat
  plays its tune within 4 cents, and with recordings missing each voice sounds its
  recording's own notes and no others), listen

### REQ-BEN-27: A break chopped the jungle way
A break can be chopped on sixteenths instead of eighths. Its `chop` is a
row of 16 steps a bar with the number of the slice that starts on each step
(1 to 8, the loop's first bar in eighths, each cut at its hit), or `.` where
none does. It can be several bars long and repeats from bar 1, as a pattern
does (REQ-BEN-17). Four more rows, written the same way, say how each slice
plays:
- `pitch`: how many semitones it is played up (`+3`) or down (`-5`), up to
  12 either way, as a sampler plays it: faster and higher, or slower and
  lower.
- `reverse`: `R` plays it backwards, from its end to its start.
- `roll`: 2, 3 or 4 strikes it that many times in its sixteenth, evenly,
  each from its start: a 2 rolls it in thirty-second notes. Strikes come at
  least a 64th note or 25 ms apart (REQ-BEN-20), so a 4 needs a slow enough
  tempo.
- `soft`: how many dB quieter it is struck, from 1 to 24, as a drummer's
  ghost notes and the first strikes of a roll are.

A mark falls only on a step where a slice starts. A slice plays until the
voice's next strike or to its own end at its own rate, whichever comes
first, so a rest after it is silent once it has run out. A chopped break
takes no chances, as a break's slices don't.

A chopped slice has the whole of its hit and nothing of the next one. It is
cut just before the greatest rise in level within 30 ms of its eighth, where
10 ms of sound stands furthest above the 10 ms before it, in the whole sound
or in its top, since a hat over a kick's ring shows only there. The rise has
to end within 12 dB of the loudest nearby, so a soft stroke just before a hit
isn't taken for it, and to be 6 dB or more; where none is, the slice is cut on
its eighth. It ends at the next slice's cut, and slice 8 at the next bar's
first hit. A row of `slices` keeps the cuts it had when Dean rated its takes,
at the strongest rise of a single millisecond.

A break's sound can say where its recording is cut instead: `cuts` on a pinned
sound (REQ-BEN-16) lists up to 16 pieces, each `[start, end]` in seconds into it
and none over another. Slice 1 is the first of the list, wherever in the recording
it lies, so a chop can play any hit of a long take, as a sampler's pads do. The same
piece can be listed again, for a break with one good kick where a chop has four. A chop
that plays a piece past the last is an error, and so are cuts with no chop, nor
row of `slices`, to play them. Cuts are true of that recording alone. Any other
break is sliced in eighths, and so is mph's own, with slices 9 to 16 the same as 1
to 8. A score whose second kick is at 9 and second snare at 11, where the first
ones are 1 and 3, so plays on any break.

`scripts/break_strokes.py` finds the strokes of a break, each where its level rises 6 dB
or more, measured as above, and says where each starts and ends and what it sounds like.
A stroke starts half a millisecond or a little more before its hit, and leaves out a softer
one that comes just before that. It ends where the next one starts, or up to 10 ms before
that, at the last place from where it can be played backwards without a click. The script
writes `cuts` from them for sixteen pads in that order, and says of a score's own cuts how
far into its stroke each pad starts, and which run into the next stroke or click. It only
reads, and opens the catalogue as REQ-QRY-02 says.

`tune` in a chopped voice's `params` tunes all of the break at once, in semitones
from the pitch that fitting it to the tempo gives it, as a sampler's tuning knob
does: a break played at 160 BPM that was recorded at 97.5 is 8.6 semitones up,
and with `tune = -4.6` it is 4 up. Its hits play that much longer or shorter
and start where the chop says all the same. Where a score cuts its recording, it is
that recording it tunes: any other break plays as the tempo fits it.

Each engine plays it the way its own users chop a break. SuperCollider
plays each strike from the slice's start at the rate that fits the break to
the tempo, times 2^(semitones/12), and a reversed one from the slice's end
at the same rate backwards, ending at its start; the 1 ms fades of
BM-DRUM-09 keep every edge free of clicks. Renoise plays sliced instruments,
one for each pitch and direction (REQ-REN-16). Without a loop to chop,
`mph_break` plays the chop's slices and rolls on mph's own drums
(REQ-BEN-05), but not its pitches or reversals, which it has nothing
recorded to turn round.

Measured: every strike's timing (REQ-BEN-01), each roll's included, and
every level but a roll's later strikes, which start while the strike before
them still rings, as a double tap's second strike does (REQ-BEN-20); clicks
at every slice edge; and each pitched or reversed slice. That slice, alone
and dry (its template), is compared with the same slice cut from the
recording and pitched and reversed by mph: the correlation of their shapes
below 4 kHz, at the best lag within 5 ms, is at least 0.9, and higher than
against the slice played plain or the other way round. A stand-in plays no
recording, so it has nothing to compare.
- **Why:** Dean's idea 15 (2026-11-13), a jungle take of BM-DRUM-09: "More
  varied chops and pitches, echoes, other effects... take the leaf out of
  the Jungle and Jungle Techno genre's book." Jungle producers cut breaks
  into hits on Akai samplers, sequenced them on sixteenths, pitched single
  hits up and down, played them backwards and rolled snares in
  thirty-seconds into a new phrase
  (docs/research/jungle-and-oldskool-tech-house.md). Eight slices on eighth
  notes can only put the break in another order. An engine that pitched or
  reversed a slice wrongly would still match its own template, so the
  timing check can't tell; the recording, changed by mph, is the reference
  instead. Below 4 kHz, because a sampler tunes in steps (Renoise's are
  1/128 of a semitone), and above it so small a step turns a hat's fizz
  round while the slice still sounds the same. Measured on a made-up break
  and on a live kit (2026-12-26): SuperCollider's pitched and reversed slices
  scored 0.997 to 1.000, and one as far out of tune as Renoise's steps can
  leave it would score 0.98 or more. A quarter of a semitone out, a slice
  scores 0.80 to 0.91 on the made-up break and under 0.4 on the live kit,
  whose snares are nearer noise; half a semitone out (the tempo's fit left
  out), 0.81 at most; and the wrong way round, under 0.1. Time-stretching,
  which jungle producers did too, is left for later. A chop takes a hit away
  from its neighbours, so one cut late loses its crack, and the slice before
  it ends on it. The first render on a live kit (Tama_2_breaks, the one Acid
  clave plays; 2026-12-26) showed this: a real drum gets louder in bursts
  for some 25 ms after it is struck, so the strongest single millisecond came
  12 to 26 ms into five of the bar's eight hits. In a row of `slices` most
  slices follow in the recording's order, where a late cut isn't heard.
  Dean, 2026-12-26, on that break alone: "These don't cut it. Look into rave
  history from late 80s and early 90s for their techniques." The makers of those
  records laid single hits out on a sampler's keys, from wherever in a record the
  best ones were, and tuned them by ear (docs/research/rave-production.md). One bar
  of eighths has at most two snares, each with the hat that came with it, and the
  same snare every time is what a machine sounds like. The strength each hit was
  played at is what makes a pattern of them groove, so a slice can be struck softer.
  The Think break has one kick with nothing else struck on it (measured 2027-01-02), and a
  chop that any break can play has kicks on four of its slices. Cuts worked out by hand for
  the two live breaks of Rave roots started 5 to 28 ms into their strokes, and no check of a
  render can hear that, since each slice is compared with itself. A snare that BM-DRUM-09's
  funk break plays backwards was cut half a millisecond into the next hit, so it began on
  that: in Renoise, which starts a slice at once, a click 11 times the jumps around it, where
  3 is the limit. SuperCollider's fades had hidden it (2027-01-02).
- **Verify:** test (hits like a live kit's, early, late, growing after they
  start and over a kick's ring, are each cut at their start; with the real
  SuperCollider, a pitched and a reversed slice each match the recording's
  slice changed the same way, and pieces cut out of order each play their own
  part of it, tuned; a piece on two pads plays alike from both in each engine;
  every stroke of a made-up break is found where it starts, and clicks neither way
  round; pads that start late, run into the next stroke or click are named), measure,
  listen

### REQ-BEN-28: The sounds of a rave
Five synths play what the rave records of 1988 to 1994 were made of. A voice asks
for one by name, or gets it for its role when the recording it wants isn't here
(REQ-BEN-05):

| synth | role | what it is, and the controls that make it so |
|---|---|---|
| `mph_sub` | sub | one sine at its note. `drop` starts it that many semitones higher and lets it fall within `drop_s` seconds, as an 808's kick does; `fade` is how long it takes to die away, 0 to hold it as long as its note; `drive` is dB of overdrive, with more on an accent |
| `mph_reese` | reese | two saws `detune` cents apart, a third an octave under them (`under`), and a low-pass that a slow wave opens and closes by `move` octaves every `move_s` seconds. Under 120 Hz both sides are the same; `width` spreads the rest |
| `mph_rave` | stab | a whole chord as one sampled sound: saws and an organ on a minor chord (`third = 4` makes it major, `chord = 0` leaves its root), kept at a few `bits`, so played lower it is slower and darker and played higher faster and brighter (`tape`) |
| `mph_hoover` | hoover | Roland's Alpha Juno and its preset "What the?": saws with a part of each cycle cut out (`pwm`), squares one and two octaves down (`under`), a pitch that falls from `swoop` semitones up, and a deep, fast chorus |
| `mph_siren` | siren | a sound system's siren: a hollow tone swept up by `depth` semitones `speed` times a second, slowing down as it goes (`slower`) |

A `crash` falls back on the ride's metal, left to ring for longer. Each is checked
as any other synth is: its accents are louder and brighter, and its notes add nothing
between their harmonics (REQ-AUD-04). That probe holds one steady note, so it leaves
out what spreads a note on purpose: a chord, a second pitch, a sweep, a sampler's grit.
- **Why:** Dean, 2026-12-26: "Combine with sub base and other sounds that combine."
  Until then a sub was `mph_bass` with its filter nearly shut, which gives a low note
  but not the drop of an 808 or a note that can be driven harder than the last, and
  a crash or a hoover had nothing to stand in for it. Where each sound comes from and
  who used it is in docs/research/rave-production.md. The recordings come first
  (Dean: "rather focus on real samples"): Rave roots plays a real Juno-2, a real JX-3P
  and a real piano, and these are what is heard without them.
- **Verify:** test (with the real SuperCollider: each plays its note in tune, louder and
  brighter when it is accented, and passes the aliasing probe), listen

### REQ-BEN-29: How much the drums change in a phrase
Each report says how many different bars the drums play in a phrase (`variety`). A phrase
is eight bars, counted from where its section starts, with a drum in every one. Two bars
are the same when the same drums strike on the same steps, and a break plays the same
pieces of itself, however loud. The report gives the number of phrases, how many of the
eight bars are different ones, as written (`different_bars`) and as chance plays them in
this take (`different_bars_played`, REQ-BEN-20), and how many times in a row one bar is
written at most (`same_bar_in_a_row`), each the mean over the phrases. A take with no
whole phrase of drums has none of it. It is reported, not judged.
- **Why:** Dean, 2027-01-01, of a version of BM-DRUM-02 at 2 stars: "Don't repeat the
  same bar over and over for a phrase, make some variation". An agent that writes a beat
  doesn't hear it, so it has to see this. The number goes with what Dean said of takes
  that day: 7.8 and 5.5 different bars as written in the rave tracks and 7.0 in
  BM-DRUM-09's jungle takes, at 5 stars each; 3.0 in BM-DRUM-11, at 3; 2.0 in
  BM-DRUM-09's first takes and 1.0 in that version of BM-DRUM-02, at 2. It isn't the
  whole of it: BM-DRUM-02 itself, one bar too, got 4 and 5 stars in December, before
  there was more to hear it beside. BM-DRUM-12, at 5 stars, is one bar as written and
  eight as chance plays it, and a style made of repetition, such as Detroit techno, needs
  fewer than jungle.
- **Verify:** test

## Drum patterns

Grid notation: 16 steps per bar, `x` hit (80% velocity), `X` accent (100%),
`.` rest, `o` open hat (80%), and the notes a player adds (REQ-BEN-20): `g`
ghost (45%), `?` maybe, `d` double tap and `f` fumble. Swing delays every
second 16th: at 58%, it lands
58% of the way through its 8th note instead of 50%. Kits come from the catalogue (909/808-style hits from the
Loopmasters techno packs, Photek hits) unless a pattern says "synth".

### BM-DRUM-01: Detroit four-to-the-floor
130 BPM, straight.
```
kick  X . . . X . . . X . . . X . . .
clap  . . . . x . . . . . . . x . . .
chh   . . x . . . x . . . x . . . x .
```
Hear: a driving, even pulse. Hats sit exactly between kicks (the offbeat
"tss"), clap on 2 and 4. Mechanical on purpose, like early Underground
Resistance or Jeff Mills.
- **Why:** the reference groove. If this isn't tight, nothing else will be.
- **Verify:** measure, listen

### BM-DRUM-02: Jersey garage shuffle
122 BPM, 16th swing 58%.
```
kick  X . . . X . . . X . . . X . . .
clap  . . . . x . . . . . . . x . . .
chh   x x x x x x x x x x x x x x x x
ohh   . . o . . . o . . . o . . . o .
```
Hear: the same four-on-the-floor, but every second 16th hat arrives late, so
the hats skip and bounce. Open hats on the offbeat give the Jersey and
Paradise Garage lift (Tony Humphries, Kerri Chandler).

Its `phrase` take, in Renoise, and `phrase-supercollider` change from bar to bar
(written out whole, REQ-BEN-07), at a swing of 62%, in two phrases of four bars:

    kick    a soft stroke before a beat in bars 2, 4, 6 and 8, and a push into the
            next bar at the end of both phrases
    clap    on two and four; it picks up at the end of bar 4 and fills bar 8, and
            one clap at the end of each phrase rings in a hall
    snare   soft strokes round the claps, and firmer ones to end a phrase
    rim     the line Remix 1's rim plays between the beats, over two bars
    chh     loudest on the late sixteenth of a beat, soft between, and silent for the
            last beat of both phrases
    ohh     every offbeat, and none at the end of bar 8
    shaker  from bar 5

Its hats are played a little loosely: 6% are missed, 4% double-tapped, and each up to
2 ms off (REQ-BEN-20). Its sounds are the fresh take's, and a snare, a rim and a shaker
from other takes that got 5 stars.
Hear: the same shuffle, played: every second sixteenth is later still, and the hats lean
on the last one of each beat with soft ones between. The kick slips a stroke in before a
beat, soft snares and a rim answer round the claps, and a shaker joins in bar 5. Bars 4
and 8 turn into the next phrase, each in its own way.
- **Why:** swing is the main thing that separates the Jersey sound from Detroit.
  It tests that swing is applied and measured correctly. The `phrase` takes answer
  what Dean said of their own version of this beat, one bar from start to end with the
  most swing mph has: "Not enough swing or groove or syncopation, which is what makes the
  Jersey Shuffle interesting. Don't repeat the same bar over and over for a phrase, make
  some variation" (2027-01-01, 2 stars). What the style's own studies do is in
  docs/research/forms-and-lines.md, "The Jersey shuffle".
- **Verify:** measure, listen

### BM-DRUM-03: UK garage 2-step
132 BPM, 16th swing 62%.
```
kick  X . . . . . . . . . x . . . . .
snare . . . . X . . . . . . . X . . .
chh   x . x x x . x x x . x x x . x x
```
Hear: no kick on beats 2 and 4. The kick skips, landing on 1 and the "and"
of 3, so the groove limps forward. A heavily swung hat carries it.
The snare is a garage one from the catalogue (words `garage`), as in BM-DRUM-10.
- **Why:** checks that the system handles broken kick patterns, not just 4/4.
  The garage snare: see BM-DRUM-10.
- **Verify:** measure, listen

### BM-DRUM-04: Electro syncopation
128 BPM, straight, synth (808-style from SuperCollider).
```
kick  X . . x . . x . . . X . . x . .
snare . . . . X . . . . . . . X . . .
chh   x . x . x . x . x . x . x . x .
```
Hear: a funky, robotic kick that dodges the beat (Drexciya, Cybotron). The
snare holds 2 and 4 steady while the kick pushes and pulls around it.
Its score is all synths, so it has no synth-kit take (REQ-BEN-07); its
fresh take (REQ-BEN-16) plays sampled 808-style drums as the contrast.
- **Why:** tests synthesised drums (not samples) and syncopation.
- **Verify:** measure, listen

### BM-DRUM-05: Dub techno with ghost notes
124 BPM, straight.
```
kick  X . . . X . . . X . . . X . . .
rim   . . . x . . x . . x . . . . x .
chh   . . x . . . x . . . x . . . x .
```
Rim velocities alternate 100% and 45% (ghost notes).
Hear: a soft, deep kick with a quiet rimshot dancing around it. Some rims are
barely audible, more felt than heard (Basic Channel feel).
- **Why:** tests velocity dynamics. Ghost notes must be quieter, not missing.
- **Verify:** measure, listen

### BM-DRUM-06: Chicago jack
125 BPM, straight.
```
kick  X . . . X . . . X . . . X . . .
clap  . . . . x . . . . . . . x . . .
chh   x x . x x x . x x x . x x x . x
ohh   . . o . . . o . . . o . . . o .
```
Hear: busy, jacking 909 hats with an open hat cutting through on each offbeat.
The open hat is choked (cut short) by the next closed hat.
Measured: from 11 ms after each closed hat that chokes it, until a 64th of a
beat before the open hat plays again (50 ms at most), the open hat stays at
least 60 dB below its peak. The same check runs wherever a score chokes a
voice (BM-DRUM-02, 10).
- **Why:** tests hat choke groups. An open hat ringing over a closed one is a
  classic programming error. A choke fades out rather than clicking off:
  SuperCollider's release takes 5 ms, and Renoise's note-off takes about 6 dB
  off a sample each millisecond, so an open hat still near its peak when it is
  cut is 60 dB down after up to 11 ms (63 cuts in two renders, measured
  2027-01-02). The check started at 6 ms, and four Renoise-made takes failed
  (BM-DRUM-02 and 10 synth-kit, BM-DRUM-06 renoise and synth-kit) while Dean
  passed all four by ear; then at 8, and BM-DRUM-02's `phrase`, whose open hat
  is long, failed by 0.7 dB. A hat that keeps ringing still fails. Renoise's
  Choke lifts a tick before the open hat's next note, so the note sounds whole
  (REQ-REN-13), and a tick is at most a 64th of a beat (16 ticks a line, 4 lines
  a beat or more). A closed hat used to come no nearer an open hat than a sixteenth,
  but a double tap's second strike can land 48 ms before one (REQ-BEN-20): in
  BM-LTFS-01's Renoise take on 2026-12-12, a window running right up to that
  note caught its first 1.6 ms, -9.6 dB under the open hat's peak, where the
  open hat cut before it was silent.
- **Verify:** measure, listen

### BM-DRUM-07: Tribal techno, 3 against 4
128 BPM. Kick in 4/4. Toms repeat every 3 sixteenths, and the tom cycle continues
across bar lines (the grid shows bar 1 only).
```
kick  X . . . X . . . X . . . X . . .
tom   x . . x . . x . . x . . x . . x
chh   . . x . . . x . . . x . . . x .
```
Hear: the toms seem to rotate against the kick, since the pattern only lines
up again every 3 bars. Hypnotic rather than repetitive.
- **Why:** polyrhythm is the base for the African drum layers in track 1.
- **Verify:** measure, listen

### BM-DRUM-08: Afro house clave
122 BPM. Son clave (3-2) over a 4/4 kick, with conga and shaker.
```
kick   X . . . X . . . X . . . X . . .
clave  x . . x . . x . . . x . x . . .
conga  . . x . . x . x . . x . . . x x
shaker x x x x x x x x x x x x x x x x
```
Hear: the clave's 3-2 call-and-response sits over a steady kick. Congas
answer between the clave hits, and the shaker gives constant motion with
natural, uneven velocity (±10% humanisation, seeded).
- **Why:** organic recorded percussion over electronic kick is the heart of
  the track 1 brief. Seeded humanisation tests variation that still repeats.
- **Verify:** measure, listen

### BM-DRUM-09: Breakbeat chop
130 BPM, 16th swing 57%. A catalogued break cut to single strokes and played again, as
off a sampler's pads (REQ-BEN-27), with a drum machine's kick and snare under it.
```
kick   X . . . . . . . . . x . . . . .
snare  . . . . X . . . . . . . X . . .
```
Slices 1, 6, 9 and 14 are kicks, 3, 7, 11 and 15 loud snares, 4, 10, 12 and 16 soft
ones, and 2, 5, 8 and 13 hats, as every break mph cuts to pads has them (parts/README.md):

    bar 1  1 . 2 . 3 . 8 4 5 10 6 . 7 . 2 16     soft snares on both sides of beat 3
    bar 2  1 . 2 4 3 . 6 9 . 10 6 . 7 . 8 8      the kick twice, the second softer
    bar 3  2 . 12 4 3 . 8 4 5 10 12 4 11 . 8 4   no kick; its last snare echoes
    bar 4  1 . 2 . 3 . 8 9 . 10 6 . 7 7 7 7      a roll that gets louder and higher
    bar 5  1 . 2 . 3 . 8 4 5 10 6 3 7 . 2 16     a low, soft snare before beat 4
    bar 6  1 . 2 4 3 . 6 9 . 10 6 . 7 . 11 .     a snare backwards into bar 7
    bar 7  2 . 12 4 3 . 8 4 5 10 12 3 11 . 11 4  no kick
    bar 8  1 . 2 . 3 4 9 . 2 4 11 . 6 . 7 .      its second snare half a beat early, and a
                                                 last one that falls and echoes

A machine's hats join from bar 5, and its kick stays out of bars 3 and 7.
Its break is the Think break the jungle takes play, tuned to less than two semitones
below its own pitch: fitted to 130 BPM it would be almost five below. Its fresh take
(REQ-BEN-16) is the same beat from a 125 BPM funk break of four bars in another pack, with
rows of its own, since that break has kicks and snares to choose from where the Think break
has one kick and two snares, and with the kick, snare and hat of BM-DRUM-10's fresh take
under it. Without a sound library, SuperCollider plays the same slices on mph's own drums
(REQ-BEN-05).
Hear: a funk break cut into single strokes and played again: soft snares between the loud
ones, and a drum machine's kick and snare under it. No kick in bars 3 and 7, a snare roll
that climbs out of bar 4, hats from bar 5, and a last snare that falls into an echo. No
clicks where a stroke is cut.

Its jungle takes (Dean's idea 15) play the Think break at 165 BPM, chopped
on sixteenths (REQ-BEN-27) over eight bars, each slice an eighth of its bar.
Slice 1 is its kick, 3 and 7 are its snares, 7 with a kick under it, and the
others hats, most with a soft snare after them (measured 2027-01-02). mph's own
drums (`mph_break`) have a second kick on 6:

    bar 1  1 . 2 . 3 . 4 . 5 . 6 . 7 . 8 .   the break as it plays
    bar 2  1 . 2 . 3 . 4 6 . . 6 . 7 . 8 8   slice 6 early too, and a stutter
    bar 3  1 . 2 . 3 . 4 . 5 . 6 3 7 . 8 .   a ghost snare 5 semitones down
    bar 4  1 . 2 . 3 . 4 6 . . 6 . 7 7 7 7   a roll rising +2, +4, +7
    bar 5  1 . 2 . 3 . 1 . 2 . 6 . 7 . 4 .   the kick again before beat 3
    bar 6  1 . 2 . 3 . 4 6 . . 6 . 7 . 3 .   a reversed snare into bar 7
    bar 7  1 . 2 . 3 . 4 . 5 . 6 3 7 . 8 .   the ghost snare again
    bar 8  1 . 2 . 3 . 4 6 . . 6 . 7 . 7 .   a reversed snare to the end

The roll strikes each of its last three sixteenths twice, in
thirty-seconds. The snare on beat 4 of bars 4 and 8 is thrown into an echo
a dotted eighth long, each repeat darker than the one before (REQ-MIX-07).
`jungle` is made in Renoise and `jungle-supercollider` in SuperCollider, and both are
written out whole (REQ-BEN-07).
Hear: the original break's feel, with a repeated slice in bar 2 creating a stutter. No
clicks at slice boundaries. Then the low ghost snares, a snare roll that climbs into the
next phrase, dub echoes that ring over the bar line, and reversed snares that swell into
the beat after them.
- **Why:** tests cutting, re-sequencing and click-free edits (fades of
  1 ms or less at zero crossings). The jungle takes test the jungle way of
  chopping a break (REQ-BEN-27): jungle runs from about 160 to 180 BPM, and
  Roni Size went "straight in at 165" (1995). There the 170 BPM Think break
  plays only 3% slower.
  Until 2027-01-02 the other takes played the break's eight eighths in another order
  (1 2 3 4 1 2 7 8 / 1 2 3 4 5 5 7 8), on eighths, straight and with nothing under them.
  Dean gave them 5 stars in December, and 2 beside the jungle takes' 5: "Given the
  Jungle results, I think we can do better with current capabilities" (2027-01-01).
  What they do now is what studies of breakbeat at this tempo do
  (docs/research/forms-and-lines.md, "Breakbeat's chops"): soft snares for swing, a machine's
  kick for weight, a third bar without one, and a fourth that turns.
- **Verify:** measure, listen

### BM-DRUM-10: Speed garage drive
130 BPM, 16th swing 55%.
```
kick  X . . . X . . . X . . . X . . .
snare . . . . x . . . . . . . x . x x
chh   x x x x x x x x x x x x x x x x
ohh   . . o . . . o . . . o . . . o .
```
Snare roll velocity ramps from 60% to 100% over the last 4 steps of every
4th bar.
Hear: four-to-the-floor with a pushy shuffle, and a snare flam that builds
into each phrase.
The snare is a garage one from the catalogue (words `garage`), as in BM-DRUM-03.
- **Why:** tests velocity ramps and phrase-level variation (every 4th bar).
  Dean failed the Renoise and SuperCollider takes of BM-DRUM-03 and
  BM-DRUM-10 because "bass is distorted" (2026-11-10), and passed their
  synth-kit takes. The one catalogue sound those four takes shared that no
  passing benchmark used was the snare. It was IB_Snare_13, from a dubstep
  pack, picked only because its pack's name sorts first among equally good
  snares. 43% of its energy is below 400 Hz (20% below 150 Hz, where the
  kick is), against 0.1% for the clap in the benchmarks Dean passed. The
  kick and closed hat were the same sounds as in BM-DRUM-01, 02 and 06, and
  the open hat as in 02 and 06, all of which he passed. Both patterns are
  garage, so the snare comes from a garage pack, like the kick and hats:
  its layered snare-clap has 1.6% of its energy below 400 Hz.
- **Verify:** measure, listen

### BM-DRUM-11: Tech house roller
127 BPM, 16th swing 60%.
```
kick   X . . . X . . . X . . . X . . .
clap   . . . . x . . . . . . . x . . .
snare  . . . . . . . x . . . . . . . .
chh    g g X g . g X g g g X g . g X g
conga  x . . . . . x . . . . g . . x .
```
The conga's second bar answers its first, `. . . . x . . . x . . . . g . .`,
so over two bars it plays the rumba clave, 3 then 2. In every fourth bar
the kick skips, with a ghost kick on the "and" of 4, and a ghost clap on
the bar's last sixteenth picks up into the next phrase. The closed hat
plays by chance (REQ-BEN-20): a hit may be missed (6%) or double-tapped
(4%), and every hit moves up to 2 ms either way. Its sounds are tech house
ones from the catalogue where it has them (words `tech`).
Hear: a short, deep kick locked four to the floor under hats that swing
hard, accented on the offbeats with ghost notes between, and a snare a
sixteenth before beat 3 of every bar that makes the groove skip. The conga
answers the kick across two bars. Drier and more stripped down than the
Jersey or Chicago patterns: no open hat.
- **Why:** Dean's idea 16 (2026-11-13): "Lets look to the oldskool for Tech
  House patterns that differentiated it compared to what we already have
  here." London's tech house of the mid to late 1990s, from the Wiggle
  parties and later The End, brought together "the toughness of techno and
  the swing of house" (Mixmag), so 127 BPM sits between them
  (docs/research/jungle-and-oldskool-tech-house.md). Against the patterns
  here: BM-DRUM-01 (Detroit) is straight, and this swings its percussion
  hard, "the tight, highly swung percussion" of UK tech house (Beatport);
  BM-DRUM-02 (Jersey) and BM-DRUM-06 (Chicago jack) lift every offbeat with
  an open hat, and this is stripped down to a closed hat accented there;
  BM-DRUM-10 (speed garage) builds a snare roll into each phrase, and this
  has one skippy snare before beat 3 of each bar, the snare "just before"
  the third kick of chugging tech house (Attack); and its conga's clave is
  the "tribal feel" Eddie Richards heard in Swag's records, over two bars
  where BM-DRUM-12's rim plays 3-3-2 in one. Mixmag calls tech house "the
  rolling, rhythmic, bassy hybrid", hence a roller.
- **Verify:** measure, listen

### BM-DRUM-12: Played, not programmed
124 BPM, 16th swing 56%.
```
kick  X . . . X . . . X . . . X . . .
clap  . . . . X . . . . . . . X . . g
rim   x . . x . . x . x . g x . . d .
chh   x x . x x d . ? x x . ? x f . x
ohh   . . o . . . ? . . . o . . . ? .
```
The closed hat chokes the open hat. The hats play by chance (REQ-BEN-20):
each closed hat may be missed (10%), double-tapped (5%) or fumbled (5%),
and moves up to 3 ms either way; the rim moves up to 4 ms and fumbles 8% of
its notes. The kick and clap are locked to the grid. Two takes of its own
make the difference heard: `tight` plays it as programmed (`chance =
false`), and `wild` as a looser player (closed hats missed 25%, doubled 15%,
fumbled 12%, moved up to 6 ms; the rim fumbles 20% and doubles 10%).
Hear: a locked kick and a backbeat clap hold the floor while the hats and
rim play like a person: now and then a hat is missed, struck twice or
dragged late and soft, and none sits exactly on the grid. The rim's 3-3-2
leans against the kick, a ghost clap leads into each bar, and a missed
closed hat lets the open hat ring on. No two bars play quite alike, yet
every render of a take plays the same bars.
Measured: timing (REQ-BEN-01) on every strike where chance put it, the
second strike of each double tap included; levels on every hit but the
second strikes; swing on the notes where they were written; the open hat's
chokes; and each voice's syncopation in the report (REQ-BEN-21).
- **Why:** Dean asked for syncopation, and missing, double-tapped and
  fumbled notes, across the board (2026-12-12). This pattern is where they
  are heard and measured on their own, with the same notes played tight,
  played and wild for an A/B. The rim's 3-3-2 (the tresillo) is a
  syncopation dance music took from Afro-Cuban music. A drummer keeps the
  kick steady and loosens the hands, so chance goes to the hats and rim.
- **Verify:** measure, listen

## Bass

### BM-BASS-01: Acid line
130 BPM. A 16-step 303-style line, synthesised in SuperCollider from a
band-limited saw through a resonant low-pass filter and soft saturation, at
the production rate, with aliasing measured (REQ-AUD-04). It renders in
SuperCollider whatever the engine, because its glides and per-note filter
envelopes can't be one-shot samples in Renoise yet. `S` works as on a 303:
the note is held into the next step and glides to its pitch without
retriggering. Before a rest, it just holds for the whole step. Other notes
sound for half a step.
```
note   C2 C2 C3 C2 D#2 C2 G2 C2 C2 A#2 C2 C3 C2 F2 C2 G2
accent .  .  X  .  .   .  X  .  .  .   .  X  .  .  .  X
slide  .  .  .  .  S   .  .  .  .  S   .  .  .  .  .  .
gate   x  x  x  .  x   x  x  x  x  x   .  x  x  x  x  x
```
Hear: the squelch. Accented notes are louder and brighter, with a vocal
"wow". Slid notes glide in pitch without retriggering. Turning cutoff up
opens from muffled to buzzy, and resonance up makes it whistle and scream.
Live controls (laptop keyboard, through Renoise in step 4, standalone in step 3):

| Keys | Control | Range |
|---|---|---|
| `1` / `2` | cutoff down / up | 80 Hz to 8 kHz, log steps |
| `3` / `4` | resonance down / up | 0 to self-oscillation edge |
| `5` / `6` | envelope mod down / up | 0 to 100% |
| `7` / `8` | decay down / up | 50 ms to 2 s |
| `9` / `0` | accent amount down / up | 0 to 100% |

Variants (REQ-BEN-07) set the controls to the ends of their range:
`cutoff-low` (120 Hz), `cutoff-high` (2.5 kHz) and `resonance-high` (0.92).

Measurements: every note that isn't slid into starts within 1 ms of its step.
Accented notes are at least 2 dB louder than the same notes unaccented, and
with the controls as scored also brighter (higher spectral centroid); the
declared variants push the controls to the ends of their range, where an
accent needn't get brighter.
A slid-into note doesn't dip by more than 3 dB. Two short probe renders of
the voice alone check the rest. In one, the score's first slide is held
until it settles, and it must land within 10 cents of its pitch (a
57 ms note is too short and changing to measure pitch that finely). In the
other, a high, open, resonant note (C5, cutoff 8 kHz, resonance 0.9) must
keep the energy between its harmonics (aliasing) below -60 dB.
- **Why:** the 303 is the canonical acid sound and a hard test of filter
  quality, slides and live control.
- **Verify:** measure, listen

## Effects

### BM-FX-01: Delay throw
A single clap at bar 4 is sent to a tempo-synced dotted-1/8 delay with 45%
feedback. Hear: the clap echoes off-beat about 5 times, each quieter and darker
(low-pass in the feedback loop). The echoes stop cleanly, and nothing else is delayed.
- **Why:** tests sends, tempo sync and automation of a send for one hit.
- **Verify:** measure, listen

### BM-FX-02: Filter build
8 bars of BM-DRUM-01. A high-pass filter on the drum bus sweeps from 20 Hz to
1 kHz over bars 1 to 7, then snaps back at bar 8. Hear: the kick thins out and
the beat gets more tense, then the full weight slams back on the downbeat.
- **Why:** tests smooth automation (no zipper noise) and the "drop".
- **Verify:** measure, listen

### BM-FX-03: Reverb wash
A stab with a long hall (4 s decay), with the reverb return automated from
-inf to 0 dB over 2 bars. Hear: the stab grows a tail that swells into a wash,
with no metallic ringing.
- **Why:** tests reverb quality and return automation.
- **Verify:** measure, listen

### BM-FX-04: Beat repeat
Bar 4 of BM-DRUM-02 repeats its last 1/8 note at 1/16, then 1/32. Hear: a
stutter roll that tightens into the next bar, landing exactly on beat 1.
- **Why:** tests buffer FX, and that timing re-locks to the grid.
- **Verify:** measure, listen

## Sidechain

### BM-SC-01: Kick-triggered ducking
130 BPM, straight. BM-DRUM-01's kick, clap and hats, the BM-BASS-01 acid
line, and a sustained pad: a C minor chord (C3, E♭3, G3) held for 15 steps
of every bar, so it's sounding when each kick lands. In a melodic gate row,
`-` holds the note before it for one more step, so the pad's gate is `x`
then fourteen `-` and a rest. The pad and the acid are sidechained to the
kick (REQ-BEN-12): 12 dB deep, with a 2 ms attack and a 400 ms release.
```
kick  X . . . X . . . X . . . X . . .
clap  . . . . x . . . . . . . x . . .
chh   . . x . . . x . . . x . . . x .
```
Expected envelope on the pad and the acid:
- It ducks 12 dB (±1 dB) within 5 ms of each kick.
- It swells back along a smooth curve, with no step between 0.5 ms
  windows bigger than 0.5 dB.
- It is within 0.5 dB of full level by 412 ms (the end of the release,
  plus 10 ms), before the next kick at 462 ms.
- In the whole mix, from 100 to 200 ms after each kick, it is at least
  2 dB quieter than bypass.

Three more takes go either side of it, each measured the same way against
its own depth, hold and release:
- `exaggerated` is the same duck at 24 dB with a 430 ms release, so the
  pump is impossible to miss. It's Dean's pick for the production sound.
- `over-the-top` goes too far on purpose, to show what ducking does. It
  drops 36 dB, holds there for 150 ms, then swells back over 290 ms, so the
  pad and bass vanish as each kick lands and stay gone for a third of the
  beat.
- `bypass` sets the depth to 0 dB, for A/B.

Hear: the pad and bass pump with the kick. They dip as each kick lands and
swell back up before the next one, and the kick punches through cleanly.
The exaggerated take makes the pump obvious, and over-the-top overdoes it:
the pad and bass drop out under each kick and only swell back later in the
beat. In bypass, the pad and bass hold steady under the kick.
- **Why:** sidechain is the backbone of club mix clarity, and in house the
  pump is a sound in its own right. The measurements check depth, timing
  and that the mix audibly changes, and the takes let Dean hear it from
  none to far too much. Dean failed the first version (6 dB, 200 ms
  release) on 2026-11-11: "Cannot hear a real difference". The mix
  measurement agreed: it changed the mix by about 0.5 dB. Later that day
  he passed all three takes, picked `exaggerated` for production, and
  asked for "one more extreme level, over the top just to give the
  listener a real idea about what side chain compression really is, for
  contrast". Depth and release alone barely go past `exaggerated` within
  one beat, so `over-the-top` holds the dip as well. It stops at 36 dB
  because at 48 dB the swell stepped more than 0.5 dB between windows;
  36 dB stays within that, at 0.30 dB.
- **Verify:** measure, listen

## Vocals

### BM-VOX-01: Local vocal fitted
The catalogue search finds a vocal loop from the local library (e.g. Phonk
Hip Hop or Maximum EDM vocals) whose BPM and key suit 124 BPM in A minor.
It's time-stretched only if more than 2% off, and placed on the bar grid over
BM-DRUM-02. Processing: high-pass at 120 Hz, gentle compression (3:1), de-ess,
and a send to BM-FX-01's delay. It's kept at its native sample rate (REQ-AUD-01).
Hear: the vocal sits on the beat, on top of the mix but not detached from it,
with no pitch wobble or stretch artefacts. Consonants are clear.
- **Why:** proves catalogue search, fit and vocal chain on material Dean owns.
- **Verify:** measure, listen

### BM-VOX-02: Spoken word from an archive
A public domain spoken word recording is downloaded from Internet Archive or
LibriVox. Demucs separates it if there's music under it. It's trimmed to
phrases at silences, and three phrases are placed over 16 bars of BM-DRUM-07.
Hear: an old, characterful voice (room tone is fine) delivering clear
phrases, each starting on a downbeat, with no music bleed and no chopped words.
Marked `licence:clear` only if every ingredient is publishable.
- **Why:** track 1 fuses spoken word with techno, and the library has none.
  Tests download, licence tracking, separation and phrase detection.
- **Verify:** measure, listen

## North star

The palette of track 1, the north star of Dean's brief: spoken word over
Detroit techno, with a Jersey garage twist (Tony Humphries, Kerri Chandler)
and African drums that mix machines with recordings. Each benchmark tests
one capability the track needs that the benchmarks above don't cover, with
a pattern from that music. The meeting has a precedent: Jeff Mills played a
TR-909 live against Tony Allen's Afrobeat kit on *Tomorrow Comes the
Harvest* (2018).
Every benchmark here gets a take for each piece of software, made the way
that software's users would make it (Dean, 2026-11-11, issue #30).

Grids here may have 12 steps instead of 16: eighth-note triplets, three to a
beat (REQ-BEN-13). Beats fall on steps 1, 4, 7 and 10 of a 12-step grid, and
on 1, 5, 9 and 13 of a 16-step one. The library has no agogo, shekere or
talking drum, and its djembes are all loops (as of 2026-11-11). So the bell,
djembe and dunun voices are SuperCollider synths until one-shots arrive,
for example with `mph catalogue fetch freesound agogo --clear-only`.

Sources: the standard bell pattern
([Bell pattern](https://en.wikipedia.org/wiki/Bell_pattern)); the timing of
Malian drumming (Polak and London,
[Timing and Meter in Mande Drumming from Mali](https://mtosmt.org/issues/mto.14.20.1/mto.14.20.1.polak-london.html),
Music Theory Online 20.1, 2014); the talking drum
([When Music Speaks](https://www.frontiersin.org/articles/10.3389/fcomm.2021.652690/text),
Frontiers in Communication, 2021); parallel chords
([Attack Magazine](https://www.attackmagazine.com/technique/passing-notes/parallel-chords/));
the M1 organ bass
([MusicRadar](https://www.musicradar.com/tuition/tech/how-to-create-a-korg-m1-style-organ-bass-sound-642650));
the Jersey sound
([Gray Area](https://grayarea.co/magazine/garage-house-and-the-new-jersey-sound));
Mills and Allen
([Rolling Stone](https://www.rollingstone.com/music/music-features/producer-jeff-mills-talks-tony-allen-afrobeat-album-731357/)).

### BM-AFRO-01: Bell timeline over the four
122 BPM, straight. The West African standard bell pattern (seven strokes in
twelve triplet pulses) and a triplet shaker, over a four-to-the-floor kick
and offbeat hats.
```
kick   X . . . X . . . X . . . X . . .
chh    . . x . . . x . . . x . . . x .
bell   X . x . x x . x . x . x
shaker X x x X x x X x x X x x
```
The bell is an agogo or gankogui from the catalogue (role `bell`), else a
synth bell. A `flattened` take moves the bell and shaker onto sixteenths:
the bell plays the pattern's usual 4/4 form,
`X . . x . . x x . . x . x . . x`, and the shaker plays every sixteenth.
In Renoise, the song runs at 12 lines per beat (REQ-BEN-13), so every
triplet stroke sits on a line of its own. SuperCollider schedules each
stroke at its exact sample.
Hear: two clocks at once. The kick and hats keep Detroit's straight four,
while the bell's lopsided seven-stroke cycle and the shaker roll in threes
over them. The bell meets the kick only on beats 1 and 4. Its other strokes
fall between, on triplet positions a sixteenth grid can't reach, so the
groove lilts instead of driving. In the flattened take the lilt goes and
the groove squares up.
- **Why:** the bell pattern is the timeline of West African drumming, the
  part every other drum keys to, and it's ternary: three pulses to a beat.
  Techno is binary. Track 1 fuses the two, so the system must hold both in
  one bar without rounding either into the other. BM-DRUM-08's clave lives
  on the sixteenth grid. This is the ternary half.
- **Verify:** measure, listen

### BM-AFRO-02: Jembe feel
122 BPM. A 12/8 ensemble over a straight four-to-the-floor kick:
BM-AFRO-01's bell and shaker, djembe tones and slaps answering each other on
the short pulses, and a dunun that leads into beats 3, 4 and 1. Every triplet voice
plays with the jembe feel: each beat's three pulses last 41%, 31% and 28%
of it (long, short, short), the average Polak and London measured in
Malian drumming (REQ-BEN-13).
```
kick   X . . . X . . . X . . . X . . .
bell   X . x . x x . x . x . x
shaker X x x X x x X x x X x x
tone   . x x . . . . x x . . .
slap   . . . . x x . . . . x x
dunun  . . . . . X . . x . . x
```
Shaker velocities are humanised by ±8% (seeded). Tones and slaps are
strokes of one djembe: catalogue one-shots (role `djembe`, matching "tone"
or "slap"), else the synth djembe with its `stroke` set. The dunun is a
catalogue one-shot (role `dunun`), else a synth. An `even` take plays
the same parts in equal thirds. In Renoise, the feel is in the delay column
of a 12-lines-per-beat song. SuperCollider schedules each stroke at its
exact sample.
Hear: next to BM-AFRO-01's even triplets, the ensemble leans. The first
pulse of each beat is held a little long and the next two hurry in, so the
tones and slaps tumble toward the next kick. It sounds played rather than
programmed, while every kick stays exactly on the grid. In the even take
the parts sit squarely in thirds, and the lean goes.
- **Why:** African drumming's timing isn't even triplets. Measured
  performances split each beat unequally and consistently (Polak and
  London, 2014), and that feel is much of what separates a played ensemble
  from a programmed one. Track 1's organic drums need it, and the kick has
  to stay locked while they lean.
- **Verify:** measure, listen

### BM-AFRO-03: Borrowed groove
122 BPM. A recorded conga loop from the catalogue (role `conga`, a loop
near 122 BPM: in Dean's library, LUS_122_Congas_08) plays over BM-DRUM-01's
kick, with closed hats on every sixteenth and a shaker on the offbeat
eighths. mph finds the loop's onsets and measures how far each sixteenth of
the loop sits from the grid, on average: its groove. It then moves the hats
and shaker by the same amounts. The kick stays on the grid. Renoise has no
groove extraction, so its take writes the borrowed offsets into the delay
column, where Dean can see and edit them. SuperCollider schedules each hit
at its borrowed time. A `grid` take leaves the hats and shaker on the grid.
Measurements: the borrowed groove is reported (an offset in ms for each
sixteenth). Every programmed hit lands within 1 ms of its borrowed position,
and within 3 ms of the loop's own onset on the same sixteenth, where it has
one.
Hear: the hats and shaker sit in the congas' pocket. There are no flams
between the recorded hands and the programmed parts, and the hats pick up
the loop's push and drag. In the `grid` take they flam against the congas.
- **Why:** the brief combines electronic sounds with organic recordings.
  Quantising a recording kills its feel, and leaving the machine on the grid
  makes the two flam. Producers fix this by borrowing the recording's groove
  (MPC and DAW groove templates).
- **Verify:** measure, listen

### BM-AFRO-04: Talking drum answers
A talking drum (the Yorùbá gángan or dùndún) answers each spoken phrase of
BM-VOX-03 with a short figure of rising and falling glides, the way the
drum imitates the tones of Yorùbá speech. Each stroke's glide (its start and
end pitch) is scored. SuperCollider gives the drum voice a pitch envelope.
Renoise uses pitch-slide commands on the note, or the instrument's pitch
envelope. Measurements: each stroke's pitch at its start and end is within
50 cents of the score, and no stroke starts while the voice is speaking.
Hear: the drum seems to talk back. Its glides follow the rise and fall of
the voice, and it never plays over a phrase.
- **Why:** the talking drum is speech made into rhythm, so it is where the
  brief's spoken word and African drums meet. It needs pitch movement within
  a hit, which no benchmark has yet.
- **Verify:** measure, listen

### BM-MIX-01: Layered kick
BM-DRUM-01's kick, with each 909-style kick layered with a djembe bass
stroke (or a dunun). The two are lined up so their low ends add. mph slides
the organic hit, by under 5 ms, to where its low band best correlates with
the kick's, and flips its polarity if that correlation is negative. In
Renoise, both samples sit in one instrument on the same key, the djembe's
sample start offset to align it. In SuperCollider, both buffers play on each
hit. A `raw` take stacks them unaligned.
Measurements: the layered hit's energy below 150 Hz is at least that of the
louder layer alone, so nothing cancels, and the two onsets align within
0.5 ms.
Hear: one kick with skin and wood on top of the 909's punch. It is bigger,
not doubled or flammy. The `raw` take sounds thinner and phasey.
- **Why:** layering is how producers blend organic recordings with
  electronic hits, the brief's core sound. Two low ends out of phase cancel,
  which is easy to get wrong by ear and easy to measure.
- **Verify:** measure, listen

### BM-KEYS-01: Detroit parallel stabs
124 BPM, over BM-DRUM-01. One chord shape (a minor ninth: root, minor
third, fifth, minor seventh and ninth) moved up and down unchanged, the
"chord memory" of Detroit techno and Jersey deep house (Underground
Resistance's "Timeline", Kerri Chandler's parallel minor sevenths in "Bar A
Thym"). Short stabs fall on off-beat sixteenths, and the last stab of every
second bar is thrown into a dotted-eighth delay. Renoise does it the sampler
way: one chord sample (the voicing rendered once by SuperCollider, or a
chord one-shot from the catalogue) played at each root, so higher chords are
also shorter, as on an old sampler. SuperCollider plays every note of the
shape as its own synth voice.
Measurements: every stab lands within 1 ms, and each stab's strongest pitch
classes are the five notes of its chord.
Hear: stabs that hang in the air and shift together, dark and hopeful at
once, with the echo answering at the end of each phrase.
- **Why:** the parallel minor chord is Detroit's harmonic signature, and it
  runs through Jersey deep house too. It tests chords (several notes on one
  step) and transposed samples, which no benchmark has yet.
- **Verify:** measure, listen

### BM-BASS-02: Jersey organ bass
122 BPM, 16th swing 58%, over BM-DRUM-02. The garage organ bass of the
Korg M1's "Organ 2" preset: a triangle-saw blend at the lowest octave, a
square three octaves up and a triangle a fifth above, with a fast filter
envelope and a touch of chorus. It plays a syncopated line with octave
jumps. In Renoise, the organ is sampled once per octave from SuperCollider
and played as a multi-sample instrument. SuperCollider plays the synth.
Measurements: every note lands within 1 ms and within 10 cents of its pitch,
and the low end stays mono (inter-channel correlation above 0.9 below
120 Hz) despite the chorus.
Hear: round, woody and percussive, with the honk of early-90s New Jersey
and New York garage.
- **Why:** the organ bass is the Jersey sound's signature bass and the
  "twist" in the brief. It tests a pitched instrument whose timbre changes
  across its range.
- **Verify:** measure, listen

### BM-VOX-03: Sermon in the gaps
Phrases of a public domain spoken word reading are cut at silences with
BM-VOX-02's pipeline. LibriVox readings, such as Paul Laurence Dunbar's
poems, keep the render `licence:clear`. The phrases are placed on downbeats
in the bars where BM-KEYS-01's stabs rest. While the voice speaks, the music
dips 3 dB, ducked by the voice the way BM-SC-01 ducks by the kick. The last
word of each phrase is thrown into a dotted-eighth dub delay.
Measurements: every phrase starts within 5 ms of its downbeat, the music is
3 dB (±0.5 dB) lower while the voice speaks, and no phrase overlaps a stab.
Hear: the voice preaches over the groove like a sermon over a congregation.
Every word is clear. The band leans back when it speaks and fills the space
when it pauses, and the echo carries the last word into the next bar.
- **Why:** spoken word is the lead of track 1, and the library has none.
  Call and response between preacher and congregation runs through gospel,
  where the Jersey sound comes from. This builds on BM-VOX-02 (download,
  separation, phrases) and BM-SC-01 (ducking).
- **Verify:** measure, listen

## Delivery and professional QA

### BM-MST-01: Mastered delivery
A 2-minute mini-arrangement (64 bars at 128 BPM, swing 58%: an intro, a groove, a
break, a drop and an outro) of BM-DRUM-02's shuffle, BM-BASS-01's acid line and
BM-SC-01's pad, mastered and delivered. A spoken line that anyone can fetch stands
in for BM-VOX-01, whose vocal comes from the reader's own library, and the pad is
two, panned apart, so the middle is the voice's. The pad and the bass duck as
BM-SC-01's `exaggerated` take does (24 dB, 430 ms release), Dean's pick for the
production sound. Its takes are the club master in SuperCollider, through mph's own
stages and limiter (REQ-MST-08 to REQ-MST-10), the club master in Renoise, through
its Bus Compressor and Maximizer (REQ-MST-01), and the streaming master in Renoise.
Measurements, for its club master and its streaming master (REQ-MST-06):
- integrated loudness within ±0.5 LU of `master.target_lufs_integrated`
  (default -8 LUFS), or of `master.streaming_lufs_integrated` (-14 LUFS),
- true peak at or below `master.max_true_peak_dbtp` (default -0.3 dBTP), or
  `master.streaming_true_peak_dbtp` (-1 dBTP), 4x oversampled at the delivery rate,
- no clipped samples, DC offset under -60 dBFS,
- low end mono: inter-channel correlation above 0.9 below 120 Hz,
- file is 48 kHz / 24-bit AIFF and lead-in is 10 ms or less (REQ-AUD-06),
- loudness range (LRA) and the loudest short-term loudness reported, not
  gated (REQ-MST-07).
Hear: two minutes that build, breathe and drop, loud and punchy but not
squashed. The kick keeps its snap in the last bars as in the first, the voice is
as clear in the drop as in the break, and nothing distorts on a big system.
- **Why:** club systems punish phasey sub and clipped masters. These are the
  numbers mastering engineers check. Dean chose the exaggerated duck for
  production on 2026-11-11. The two masters and their targets come from
  the club mastering claims checked on 2026-12-12
  (docs/research/club-mastering.md).
- **Verify:** measure, listen

### BM-MST-02: Render determinism
BM-MST-01 rendered twice gives bit-identical SuperCollider stems, and the
Renoise master null-tests below -120 dBFS (REQ-AUD-05), with any voice that
plays by chance left out of the comparison and named. Both are in the report of
its takes rendered in full (`mph bench render BM-MST-01 --stems`, REQ-BEN-26).
- **Why:** an A/B compares two versions of a score, and if renders didn't
  repeat, a difference could be chance rather than the change. Where a voice
  plays by chance on purpose (ADR-0016), leaving it out keeps the rest
  comparable without steadying the sound.
- **Verify:** measure

### BM-MST-03: Delivery path comparison
BM-MST-01's Renoise song delivered two ways: (a) Renoise renders 96 kHz float,
then libsoxr SRC plus TPDF dither (ADR-0003), and (b) Renoise renders 48 kHz /
24-bit directly. `scripts/delivery_paths.py` renders both in one Renoise and
reports, beside each file's loudness and true peak, how far apart they are octave
by octave, what is left when one is taken from the other, the same for (a) rendered
twice, and what Renoise's own step to 24 bits adds. Its `--pair` writes both, at one
loudness and in an order drawn by chance, for Dean's blind A/B.
- **Why:** ADR-0003 was a reasoned bet, and this benchmark settled it with evidence
  (2026-12-23).
- **Verify:** measure, listen
