---
name: remix
description: Make a remix of a song from Dean's library as mph scores (a whole-track score and short blocks cut from it), rendered in SuperCollider and Renoise. Covers Dean's rules for remixes, the steps from stems to scores, and what went wrong before.
---

# Remix a song

The worked example is Love Train remix 1, Detroit x Jersey
(`spec/tracks/love-train.md`; scores BM-LTDJ-01 to BM-LTDJ-05 in the example
project `examples/projects/love-train-remix-1-detroit-x-jersey/`, whose
README says what Dean thought of each version). Read it first: it shows
every step below. The rules for tracks, clips, excerpts and stems are in
`spec/components/tracks.md`, the mix in `spec/components/mix.md`, and the
background research in `docs/research/love-train-remix-practice.md` (the
spec wins where they differ).

A new remix is a new project: a folder with a `project.toml` and its scores
(spec/components/projects.md). Dean's own remixes go under
`examples/projects/`; anyone else's go in a folder listed in
`[projects].folders` of their own config. `mph projects fill` lists what a
project needs that the catalogue lacks, and a remix's stems are recordings
no placeholder can stand in for.

## Dean's rules

- Keep only the vocals and one or two signature sounds from the source
  (Love Train: the train's horn). Everything else is new: drums, bass,
  harmony and effects, written to follow the source's chords, with real
  sound design (sends, filter moves, automation) from the first block. A
  re-edit of the source's own bars isn't a remix to Dean: remix 1's first
  version was one, every measurement passed, and Dean gave every block 0
  stars (ratings 226 to 234, 2026-11-14).
- Weave the vocal lines through the arrangement one at a time, each on its
  own chords, rather than playing long passages of the source.
- Never stretch the vocals: the remix runs at the source's tempo.
- No harsh or jarring sounds, even where they came closest to a reference.
  A part may play a sound that isn't its drum when it sits well: of the
  Surge XT lab's 151 candidates, Dean found most others "way too harsh and
  jarring" and picked a sequence patch's note for the clap and the ride
  (2026-12-04).
- About 8 minutes, as one Renoise song a person can edit, with short blocks
  of 28 to 32 bars that Dean rates first (REQ-TRK-03). Finish one remix
  before starting the next.
- Remixes are for Dean's own listening: every render carries
  `licence:private` (REQ-MST-04). Never quote the lyrics, in the repo or in
  messages. Name a line by where it sits and how long it lasts. A free
  version that uses nothing of the source is the exception: it is
  `licence:clear` (below).
- Lean into syncopation, and let parts play like people (Dean, 2026-12-12,
  "across the board"). See "Feel" below.
- Repeatability is welcome, never at the cost of options (ADR-0016): a
  sound that plays by chance is fine when it is the better sound; the
  report names it, and its delivered file is kept (REQ-RET-08).

## Feel

Write the parts so they pull against the beat, then loosen them:

- **Syncopate on purpose, each part in its own way** (REQ-BEN-22,
  docs/research/syncopation-by-instrument.md). The kick holds the pulse and
  syncopates only where a phrase turns; the backbeat stays on 2 and 4 with a
  pickup into a phrase; hats and shakers leave steps open (the backbeat, a
  beat at a phrase's end); open hats and cymbals take the offbeats or a
  3-3-2; percussion plays clave-family counter-figures; the bass answers
  the kick, off its strongest beats, and pushes a chord change a sixteenth
  early, held over the bar line; stabs sit on the offbeats or the
  Charleston figure; pads push a change an eighth early; a lead anticipates
  a phrase's last note. Push only into a bar inside a section (the even bar
  of a two-bar pattern), or the section's first beat goes empty.
  Every report gives each part's syncopation and the drums' sum
  (REQ-BEN-21): use it to compare takes and see what a change did.
- **A phrase, not a bar.** "Don't repeat the same bar over and over for a phrase, make
  some variation" (Dean, 2027-01-01, of a beat at 2 stars). Write a beat over four bars
  or eight, with more happening where the phrase ends; a report says how many of the
  eight bars are different ones (`variety`, REQ-BEN-29).
- **Medium, not the most.** Listeners want to move most at medium
  syncopation and less at low or high (Witek and colleagues, 2014). Keep
  something steady (the kick, or a hat) for the rest to pull against, and
  judge by ear: the number only compares.
- **Played, not programmed** (REQ-BEN-20). Ghost notes (`g`), maybe notes
  (`?`), double taps (`d`) and fumbles (`f`) in the grids, and on a voice
  `drop`, `double`, `fumble` (0 to 1) and `nudge_ms` (up to 10). Start
  small: a 5 to 10% chance on hats and percussion and a few milliseconds of
  nudge reads as a player; the kick and the main backbeat usually stay
  locked. BM-DRUM-12 is the worked example, with `tight` and `wild` takes.
- **Chance repeats.** Every roll comes from the score's `seed` and the
  note's place in the track, so blocks play what the track plays and a
  render repeats. For another performance, change the seed (or add a take
  with its own `seed`), never rely on rendering again.
- **Played by default.** A track is played and syncopated by default, and
  its masters are rendered from the played parts (REQ-BEN-22; Dean,
  2026-12-12: "I prefer 'Played'"). A take with every note as written
  (`chance = false` against the played one) is only a reference, made when
  a feel is new so Dean can rate it apart from the sounds.

## Steps

1. Name the source by its catalogue hash, never by its path, and write its
   facts into the track's spec file (`spec/tracks/<song>.md`): format,
   length, loudness, tags and grid, as Love Train's "The source and its
   stems" does.
2. Separate it on the Mac: `uv run mph catalogue derive SOUND stems`
   (htdemucs_ft on the CPU: about 9 minutes for a 5.5-minute song; cached
   in mph's data folder; the same bytes every run). Write the stems' hashes
   into the spec file too.
3. Map it on the Mac, from the full mix and the stems: the bars and
   sections, the chords and bass per bar, each vocal line's first beat,
   length and range (as bar.beat), and where each signature sound starts,
   peaks and ends. The catalogue's first beat and drift give the grid.
   Write the map into the spec file, and keep the raw measurements in mph's
   data folder under `analysis/<song>/` (Love Train's are in
   `analysis/love-train/`) for the next remix of the same song.
4. Write the whole track as one score: its sections, the new parts, the
   vocal lines as clips cued on their own chords (REQ-TRK-02, REQ-TRK-05),
   and the mix: strips, sends, automation and the sidechain. Then cut the
   blocks from it as excerpts, `excerpt = { of = "BM-<ID>-05", bars = [25, 52] }`,
   so a fix to the whole track reaches every block.
5. Spec each score with what to listen for ("Hear"), a Why and
   "Verify: measure, listen".
6. Render on the Mac, blocks first, in SuperCollider and in Renoise (the
   mac-work skill: check the disk first; a whole track is several GB).
   Every measurement must pass before Dean listens.
7. Dean rates each take on the listening page. Read the unresolved ratings
   and ideas with the `feedback` MCP tool, and list the rating ids a PR
   answers (CLAUDE.md rule 2).
8. Master the whole track for the club once Dean has approved a block
   (REQ-MST-06, docs/research/club-mastering.md): a competent DJ will play
   it out on CDJs into a club mixer such as a Xone:92, so the score's own
   `[master]` is the club master, `loudness = -8` and no louder,
   `true_peak = -0.3`, `mono_below = 120`. In Renoise, a Bus Compressor that
   takes about 2 dB off the loudest part comes before the Maximizer, whose
   ceiling turns the whole master down until its true peaks fit (it holds
   sample peaks); `scripts/renoise_master.py ID` finds the threshold, the boost
   and the ceiling in one run on the Mac (REQ-MST-01).
   Read the report's loudest three seconds and loudness range (REQ-MST-07):
   loudest three seconds much past -6 LUFS short-term, or true peaks more
   than a dB over the Maximizer's ceiling, means it is squashing the
   drops, so settle at `loudness = -9` with the ceiling lowered to hold the
   true peaks, rather than push; the DJ's trim makes up the dB. Under heavy
   limiting the loudness rises less than a dB for each dB of boost; once a
   dB of boost adds a third of a LU or less, the Maximizer has saturated:
   stay at the boost where it began to and take the loudness it reaches
   (the free remix's club master: about -11 LUFS at boost 12). Add a
   `streaming` variant with its own
   `master` table (-14 LUFS, `true_peak = -1`) only for a track that goes
   to streaming services. The free remix of Love Train came first: it was
   mastered for streaming, then for the club, and once Dean had heard both,
   the club master "sounds far superior" (2026-12-13), so its own
   `[master]` is the club master and its `streaming` variant the streaming
   one. A SuperCollider take is mastered by mph itself, to the same loudness:
   `warmth`, `glue` and `clipper`, each asked for in the dB it takes off, share the
   work before mph's limiter, which finds its own boost (REQ-MST-08, REQ-MST-10).
   Check its loudness range against the Renoise take's.
9. Make sure a fresh clone still renders the track, if it is meant to
   (REQ-PRJ-07): with no config, no samples and no Renoise, `uv run mph
   bench render ID` in a cloud copy (HOME set to an empty folder) must
   pass every check, and the README's commands must still work as written.
   Hand the finished track over with `mph deliver ID` (REQ-MST-02): it takes the
   render Dean heard, needs its checks to pass, tags the file for a DJ's player and
   saves it with what made it. The song's stems, and every other recording the remix
   plays, are left out, with the Renoise song that has them inside, and mph lists where
   they are (REQ-REL-11, REQ-REL-12). To keep any take whole, `mph bench export`
   saves it as it stands (REQ-FBK-09), since mph keeps only the newest render of
   each; `--render HASH` saves a render the score has moved past, while
   its folder is kept.

## What went wrong before

- A kick with a long body hides the pump: remix 1's first kick held near
  full level for 150 ms, and the duck couldn't be heard in the whole mix.
  Pick a tight kick (about 18 dB down 150 ms after it hits) and watch the
  `sidechain: whole mix 100-200 ms after the kick` check. A Surge XT kick
  can hold too: Dean's pick, 808s & More, sustains at 100%, and the free
  remix's Renoise take pumped 0.81 dB until its `renoise` table turned its
  amp envelope shorter (BM-LTFS-01, 2026-12-05). Measure a kick pick's body
  through pedalboard before it goes in, and turn its Amp EG's sustain down
  with a shorter decay and release: decay and release alone do nothing
  while it sustains at 100%.
- A loud source sound bleeds into the vocal stem: Love Train's horn plays
  from both its "other" and "vocals" stems at once, so cue both together.
- Look for where the lines sit on the song's loop. Every vocal line in Love
  Train starts on beat 2 of an even bar, a pickup into the next odd bar, so
  a line placed on an even bar of the remix stays on its own chords.
- Dean's production duck is BM-SC-01's exaggerated take: 24 dB in 2 ms,
  released over 430 ms. The parts that hold under the kick take it (bass,
  organ bass, strings); off-beat stabs need none while they're short. A
  plug-in that rings on holds where its synth doesn't: Dean's Surge XT
  stab, I See I Saw, rang through the kick and held the free remix's pump
  at 1.71 dB, so its `renoise` table says `ducked = true`, which ducks it in
  the Renoise take only (about 2.3 dB from the stems, 2026-12-05). Ducking
  kept its ring; a shorter ring would have helped less. Never duck a part
  that hits with the kick, such as a clap on 2 and 4: the duck would swallow
  its hit.

## A free version: lines written as phrases

A free version is for anyone without Dean's library (issue #68). The first
is `examples/projects/love-train-remix-1-free-synthesised/` (BM-LTFS-01 to
05, spec/tracks/love-train.md): remix 1's form, parts and mix, with a 909
kit and the horn (`mph_horn`), all synths, so it renders the same from any
fresh clone. It is instrumental: it had a talk box lead (`mph_talkbox`), a
vocoder lead (`mph_vocoder`), a group (`mph_singer` with a chord) and the
group's shouts (`mph_vocoder` with a chord), and Dean scrapped them all
(2026-11-29): "instrumental is better than them". Don't give a free version
synthesised voices again until a session on convincing ones (issue #78)
has found voices Dean likes. Its vocal lines were phrases (REQ-TRK-08):
notes with a syllable each (REQ-BEN-19), accents and slides, one table per
line, cued like clips. The horn still is one. What they taught, for when
voices come back:

- Write the lines the source's way: from beat 2 of an even bar, 2 to 4
  bars long, in the key over the parts' chords, with a hook that returns
  and a group that answers it. A group in parallel triads stays in the key
  only on some roots (F, G and C major over C major's two chords): check
  every chord tone.
- Write the rows in aligned columns, a bar between each `|`. Only a
  one-step note slides, into a note on the very next step, and that note
  sings `-` (it keeps the syllable it glides from).
- A voice's level is measured on the first note of its first phrase, so
  put a line that represents the voice first.
- A section that lists a phrase voice needs one of its phrases playing in
  it, in every block too: a block cuts a section at its own bars, so a cue
  just past the block leaves the voice with nothing to carry on. Split the
  section where the voice comes in (the free version's dub was two
  sections). A phrase that runs on into the next section needs that
  section to list the voice too, or it stops there: a shout on the drop's
  pickup is cued in the section before the drop. When the voice goes,
  merge such a split back (the free version's dub is one section again).
- Synth vocals that sing (syllables) ride on top of the pump, as a remix's
  recorded vocals do: the whole-mix check leaves them out (REQ-BEN-12), so
  set their level by the balance, not by the pump. The talk box lead sits
  about level with the music under it in the verse (`gain_db = -4`). A
  voice is level-matched on the first note of its first phrase, so a line
  sung much higher than that note comes out louder than its match.
- Synth vocals should own being machines (Dean, 2026-11-22): a formant
  singer imitating a soul voice, low and close, was "lethargic and low
  energy". Write high, busy lines with gaps for the group to shout back,
  and pick sounds that sound like what they are (a talk box, a vocoder).
- Check a render's balance bar by bar (each stem's K-weighted loudness
  against the mix) and each voice's gain in the report: a synth held at
  +12 dB is too quiet at its source (REQ-BEN-09). The first singing synths
  were 17 dB under their target until their output was raised.
- A free version with cleared vocal samples (Freesound and other free
  sources) is the next variant of issue #68.

A free version's Renoise take plays Surge XT, each voice explored on its
own terms in the Surge XT lab (REQ-REN-14; the `renoise-bridge` skill runs
it). When Dean picks candidates ("bass 3, kick 2"), print their Renoise
tables (REQ-REN-15) from the lab's `lab.json`, on the Mac in the lab's
worktree (no pedalboard needed), and put each under its voice in the score:

    uv run python scripts/surge_lab.py --block BM-LTFS-01 --picks "bass 3, kick 2"

To make a free version sound like a remix Dean likes, aim the lab at it:
`--target BM-LTDJ-01` fits each voice to the sound the same voice plays
there (its sample, or its synth's one-shot), in a page of its own, and
every candidate plays at the note where it comes closest, with the
`transpose` its table then needs (REQ-REN-14). The voice's sound in the
score now is candidate 1, and a fit starts from it too, so a voice Dean
picked can move toward the target without losing what Dean liked. Run it
with `--per-voice 4 --fit-budget 600` or so: every voice fits for minutes.
Print its picks with the same `--target`. Pinning the closest candidate
for Dean to hear is allowed (REQ-MAT-07); Dean's rating of the take decides.
Compare candidates only by `closeness`, the page's scale: a fit's own
distance is on the scale of its search. Check the musical sense of each
note it chose: a kick a semitone or two from the bass's root fights it,
and a drum with a pitch (a rim, a clap, a tom) belongs on a note of the
key, better one of the chord under it. BM-LTFS-01's round 2 (2026-12-06)
put the kick at A1, a minor third under the bass's C2 and a major third
over its F1, and the clap and rim on E, in both bars' chords.

Don't trust `closeness` alone either. On 2026-12-06 it put the clap 16
semitones down and the rim's fit 14 down, most of their energy under
250 Hz where BM-LTDJ-01's have almost none; played again the way the take
plays them (the patch, then the recipe's knobs, in a fresh Surge XT, at the
table's note) and measured as take_compare measures, against the target's
stems, other notes came 4 to 7 times closer. Until the lab does that
itself (the next step on PR #71), do it before pinning. Renoise takes from
before 2026-12-06 played every Surge XT note an octave low (REQ-REN-13), so
they don't show a pick as the lab played it.

Measure each round the same way, before and after, on the Mac (REQ-MIX-05):

    uv run python scripts/take_compare.py BM-LTFS-01 BM-LTDJ-01

It reads both blocks' newest Renoise takes and prints each shared voice's
level against its own sum, centroid, five bands, width and strongest
partial beside the target's, then the widest gaps. The stems are dry, so a
strip's filter or pan isn't in them; the two scores share their strips, so
a gap there is the sound's. Fix the widest gap first, since one voice too
loud makes the others read quiet, and say which gaps a round closed.

A voice plays one sound. Where Dean liked several (a star marks a
favourite), take, of those that play as they come (no knob to go wrong
between the lab and Renoise), the one that came closest to the voice's
reference (`closeness` in `lab.json`, lower is closer), or the first where
there is none, and not another voice's patch. Write that and the others in
the project's README, so Dean can swap one in by number.


```toml
[voices.bass.renoise]
plugin = "Surge XT"
patch = "patches_factory/Basses/Acid Classic.fxp"  # the recipe's patch, as lab.json has it
turn = [["A Osc 1 Type", "Sine", 0.0909], ["A Filter 1 Cutoff", "233.08 Hz", 0.4375]]
```

`turn` is the recipe's `turned` list as it stands, each knob with what it
showed and its raw value in full: a value cut short can show another than
the lab heard, and the take refuses a knob that doesn't show its recipe's
value. `changes` stays out, since the knobs make it. The lab's strings play
both string voices, so they get a table each. Add
`kind = "AU"` or `"VST3"` only when it matters. The SuperCollider take
keeps the voice's synth, and its hash doesn't change. Render the Renoise
take on the Mac; the report lists the voice's sound as the patch and its
knobs, at the level Surge XT itself plays it. Many patches play by chance
(an oscillator that isn't retriggered, drift, noise): the take plays them as
picked, its kit entry says so, and its null test and note timing leave them
out (REQ-REN-15).

A voice no library patch gets close to can be built in Surge XT, as mph's
own synths are built, and fitted with mph's matcher (`mph.match.search` and
`views`) on a few knobs that each mean something: Dean chose this for the
clap and horn (2026-12-06, round 3 of BM-LTFS-01). Start from
`patches_factory/Templates/Init Saw.fxp`; the score lists its modulation
routings as `route` and the knobs as `turn` (REQ-REN-15). What the first two
builds taught (Dean's Mac, 2026-12-12):

- Make it play the same every time, or the fit chases chance: oscillators
  retriggered, no drift, LFOs key-triggered. Surge XT's noise differs on
  every render; FM of three sines (3 > 2 > 1, 9.6 dB) is as flat and
  steady. Fed whole 32-sample blocks, two renders null at -175 dBFS.
- Fit the VST3 in pedalboard (the Audio Unit crashed there on its second
  state and on reading knob values) and write `kind = "VST3"`.
- The matcher hears every try at the reference's level, so set the level
  apart, with a VCA gain after the drive: the first clap fit came out 30 dB
  quiet. Width came from a 12 ms delay; chorus and the scene's width barely
  moved it.
- A host skips a turn to the raw value it already holds, so after a type
  turn a knob meant to be 0 keeps the type's default: write 0.0001. The
  same skip hid a choice knob from the horn's fit whenever a try repeated
  it.
- Before pinning, play the score form back as the take does: Init Saw with
  its formulas and routings written in (`surge.with_formulas`, then
  `surge.with_routes`), the types, a block, the rest, a block, nulled
  against the build (round 3's both came to -114 dBFS, round 4's horn to
  -111, and the routings survived the type turns).
- A Formula modulator (Lua, `formula` in the renoise table) can model what
  a patch alone can't, such as round 4's passing train: Doppler pitch, 1/r
  level, air and pan from one function of time, with the fitted quantities
  (distance, when it passes) on macros. A turned macro glides to its value
  and can stop about 0.0016 short, by how far it came, which drifts the
  phase and spoils the null, so a formula reads each macro in steps of
  1/200 and the score turns it to a step's centre. What a macro shows lags
  its raw value, so its turn's shown text is "" (not checked). Surge XT
  names the macros to a host "M1: -" to "M8: -", their labels included.
- A formula can move a voice on the song's own clock: `state.songpos` is
  the song's position in beats (Surge XT 1.3.4), and every Renoise render
  starts from the song's position, so the motion repeats exactly (round
  5's first Bells take nulled at -132.5 dBFS). The song's position runs a
  bar ahead of a take's first beat, for its lead-in. In the lab each Surge
  XT instance counts its own position, so a lab null of such a voice
  doesn't hold. Voice LFO n is `a_lfo(n-1)` in the patch, and scene LFO 1
  is `a_lfo6`.
- A choice per hit drawn in a formula from a hash of where the hit falls
  in the song (its sixteenth) repeats from take to take, as the Bells'
  missing, doubled, fumbled and crashing hits do. Surge XT's
  sample-and-hold and noise LFOs and its noise oscillator don't, so a
  voice with them plays by chance (ADR-0016).
- A voice whose sound changes from hit to hit on purpose but repeats
  exactly fails the timing and velocity checks, which match each hit to a
  template hit: the first Bells take read 4.9 ms and 0.72, though its
  onsets sat within 0.15 ms of the grid by their envelopes. A voice that
  plays by chance is left out of those checks.
- A plug-in voice's level is matched on one hit, so a patch that washes
  or crashes between its hits sits louder in the mix than its role says.
  Measure each stem against the rest of the mix (LU against all the other
  voices summed, with its strip level added back: Renoise renders stems
  before the strip) and set the Renoise take's own `gain_db`, its fader
  (the Bells: the ride 21.1 dB down, the open hat 12.5, in steps by ear,
  the last to match the stems of the block Dean picked).
- Judge a level change by measuring the stems, not by the fader: with two
  renders of its level note, a chance voice's matched level drifted up to
  9 dB from take to take, so the Bells' 6.5 dB step didn't sound like one.
  mph now renders such a note eight times (REQ-REN-15). And look at who
  fills a band before turning a part down: once the Bells were down, the
  closed hat carried 59% of the energy above 8 kHz, so turning the Bells
  down further took only 0.5 dB off the mix's highs.
- When a check fails after a change of feel, find where its worst value
  falls before touching the check or the score: the played closed hat's
  first take failed the choke check at -9.6 dB, and the worst residue was
  the next open hat's first 1.6 ms after a double tap's second strike, not
  an open hat ringing on (BM-DRUM-06's window now stops short of the next
  note).

The builders are still scripts in the Mac's scratch (`surge-build`), not
part of the lab: bring them in before building more voices (issue #87).

## Fitting a synth to a recorded sound

A synth made by hand can be fitted to a recording, such as the song's own
horn: `mph match` searches the synth's knobs for the patch that sounds
closest (ADR-0014, spec/components/matching.md). The first match is
`examples/projects/love-train-remix-1-free-synthesised/matches/horn.toml`.

1. Write a match file in the project's `matches/` folder: the synth, the
   score and voice whose `params` are the baseline, the reference by its
   catalogue hash (never a file in the repo), the span, the notes the
   reference plays and when, and the knobs with their ranges. A range must
   hold the score's value (a test checks), and `keep` names what the score
   decides, such as a fall that stays in the key or a fall placed on the
   drop: those knobs are turned only to line the candidates up.
2. On Dean's Mac, from a worktree (the `mac-work` skill), run
   `uv run mph match analyse FILE`. It prints the span's level and pitch
   every quarter of a second, and its strongest partials: check the notes,
   when they start and how long they hold, and fix the file if they're off.
3. `uv run mph match check FILE` hides a patch and must find it again. Trust
   a run only once its check passes. A knob it says is barely heard is one
   whose fitted value is a guess: note it for step 5, where Dean's ear may
   change it. If the check doesn't pass, raise the match's `budget` (the
   horn's 20 knobs needed 18,000 renders) before trusting its run.
4. `uv run mph match run FILE` leaves `reference.wav`, `baseline.wav` (the
   hand-made patch) and up to three candidates, all at one level, in
   `data_dir/matches/PROJECT/MATCH/TIME/`, and prints the closest one as
   `params`. Dean listens and decides; the number only shortlists.
5. Pin the closest candidate, or the one Dean picks, in the score voice's
   `params`, with a comment that names the match file, the run and its
   distance against the baseline's (REQ-MAT-07), and render the take for
   Dean to rate. Pin it whole, every knob the run printed: knobs trade off,
   so a knob put back to its hand-made value makes a sound nobody heard.
   Name the knobs the check barely heard in the comment instead. The
   reference and the search stay out of renders.

What it taught:
- OSC sends every control as a 32-bit float. A test's made-up reference
  must go through float32 too, or the same patch doesn't sound the same.
- The views hear down to 60 dB under the sound's own level. Without that
  floor, rounding noise counted for two thirds as much as a real change of
  tone.
- With the real mph_horn in a cloud copy, a check found 2 knobs exactly in
  360 renders (12 s) and 6 knobs within 0.1% in 2,376 renders (a minute),
  at 24 kHz with 2-second notes. A run at the reference's 44.1 kHz with
  10-second spans costs about ten times as much per render.
