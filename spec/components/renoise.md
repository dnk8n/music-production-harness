# Renoise bridge

**Status:** draft (benchmark songs built in step 3, the track template in
step 4; synths, the mixer and ducking for remix 1's second version,
2026-11-15; plug-in instruments for the free remix, 2026-11-29). Target:
Renoise 3.5.4 arm64 (licensed), Lua API 6. Decision: ADR-0009.

### REQ-REN-01: Songs are generated, not hand-built
Python turns score data into a song plan: tempo, lines per beat, tracks,
instruments (samples, slices, tuning), notes with volume and delay, track
volumes, and the renders wanted. The bridge tool builds the song from that
plan through Renoise's Lua API. A Renoise song is a build output, and its
sources are the score and the spec.
- **Why:** regenerable from spec (ADR-0001). Building through the API, not
  hand-written XML, lets Renoise itself guarantee the song is valid. Hand edits
  in Renoise are welcome, but get captured back as score changes or the
  next render replaces them.
- **Verify:** test

### REQ-REN-02: Generated songs open cleanly
Every generated song is saved with its samples inside, opens in Renoise 3.5.x
without warnings, and plays the same as the render made from it.
- **Why:** the song Dean opens must be the one that was measured.
- **Verify:** test

### REQ-REN-03: Scripted render through a job folder
A small Renoise tool (Lua, shipped in `src/mph/renoise/tool/`) watches a job
folder under `data_dir/renoise/jobs/`. mph writes a job (the plan, as a Lua
data table), and the tool starts a new song, builds it, saves the `.xrns`,
renders each requested WAV (32-bit float at the production rate, unless the
render names a rate or a bit depth of its own, as BM-MST-03's comparison does;
with other tracks muted for a stem, or with the tracks it names muted), saves
it again, then writes a result file
with any error. It leaves nothing unsaved behind it (REQ-REN-08). The first render of a freshly
built song starts about 30 samples late in Renoise 3.5.4, so mph asks for a
throwaway warm-up render first and measures only the renders after it. A
song with a mix (REQ-REN-10) renders its stems dry: each stem with the
strip devices, the sends and the master's devices switched off and its duck
on, and each sidechain target once more with its duck off too (REQ-REN-11).
A plug-in voice's Choke stays on in every render (REQ-REN-13). A song
with a Maximizer renders its null test's two renders with only the
Maximizer off (REQ-AUD-05).
A take renders its mix, then every voice's stem in the score's order, then
its dry renders, and renoise-check renders in the same order, because the
first render after a switch from the mix can start quieter on a track whose
devices were just switched off: in renoise-check (2026-11-20) the bass's
stem, rendered straight after the mix, came out about 6 dB quieter in its
first 0.6 ms, and the same stem rendered after the kick's was right.
The song is saved with nothing muted and every device as built. If a
device or parameter the plan names isn't there, or never shows the value
asked for, the build fails naming all of them, with the parameters the
device does have. The result file lists the parameters of every kind of
mixer device the song uses, and what each of the song's mixer devices shows
once built, with the optional settings it doesn't have and the other
settings in its preset data. mph keeps it in the render folder, so a
parameter Renoise names or shows differently comes to light in one run.
mph deletes each rendered WAV once it has read it.
The tool builds a song a slice at a time: once a slice has run about 0.2 s,
it stops and goes on in Renoise's next idle step, so no single call runs
long enough for Renoise to ask whether the script has stopped responding.
Every file the tool needs is installed with it. Renoise's Lua is LuaJIT,
which won't load a function that holds more than 65,536 constants, so a big
job is written as functions that each hold fewer.
mph starts Renoise in the background, kept out of App Nap for that run only
(`-NSAppSleepDisabled YES` as a launch argument, so Renoise's own settings
stay as they are), and waits for the result. If Renoise is already open when a render command starts, mph refuses and asks the user to
save their work and quit Renoise: it only renders in a Renoise it started
itself, from a fresh song, so a song someone is working on is never touched
and an open session can't change the render. Later renders in the same
command reuse the Renoise mph started, and once the command's renders are
done, or one fails, mph asks that Renoise to quit, so none is left open; a
render the listening page asks for does the same. A Renoise that is still
open 30 seconds after being asked (it is asking something) is left as it
is, and mph says so. `scripts/renoise-check` asks its own Renoise to quit
the same way however it ends, even when the check itself breaks. Nobody
needs to click anything. `mph renoise install` copies the tool
into Renoise's Tools folder, and doctor checks that it's there.
- **Why:** Renoise has no command-line render. A job folder needs no network
  port or preference changes, survives a Renoise restart, and leaves a
  readable trail when something fails. Renoise asks whether to stop a script
  that holds it too long, and a render then waits for someone to click "no":
  built in one call, each of the remix's blocks took about 19 s and asked
  every time (2026-11-21). In slices, the longest step took 0.8 s, and the
  blocks rendered with nobody at the Mac. A tool file the installer left out
  stopped Renoise loading the tool at all. Written as one table, the whole
  remix's job held more constants than LuaJIT allows, and Renoise refused it
  before building anything; the blocks' jobs were small enough (2026-11-21).
  Dean, 2026-11-29: don't leave Renoise open after a render. A Renoise a
  render left open made the next render and renoise-check refuse to run,
  since neither can tell mph's Renoise from Dean's. A bug in renoise-check
  left its Renoise open the same way (2026-11-29). Started in the background
  with nobody at the Mac, Renoise rendered the whole free remix, Surge XT
  voices and all, about five times slower than real time while using 39% of
  one core (2026-12-12): App Nap, which macOS applies to apps nobody can
  see, slows exactly that, and a take of a whole track renders it some 23
  times.
- **Verify:** test

### REQ-REN-04: Laptop keyboard performance
The template maps laptop keys to macros (filter, FX sends, mutes, beat
repeat) using Renoise's MIDI/keyboard mapping. The mapping table is data,
so MIDI controllers can be added later without code changes.
- **Why:** live and hybrid performance from day one, controllers later.
- **Verify:** listen

### REQ-REN-05: Free plug-ins first
The template uses Renoise native DSP plus free plug-ins (Surge XT first).
Plug-ins are listed in config, and doctor checks they're installed.
- **Why:** free first, and a render must never silently miss a plug-in.
- **Verify:** test

### REQ-REN-06: Tracks ready for hands-on mixing
Each sound's level-matching gain (REQ-BEN-09) is set on its sample's
volume, so every track's own volume starts at 0 dB, free for mixing by hand.
Every track also has a filter device that starts bypassed, unless its
voice's strip already filters it (REQ-REN-10). Notes
use the volume and delay columns, so velocity and swing are visible and
editable in the pattern. Choked voices get a note-off (and a plug-in
voice its Choke as well, REQ-REN-13). Every note keeps a
line of its own: where chance (REQ-BEN-20) or a roll (REQ-BEN-27) would
put two notes of a track on one line, or a note-off 8 ms or more before a
note on its line, the song
doubles its lines per beat until none do, up to 16 (24 with triplets), or
as far as Renoise's 512-line patterns allow.
- **Why:** Dean should be able to tame a sound, or move a note, without
  adding anything first. A line holds one note in a column, so a second
  note there would replace the first, and an off that has to give way to a
  note lets a choked hat ring on. Notes chance moved are at least a 64th
  note apart, one line at 16 lines per beat; a choke can fall anywhere, but
  one less than 8 ms before the next note is cut by that note in time
  (BM-DRUM-06).
- **Verify:** test

### REQ-REN-07: Open a render's song in Renoise
The Benchmarks page has an "Open in Renoise" button for each render that has
a song. The local server opens that render's `.xrns` (only one listed in its
`report.json`) with Renoise. It accepts the request only as JSON from the
page's own origin, like a rating (REQ-FBK-05).
- **Why:** a plain web link can't open an app, but the page is served by mph
  on Dean's machine, so mph can open it for him.
- **Verify:** test

### REQ-REN-08: Nothing left to save
Renoise never has to ask whether to save a song mph built, so a render never
waits for a click. The bridge tool saves each song for the last time in an
idle step of its own, after the step that last changed it, and starts the
next song only after that save. After a job's last song, the tool saves the
open song once more as mph's scratch song,
`data_dir/renoise/scratch/mph-scratch.xrns`, and only then writes the
result. So the song Renoise is left with is saved, and it is still on disk
after the render's `work/` folder goes (REQ-RET-03).

Before a job starts its first song, the tool saves the song that's open if
it is mph's. A song the tool built itself is saved as the scratch song. A
song opened from mph's data folder, such as a render's song opened with
"Open in Renoise" (REQ-REN-07), is saved as a copy,
`data_dir/renoise/scratch/<UTC time> <name>.xrns`. Changes made to it by hand
are kept there, the render's own `.xrns` stays as it was measured
(REQ-REN-02), and mph says where the copy is. mph never saves a song that
isn't its own: Renoise asks about that one as it always has, because the
question protects someone's work. `mph prune` lists scratch songs once
they are an hour old (REQ-RET-05).
- **Why:** Renoise asks to save a changed song before it closes it: when mph
  starts its next song, when "Open in Renoise" loads another song, and when
  Renoise quits. The question holds up a render until someone clicks, and
  made quitting Renoise a chore (Dean, 2026-11-13). The tool did save each
  song after its renders, yet Renoise still asked: that save ran in the same
  step as the song's last change, and the song left open was the measuring
  song in `work/`, which is deleted when the render finishes. Scratch songs
  are throwaway, like any hand edit to a song mph made (REQ-REN-01). They
  are called scratch songs because a stash in mph is a sound Dean chose to
  keep.
- **Verify:** test, with a fake Renoise that counts a step's changes as unsaved even after a save in that step, and asks before closing a changed song; inspect on the Mac: two renders in one Renoise, then Renoise quits without asking

### REQ-REN-09: Synth parts as sampled instruments
A melodic voice (REQ-BEN-17, REQ-BEN-18) plays from a Renoise instrument
sampled from its SuperCollider synth, the way a sampler holds a synth
patch, unless its score gives it a plug-in to play in Renoise
(REQ-REN-13):
- SuperCollider renders one sample for each sound the voice makes: each
  pitch it plays, plain and accented, on each syllable it sings
  (REQ-BEN-19), with a chord sampled whole at its root (chord memory). Each
  is held for the longest note of that sound (notes tied together count as
  one) plus the synth's release, at the production rate, full velocity and
  unit gain.
- Each sample sits on its own key, and the keys between sampled notes play
  the nearest one transposed, so any note Dean types sounds. A voice with
  accents has a second instrument, named after it with "accent", that holds
  its accented samples: an accented note plays that instrument. A voice
  that sings has an instrument for each syllable, plain and accented, named
  after the voice and the syllable ("lead ye", "lead ye accent"), and each
  note plays the one for its syllable. The voice's track instrument is the
  plain one for the first syllable it sings. Velocity stays in the volume
  column for all of them.
- An AHDSR on volume ends notes as the synth does: a note-off at the end of
  a note's gate releases it over the synth's release time, and a new note
  in the column releases the one before it.
- A song with a melodic voice runs at 8 lines per beat, so a line is half
  a sixteenth and a plain note's gate (half a step, BM-BASS-01's rule) ends
  on a line of its own, where its note-off goes. A note and its note-off
  can't share a line. A triplet song's 12 lines per beat already allow it
  (REQ-BEN-13). A song with a duck may run at a multiple of these
  (REQ-REN-11).
- A tied note (a slide) doesn't start a new note: the next note carries a
  glide command (0Gxx) in the effect column, fast enough to cover the
  interval in the synth's glide time, and the sample that is playing bends
  to the new pitch.
- Each sample's volume holds its voice's level-matching gain (REQ-BEN-09,
  REQ-REN-06). Renoise clips a float sample above full scale when it loads
  it, so when any of a voice's samples peaks above 1.0, all of them are
  lowered by the same factor to peak at 1.0, and the factor goes back on
  their volume.
- A melodic voice that plays nothing in a take, as the group did in the
  free remix's first block (BM-LTFS-01) when it had voices, has nothing to
  sample: its track keeps the synth's one-shot as a plain instrument and
  has no notes.
- **Why:** Dean's rule (2026-11-11): each take is built the way its
  software's users would build it. Renoise users play synth sounds from
  sampled instruments, which Renoise makes itself from a plug-in ("render
  plug-in to instrument"), and Detroit's chord memory is a chord sampled
  once and played from one key (#40). The notes stay notes, so Dean can
  move, re-pitch and lengthen them in the pattern. A sampler bends a glided
  note's sample rather than keep the synth running, and a glided note keeps
  the first note's accent. A sampled choir holds a patch for each vowel
  ("aah", "ooh"), and an instrument for each syllable does the same, with
  the syllable on the note where Dean can see and change it. A native
  Renoise patch for the acid line is #30's job. At 4 lines per beat a
  plain note's note-off would fall on its own note's line and be lost, so
  every note would ring on until the next one; Renoise users raise the
  lines per beat for short gates. A synth renders at unit gain, so a hot
  one's samples go past full scale: the free remix's talk box lead peaked
  up to 7.4 times it, and Renoise played it flat-topped, 6.7 dB quieter
  than SuperCollider did, with its accents 1.15 dB louder than its plain
  notes instead of 2.68 (BM-LTFS-01, 2026-11-22). Lowering all of a
  voice's samples together keeps their accents and pitches level with
  each other.
- **Verify:** test, with the fake Renoise; measure, with the checks the
  SuperCollider take passes

### REQ-REN-10: The mix as a Renoise mixer
A score's mix (spec/components/mix.md) is built from Renoise's own devices:
- On each voice's track, after its duck (REQ-REN-11): a Digital Filter for
  each strip filter it uses (high-pass, then low-pass), a Gainer for the
  strip's level and pan, then a #Send for each send, routed to that send's
  track and keeping the source. A plain filter is Butterworth 4n, 24 dB an
  octave like the SuperCollider strip's filters. A resonant one keeps
  Renoise's Biquad, the model with a resonance knob, turned the strip's
  share of the way.
- Each send is a send track after the master, holding its effect, fully
  wet, then its return strip: the same filters, Gainer and #Sends, to sends
  after it. A delay is a Multitap's first tap with its dry signal muted,
  line-synced to the echo time, with the feedback, ping-pong when asked,
  and its low-pass on the input and in the feedback path, so the first echo
  is filtered once and each repeat once more. A reverb is mpReverb 2, all
  wet, with the decay as its duration and the predelay.
- The master's strip is on the master track.
- Automation (REQ-MIX-03) becomes automation in the patterns, on the
  parameter each lane moves: a point at each of the lane's points and one
  every beat along a move, so filters move evenly in octaves and levels in
  dB whatever scale Renoise gives the parameter. A jump is two points 1/256
  of a line apart. Each pattern starts and ends on the lane's value there.
- Values are given as Renoise shows them (Hz, dB, ms, %, lines). The bridge
  finds the value that shows each one, from a table of what each
  parameter shows across its range, so Renoise's own scales needn't be
  known. A number is read only in its own unit, so a level is never taken
  from a percentage. A setting that isn't a parameter, such as a #Send's
  mode or a filter's model, is set in the device's preset data, by its XML
  tag. An optional setting may be missing, and an optional preset setting
  may keep Renoise's own value if Renoise won't take the one asked for; the
  result file shows what it kept.
- **Why:** Dean's rule (2026-11-11). Renoise users mix with send tracks,
  native devices and automation drawn in the patterns, where Dean can see
  and change it. The Multitap is Renoise's echo with ping-pong and a filter
  in its feedback path, so each echo is darker than the one before, as in
  the SuperCollider take. Renoise doesn't document its parameters' scales,
  and what it shows is the unit the score is written in. The first run in
  real Renoise (3.5.4, 2026-11-20) found what the names had guessed wrong:
  the Multitap's dry switch is "Mute Dry"; with line sync on, a tap's time
  in lines is its "Sync Time", while its "Sync DelayTime" is a pattern
  command's target that always reads -1; feedback, resonance and the
  reverb's wet and dry mix are shown in %; the #Send's "keep source" mode
  isn't a parameter, and nor is the filter's model, which is in its preset
  data (Biquad, 12 dB an octave, unless set); and the reverb has no damping,
  so it keeps Renoise's own. Read as dB, the reverb's "0.000 %" would have
  silenced the hall without an error. Switched to Butterworth 4n, the filter
  took the model and blanked its resonance knob to "(void)": Butterworth
  has no resonance, so a resonant filter stays Biquad, as a Renoise user's
  would.
- **Verify:** test, with the fake Renoise; inspect on the Mac with
  `scripts/renoise-check`; listen

### REQ-REN-11: The duck as Gainer automation
A sidechain (REQ-BEN-12) is a Gainer named Duck, first on each target's
track, whose gain is automated at every trigger hit: down to the depth
over the attack, held for the hold, and back along the release's
half-cosine curve, with a point at least every 32nd of the release. Where
a hit comes before the last dip has come back, the deeper of the two dips
wins: the new dip falls from wherever the gain is, and its release keeps
its own shape. The Duck's smoothing is off (`SmoothParameterChanges` in its
preset data), so it steps to each new gain at the tick that reads it. The
whole curve is drawn one tick early, so its first step down lands on the
hit's own tick (the step check counts that fall as the next dip's,
REQ-BEN-12), and the Duck's own gain starts where its automation does,
so a hit on the song's first line doesn't step down. Each point is placed on the
nearest 1/256 of a line with the gain the curve has at its own time, so the
floor of a 2 ms attack isn't missed. Every song runs at 16 ticks a line,
Renoise's most. A song with a duck doubles its lines per beat until the
release moves at most 0.35 dB in a tick, as long as a four-bar pattern
still fits in Renoise's 512 lines: at 120 BPM, the remix's duck (24 dB,
back over 430 ms) gets 16 lines a beat, where a tick is about 2 ms.
- **Why:** Renoise has no sidechain that follows the pattern, and an
  automated Gainer is how Renoise users draw an exact pump (#30). Dean can
  see and edit the curve in the automation editor. Renoise reads automation
  once a tick, and by default its Gainer glides to each new value, to avoid
  clicks. In real Renoise (3.5.4, 2026-11-20), the remix's duck (24 dB in
  2 ms), drawn about 20 ms early on a steady tone, began to fall 15 ms
  before the kick, was 19.7 dB down at the kick and 22.3 dB down 10 ms
  after it, and never reached its depth, where REQ-BEN-12 wants the full
  depth within 5 ms. Renoise's developers say the Gainer's gliding is a
  setting kept out of its panel, `SmoothParameterChanges`, and that with
  it off the delay is gone (Renoise forum, 2022). Off, the Gainer steps
  once a tick instead, so the ticks must be short: at 8 lines a beat and
  120 BPM a tick is 3.9 ms, and the remix's release would step up to
  0.46 dB at a time, next to REQ-BEN-12's limit of 0.5 dB. Twice the lines
  halves that, and Renoise users raise the lines per beat for finer
  automation. Drawn one tick early, a dip's first step down lands on the
  kick's tick, as SuperCollider's dip starts on the kick. SuperCollider
  adds overlapping dips up to the depth (REQ-BEN-12). After the remix's
  kick pushed onto the last eighth of a bar, that holds the gain at the
  depth for about 90 ms past the next kick, then brings it back up to five
  times as steeply as one release does. Read once a tick, that stepped
  0.58 dB at a time on the strings in three of the four blocks
  (2026-11-20), past REQ-BEN-12's 0.5 dB. A Renoise user draws each kick's dip from the floor,
  so a kick that comes early starts a dip of its own, as a volume shaper
  restarts at each hit; drawn that way, the remix's steps stay at its
  release's own 0.23 dB.
- **Verify:** test; measure, with REQ-BEN-12's checks in `scripts/renoise-check`
  and on the Renoise take

### REQ-REN-12: Track headroom at 0 dB
Every song the bridge builds sets Renoise's global track headroom to 0 dB,
so a take's levels are the ones REQ-BEN-09 set.
- **Why:** a new song's headroom is -6 dB, so every Renoise take came out
  6 dB quieter than the SuperCollider take of the same score (#35).
- **Verify:** test

### REQ-REN-13: Plug-in instruments
A voice can play a plug-in instrument, as a Renoise user plays a synth
they chose. The plan names the plug-in, the patch it plays and any of its
parameters to turn. The bridge loads the plug-in into the voice's
instrument, picking it from the plug-ins Renoise found by its name (and
its format, Audio Unit or VST3, when the plan asks for one). It then loads
the patch: the plug-in's own saved state, put where Renoise keeps it in the
device's preset data (`<ParameterChunk>`, base64 in a CDATA section, as
Renoise 3.5.4 writes it), framed as Renoise frames that plug-in's state.
A patch edited to change one of Surge XT's oscillators to another type gives
that oscillator the new type's own settings, as Surge XT does when its type
is turned. Then it sets each parameter the plan names to the value
it shows, found as a mixer device's are (REQ-REN-10). Renoise names an
instrument after the plug-in it loads ("AU: Surge XT (Init)"), so last the
bridge names it after its voice again. The voice's
level-matching gain (REQ-BEN-09) is the plug-in instrument's volume, so the
track's own volume starts at 0 dB (REQ-REN-06). Notes reach the plug-in as
MIDI notes. Renoise sends a plug-in a note's value as its MIDI note number,
so each note goes in the pattern at its MIDI number: middle C, MIDI's 60,
shows as C-5, an octave above the key a sample plays its own pitch on
(C-4). Velocity comes from the volume column, and a note-off where each
note's gate ends; a hit, which has no gate, plays middle C (C-5) and is let
go a sixteenth note later, as the Surge XT lab plays one (REQ-REN-14). In a voice with accents, a plain note is hit at three
quarters of an accented note's velocity, since velocity is how a plug-in
hears an accent; its patch decides what that does. Its patch decides how
loud each velocity plays too, so the velocity check (REQ-BEN-01) holds a
plug-in voice's hit to the level its other hits at the same velocity come
out at, not to its velocity itself. A chord (REQ-BEN-18) plays its notes side by side, a note
column each, as a Renoise user writes one. A note tied into the next is held
until just after the next starts, in the other columns, so the plug-in hears
the two overlap and plays them legato, gliding if its patch says so: a
Renoise glide (0Gxx) moves a sample's pitch, not a plug-in's. A track has at
most 12 note columns, so a score whose tied chord needs more fails.

A plug-in voice that another voice chokes (BM-DRUM-06) also gets a Gainer
named Choke, first on its track, with its smoothing off as the Duck's is
(REQ-REN-11). Its gain is automated: 0 dB, but silent from the first hit
that chokes the voice after each of its notes until its next note. The cut
and the way back are drawn one tick early, as the duck is, so the cut lands
on the choking hit's own tick and the voice is open again on its next
note's tick. The Choke stays on in every render, stems and dry ones too
(REQ-REN-03), since a choke is part of how the voice plays, and the voice
still gets its note-offs (REQ-REN-06).

A song with a plug-in starts with a lead-in: an empty pattern named
"lead-in", of whole bars and at least two seconds long, before the music's
first pattern. Every render plays it, and mph cuts it off each render before
using it, so the music still starts on the render's first sample; the song
keeps it when saved, so it renders whole in Renoise too.

If the plug-in isn't there or won't load, the build fails naming the
plug-ins Renoise has that look like it; a parameter that isn't there, or
never shows the value asked for, fails it too, naming the plug-in's
parameters. The result file lists, for each plug-in in the song, its path,
every parameter as Renoise names and shows it once the patch is in, and
its preset data, so a change in either comes to light in one run.
- **Why:** Dean's rule for the free remix (2026-11-22): its Renoise take
  doesn't rely on SuperCollider, and is built as a Renoise programmer
  would, with plug-ins they chose and Renoise's own devices and features.
  Surge XT is free and open source, and runs on any Mac (REQ-REN-05). A
  patch loaded whole carries every setting the synth has, its modulation
  routings and oscillator models among them, which a host can't set as
  parameters: Surge XT 1.3.4 lists 775 parameters to a host, and none of
  them picks its Twist oscillator's model or routes an envelope to a pitch
  (2026-11-22). In the song, the plug-in stays live, so Dean can open it
  and keep turning its knobs. Renoise 3.5.4 frames Surge XT 1.3.4's state
  as JUCE does (renoise-check, 2026-11-29): an Audio Unit's as a binary
  property list holding the patch under "jucePluginState", a VST3's as a
  VST3 preset whose "Comp" chunk holds the patch and JUCE's own data, with
  an empty "Cont" chunk. An oscillator's seven settings mean what its type
  says, and a type changed in the patch alone keeps the old type's: a patch
  with its first oscillator changed from Classic to Sine played as rich as
  a saw, because the Classic's width of 0.5 became the Sine's feedback
  (renoise-check, Dean's Mac, 2026-11-29). Surge XT in Renoise 3.5.4 loses
  the notes that start in a render's first moments. In BM-LTFS-01's Renoise
  take (Dean's Mac, 2026-12-05) the level job played each voice's one note
  at the very start of its render, and the notes came out at least 20 dB
  under the same voices' notes later in the song, or silent, so 8 voices
  were held at +12 dB and the mix clipped. In the song the
  bass lost its notes at 0, 0.14 and 0.25 s and played from 0.39 s, where a
  voice whose first note came a quarter of a second in played it whole.
  renoise-check's songs had been losing their first chord the same way
  since 2026-11-29, which read then as a click before a chord a second
  late. Renoise's forum has had reports of first notes missing from renders
  of plug-ins, Surge XT among them, for years, and an empty pattern before
  the music is the known way round it. Two seconds is five times the
  longest loss measured, and a pattern of whole bars reads as a lead-in to
  anyone who opens the song. A note-off only sends a plug-in's note into
  its release, which lasts as long as its patch says: in the same take,
  Surge XT's T8 Cymbal on the open hat was still 0.1 dB under its peak
  just after each closed hat that chokes it, where BM-DRUM-06 wants it 60 dB
  down. A sample is silent about 10 ms after its note-off because its
  instrument fades it out; Renoise has nothing like that for a plug-in, and
  two Surge XTs share no choke group. An automated Gainer cuts any plug-in
  the same way, as the Duck draws a pump, and Dean can see and move each
  cut in the automation editor. The cut is a step, as a gate's is, and the
  closed hat that makes it covers it. Dean's rim pick, Surge XT's Happy
  Bass 2, doesn't follow velocity at all (its velocity sense is 0 dB), so
  in the same take its hits, all scored at 80%, came out up to 0.2 off
  their velocity against its template at full velocity. Until 2026-12-06
  the bridge wrote a plug-in's notes as it writes a sample's, middle C as
  C-4, and Renoise sent C-4 to Surge XT as MIDI's 48, so every Surge XT
  voice in every Renoise take played an octave under its score, and under
  the lab that picked its patch. In BM-LTFS-01's round-1 take (Dean's Mac,
  2026-12-06), the stabs measured a centroid of 361 Hz, where Surge XT
  playing their part outside Renoise measured 468 Hz at the written notes
  and 366 Hz an octave under, every band under 8 kHz within 0.5 dB of the
  octave-under render; the bass measured 251 Hz, against 279 Hz written and
  249 Hz an octave under, its three lowest bands within 0.3 dB. In the
  takes before it, Dean's bass, Surge XT's Bass N4 moved two octaves up to
  sound at its score's C2 and F1, was playing C1 and F0 (22 Hz), under what
  most speakers play.
- **Verify:** test, with the fake Renoise, whose plug-ins lose the notes
  that start in a render's first 0.4 s and ring for 0.3 s after a
  note-off; inspect on the Mac with `scripts/renoise-check`: Surge XT
  loads, takes a patch and plays it, the same way twice, at the pitch its
  notes say, and each song's first chord, after the lead-in, starts on its
  line; measure BM-DRUM-06's
  choke check on a Renoise take whose open hat plays Surge XT (BM-LTFS-01)

### REQ-REN-14: A sound lab for Surge XT
`scripts/surge_lab.py` explores Surge XT's sounds for a block's voices on
Dean's Mac, outside Renoise, through a JUCE host for Python (pedalboard):
- **Survey:** every patch Surge XT installed (its factory and third-party
  folders) plays one probe note, and the lab measures it: level, attack,
  sustain, release, brightness, noise, low end, movement and stereo width.
  The measurements are kept, every 100 patches as the survey goes, and
  reused for a patch file that hasn't changed. A patch that won't read or
  play is counted, not fatal.
- **Cast:** for each voice, the patches whose category or folders name its
  kind of sound (for a drum, its own kind, such as a hat, or any patch that
  measures like one: a drum folder alone doesn't make a kick a hat) and
  whose measurements fit the voice, picked to differ from each other, the
  best fitting first. A voice with a match file in the block's project
  (`matches/<voice>.toml`, REQ-MAT-01: the horn's is the song's own horn,
  the kit's are drums from Dean's library) has them ranked by the
  matcher's distance to its reference (REQ-MAT-03) when the reference is on
  the Mac; a drum is heard at the note the lab plays drums at.
- **Vary:** on a voice's best patches, Surge XT's own dimensions turned a
  few at a time: oscillator and filter models, waveshapers and effects
  (and the amp envelope, for a drum). A variant that sounds different from
  its patch and still fits the voice is kept. A wild variant turns up to
  four of every dimension the lab knows (filter cutoff and resonance,
  drive, unison, feedback and modulation rates too) and only has to sound
  different. A variant never turns to a model that needs an input (Audio
  In, the vocoder), and a silent one is dropped.
- **Fit (a voice with a match file):** from the patches closest to its
  reference, every knob of scene A and of the effects is turned a little
  either way to hear which change the sound most; those (24 by default) are
  then searched together by differential evolution for the patch closest
  to the reference, as the matcher hears it in all its views, width and pan
  included (REQ-MAT-03). It leaves alone what sets the pitch, how notes are played,
  the routing, the overall level and macros nothing is assigned to. The
  patch as it came is heard twice, since some patches play a little
  differently each time: a knob counts as changing the sound only when its
  nudges move it further than that, and a fit must come closer than both
  hearings by more than they differ. The search starts from the patch as it
  came, each nudge that came closer on its own, and patches around it, and
  turns only the knobs a try moves. A try whose hit loudness (REQ-BEN-09)
  is more than 20 dB under the patch's as it came has faded, and counts as
  far from the reference as can be. Up to
  three fits from each patch that beat it and differ from each other become
  candidates, each saying how much closer it came, what it turned and where
  it is still furthest. A fit's recipe holds each knob as it was turned,
  what it showed and its raw value then: pedalboard's readout after a patch
  loads is stale (#81). Before a fit becomes a candidate, it is loaded as
  Surge XT wrote it back and heard again at its note: one that crashed
  Surge XT on the way, or that has faded (as a try does), is dropped,
  saying so.
- **The note it plays:** a patch is heard against its reference at the note
  where it comes closest, which a score's `transpose` then plays
  (REQ-REN-15): a drum from three octaves under the lab's drum note to two
  over, an octave apart and then a semitone apart near the closest octave;
  a melodic voice an octave or two either way of its written pitch, so it
  stays in the key. A shift whose hit is 20 dB under the loudest of the
  patch's isn't counted (a patch can fall silent out of its keys' range).
  Each patch's notes are then weighed on the scale all of the voice's
  candidates are shown on (REQ-MAT-03: each view's median over the voice's
  patches, each at the note where it came closest on its own), so the note
  a patch plays is the one where its shown distance is least.
  Candidates, variants and fits play at their patch's shift, and the page
  says how far it moved them.
- **The score's own sound:** a voice the block's score already plays on
  Surge XT is heard first as the score plays it (its patch, the knobs it
  turns and its transpose), then, when it has a reference, at the note where
  it comes closest, if that's another and comes closer there than the
  score's own. A fit starts from it too, at the closer of the two,
  turning no knob that picks a model, since a new model would reset the
  knobs the score turns; its recipe is the score's knobs, then the fit's.
- **A target:** with `--target BM-ID`, each voice is aimed at the sound the
  same voice plays in another benchmark rendered on the Mac, instead of its
  match file: a sample by its hash in the catalogue, heard for as long as
  the target lets one of its hits sound (up to a second, its length limit,
  or until the voice that chokes it hits, the median over its hits), and
  played as the Renoise take plays a hit, for a sixteenth note, with the
  voice's match file's notes and weights (without one, at middle C with
  its pitch not counted); or a synth's one-shot (its first
  note, chord and all) from the target's newest render that kept one, or
  from the block's own when the block plays that voice on the same synth
  with the same settings. A voice the target hasn't, or plays from a
  recording, keeps its match file. Such a run varies nothing unless asked,
  and keeps its page and `lab.json` in `surge-lab/<block>-<target>`, so the
  block's own page keeps the numbers Dean picked by; `--picks` with the
  same `--target` reads them.
- **Audition:** each candidate plays its voice's part of the block (its
  first 8 bars, as the Renoise take plays it: REQ-REN-13), alone, at one
  loudness, as an MP3. A page lists them by voice and number, and
  `lab.json` holds each one's recipe, ready for a score: the patch file it
  starts from, the knobs it turned in the order it turned them (what each
  shows, and its raw value), and the parameters that changed in the patch,
  by storage name. The knobs are what to replay: turning an oscillator's
  or an effect's type sets that unit's other settings too, with value types
  and switches the changed values alone don't carry (REQ-REN-13). A knob
  that picks a type (an oscillator's, a filter's, a waveshaper's or an
  effect's) is turned first, and Surge XT plays a block before the rest are
  turned, so a replay does the same. Every parameter Surge XT shows a host goes in `knobs.json`. A run
  for some voices keeps the candidates an earlier run made for the others.
- **Picks:** `--picks "bass 3, kick 2"` prints the `renoise` tables
  (REQ-REN-15) of the candidates Dean picked, by voice and number as the
  page lists them, from the last run's `lab.json`, without running the
  lab: each pick's patch and every knob it turned, in order, with what it
  showed and its raw value in full. A lab voice that plays several of the
  score's (the strings) gets a table for each. A pick the lab hasn't got,
  a voice picked twice or a block the lab hasn't run for is named, and
  nothing is printed.
- **A crash:** Surge XT runs in a process of its own. A call that ends
  that process, or that it doesn't answer within ten minutes, starts
  Surge XT again, and the patch it was on plays silence until another
  loads, so the lab hears it as silent or faded and goes on. A patch that
  crashed as it came is left out for the rest of the run (in the survey,
  it is one that wouldn't play). One whose turned states crashed five
  times still plays as it came, for every voice, but its knobs are left
  alone for the rest of the run: a try that turns them plays silence.
  Each crash is said, with the patch's name and how the process ended.
  The page and `lab.json` are written after each voice, so
  a run that stops keeps the voices it finished. Surge XT settles at the
  rate it last played at.

Everything it makes goes in `data_dir/scratch/surge-lab/<block>`, and none
of it goes in the repo (REQ-ENG-10). It never touches the song's stems: the
horn's distance is worked out on the Mac and only the numbers are shown.
- **Why:** Dean (2026-11-29): "Focus on the Renoise Surge XT, push its new
  dimensions and see what sounds come out of it, don't restrict yourself,
  explore! And don't limit software A's capabilities try match Software
  B's... they each should be approached individually." And of the horn:
  "The train horn is better but I think we need way more dimensions to get
  an immersive fit." Surge XT has 637
  factory and 2,371 third-party patches on Dean's Mac, too many to hear one
  by one, and its oscillator, filter and effect models make sounds no
  SuperCollider synth of ours does. Measuring every patch, then letting Dean
  pick by ear from a short, varied list, finds Surge XT's own sounds for
  each voice instead of copies of the SuperCollider take's. Surge XT takes
  a new state, or a turned knob, on the next block it processes (Dean's
  Mac, 2026-11-29), so the lab processes a quarter of a second of silence
  after each change before it plays or reads the state back. A patch file
  is a VST2 program around the patch ("CcnK", "FPCh", then "cjs3"), and
  pedalboard's VST3 state is JUCE's: "VC2!", the length of an XML document,
  and the plug-in's state in it in JUCE's own base64. pedalboard 0.9.26
  calls every Surge XT parameter a choice of 2,147,483,647 steps and lists
  2,080 hidden "MIDI CC" ones besides its 775: the lab takes each one's
  real choices from the values pedalboard's own list shows, and leaves the
  hidden ones out (the first run picked a step from two billion and ran out
  of memory, Dean's Mac, 2026-11-29). Three of the patch files are written
  in Latin-1, not UTF-8 (such as "µcomputer"), and stopped the first full
  survey. The first horn fit turned every knob it searched on each try,
  even those a try left where the patch had them, and never heard the patch
  as it came: Surge XT gives a filter, turned even to the type it has, the
  subtype it last remembered for that type, and an oscillator or an effect
  the new type's own settings on the next block it processes, undoing knobs
  turned with it. Its first patches came out 10% to 35% further from the
  song's horn than the patch they started from, and its best came barely
  closer (6.96 against 6.98) or not at all (Dean's Mac, 2026-11-29). Once
  it turned only what moved, both horn fits beat their patches (6.86 to
  6.18 and 7.04 to 6.42), and the open hat's first fit came 60% closer
  (5.02 to 2.01). Some patches wander a long way between two hearings
  ("Hats 1": 5.87, then 6.52), enough to make a knob that does nothing,
  such as an unassigned macro, look like one that matters. The matcher
  hears every try at its reference's level, so a fit could fade toward
  silence unheard: seven of the first run's fits (an open hat, a rim shot
  and five horns) played silent on the page (Dean, 2026-12-04). 20 dB is
  past the 12 dB a voice's
  gain can make up in a take (REQ-BEN-09), with room for a fit that only
  shortens a hit, whose loudest 100 ms then holds less. A recipe copied
  by hand invites slips, and a raw value cut short shows another value
  than the lab heard: at four decimals, a filter's cutoff near 370 Hz (its
  knob spans 130 semitones) can be off by more than a tenth of a hertz,
  over ten steps of the last digit it shows, and the Renoise take refuses
  a knob that doesn't show its recipe's value (REQ-REN-15). Dean, 2026-12-05,
  of BM-LTFS-01's first passing take: "musically it doesn't sound good", and
  BM-LTDJ-01, remix 1 itself, "is wonderful as a target point (minus
  vocals)... If you could get Surge XT to fit the sound that is already
  present there (we are not too far off) that would be a goal reached."
  Measured against BM-LTDJ-01 on the Mac, the lab had played every drum at
  middle C: Dean's 808 kick sat above BM-LTDJ-01's (centroid 823 against
  156 Hz, 11 dB less under 60 Hz), and the clap and ride were a pitched
  patch (One Note IDM) and the rim a bass (Happy Bass 2), all near 120 to
  320 Hz, where BM-LTDJ-01's sit at 1.4 to 9.7 kHz. A bass patch that sits
  two octaves down had already needed a transpose. Its tonal voices are
  SuperCollider synths, so their one-shots are their sound. BM-LTDJ-01
  cuts its ride at 0.24 s and its rim at 0.2 s, and its closed hat chokes
  its open hat a sixteenth after each, so a whole sample isn't what it
  plays; the ride's match file held its note for 0.93 s, where the Renoise
  take holds a hit for a sixteenth note (REQ-REN-13). Aimed at BM-LTDJ-01,
  the lab fitted the kick, then Surge XT 1.3.4 crashed with a bus error in
  its Ring Modulator (`RingModulatorEffect::process`, as it rang out) while
  it heard the clap's candidates at their notes, twice, and took the lab
  down with it: the kick's fits were lost, as nothing had been written yet
  (Dean's Mac, 2026-12-06). A crash in a plug-in's native code can't be
  caught in the process that hosts it. A patch that crashes Surge XT in
  the lab could crash Renoise in a render, so it isn't offered. The lab
  had settled Surge XT at 48 kHz between tries played at a reference's own
  rate, switching its rate twice for every try of such a fit. Its next run
  (118 candidates in 82 minutes, Dean's Mac, 2026-12-06) crashed Surge XT
  15 times, always with knobs turned, on three patches ("One Note IDM",
  "DR hats open VA" and "Ride"), and left each out after five crashes for
  every voice: "One Note IDM" was the score's ride, so the ride's own
  sound was heard as silence. The fits found on those patches before the
  crashes were kept, though heard again they played silence (three of a
  voice tied at one distance, their knobs showing nothing). Each patch's
  notes were weighed on a scale of its own: the score's "Bass N4"
  came closest two octaves under its transpose that way, though on the
  scale its candidates were shown on it was further there (30.99 against
  22.83), so its fits started there and played two octaves under the
  written pitch.
- **Verify:** test, with a fake Surge XT; inspect on the Mac: Dean hears
  the page

### REQ-REN-15: A voice that plays Surge XT in the Renoise take
A voice can say how the Renoise take plays it: a Surge XT patch, picked in
the lab (REQ-REN-14), the knobs its recipe turned, and any the track needs
turned. The score names them in a `renoise` table, as text:

```toml
[voices.bass.renoise]
plugin = "Surge XT"
patch = "patches_factory/Basses/Acid Classic.fxp"
turn = [["A Osc 1 Type", "Sine", 0.0909], ["A Filter 1 Cutoff", "233.08 Hz", 0.4375]]
```

`patch` is a patch file in Surge XT's data folder (on a Mac,
`/Library/Application Support/Surge XT`), read where it is, never copied.
`turn` lists the recipe's knobs in the order the lab turned them, each once,
with what it showed and its raw value, then any the track needs turned, such
as a kick's amp envelope made shorter so its body dies away before the duck
is heard (REQ-BEN-12). `kind` ("AU" or "VST3") picks a format
when it matters. `transpose` moves every note the plug-in gets, hits too, by
that many semitones (a whole number from -48 to 48; none if left out), for a
patch made to sound away from the keys it's played on: a bass whose maker set
it two octaves down sounds at the score's pitch with `transpose = 24`. The
pattern holds the moved notes, as someone playing that patch in Renoise would
type them. `ducked = true` has the kick duck the voice in the Renoise take,
as the score's sidechain ducks its targets (REQ-BEN-12), where the
SuperCollider take leaves its synth alone: a patch that rings on can hold
under the kick where the synth it stands in for doesn't. It needs the
score's sidechain, and a voice the sidechain already ducks or is triggered
by can't say it. `gain_db` moves the voice's level in the Renoise take
only, as its fader would: after its level is matched (REQ-BEN-09), and past
the limits a matched gain stops at (from -30 to 12 dB, none if left out).
The level is matched on one hit, so a patch that rings or washes between
its hits sits louder in the mix than its hit says, where the synth in the
other take may not. The report's kit gives the voice's gain with it. `route` lists modulation routings written into the patch
before Surge XT loads it, for a voice built from a plain patch as mph's own
synths are built: each as [source, knob, depth], the source as mph names
Surge XT's (Velocity, Keytrack, Amp EG, Filter EG, Voice LFO 1 to 6, Scene
LFO 1 to 6), the knob by its name in the patch file's XML (`a_vca_level`),
and the depth in the knob's own units, as a patch file writes it (-48 for
48 dB down). A source mph doesn't route, or a source and knob given twice,
is refused, and a knob the patch hasn't stops the render before Renoise
starts. `formula` gives LFOs Lua to run as Surge XT's Formula modulator, by
the LFO's name in the patch (`a_lfo0` to `a_lfo5` are scene A's voice LFOs,
`a_lfo6` to `a_lfo11` its scene LFOs, `b_` scene B's): each LFO is turned
to Formula and its code written in, as Surge XT stores it, before Surge XT
loads the patch, so a voice can follow a physical model, such as a horn on
a passing train. A routing takes one of a formula's outputs by a fourth
item, its number from 1 (the first if left out). Only the Renoise take reads the table: the SuperCollider
take plays the voice's synth, and its hash doesn't change with the table.

In the Renoise take, the voice's instrument is the plug-in (REQ-REN-13),
not samples of its synth (REQ-REN-09), and the take needs no SuperCollider
for it:
- **The patch:** the file's patch, with the score's routings written in,
  goes into Surge XT's state as Renoise frames it. mph learns that framing from Renoise itself first: it loads
  the plug-in, bare, in a song of its own and reads back its preset data.
  A patch file that isn't there stops the render before Renoise starts.
- **The knobs:** the bridge finds each knob by the name Surge XT gives it
  as it loads, as the lab named it, keeps its place among the plug-in's
  knobs, and asks for the knob at that place each time it turns or reads
  it. It turns each to its raw value, in the
  recipe's order: the knobs that pick a type first, then the rest. While
  the song is built, Renoise doesn't suspend the plug-in, and the bridge
  lets it play a block (a quarter of a second) after the patch, after the
  types and after the rest. Each knob must then show what the recipe says
  it showed (the same text in any case, or the same number and unit to
  within a step of the last digit either shows), or the build fails naming
  it; then the plug-in suspends again as Renoise had it. After the renders
  the knobs are checked again, and one that moved fails the job.
- **Its level:** before the song is built, Renoise plays the voice's first
  note on the plug-in alone, after the lead-in (REQ-REN-13), at unit volume,
  hit as the take hits a plain note (at full velocity, or as softly as a
  melodic voice with accents plays its plain notes, REQ-REN-13), as
  SuperCollider renders a synth's one-shot unaccented (a drum's hit at
  middle C, held a sixteenth note), with four seconds more for it to ring out. That sets
  the voice's level-matching gain (REQ-BEN-09), and how long the note rang
  after its note-off, until it was 60 dB under its peak, is the voice's
  release: the room its templates get (REQ-BEN-01) and what counts as
  legato. The report lists the voice's sound as the plug-in and its patch,
  with the knobs turned, its routings, how far its notes are moved and
  whether the kick ducks it.
- **Its duck:** a voice whose table says `ducked` is one of the sidechain's
  targets in the Renoise take: its track gets the duck, renders again
  without it for the checks (REQ-BEN-12), and is measured as a target is.
- **Its chance:** Surge XT seeds its chance from the clock: an oscillator
  that isn't retriggered starts each note at a random point in its cycle,
  drift wanders, and noise is noise, so many patches never play a note the
  same way twice. The level render plays each voice's note twice, after a
  warm-up, and a voice whose two renders don't null below -120 dBFS plays
  by chance. It plays as picked, and the report says so. The take's null
  test (REQ-AUD-05) renders the master twice more with those voices' tracks
  muted, and compares the two; the master it delivers has them. Their notes
  aren't timed against their templates either (REQ-BEN-01), nor their
  accents held to their plain notes' templates, and one the sidechain ducks
  has its dips measured in the whole mix only (REQ-BEN-12). Its level is
  the mean power of eight renders of its note (the two that found it out,
  then six more in a job of their own), since each plays it its own way.
  The report says so.
- Its templates come from the plug-in too, in the templates song
  (REQ-BEN-10).
- **Why:** Dean (2026-11-29) asked to explore Surge XT freely, each engine
  on its own terms, and the lab's picks have to reach the Renoise take as
  text in the score (REQ-PRJ-02). In the song Surge XT stays live, with the
  patch and the knobs in it, so Dean can open it and keep turning. The patch
  files come with Surge XT, so a score names one and never copies it.
  Patches made for other sounds fall short: Dean heard the round-2 take's
  clap and horn, picked from Surge XT's library, as "way off", where the
  SuperCollider take's, built for their jobs and then fitted, sounded better
  (2026-12-06). So a voice can be built from Surge XT's plain Init Saw, as
  mph's synths are built (a clap's strikes are an LFO on its amp). A host
  can turn Surge XT's knobs but can't route its modulation, so the score
  says the routings and the bridge writes them into the patch, which is
  still read where it is. Dean heard the built horn as "almost like a real
  stationary train horn" and asked for the physics of one passing a
  listener (2026-12-12): its distance and angle, and what follows from them
  (the Doppler shift, the level falling as 1/distance, the air dulling it,
  its place), are functions of time that Surge XT's Formula modulator
  computes exactly, where envelopes and LFOs only come near them. The
  ride and open hat Dean then asked for, after Jeff Mills' "The Bells",
  wash and crash between their hits, and though each hit matched its role's
  level, Dean heard them dominate the mix and wanted them just beneath the
  other parts (2026-12-12), using standard levelling practice: a fader of
  the Renoise take's own sets that, as a mixing engineer would, and leaves
  the SuperCollider take's ride and open hat as they were. A fader can go
  past the limits that guard level matching, which are there to catch a
  sound measured wrong, not to limit a mix.
  Renoise frames Surge XT's state its own way, an Audio Unit's as a property
  list and a VST3's as a preset with JUCE's data (REQ-REN-13), so mph takes
  Renoise's own framing rather than writing one. Surge XT takes a turned
  knob on the next block it plays, and turning an oscillator's or an
  effect's type sets that unit's other settings then (REQ-REN-14), so the
  types go first and the rest after a block, as the lab turned them; it
  takes a new patch on the next block too, which would undo knobs turned
  before it. A Surge XT that played no block while the song was built
  would take the patch and the types only in the render, so the check after
  the renders catches it. Kept playing through the renders as well, Surge
  XT rendered a steadied patch 0.00014 of its peak apart from one render to
  the next, where suspended between them, as Renoise has it, it had
  rendered the same both times (renoise-check, Dean's Mac, 2026-12-04).
  Once Surge XT takes a patch, Renoise has made its knobs anew: a knob
  found before the patch was gone after it, and the build stopped with
  Renoise's "trying to access a nil object" (renoise-check, Dean's Mac,
  2026-12-04), so the bridge keeps a knob's place, which a patch doesn't
  change, rather than the knob. A Surge XT patch can be far louder or quieter
  than the synth it stands in for, and can ring for seconds, so its level
  and its release come from Surge XT itself. Its chance is part of its
  sound (unison voices that start apart, drift, noise): steadying it would
  change what Dean picked, and noise can't be steadied, so Dean chose to
  keep it as picked (2026-11-30), and the null test leaves such a voice out
  and still holds the rest of the take to it. Its duck can't be measured on
  its own for the same reason: its stem and its dry render are two renders,
  and Bass N4's parted at every note, so its own dip read 130 dB where 24
  was wanted, with a step of 127 dB in half a millisecond (BM-LTFS-01,
  Dean's Mac, 2026-12-05). Its accents can't be held to its plain notes
  either: each template is another note, played its own way, and the check
  takes the worst pair. Played at its written pitch, Bass N4's accents came
  out 1.1 dB louder and darker, where its velocity sense of -23.9 dB makes
  them louder (BM-LTFS-01 at 39021c4, Dean's Mac, 2026-12-05).
  A plug-in hears an accent as velocity (REQ-REN-13), so a voice with
  accents hits its plain notes softer. Matched at full velocity, Bass N4
  played its plain notes softer than the note its level came from, and the
  whole mix pumped 0.17 dB where 2 is wanted (the same take). SuperCollider's
  one-shot is an unaccented note, so the level job hits one as the take
  hits it.
  A muted track's sends must go quiet with it, or the voice would still be
  heard in its reverb and echo, so renoise-check mutes a track that sends
  and listens for silence.
  A Surge XT patch can be made to be played away from where it sounds:
  Dean's Bass N4 pick has its scene's Octave at -2, so the take played the
  score's C2 near 16 Hz and its F1 near 11 Hz, felt more than heard and
  under the 30 Hz high-pass the score's mix gives the bass. Its
  oscillators aren't retriggered, so each note starts at a random point in a
  cycle 60 ms long, and with a short pluck its level came out 7 dB apart from
  one take to the next (BM-LTFS-01, Dean's Mac, 2026-12-05). The lab plays a
  patch at the score's own notes (REQ-REN-14), and so did the take; moving
  the notes plays the patch where its maker meant it to be played, its key
  tracking too, and leaves the patch as it came, where turning its Octave
  would change it.
  A pick is heard alone in the lab, and a track can ask more of a voice
  than that: this track's kick must die away for the duck to be heard
  (REQ-BEN-12). Dean's kick pick, 808s & More, holds full while a note is
  held and fades over about 300 ms, so 100 to 200 ms after each hit the
  window was the kick, 1.7 dB under the whole mix and 11 dB louder there
  than the SuperCollider kick, and the mix dipped 0.81 dB where 2 is wanted
  (BM-LTFS-01 at 50f46ac, Dean's Mac, 2026-12-05). The kick isn't ducked,
  so nothing ducked could make that window dip. Its decay and release
  alone barely changed it while it sustained at 100%; a 160 ms decay to
  12.5%, released over 80 ms, brought its body down 19 dB 150 ms after a
  hit, as the SuperCollider kick's, where it had been down 2 (Surge XT
  alone, through pedalboard). A knob turned in the score keeps the patch
  Dean picked, its tone and its attack, and shows in the song for Dean to
  turn back.
  With the kick shortened the mix dipped 1.71 dB (BM-LTFS-01 at 7bbb8ea).
  Dean's stab pick, I See I Saw, rings on: 350 ms after a note it is 15 dB
  under its peak, where the SuperCollider stab is silent by 200 ms, so it
  holds under the kick, and one stab note in five starts inside the window
  where the duck is heard. The score's rule is that the kick ducks the parts
  that hold under it, and in the Renoise take the stabs do. Computed from
  that take's stems, ducking them too brings the dip to 2.32 dB with their
  ring kept, where silencing them in the window, as a shorter ring would,
  brings it only to 2.01 (Dean's Mac, 2026-12-05). The SuperCollider stab
  is short, so ducking it there would cut it off at the next kick.
  The same take's level renders gave Bass N4 a gain of +3.37 dB, where the
  take before had +4.54: a voice that plays by chance plays its level note
  differently each time, so one render of it is one draw, and the pump
  moved with it. The level job already renders the note twice, so the mean
  of both costs nothing. Two weren't enough for the Bells: with the same
  faders, their ride came out 8.6 dB lower in one take than in the next,
  and the open hat 1.7 dB higher, so a fader move of 6.5 dB didn't sound
  like one (Dean's Mac, 2026-12-12). Eight renders of the note keep a
  chance voice's level steady at the cost of a short job, run only when a
  voice plays by chance.
- **Verify:** test, with the fake Renoise (a voice with `transpose` has its
  notes moved in every song that plays it, and its templates with them; a
  voice with `ducked` dips under the kick in the Renoise take only; a voice
  with `route` has its routings written into its patch, and one whose patch
  lacks a knob it routes to stops the render first; a voice with `formula`
  has each LFO turned to Formula and its code stored in the patch, in place
  of any it had);
  inspect on the Mac with
  `scripts/renoise-check`: a voice from a factory patch, with a type turned
  and knobs after it, among them knobs that steady it (every oscillator
  retriggered, no drift), shows what its recipe says, plays the new type's
  sound, and renders the same twice after a warm-up, as a take renders; a track that sends, muted, is silent,
  its sends too; the take of a score with a lab pick passes its null test

### REQ-REN-16: A chopped break
A break chopped the jungle way (REQ-BEN-27) plays from sliced instruments,
as a Renoise user pitches and reverses slices: the break's own instrument,
sliced where each slice starts, and a copy of it for each pitch and
direction the chop plays, named for it (`break +3`, `break reversed`, `break
reversed -5`). Renoise plays a slice up to the next mark, so one with a gap
after it, as `cuts` can leave, is marked where it ends too. A copy's sample
is transposed before it is sliced, so each of its slices plays at the copy's
pitch, on top of the tuning that fits the break to the tempo. A reversed
copy loads the loop's first bar backwards, which mph writes into the
render's `work/` folder at the loop's own rate and bit depth, so nothing is
converted (ADR-0003), and slices it where the slices end, so its first slice
is slice 8 backwards and its last is slice 1. Renoise numbers slices in the
order they lie in, so where a score cuts its own (`cuts`) in another order,
each note plays the one its number means. Each note plays its slice on the
copy its pitch and direction call for. A roll's strikes are notes of their
own, each on a line of its own (REQ-REN-06), and a note-off ends a slice at
its own end where the next note comes later, as the SuperCollider take ends
it.
- **Why:** Dean's rule (2026-11-11): each take reaches the intent the way
  its own software does. Renoise picks a slice by the key it is played on,
  so a note can't pitch a slice, and its pitch commands slide rather than
  jump; a Renoise user transposes a slice, or a copy of the instrument,
  instead. The reverse command (`0B00`) on a slice plays from the end of
  the whole sample unless the slice is set to stop at its own end (Renoise
  forums, "Slices and 0Bxx Command"), a setting its API doesn't reach, so a
  copy that is backwards already is the safe way. A copy is one sample
  read in place, or one written once beside the render, like the samples
  of a synth (REQ-REN-09). The retrigger command (`0Rxy`) is the other way
  a tracker rolls a hit, but it counts ticks from the start of the line, so
  it can't follow a strike that a delay column moves. A note-off alone ends a
  slice too late: Renoise takes about 6 dB off a sample each millisecond after
  it. In the first render of BM-DRUM-09's funk break in real Renoise, ten of its
  sixteen pads played 4 to 7 ms of the recording's next stroke, and the
  velocity and clicks checks failed (2027-01-02). In the Think break each piece
  starts where another ends, so the takes of that had never shown it.
- **Verify:** test, with the fake Renoise (a chop's pitches and reversals
  each get a copy of the instrument, sliced and tuned, with each note on
  the copy it calls for and a note-off where a slice ends before the next;
  a score's own cuts, out of order, each play from the key they lie on, and
  stop where they end though the recording goes on);
  measure on the Mac (REQ-BEN-27's comparison of each pitched and reversed
  slice with the recording, in the jungle take)
