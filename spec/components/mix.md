# Mix

**Status:** draft (for Love Train remix 1, version 2, 2026-11-14; the phaser,
the drive, moving effects and throws for Acid clave, 2026-12-22; the chorus and
a strip's width for its finished version, 2026-12-23)

A score can mix its voices the way a desk does: each voice goes through a
channel strip, some of it is sent to shared effects, and the controls move
bar by bar. A score without a mix renders as before, every voice straight
into its stem, and keeps its hash.

The mix is written in the score, next to the parts. A voice's strip is a
`mix` table on the voice, the shared effects are `sends`, and the master has
a strip of its own. Moves are `automate` tables, a list of points for each
control they move:

```toml
[voices.stabs.mix]
highpass = 200
lowpass = 1200
send = { echo = -8, hall = -14 }

[voices.stabs.automate]
lowpass = [[37, 1200], [53, 3000]]  # opens over groove A

[sends.echo]
kind = "delay"
beats = 0.75
feedback = 0.5
lowpass = 2500
highpass = 250
send = { hall = -12 }

[sends.hall]
kind = "reverb"
decay_s = 3.2
damping = 5000
predelay_ms = 25
highpass = 300
```

### REQ-MIX-01: Channel strips
A voice's `mix` table sets its strip: a high-pass and a low-pass filter, each
24 dB per octave and off unless set (`highpass`, `lowpass`, in Hz), the
low-pass filter's `resonance` (0 to 1), a `level` in dB (0 unless set), a
`pan` from -1 (left) to 1 (right), and what it sends to each of the score's
sends (`send`, in dB). Pan is a balance: the centre leaves both channels as
they are, and turning it towards one side turns the other side down. Sends
take the strip's output, after its filters, level and pan.

The strip takes its voice after the sidechain (REQ-BEN-12), so the voice's
sends dip with it. The master strip (`[master]`) takes the sum of every
strip and every send's return, and has the same filters and level. The
render's master is what comes out of it.
- **Why:** the remix's sound design lives in the mix, as it does in a DAW:
  the stabs reach the echo, the vocals reach the hall, and a part is
  filtered to make room for the others. Dean asked for "sophisticated sound
  design" in his ratings of remix 1's first version (ratings 226 to 234).
  Pan as a balance keeps a centred strip at exactly its voice's level, so
  levels matched by role (REQ-BEN-09) still hold.
- **Verify:** test

### REQ-MIX-02: Send effects
Each table in `sends` is a shared effect that strips feed: one of these two
kinds, a phaser or a drive (REQ-MIX-06), or a chorus (REQ-MIX-08):
- `delay`: an echo every `beats` beats, so it follows the tempo. Each echo
  is `feedback` times the one before (under 1). A low-pass filter in the
  loop (`lowpass`, in Hz) and a high-pass at 80 Hz darken and thin each
  repeat. With `pingpong = true`, the echoes alternate between left and
  right.
- `reverb`: a hall whose tail takes `decay_s` seconds to fall by 60 dB, with
  highs that die away faster above `damping` Hz, after a gap of
  `predelay_ms`. Four allpass filters diffuse the input, then eight delay
  lines feed back through an orthogonal (Hadamard) mix. Each line's length
  drifts by a fraction of a millisecond, so the tail is dense and smooth
  rather than metallic.

Every send returns through a strip of its own, set in the same table:
`highpass`, `lowpass`, `level`, `pan`, and a `send` to a send listed after
it, so dub echoes can fade into the hall. Nothing in a send is random, so a
mix renders the same every time (REQ-AUD-05).
- **Why:** a tempo-synced delay and a smooth hall are the two effects that
  Detroit and dub techno lean on most, and BM-FX-01 and BM-FX-03 describe
  them. SuperCollider's built-in reverbs ring metallically. A feedback delay
  network with an orthogonal mix and slowly moving lines is the standard
  way to get a dense, colourless tail. Only sending to later sends keeps
  feedback between sends impossible.
- **Verify:** test, measure

### REQ-MIX-03: Automation
An `automate` table moves strip controls over the track. On a voice it can
move `highpass`, `lowpass`, `level`, `resonance`, `pan` and each send, named
as in `send`. On a send's table it moves the same controls of the return's
strip, and the effect's own settings that can move (REQ-MIX-06). On the
master it moves all of them but `pan`. Each control gets a list
of points, `[bar, value]`. Bars count from 1, and a fraction of a bar is a
place in it: 43.5 is the third beat of bar 43. Between two points the
control moves in a straight line: frequencies evenly in octaves,
levels and sends evenly in dB, and the rest evenly in their own units. Before
the first point it holds the first value, and after the last point the last.
Two points at the same bar make a jump, so a send can open for one word and
close again: an echo throw (which `throws` writes shorter, REQ-MIX-07).
A level or send of `-inf`, or anything at -90 dB or lower, is silent, and
a move from silence starts at -90 dB.

A filter that is automated is on, even if the strip doesn't set it. Every
change is smoothed over 5 ms, so a jump doesn't click. An excerpt
(REQ-TRK-03) plays the automation of its own bars: each control starts at
the value the track has at the excerpt's first bar, and ends at the value it
has just before the bar after the excerpt's last. A jump on that bar belongs
to the bar, so the excerpt ends where the jump leaves from.
- **Why:** filter sweeps, swells and echo throws are how a track moves from
  one section to the next without new parts. A throw on the last word of a
  vocal line is the dub way of weaving a vocal into a groove. Octaves and
  decibels are how ears hear frequency and level, so straight lines in
  them sound even. Until 2026-12-22 an excerpt ended at the value a jump on
  the bar after it landed on, so its last bars drifted towards a move the
  track only makes later: the last two bars of Acid clave's block turned
  their 303 towards a square wave that belongs to the bar after them. It
  changed what 8 takes of three older blocks would render next (BM-LTDJ-02,
  BM-LTDJ-03 and BM-LTFS-03).
- **Verify:** test

### REQ-MIX-04: Rendering a mix
A score with a mix renders in SuperCollider in one pass. Each voice writes
its stem as it enters its strip, so stems stay dry and every check
measures them as before: a filter or a send never moves a hit away from
its template. The sidechain's targets are also written before they are
ducked, for REQ-BEN-12's dip check. The master comes out of the master
strip in the same pass. A second pass writes the master alone, and it must
match the first exactly (REQ-AUD-05).

SuperCollider gets enough working memory for every send's delay lines on
top of the voices' share. Any SuperCollider render, mixed or not, fails
with a plain reason if a synth couldn't start, since a note or a part of
the mix would be missing.

In Renoise the mix is built the Renoise way, with send tracks, native
effect devices and automation in the patterns (REQ-REN-10). Its stems are
rendered dry too, with the strips, sends and master devices switched off.
Renoise builds a benchmark's mix as it builds an arranged track's, as long
as the mix uses only what REQ-REN-10 builds: delay and reverb sends, throws,
and filters and levels that move. A benchmark whose mix needs more renders
in SuperCollider until #30 and #50 build it (REQ-BEN-07).
- **Why:** measuring the dry voices keeps every existing check meaningful.
  One pass for stems and master, instead of a separate bypass render and a
  full second render, keeps an 8-minute track within the Mac's disk (about
  9 GB free on 2026-11-14), and the master is what the determinism check
  needs. On 2026-11-14 a test mix with one echo at 96 kHz used up
  SuperCollider's default 8 MB: most notes never started, the render still
  "succeeded", and only the timing check noticed. A benchmark's mix waited
  for its Renoise take until BM-DRUM-09's jungle takes (Dean's idea 15)
  needed an echo in both engines, and a benchmark's echo and filters are the
  same Renoise devices as a track's.
- **Verify:** test, measure

### REQ-MIX-05: A take's sound against a target's
`scripts/take_compare.py BENCHMARK TARGET` compares the newest render of a
benchmark's take with the newest render of another benchmark's take
(`--take` and `--target-take`, each the Renoise take unless given), from
their dry stems (REQ-MIX-04): each role both of them play, and the sum of
those roles. A role is a voice by its name, or every voice that plays it
where the score says so, or the brief it was assembled from (REQ-PRT-03).
For each it gives:
- its loudness where it plays, integrated, in LUFS: its silences don't
  count, so a track can be held against one with other sections;
- its level against that sum, in dB: its energy over the sum's;
- its spectral centroid;
- its share of energy in five bands, in dB: sub 20 to 60 Hz, low 60 to 250,
  mid 250 to 2,000, high 2,000 to 8,000 and air 8,000 to 20,000;
- its width: its side's energy against its mid's, in dB;
- its strongest partial and its note, read between FFT bins, or none for
  a noise: a partial that stands under 15 dB over the spectrum within a
  third of an octave of it isn't a pitch.

A role only one of them plays is named and left out of both sums. Then it
lists the widest gaps, the take's minus the target's, each against what's
plain to hear in a mix: 2 dB of loudness or level, half an octave of
centroid, 6 dB of a band's share or of width. A band under -40 dB of its sound's energy
counts as -40, and a side 30 dB or more under its mid (channels 0.998
alike) counts as 30 under, since neither is heard beside the rest. A take
with no render, or one whose stems aren't on disk, is named. It prints
only numbers and copies nothing, so a private stem's sound stays where it
is.
- **Why:** Dean (2026-12-05) wants BM-LTFS-01's Renoise take brought to the
  sound of BM-LTDJ-01, remix 1 itself without its vocals, in rounds, with
  "mathematics and music theory principles". BM-LTFS-05 kept BM-LTDJ-05's
  strips, sends and master, so the two blocks' dry stems differ only in
  their sounds, and matching those matches the mixes. The first
  comparison was a one-off script on the Mac (2026-12-05): it found the
  free take's kick tuned above the target's (its body near 65 Hz against
  57), its clap, ride and rim pitched patches around 120 to 320 Hz where
  the target's are bright, its hats wide where the target's are mono, and
  its shaker 6 dB loud. Each round needs the same numbers, measured the
  same way, to show what moved. A voice's level is against its own take's
  sum, so one voice too loud makes the rest read quiet: the widest gap
  goes first. A brief's track has the roles of the take its parts are from
  and not its voices: held against it role by role, the first two in jungle
  and tech house showed a chord 8 dB too quiet, and congas that would have
  been up to 27 dB too loud on a synth, before anyone heard them
  (2027-01-01).
- **Verify:** test

### REQ-MIX-06: A phaser, a drive, and effects that move
Two more kinds of send (REQ-MIX-02), which only SuperCollider plays so far:
- `phaser`: eight allpass filters in a row. What it returns is as loud as
  what went in, with its phase turned, so where the voice's own strip sounds
  beside it four notches move through the sound. They sweep from `low` to
  `high` and back (in Hz, 300 and 4,000 unless set) once every `beats` beats
  (up to 256), evenly in octaves, the right side a quarter of a sweep behind
  the left.
- `drive`: overdrive by `drive` dB (0 to 36), softened by a low-pass at
  `tone` Hz (5,000 unless set). What it takes in is cut below 120 Hz first,
  so the low end stays clean. Its curve is averaged from each sample to the
  next (antiderivative antialiasing), which keeps what it adds in tune, and
  beside the voice's own strip it is parallel distortion.

An `automate` table on a send's table moves these settings of its effect:

| kind | settings that move |
|---|---|
| `delay` | `beats`, `feedback` |
| `reverb` | `decay_s` |
| `phaser` | `low`, `high` |
| `drive` | `drive`, `tone` |

`lowpass` there moves the return strip's, not the delay's own. Every value on
the way has to be one the setting could hold still at, and an echo never comes
after more than 4 seconds. An echo whose `beats` moves bends in pitch while it
does, as a tape echo does when its speed changes. No send can have the name of
a strip control, and a send can't feed one named after a setting of its own
that moves: the name would mean two things.

A score with a phaser, a drive, an effect's setting that moves, or a
`resonance` or `pan` that does has no `renoise` take, and asking for one says
why.
- **Why:** Dean, 2026-12-22, on Acid clave's first version: "We can get more
  twisty with the effects and acid knobs too." The two effects mph had stood
  still. A phaser and overdrive are what acid and electro put a 303, a break
  or a choir through, and feedback turned up into a break and then let go is
  how a dub mix is played. As sends, they take as much of a voice as its
  strip gives them, and a brief turns them like any other knob
  (REQ-ASM-13). Both are made in full in synthdefs.scd, so they repeat
  bit for bit and the take's code holds them (REQ-BEN-23).
- **Verify:** test (with the real SuperCollider: the notches move from where
  `low` puts them to where `high` does; harmonics grow with `drive`; echoes
  stop when their feedback closes; an echo whose time shortens plays sharp by
  as much as it should), listen

### REQ-MIX-07: Throws
A voice's `throws` opens one of its sends only on the steps
marked `X`: `throws = { echo = ". . . . . . . . X X X X . . . ." }`. A row has
16 steps a bar (12 in triplets), can be several bars long and repeats from the
track's bar 1, as a pattern's does (REQ-BEN-17). While it is open the send has
the level the voice's `mix` gives it, and it is silent the rest of the time.
It opens and closes 5 ms early, the time a strip takes to move a control: what
starts on the step is sent from its first sample, and what starts just after
the throw isn't sent at all. A send is thrown to or automated, not both, and
one the voice's `mix` gives no level can't be thrown to.
- **Why:** an echo on one word, with the rest of the line dry, is the dub way
  of weaving a voice into a groove (REQ-MIX-03). As automation it takes four
  points for each word, in the track's own bars. As a row beside the notes it
  goes wherever the line does, so a part can carry it (REQ-PRT-02). Opened
  on the step itself, a rim hit lost 2.4 dB of its echo, all of it from the
  attack (2026-12-22).
- **Verify:** test (with the real SuperCollider: a hit that is thrown echoes at
  its full level, and one that isn't doesn't), listen

### REQ-MIX-08: A chorus, and how wide a strip is
`chorus` is one more kind of send (REQ-MIX-02): what a voice sends it comes
back from a delay whose length a slow triangle sweeps, from 1.6 ms to
`sweep_ms` more (3.7 unless set) and back, `rate` times a second. The right
side turns the other way from the left. What it takes in is cut below 150 Hz,
so the low end stays where it is, and it comes back through a low-pass at
`tone` Hz (8,000 unless set). Beside the voice's own strip, a chord in one
place becomes several that drift against each other, across the whole width.
All three settings move in an `automate` table (REQ-MIX-06).

A strip's `width` says how much it keeps of what its two sides don't share: 0
is mono, 1 leaves it (as a strip does unless it is set), and 2 doubles it. It
sits after the strip's filters and before its `pan`, on a voice, a send's
return or the master, and it moves like the other controls. A sound that is
the same on both sides has nothing to widen: it needs a chorus or a hall.

A score with either has no `renoise` take, and asking for one says why.
- **Why:** Dean, 2026-12-23: "In general the tracks sound cold, one
  dimensional and empty even though the beat is good." Acid clave measured 5 to
  7 dB narrower between 250 Hz and 1 kHz than the free remix, which Dean
  passed. The records the style comes from got theirs from a polysynth's
  chorus and from strings: 808 State's "Pacific State" sits on a Juno-106's
  chords (docs/research/warmth-and-depth.md). That synth's chorus is a triangle
  of about half a sweep a second whose right side is the left's turned over,
  which is what these settings make. A live recording can be as wide as it
  likes and still have to share a mix, so a strip can take width off as well
  as add it.
- **Verify:** test (with the real SuperCollider: a mono organ comes back wide
  above 150 Hz and mono below it, and in tune to within the sweep's 6.4 cents;
  a width of 0 is mono, 1 changes no sample and 2 doubles the sides), listen
