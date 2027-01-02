---
name: renoise-bridge
description: Change or debug mph's Renoise bridge (the song plan, the mixer plan and the Lua tool that builds, renders and saves songs in Renoise). Covers where things are, the fake Renoise, checking in real Renoise, what Renoise 3.5.4 really calls and shows, and the traps in its API.
---

# Change the Renoise bridge

The bridge turns a score into a Renoise song (spec/components/renoise.md,
REQ-REN-03 and REQ-REN-08 to REQ-REN-13):

- `src/mph/renoise/plan.py` writes the song plan: patterns, notes, sampled
  synths, what to render and where to save.
- `src/mph/renoise/mixplan.py` writes its mixer: devices, send tracks,
  automation and the duck.
- The Lua tool in `src/mph/renoise/tool/com.mph.bridge.xrnx/` builds,
  renders and saves the song inside Renoise: `build.lua` (tracks, notes,
  instruments, plug-in instruments), `mixer.lua` (devices, automation, render
  modes), `main.lua` (jobs, idle steps, saving).
- `src/mph/renoise/surge.py` reads and edits a Surge XT patch inside the
  state Renoise keeps for it (REQ-REN-13).

## The loop

1. Spec first: the requirement and its Why in `spec/components/renoise.md`.
2. Change the plan and the Lua together. The tests run the real Lua under
   LuaJIT, Renoise's own Lua (plain Lua 5.1 where LuaJIT is missing), against
   `tests/renoise/fake_renoise.lua` (marked `lua`):
   `test_mixplan.py` checks the plan, `test_mixer.py`, `test_plan.py` and
   `test_bridge.py` what the tool builds (through `tests/renoise/harness.lua`),
   and `tests/test_renoise_check.py` the real-Renoise check.
3. The fake is a model of Renoise 3.5.4: its devices are named, ranged and
   shown as the real ones are (below). Change it only to match what real
   Renoise reported, never just to make a test pass.
4. Push, then run `scripts/renoise-check REF` on Dean's Mac with Renoise
   closed (the mac-work skill). It builds small songs in real Renoise.
   The third has a mix and sampled synths, and the check fails if a planned
   setting doesn't show what was asked, the duck fails REQ-BEN-12's checks, a
   #Send mutes its source or an echo comes back late. Its report lists every
   parameter of every kind of device as Renoise names and shows it, and the
   settings in their preset data. When it fails, fix the plan's names and
   units from that report, and the fake to match. Ask for its output word for
   word: a summary loses the names.
5. A render needs the installed tool to match the code that renders. Close
   Renoise, run `uv run mph renoise install` from that worktree, render, then
   put back the tool Dean's checkout uses.
6. Hold a render beside the track's other engine, voice by voice, both rendered with
   `--stems`: `uv run python scripts/take_compare.py BM-ID BM-ID --take renoise
   --target-take supercollider`. A check holds each voice to itself, so all of them passed
   with the free remix's rim shot 24 dB too quiet (2027-01-02).
7. A new file in the tool's folder goes on `bridge.TOOL_FILES`, the list
   `mph renoise install` copies, and a new Lua file also goes on
   `rerender.CODE`, so it counts as a change to the renders (REQ-BEN-14).
   `test_bridge.py` checks both. A file left off the first list stopped
   Renoise loading the tool at all (2026-11-21).

## What Renoise 3.5.4 calls and shows

From renoise-check on Dean's Mac (2026-11-20). Values in quotes are as
Renoise shows them.

- **Digital Filter**: Type ("LowPass" to "HighPass"), Cutoff in kHz to two
  places ("0.03 kHz"), Resonance in % (default 12.5), then "(void)" and
  Inertia. Its model isn't a parameter: it's `<Model>` in the preset data,
  Biquad by default (12 dB an octave); the manual's others are Butterworth
  4n and 8n and Chebyshev 4n and 8n. Renoise takes a new model from the
  preset data, and Butterworth has no resonance: its Resonance knob turns
  into "(void)". So plain filters are Butterworth 4n and resonant ones stay
  Biquad.
- **Gainer**: Gain from "-INF dB" to "12.041 dB" (a linear 0 to 4
  underneath), Panning ("50 L", "Center", "50 R"). By default it glides to
  each new gain, to avoid clicks; `SmoothParameterChanges` in its preset
  data, kept out of its panel, turns that off (Renoise's developers on
  their forum, 2022). The Duck has it off.
- **#Send**: Amount (dB), Panning, Receiver (the send track's number, from
  0). Keeping the source is `<MuteSource>false</MuteSource>` in the preset
  data, which is also the default; `SmoothParameterChanges` and
  `ApplyPostVolume` sit beside it.
- **Multitap**: "Mute Dry" (On means fully wet), then for each tap T1 to T4:
  "Dly Left" and "Dly Right" (ms), "Amount", "L Feedback" and "R Feedback"
  (%), "Ping Pong", "Flt Mode" ("Off", "In + Feed", "Output" and others),
  "Flt Type", "Flt Freq." (kHz), "Line Sync", and with line sync on, the
  time in lines is "L Sync Time" and "R Sync Time". "Sync L DelayTime" is a
  pattern command's target that always reads -1. Only T1 is loud by default.
- **mpReverb 2**: Duration and Predelay (ms), Wet Mix and Dry Mix (%). It
  has no damping.
- **Bus Compressor** (before the Maximizer, REQ-MST-01): Threshold -60 to 0 dB,
  Ratio 1 to 20 (shown as "2.000 :1", so its unit is `ratio`: read as a plain
  number, nothing matched), Attack 0.1 to 1,000 ms, Release 1 to 2,000 ms, Makeup
  0 to 30 dB, Knee 0 to 30 dB (default 10; mph leaves it). Its role is `master`, so the null
  test's renders keep it.
- **Maximizer** (the master's limiter, REQ-MST-01): Boost 0 to 18 dB
  (default 0), Threshold -60 to 0 dB (default -0.02), "Peak Rel." 1 to
  160 ms (default 1), "Slow Rel." 60 to 400 ms (default 80), Ceiling -6 to
  +3 dB (default 0); the dots are part of the names. It holds sample peaks
  at its threshold, then turns the whole signal down by its ceiling, so the
  ceiling isn't limiting: a master at -2 dB measured exactly 0.5 dB under the
  same one at -1.5, at every boost. True peaks go over the ceiling (0.1 to 2.3 dB,
  more with more boost), so it sits under the true-peak limit by that. Holding a
  kick hard, it moves the middle of the wave off zero (-52 dBFS on BM-MST-01),
  and mph centres the finished render, so the saved song plays without that. Its role
  is `limit`, and the null test's two renders (mode `null`) leave it off:
  working hard, it turns the tiny differences between two renders into
  large ones (the free remix's club master nulled at -60.4 dBFS at boost
  12 dB, where the streaming master's 5.2 dB gave -130.5, REQ-AUD-05).
- **AHDSR** (an instrument's volume modulation): Attack, Hold, Decay and
  Release from 0 ms to 60 s, Sustain 0 to 1.
- **Automation timing**: Renoise reads automation once a tick (16 ticks a
  line in mph's songs, Renoise's most). With the Gainer's smoothing on, the
  remix's 24 dB, 2 ms duck, drawn 20 ms early, fell over about 25 ms and
  never reached its depth (2026-11-20). With it off, the Duck steps once a
  tick: it's drawn one tick early, and a song with a duck gets enough lines
  a beat that its release steps at most 0.35 dB a tick (`plan.lpb`,
  `mixplan.release_step_db`, REQ-REN-11). renoise-check prints the duck's
  real shape around a kick on a steady tone ("the duck on the steady tone,
  around a kick (ms: dB): ..."), how many samples apart each ducked render
  and its dry render are ("... stem runs N samples behind ... dry"), and
  each part's first 2 ms. Read the shape before changing the curve. A note
  that starts from silence with the song can read strangely in its first
  half-millisecond: check the dry level there before blaming the duck.
- **Notes chance moved** (REQ-BEN-20): every note of a track needs a line
  of its own (build.lua writes one note column, so a second note on a line
  replaces the first), and a choke's note-off that falls 8 ms or more
  before a note on its line would be dropped, letting the hat ring on. A
  song whose score has chance or double taps doubles its lines per beat,
  up to 16 (24 with triplets), until neither happens (`plan._apart`,
  REQ-REN-06); BM-DRUM-12's takes run at 8 or 16. Scores without chance
  keep the lines per beat they had.
- **Overlapping dips**: where a kick comes before the last dip has come
  back (the remix's kick pushed onto the last eighth), the deeper dip wins
  in Renoise. Added up, as SuperCollider does, the two held the depth for
  90 ms past the next kick and then came back about five times as steeply
  as one release, which Renoise's ticks turned into 0.8 dB steps; the
  remix's four blocks failed REQ-BEN-12's steps (2026-11-20). A take's
  "biggest step on the way back" check says where its step is, the level
  either side and the dry part's own level there: a big change in the dry
  level means a note starting, not the duck. A fall just before a hit is
  that hit's own dip, drawn a tick early, so the check ends each way back
  at its highest point (REQ-BEN-12). Before it did, the remix's takes
  failed at 3.7 dB, half a millisecond before each kick that came 250 ms
  after the last (2026-11-21).

## Plug-in instruments

A voice can play a plug-in, Surge XT first (REQ-REN-13). The plan names it
(`plan.Plugin`), gives its patch as the state Renoise keeps for it (base64,
the text of `<ParameterChunk>` in the plug-in's preset data) and any
parameters by the values they show, set after the patch. Its gain is the
plug-in instrument's volume, a chord plays a note column a note, and a tied
note overlaps the next in the other columns so the synth plays it legato
(0Gxx glides only samples).

- Surge XT's state is its patch: "sub3", the sizes of its XML and its six
  wavetables, the XML (each parameter by its storage name, such as
  `a_osc1_type`), the wavetables. JUCE wraps it: in a property list under
  `jucePluginState` for an Audio Unit, with its own data after it for a
  VST3. `surge.with_patch` edits the patch inside either and keeps the rest.
- Surge XT 1.3.4 shows a host 775 parameters, such as "A Osc 1 Type",
  "A Osc 1 Retrigger" and "A Osc Drift" (Dean's Mac, 2026-11-22, through
  pedalboard; Renoise's own names are in renoise-check's report). Its model
  for the Twist oscillator, its wavetables and its modulation routings are
  only in the patch. As it comes it doesn't render a note the same way
  twice; with every oscillator retriggered and no drift it does.
- Renoise 3.5.4 keeps `<ParameterChunk>`'s base64 in a CDATA section
  (`<![CDATA[...]]>`). renoise-check found it on 2026-11-29: decoded
  leniently, the letters of "CDATA" were read as data, every byte after them
  shifted, and the VST3 chunk wouldn't decode at all. `surge.bare` takes the
  base64 out, decoding is strict, and the bridge writes a patch back in a
  CDATA section when the device's own chunk is in one. Renoise lists Surge
  XT 1.3.4 with 775 parameters as an Audio Unit (`aumu:SgXT:VmbA`) and 774
  as a VST3.
- Inside the CDATA (renoise-check, 2026-11-29): the Audio Unit's state is a
  binary property list (keys manufacturer, data, element-name, subtype,
  version, type, jucePluginState, name), the patch whole under
  jucePluginState; the VST3's is a VST3 preset ("VST3", version 1, the class
  id as 32 ASCII characters, where its list is) whose "Comp" chunk holds the
  patch and 31 bytes of JUCE's data, and whose "Cont" chunk is empty. The
  fake frames the VST3 the same way, and the Audio Unit as an XML property
  list (Lua can't easily write a binary one; mph reads both).
- Loading a plug-in renames its instrument ("AU: Surge XT (Init)",
  "VST3: Surge XT"), so the tool names it after its voice last. The fake
  renames it too, and the result file gives each plug-in's track as well as
  its instrument's name, so key plug-ins by track.
- The fake's Surge XT parameter names, ranges and how they show are guesses
  until renoise-check reports Renoise's. Jobs 4 and 5 of
  renoise-check print how Renoise lists the plug-in, every parameter across
  its range, the preset data around the chunk and what the chunk holds, then
  load edited patches and check they took and play the same twice. Job 6
  plays a score voice with a Renoise table (a factory "Init Saw" turned to a
  sine, its detune after it) through the render's own code; its recipe
  steadies it too (every oscillator retriggered, no drift), since Surge XT
  seeds its chance from the clock and a factory patch as it comes never
  renders the same twice.
- Surge XT takes a new state, or a turned knob, on the next block it
  processes. A sweep of its knobs (describing them, or settling a value by
  turning it) can leave the swept values in its state, such as an effect
  turned to "Audio In", which silences it. So change Surge XT in its patch
  XML, by storage name, not with swept knobs, and read its state back only
  after it has processed a block.
- Renoise 3.5.4 doesn't redraw a VST3's knobs after the plug-in takes a new
  state: a patched VST3 Surge XT played the sine its state held while
  Renoise still showed "Classic" (renoise-check, 2026-11-29). Judge a
  patched plug-in by its state and its render, not by what Renoise shows.
- A note-off only sends a plug-in's note into its release, as long as the
  patch makes it: in BM-LTFS-01's take (2026-12-05) Surge XT's T8 Cymbal
  rang on through the closed hat that chokes it, 0.1 dB under its peak. So
  a plug-in voice that another voice chokes gets a Gainer named Choke,
  first on its track and on in every render, automated silent from the
  first choking hit after each of its notes until its next note
  (`mixplan.choke_curve`, REQ-REN-13). Samples choke by note-off alone. The
  fake's Surge XT rings 0.3 s after a note-off, so without the Choke the
  choke check fails in tests too.

## A lab pick in the Renoise take

A voice's `[voices.X.renoise]` table (REQ-REN-15) names the plug-in, the
patch file (relative to Surge XT's data folder, `surge.DATA`) and the
recipe's `turn` list, from the pick's `lab.json` recipe (`patch` and
`turned`), as text: `scripts/surge_lab.py --picks "bass 3"` prints it, raw
values in full. Only the Renoise take reads it. For such a voice the
render (`render._plug_in`) runs two small jobs before the song's, in the
same Renoise: one loads the plug-in bare and reads back its preset data,
which is Renoise's own framing of Surge XT's state; the other plays the
voice's first note on the plug-in alone, after the lead-in (a hit at middle
C, held a sixteenth note) for its level and for how long it rings after its note-off
(to 60 dB under its peak), which gives its templates their room. Then the
song's track loads the plug-in, the patch in that framing, and the knobs.

The bridge (`setup_plugin` in build.lua) finds the knobs by name as soon
as the plug-in loads (the names the lab saw) and keeps each one's place
among the plug-in's parameters, not the parameter: once Surge XT takes a
patch, Renoise has made them anew, and one found before fails with
"trying to access a nil object of type 'class FilterDeviceParameter'"
(renoise-check's job 6, 2026-12-04). `knob(instrument, place)` asks for it
again each time it's turned or read. It turns auto suspend off, and
lets Surge XT play a block (`slice.wait`, three idle steps) after the
patch, after the type knobs (the plan's first `types`) and after the rest.
Each knob with `shows` must then show it, trimmed and in any case, or as
the same number and unit within a step of the last digit; after the renders
`main.lua` checks again, and a knob that moved fails the job. Once the knobs
show their values, auto suspend goes back to what Renoise gave it: kept
playing through the renders too, Surge XT rendered job 5's steadied patch
0.00014 of its peak apart twice (2026-12-04), where suspended between
renders it had rendered it the same both times. renoise-check prints where
two renders part (`where_apart`) when they do. The fake
models the hard case: a suspended plug-in plays no block until a render,
and the harness's `silent` option turns the audio off, so the check after
the renders is what catches it.

Surge XT seeds its chance from the clock (`SurgeStorage::rngGen`, seeded
from the system time): an oscillator that isn't retriggered starts each
note at a random point in its cycle, and drift and noise draw from it too.
So the level job renders each voice's note twice, after a warm-up, and a
voice whose two renders don't null below -120 dBFS plays by chance
(`Plugged.chance`). Its kit entry says so, its notes aren't timed against
its templates (they can't fit a note that starts elsewhere in its cycle),
and the take's null test compares two more renders of the master with its
track muted (a render's `mute` list, `build.solo`), not the master it
delivers. That relies on a muted track's sends going quiet too, which
renoise-check's song M checks (the stab, soloed and muted, must be silent).
The bench fake plays by chance when a patch's `a_osc1_retrigger` is 0.

A plug-in's patch decides how loud each velocity plays: Dean's rim pick,
Happy Bass 2, has a velocity sense of 0 dB, so its hits at 80% matched its
full-velocity template 0.2 over (2026-12-05). So the velocity check holds a
plug-in voice's hit to the median of its hits at the same velocity, plain
or accented (`checks.velocity(matches, plugged)`, REQ-REN-13), and says so
in its note. The fake's Surge XT follows velocity in a straight line.

Renoise sends a plug-in a note's value as its MIDI note number: C-4, 48, is
MIDI's C3, an octave under middle C. So a plug-in voice's notes go in at
their MIDI numbers (`plan.plugin_note`: middle C shows as C-5), where a
sample track's go in an octave lower, on the keys its samples play their own
pitch on (`plan.renoise_note`: middle C as C-4). Until 2026-12-06 plug-in
notes went in as a sample's, and every Surge XT voice in every Renoise take
played an octave under its score and under the lab, whose host (pedalboard)
sends MIDI numbers as they are: round 1's stabs and bass measured as Surge
XT's own renders of their parts an octave down, band for band (REQ-REN-13).
Nothing caught it because renoise-check's sine test measured levels at fixed
frequencies, which an octave-low chord passes too; its sines now must have
their root at C3. To check a Renoise take's plug-in voice against the lab,
render the lab's patch at the same MIDI notes: the two should match band
for band.

A patch can be made to sound away from the keys it's played on. Dean's bass
pick, Bass N4, has its scene's Octave at -2 (`a_octave` in the patch), so
the lab, which plays the score's own notes, played the score's C2 near
16 Hz (2026-12-05), and the take lower still. Before a pick goes in a score, read
its scenes' octaves (`surge.value(patch, "a_octave")`, and `b_octave` if the
patch uses scene B), and ask Dean when one isn't 0: the lab let Dean hear
the pick where it played. A table's `transpose` (semitones, REQ-REN-15)
moves every note the plug-in gets, hits too, in the level job, the take and
the templates alike (`plan.plugin_notes(..., transpose)`), so the pattern
shows the moved notes; a transpose of 0 leaves the score's hash as it was.

A table's `ducked = true` makes the voice one of the sidechain's targets in
the Renoise take only (`score.renoise_take`, applied in `render.take`): its
track gets the duck and a dry render, as a target does, and the
SuperCollider take, which strips the tables, keeps its hash. A voice that
plays by chance takes its level from both of its level renders, at their
mean power (`render.plugged_loudness`): one render is one draw, and Bass
N4's gain moved 1.2 dB between takes (2026-12-05).

## Exploring Surge XT's sounds

Dean asked (2026-11-29) to explore Surge XT freely for each voice, as its
own instrument, not as a copy of the SuperCollider take.
`scripts/surge_lab.py` (REQ-REN-14) does it on Dean's Mac, outside Renoise,
in a worktree:

    uv run --with pedalboard==0.9.26 python scripts/surge_lab.py --block BM-LTFS-01 \
        [--voices bass,chh] [--per-voice 6] [--variants 4] [--wild 2] [--limit 40] \
        [--fit-budget 1500] [--fit-knobs 24] [--fit-starts 2]

Run it with output that isn't lost if macOS stops it (the lab flushes
every line; with `tee`, add `set -o pipefail` so the exit status shows).
pedalboard 0.9.26 calls every Surge XT parameter a choice of 2,147,483,647
steps and lists 2,080 hidden "MIDI CC" parameters: the lab reads the real
choices from pedalboard's own parameter list once at the start and leaves
the hidden ones out. It surveys every installed patch once (cached in
`data_dir/scratch/surge-lab/survey.json`), casts each voice from the
patches that suit it, turns Surge XT's dimensions for suited and wild
variants, and writes an MP3 of each candidate playing the voice's part,
`index.html` to hear them and `lab.json` with each one's recipe (patch file
plus changed parameters by storage name), all in
`data_dir/scratch/surge-lab/<block>`. `--limit 40` surveys only the first
40 patch files, for a quick try. It prints which parameters each dimension
turns (and writes every parameter to `knobs.json`), so a new dimension can
be added by the words in its parameters' names. Dean picks by voice and
number ("bass 3"), and `--picks "bass 3, kick 2"` prints the picks'
tables for the Renoise take's score from `lab.json`, running nothing else
(no pedalboard needed). Every candidate is heard at one level, so a pick can be a patch too
quiet to be brought to its own: the render says so (REQ-BEN-09), and then another is needed.

Surge XT runs in a process of its own, because it can crash: its Ring
Modulator died with a bus error while the lab heard clap candidates at
their notes (Surge XT 1.3.4, Dean's Mac, 2026-12-06), and took the whole
run down. A crash now starts Surge XT again and costs only that patch: the
log says `Surge XT crashed (SIGBUS) on <patch>, ...`, and the patch plays
silence, so it drops out. A patch that crashed as it came is left out for
the rest of the run; don't pin one by hand, as it could crash Renoise in a
render. One whose turned states crashed five times still plays as it came,
but its knobs are left alone from then on (the log says so): in the
2026-12-06 run, leaving such patches out silenced the ride's own sound.
Every fit is heard again, as Surge XT wrote it back, before it's offered,
and one that crashed or faded is dropped (`heard again, ...: dropped` in
the log), since such fits had played silence on the page. The page and
`lab.json` are written after each voice, so a run the Mac stops keeps the
voices it finished: run the rest with `--voices`.

pedalboard 0.9.26 doesn't refresh its knobs' readout when a patch is
loaded through `raw_state`: a fresh instance that loads 808s & More shows
Surge XT's Init values (an amp release of 31.2 ms, where the patch has
about 300 ms), and an instance that turned knobs for one patch still shows
them after the next loads (Dean's Mac, 2026-12-05). The sound follows the
patch, and a turned knob shows its new value, so recipes replay as heard.
Read a patch's own values from its XML (`surge.value`, `surge.values`),
and measure each patch in a fresh `Pedalboard()` when you compare several.
The lab still reads the readout for its fits' nudges (#81).

A voice with a match file in the project (`matches/<voice>.toml`: the
horn's is the song's own horn, the kit's are drums from Dean's library) is
also fitted to its reference: from the two patches the matcher hears as
closest, the lab turns every scene A and effect knob a little to find the
24 that change the sound most, then searches those together (differential
evolution, 1,500 renders a patch) for the patch closest to the reference,
width and pan included. A drum is heard at the note the lab plays drums at.
Each fit renders the match's span a couple of thousand times (the screen,
then the search; the horn's span is 8.5 s, a drum's under 1.5 s), so fits
take the longest: run every voice first with `--fit-budget 0`, then the
voices with match files on their own (`--voices horn,kick,clap,chh,ohh,ride,rim`).
A run for some voices keeps the others' candidates on the page. A
reference never leaves the Mac: the page and `lab.json` hold only
distances and recipes, and the MP3s are Surge XT's.

A patch file may be Latin-1, not UTF-8 (three of Dean's 3,008 are, such
as "µcomputer"): `surge.read_patch` falls back to Latin-1 and writes it
back the same way.

To change an oscillator's type in a patch, use `surge.set_osc_type`, not
`set_values`: Surge XT gives an oscillator the new type's own seven
settings when its type is turned, but a patch is loaded as written, so a
type changed alone reads the old type's settings with its own meanings. A
Classic's width of 0.5 became a Sine's feedback, and renoise-check's
"sine" sounded like a saw (Dean's Mac, 2026-11-29). `set_osc_type` knows
Classic and Sine so far; for another type, turn it as a parameter, which
Surge XT handles itself. The same goes for an effect's type. So replay a
lab pick by its `turned` knobs, in order, not by its `changes`.

Turning a Surge XT knob to where it already is isn't always nothing: a
filter's type, turned even to the type it has, takes back the subtype Surge
XT last remembered for that type (not the patch's), and a new oscillator or
effect type brings its own settings on the next block, undoing that unit's
knobs turned with it. So turn only the knobs that move, the types first, and
let Surge XT play a block before turning the rest (`Pedalboard.turn` and
`turns` in the lab do; a replay must too). The first horn fit missed this
and never heard the patch it started from. The other way round, a host
skips a turn to the raw value it already holds: after a type turn, a knob
turned to 0 where the host last saw 0 keeps the new type's default (a
delay's 4 to 62 ms, in pedalboard, 2026-12-12). A built voice writes such a
knob as 0.0001; in Renoise, the check that each knob shows its recipe's
value would catch the skip.

A fit's distances are scaled by each view's median over the patch and its
nudges, so when most nudges don't change a drum's sound, the patch as it
came scores exactly the number of views that differ: "as it came 6.000"
is a mono drum against a mono reference (pan 0), not a bug (Dean's Mac,
2026-11-29). Surge XT plays some patches a little differently each time
(the horn's "heard again" was 0.09 to 0.16 off), which is why a fit must
beat both hearings of its start by more than they differ.

The matcher hears every try at its reference's level, so it can't tell a
fit that fades: seven of the first run's fits (an open hat, a rim shot and
five horns) played silent on Dean's page (2026-12-04). `Ear.hear` gives a
try's hit loudness as well (REQ-BEN-09's measure), the screen keeps the
patch's own as it came, and a try more than `QUIETER_DB` (20 dB) under it
counts as `FADED` in the search. The page's MP3s are all at one loudness,
so check a candidate's `level_db` in `lab.json` before trusting how loud
it sounded.

## Traps in the API

- Give values as Renoise shows them (Hz, dB, ms, %, lines). The tool finds
  the raw value from a table of what the parameter shows across its range,
  so Renoise's own scales needn't be known. Read a number only in its own
  unit: "0.000 %" read as a level would have silenced the reverb.
- A setting that isn't a parameter lives in `device.active_preset_data`, an
  XML string. Rewrite its tag, assign the whole string back, then read it
  again to see whether Renoise took it. Set preset data before parameters:
  loading it can change them. On a plug-in it does more: once the plug-in
  takes the state, its parameters are new objects, and holding an old one
  is an error, so keep a parameter's place and ask for it again.
- `insert_track_at` at the master's index makes a send track. Send tracks
  come after the master.
- A track's first device is its mixer and can't be deleted. Planned devices
  go after it, so their places in the plan count from 2 in Renoise.
- Automation points sit on 1/256 of a line, with values from 0 to 1 of the
  parameter's range; use the "lines" play mode. Each pattern holds its own
  automation, so a move that crosses patterns needs a point at each
  pattern's start and end. If Renoise refuses points after a pattern's last
  line starts, the tool keeps them to that line, and renoise-check says so.
- Surge XT loses the notes that start in a render's first moments, a known
  Renoise problem with plug-ins: on Dean's Mac (2026-12-05) the level job's
  notes, all at 0 s, came out 20 dB or more too quiet or silent, and the
  take's bass lost its notes until 0.39 s; renoise-check's songs had lost
  their first chord since 2026-11-29, which read as "a click, then the chord
  a second late". So every song with a plug-in starts with a lead-in, an
  empty pattern of whole bars, at least 2 s (`plan.lead_s`, REQ-REN-13), and
  whoever reads its renders cuts it off (`render._leads`,
  `renoise_check.read_plugged`). A new reader of a plug-in song's renders
  must cut it too. The bench fake loses a plug-in's notes in a render's
  first 0.4 s (`WAKE_S`), so a reader that forgets fails its tests.
- The first render of a freshly built song starts about 30 samples late, so
  render a throwaway warm-up first and measure only the renders after it.
  With Surge XT it starts differently too: renoise-check's song R, rendered
  first, parted from its second render at its very start by 0.049 of its
  peak (2026-12-05). A check song that compares renders starts with a
  warm-up, as a take does.
- The first render after switching render modes can start quieter on a track
  whose devices were just switched off: the bass's stem, rendered straight
  after the mix, came out about 6 dB quieter in its first 0.6 ms
  (2026-11-20). A take renders the mix, then the stems in the score's order
  (the kick's first in every score so far), then the dry renders; keep
  renoise-check in that order, and don't make a measured part the first
  render after a switch.
- Renoise asks whether to stop a script that holds it for too long ("may
  be busy or may have stopped responding"), and the render then waits for
  a click. So the build runs in a coroutine (`main.lua`) and calls
  `slice.pause()`, which yields once a slice has run 0.2 s (REQ-REN-03). A
  new loop in the build should call it too, but never inside a `pcall`:
  Lua 5.1 can't yield across one. The harness's `slice=0` makes the build
  pause at every chance.
- Renoise's Lua is LuaJIT, and one LuaJIT function holds at most 65,536
  constants: every table literal and value in a job can be one. Written as
  one table, the whole remix's job held more, and Renoise refused it with
  "main function has more than 65536 constants" before building anything
  (2026-11-21). `luadata.document` puts a big table's costliest parts in
  functions of their own and a long list in groups, and the tests load a
  job past that limit.
- Save each song in an idle step of its own, after the step that last
  changed it (REQ-REN-08). Otherwise Renoise asks whether to save, and a
  render waits for a click nobody makes.
- Melodic parts need 8 lines a beat, so a note's gate (its note-off) lands
  where SuperCollider's does; triplet grids need 12; a song with a steep
  duck doubles that, up to what a four-bar pattern of 512 lines holds.
- A new song's track headroom is -6 dB: set it to 0 dB (REQ-REN-12), or
  every Renoise take comes out 6 dB quieter than its SuperCollider take.
- A slice is a key: a sliced instrument's slices share its transpose, and a
  pitch command slides or retriggers rather than setting one note's pitch.
  So a chopped break (REQ-BEN-27) plays each pitch on a copy of its sliced
  instrument, transposed before it is sliced, and a reversed slice on the
  break's first bar written backwards into the render's `work/`, sliced
  where the slices end, so the reversed copy's first slice is the break's
  last (REQ-REN-16, `render.chop_copies`). A note names its copy as
  `sound`, from 1, as a sampled synth's accented notes do. Not yet heard in
  real Renoise (2026-12-26): render BM-DRUM-09's `jungle` take on Dean's Mac
  and read its `chops` and timing checks before trusting it.
- A check that fails on one voice in the Renoise take only: look at what
  else is heard in that voice's templates. They once came from one render
  of the templates song, and the strings' last one, released over 1.4 s,
  still faded into the horn's, so the horn's quiet start measured 0.64 off
  its velocity (2026-11-30). Each voice's templates now render with the
  others muted, and a long release gets a longer slot (REQ-BEN-01,
  REQ-BEN-10).

## A song written without Renoise

Booth's demo has no Renoise to build its takes' songs, so
`mph.app.demo_song` writes their `Song.xml` itself (REQ-APP-25). What
Renoise 3.5.4 makes of such a file (Dean's Mac, 2026-12-30):

- It fills in nearly everything that's left out with its own defaults
  (hundreds of places in a small song), so write down what must not be a
  default: an instrument's sample loads with cubic interpolation and a loop
  that ends on its first frame unless the file says otherwise. It reads WAV
  samples and saves them as FLAC.
- It can't do without a mixer in each track (`TrackMixerDevice`, and the
  master's `MasterTrackMixerDevice` with the song's BPM, lines and ticks):
  without them it crashes as it opens the song. An empty song, which is
  what the demo handed out before, crashes it the same way.
- A crash leaves its trace in `~/Library/Logs/Renoise.log`, on the lines
  that start with "CrashLog:", and no crash report from macOS. The next start
  asks about a recovery (the mac-work skill says what to do first).

Job 7 of renoise-check opens the demo's song and compares the copy Renoise
keeps, so run it on the Mac after a change to `demo_song.py`.

## Dean's rule for takes

Every benchmark gets a take per software, even one not used in practice,
because the takes are system tests (2026-11-11). Build each the way that
software's users would: in Renoise, send tracks, native devices and
automation drawn in the patterns, where Dean can see and edit it. Where
Renoise lacks something SuperCollider does, reach the same intent the way
Renoise users do, rather than copying SuperCollider's method.
