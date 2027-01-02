# Tracks

**Status:** draft (arranged scores for the Love Train remixes, 2026-11-14;
stems' tempo, a track's rate and cues inside sections for remix 1, version 2;
phrases for the free version of remix 1, 2026-11-21)

A track is a long score in a project of its own, such as a remix. It is the
same TOML as a benchmark (REQ-BEN-04), with four additions. Sections say
which voices play in which bars. A clip voice plays whole bars of a
recording, such as a full track or one of its stems (REQ-CAT-10,
REQ-CAT-11). A phrase voice plays written lines, such as a sung part, cued
the way clips are. And an excerpt is a block of a track's bars that renders
and is rated on its own, so Dean can judge a track in pieces before it is
finished.

Tracks render the way benchmarks do (REQ-BEN-06, REQ-BEN-10): a Renoise song
or a SuperCollider pass for each take, stems, the checks, and the 48 kHz /
24-bit delivery. Renoise gets time in proportion to the audio it renders, so
an 8-minute track has as long as it needs. Their entries live in `spec/tracks/`, one file per source
track and a heading per project, written like benchmarks: what to hear, why,
and how it is verified.

### REQ-TRK-01: Sections
A score can be arranged in `sections`, each with a name, its first and last
bar, and the voices that `play` in it:
`{ name = "Departure", bars = [29, 32], play = ["source:train"] }`. Sections
follow each other from bar 1 to the score's last bar, with no gaps and no
overlaps, and a section may play nothing. A drum or melodic voice plays its
pattern in the bars of the sections that list it and rests in the others.
Its pattern runs on underneath, so when the voice comes back it plays what
it would have played there, with the same velocities, humanising and chance
(REQ-BEN-20). A score
with no sections plays every voice in every bar, as before, and keeps its
hash.
- **Why:** an 8-minute remix is built from sections (Dean, 2026-11-13: "a
  Renoise project file per remix", "about 8 minutes"), and voices come and go
  between them: remix 1's DJ intro is kick and hats only, and every new part
  stops for the train passage. A benchmark plays every voice in every bar,
  which can't say that.
- **Verify:** test

### REQ-TRK-02: Clips of a recording
A clip voice plays bars of one recording, pinned by its hash (REQ-BEN-16), and
names them in `clips`: `clips = { train = [9, 12], groove = [13, 28] }` names
the recording's bars 9 to 12 and 13 to 28. The recording's bar 1 starts at
its first sample, unless the voice says where it starts (`bar_one_s`). A
section cues a clip by naming it after the voice (`"source:train"`), and the
clip starts on the section's first bar. A section that lists the voice on its
own lets the clip that is playing carry on. A clip stops at its own last bar,
when a section cues another clip, when a section leaves the voice out, or at
the end of the score. Nothing else stops it: no voice can choke a clip voice.

A clip is never stretched or pitched. The recording plays at its own speed, so
the score must be at the recording's tempo as the catalogue measured it
(REQ-CAT-10), to within 0.01 BPM, or the render stops and says why. A clip
plays at the recording's own level, plus the voice's `gain_db`, with none of
the level matching that kit sounds get (REQ-BEN-09). A clip voice needs its
recording: it never searches the catalogue for another sound or falls back
to a synth. So a score with clips gets no `synth-kit` take (REQ-BEN-07).

In Renoise, each clip is cut from the recording, sample for sample at its own
rate, into a sample of its own in the voice's instrument, on its own key from
C-4 up. So the pattern shows one note for each cue. Autoseek is on, so
starting playback in the middle of a clip plays it from the right place, and
Autofade keeps the cuts free of clicks. In SuperCollider, a cue plays the
recording from the clip's first frame.

Every render checks each cue against the recording, near its start and near
its end: at the loudest half second in the cue's first quarter and in its
last quarter, so a vocal line that starts on beat 2 is checked where it
sings, not in the silence before it. The clip's stem must line up with the
recording's bars to within 1 ms, and cancel against them until what's left
is 20 dB or more below the cue's loudest half second. So a clip that starts
late, drifts, plays the wrong bars or plays at another speed fails.
- **Why:** a remix is built from the source's own bars (2026-11-13: "take a
  few loops, stem separate them, infuse it with other sounds"). The research
  for remix 1 recommends a re-edit built from source bars before anything
  else, to test cutting, long samples, rendering and delivery. At 120 BPM
  every bar of Love Train starts on an exact 2-second line, so whole bars cut
  cleanly and nothing needs stretching. Cutting each clip once, without
  converting it, follows REQ-AUD-01 and REQ-AUD-02. Renoise's sample offset
  effect reaches only 256 points in a sample, 1.3 s apart in Love Train, and
  slicing every bar would need a note in every bar. Checking against the
  recording itself, not a template cut the same way, catches a wrong bar as
  well as a late one. SuperCollider plays a recording at another rate
  through cubic interpolation, which follows low sounds closely and bright
  ones less so: a real render of white noise from 44.1 kHz at 48 kHz kept
  -11 dB after cancelling, against -64 dB for noise below 2 kHz
  (2026-11-14). A stem's faint leftovers between lines are that kind of
  sound, so each window is judged against the cue's loudest stretch, not
  against itself; a bright recording played loud still fails. The stem is
  lined up with each window by shape, not by size: a window that ended as
  a sung line came in lined up one pitch period (6.7 ms) late, where the
  voice was louder (remix 1's second version, block 1, 2026-11-14).
- **Verify:** test, measure

### REQ-TRK-03: Excerpts
A score file can be an excerpt of a track: `excerpt = { of = "BM-LTDJ-05",
bars = [25, 48] }`, with its own id, title, project and "Hear:" text. It plays
exactly those bars of the track, with the same voices, sounds and takes. Its
sections are the track's, cut to its bars. Each pattern plays what the track
plays there. A clip already playing at its first bar is cued again from the
bar it has reached, and the notes chance gives are the track's
(REQ-BEN-20). It keeps only the clips it plays, so its Renoise song
holds just those. It renders, is measured and is rated like any benchmark,
as a song of its own. The track's sections and clips outside its bars don't
shape its hash, so changing them doesn't make it render again.
- **Why:** Dean asked for "some small sections for early feedback, then the
  final track separate" (2026-11-13). An excerpt is cut from the track's score
  rather than copied, so what Dean rates is what the track plays there, and a
  change to those bars of the track reaches the excerpt. A block of 24 to 32
  bars lasts about a minute, like a benchmark, and its Renoise song is small
  enough to open and work on.
- **Verify:** test

### REQ-TRK-04: Sections in Renoise
In a track's Renoise song, every section starts a new pattern, and the
pattern sequencer shows the section's name there. A section longer than 4
bars runs over patterns of up to 4 bars. A clip that stops before its own
last bar gets a note-off where it stops.
- **Why:** Dean works on these songs by hand (2026-11-08: "individual
  human-editable tracks"). Named sections in the sequencer are how Renoise
  users find their way around an arrangement, and they let Dean move, copy
  or repeat a section as one block.
- **Verify:** test; inspect: open a track's song in Renoise

### REQ-TRK-05: Stems keep their recording's tempo and licence
A stem separated from a recording (REQ-CAT-11) plays at the recording's
speed, so a clip voice that pins a stem places its clips by the tempo the
catalogue measured for the recording it came from, when the stem has no
tempo of its own. Bar 1 is where it is in the recording. The report lists a
stem with its recording's licence, and any other sound that mph made, such as
a trim, with that of the file it came from.
- **Why:** remix 1's second version plays the vocals and the train's horn
  from their stems, not from the mix. Demucs keeps every sample in place,
  so a stem has its recording's grid, but the catalogue measures tempo for
  sources, not for derivatives. A stem is still the recording's music: on
  Dean's Mac the report listed the stems' licence as unknown, where the
  whole recording had been private (2026-11-14). A trim is too, and was
  listed as unknown until 2026-12-30, so that a track which played a cut of a
  recording that is free to use couldn't be marked `licence:clear`.
- **Verify:** test

### REQ-TRK-06: A track's sample rate
A track can render at a rate of its own, `rate = 48000`, in place of the
production rate (REQ-AUD-02), but never below the delivery rate. Its stems,
master and checks use that rate, and its delivery needs no conversion.

SuperCollider writes a pass to one file, with two channels for each voice, two
for each voice the sidechain ducks and two for the master. A WAV holds 4 GB, so
a pass that needs more is written as an RF64, a WAV that counts in 64 bits.
Each part then goes into a file of its own, and is read from there when it is
measured, one at a time: a long track of many voices takes disk, not memory.
A pass that the disk has no room for, with its parts beside it, stops before it
starts and says what it needs. A track that `mph assemble` makes has the
delivery rate as its own (REQ-ASM-01).
- **Why:** an 8-minute track with 14 voices writes about 2.6 GB of stems at
  48 kHz and twice that at 96 kHz, and Dean's Mac had about 9 GB free
  (2026-11-14). The new synths are band-limited (REQ-AUD-04), so they don't
  need the higher rate to keep aliasing down, and the clips play from
  recordings at 44.1 kHz. scsynth cuts a WAV that is too long short, and
  says nothing: an assembled 8-minute track of 12 voices needed 6.2 GB at
  96 kHz, lost its last 143 s, and failed seven checks that didn't say why
  (2026-12-22). A lower rate isn't always the way out: Acid clave's 38 voices
  need 5.6 GB for 5:30 at 48 kHz, on a Mac with 16 GB of memory (2026-12-23).
- **Verify:** test (with the real SuperCollider: the same sound in either file)

### REQ-TRK-07: Cues inside a section
A clip voice can cue clips at the start of any bar, not only where a
section starts: `cues = [[40, "verse-1"], [44, "verse-2"]]`. The section
holding that bar must list the voice, and nothing else may cue it in the
same bar. A clip cued this way stops like any other: at its last bar, at
the next cue, in a section that leaves the voice out, or at the end. A
section can list the voice on its own while nothing plays, as long as one
of the voice's cues falls inside it. An excerpt keeps the cues in its bars.
- **Why:** a singer starts a line where it fits the song, not where the
  arrangement changes. Love Train's lines start on beat 2 of even bars, as
  pickups into phrases that start on odd bars. Cueing them inside sections
  keeps the sections, and the Renoise patterns made from them
  (REQ-TRK-04), lined up with the phrases.
- **Verify:** test

### REQ-TRK-08: Phrases
A melodic voice in a track can hold `phrases` instead of one pattern: named
lines of a bar or more, each written in the rows a melodic voice uses
(`gate`, `notes`, `accent`, `slide` and `syllables`; REQ-BEN-17, REQ-BEN-19),
as in `[voices.lead.phrases.hook-a]`. Phrases are cued the way clips are
(REQ-TRK-02, REQ-TRK-07): a section names one after the voice
(`"lead:hook-a"`), or the voice cues one in any bar (`cues = [[60,
"hook-a"]]`). A phrase plays once, from its first bar, and stops at its own
last bar, at the voice's next cue, in a section that leaves the voice out,
or at the end of the score. A note still held when it stops ends there.
Between phrases the voice rests. The voice's synth, controls, chord
(REQ-BEN-18) and mix are the same for all its phrases. In a track assembled
from a brief, a voice with phrases plays them in turn, in the order its part
gives them, from the first bar of each section that plays it until the
section ends.

Its level (REQ-BEN-09) is measured on the first note of its first phrase.
An excerpt keeps that phrase and the phrases it cues, and leaves out the
rest, so changing a phrase outside its bars doesn't make it render again.
An excerpt that starts inside a phrase cues the phrase again from the bar
it has reached, and a note held into the excerpt's first bar is left out,
as a pattern's is (REQ-TRK-03).
- **Why:** the free version of remix 1 (issue #68) needs vocal lines that
  no recording holds. A sung line starts where it fits the song and is
  sung once, like a clip, but it is written as notes, so a synth sings it
  and Dean can change any note. A pattern repeats in every bar it plays,
  which a sung line never does, and writing a line out over the whole
  track would bury it in rests. Measuring the level on one fixed note keeps
  a track and its blocks at the same level. A brief names roles and not lines,
  so its robot asked one question a section and then said nothing (2026-12-22).
- **Verify:** test
