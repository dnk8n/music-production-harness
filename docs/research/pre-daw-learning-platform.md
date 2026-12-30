# Booth as a pre-DAW: a learning platform from zero to the DAW

Researched on 2026-12-25, for Booth's north star
([spec/vision.md](../../spec/vision.md#north-star-booth-as-a-pre-daw)), and kept
for later: the order of work in the [roadmap](../roadmap.md) stands, and issue #114
holds the work. Dean's words that day: Booth "becomes a 'pre-DAW' encoding music
structures and other theory into the product", to "bridge from zero to advanced DAW
usage", perhaps with "a form of comprehensible input to walk users through complex
steps by using visual and other workflow aids to bring about what is in their
imagination". It should "deliver out of the box starting kit with little direction",
and also take "a longer more directed/iterated/controlled journey before final
delivery of DAW project to proceed out of band". Success is when mph is no longer
needed: "a state where dropping straight into the DAW is more satisfying". Nothing
built is thrown away, only repurposed. Dean answered the questions this research
raised the same day: [Dean's answers](#deans-answers) says what was decided.

**The short answer.** mph was built so that Dean could teach a machine by ear, and
the same pieces can teach a person. A benchmark says what to hear, plays takes that
differ in one thing and measures what changed. A part is a named example, `mph
assemble --explain` is a worked example and a knob is one thing to change and hear.
What a learning platform adds is small beside that: lessons kept as files, as parts
are; a record of what each learner can do; pictures of what the ear hears; ways in
that need no words, such as tapping, humming and a rhythm drawn on a circle, each
matched to the music it comes closest to; and a map that carries the learning into
the Renoise song and SuperCollider code a bundle already holds, with SunVox next.
The levels stay what they are, the dial for how much AI helps. Learning adds a
second dial, for how much the learner decides, set skill by skill and turned down
until Booth has nothing left to do. All of it works at level 1, out of the box,
offline and with no model. Levels 2 and 3 add conversation and new lessons, and what
they explain twice becomes a lesson that level 1 plays (REQ-PRC-08).

## What others do

| Product | What it does | What to take from it |
|---|---|---|
| Ableton's Learning Music (2017) [1] | Lessons in the browser on beats, melodies, basslines, chords and song structure, to play with as you read. What you make exports as a Live Set | Lessons you play, that end as a file a DAW opens |
| Ableton's Learning Synths (2019) [2] | A synth in the browser, a lesson per control and a playground. Since 2022 it records what you play and exports the sound to a Live Set | A playground beside every lesson |
| Ableton Learn (a quiet launch in July 2026) [3] | Lessons for total beginners with simplified versions of Live's clip view in place of videos, and a playground, "an ultra-simplified sketchpad version of Live", built mobile-first on the engine of Move and Note | The nearest thing to a pre-DAW, from a DAW's own maker: a simpler DAW for the first steps |
| Ableton Move and Note [4] | Sketch away from the computer. A Set opens in Live, and once saved there it can't go back | A sketchpad that hands over to the DAW for good |
| Syntorial (2013, version 2 in 2023) [5] | 199 lessons on its own synth. Each explains a control, then plays a hidden patch to match by ear and says which controls were right. Controls are added as the course goes on | Hear a target, make it, see what was right; controls unlocked as they are learnt |
| Hookpad [6] | Melody in scale degrees and chords in Roman numerals, so a song changes key without changing. Chord suggestions from a database of transcribed songs, "safe", "adventurous" and "spicy", with an explainer. MIDI out, and a plug-in inside the DAW | Theory as the way to write, not a lecture; every suggestion with its reason |
| Groove Pizza [7] | A bar as a circle of sixteen slices for each drum; shapes give even rhythms, and swing widens every other slice. It teaches strong and weak beats, syncopation, how genres differ, and claves, with classic beats as presets | A picture for exactly what mph's parts hold: grids, claves, bells and swing |
| EarSketch (since 2012) [8] | Coding in Python or JavaScript taught through remixing, with a DAW view beside the code. A study found gains in what students knew and how they felt about coding | Text and the DAW side by side: mph's scores are text too |
| Strudel's workshop [9] | TidalCycles' patterns in the browser: a short example to play, change and hear again, from first sounds to effects | Change it and hear it in seconds |
| *Making Music: 74 Creative Strategies* (Dennis DeSantis, Ableton, 2015) [10] | Problems and ways round them, for beginning a track, carrying it on and finishing it | Help organised round the problems producers hit |

None of them starts from a finished track. Each teaches the pieces and leaves the
whole to the learner, which is where beginners stall: Attack Magazine describes the
"inertia" after a loop, when "you just can't seem to take the next step of turning
your idea into an arrangement" [11]. mph makes a whole, mastered track from two lines,
explains every choice and renders it in tools a person can open: Renoise and
SuperCollider. What mph lacks is what they have: a path, pictures and exercises.

## How people learn this

- **Sound before symbol.** Edwin Gordon's Music Learning Theory has learners hear
  and imitate patterns first, then give them names, then read and write them, and
  only then learn the theory [12]. Club music is learnt by ear more than from
  notation, so a lesson starts with something to hear.
- **Comprehensible input, as a rule of thumb.** Krashen's input hypothesis says
  learners move on by understanding input a step beyond what they know, "i+1" [13].
  It is also criticised as untestable and as overstating input against practice
  (McLaughlin, Gregg, White) [13]. Taken as a design rule and not a law: one new thing
  at a time, in a track that is otherwise understood, heard before it is explained,
  and then made by the learner.
- **Contrast first, then telling.** Learners who first compare cases that differ in
  a few ways notice the differences, and then learn more from an explanation:
  "learners are prepared to be told the significance of the distinctions they have
  discovered" (Schwartz and Bransford, 1998) [14]. A benchmark's takes are such
  cases. Dean asked for BM-SC-01's `over-the-top` take on 2026-11-11 "to give the
  listener a real idea about what side chain compression really is, for contrast".
- **Worked examples, faded.** Beginners learn more from studying worked examples
  than from solving problems alone, but the guidance that helps them holds experts
  back (the expertise reversal effect, Kalyuga and others, 2003). Help should fade as
  each learner shows they can do without it, and fading that follows the learner
  works better than a fixed schedule [15]. Scaffolding means ongoing diagnosis, help
  fitted to the learner and fading, and tools called scaffolds often drop all three
  (Puntambekar and Hübscher, 2005) [16]. A help that never goes away isn't
  scaffolding: Dean's measure of success is the same rule.
- **Hand over step by step.** The gradual release of responsibility (Pearson and
  Gallagher, 1983) goes from "I do" to "we do", "you do it together" and "you do it
  alone" [17]. Computing education's Use, Modify, Create does the same with programs:
  run an example, change it, then make a new one [18].
- **Training wheels.** A word processor cut down to its core features was learnt
  faster than the full one (26% and 21% faster in two studies), and once the wheels
  came off its learners were 52% faster at advanced tasks (Carroll and others) [19].
  In Shneiderman's multi-layer interfaces, users choose when to move up to a layer
  with more features, and experts may stay low where it takes fewer steps [20].
- **Low floor, high ceiling, wide walls.** Easy to start, room for ever bigger
  projects, and many kinds of project for people with different interests: Papert's
  first two, and the third that Scratch added (Resnick and others, 2009) [21].
- **What novices find hard.** In a 2025 study of novices mixing on a DAW and on a
  desk, finding their way round the DAW was the biggest problem, and they valued its
  visual feedback, the EQ's most of all [22].

## What theory to encode

Club music is built from rhythm, metre and the parts layered over them. Mark
Butler's study of electronic dance music is about exactly that, its rhythm, metre
and design, and it notes techno's "total lack of cadences" [23]. Its form is phrases, often of 8 or 16 bars, with contrast made "by
subtraction", and "a club mix may need a clear introduction and ending for DJs" [24].
So the theory comes in this order, each already in mph as rules, parts and checks:

1. **Groove**: the grid, four to the floor, swing, syncopation measured per part
   (REQ-BEN-21), each class of instrument syncopating its own way (REQ-BEN-22),
   timelines and claves (BM-AFRO-01, BM-DRUM-08), and a feel that is played, not
   programmed (REQ-BEN-20).
2. **Form**: sections in phrases, which roles play where, and the arrangement as
   parts arriving and leaving; mph's form parts hold exactly this (REQ-PRT-02).
3. **Sound**: synths and their knobs (REQ-PRT-04), and fitting a synth to a recording
   (ADR-0014).
4. **Mix**: levels, sends, the duck (REQ-BEN-12), and a full section's floor, middle
   and top (REQ-ASM-14).
5. **Master**: loudness and peaks for the club (REQ-MST-06), and work shared out in
   stages (REQ-MST-10).
6. **Harmony**, last: keys fitted to each other (REQ-ASM-09) and chord memory
   (BM-KEYS-01), shown in scale degrees as Hookpad shows them, so a key change
   changes nothing a learner has to relearn. music21 (BSD) can analyse harmony in
   Python if mph ever needs more than it has [32].

## Two dials

| Dial | Says | Set by |
|---|---|---|
| Level | how much AI helps: 1, mph's own code; 2, local models too; 3, Claude too (REQ-BRF-04) | the brief and the config, as now |
| Hand-over | how much the learner decides, one skill at a time | the learner's record, and the learner |

The levels keep their meaning in the briefs and the tutorials. The hand-over has
five steps, from the gradual release of responsibility [17]:

1. **Watch.** mph decides and says why. The learner hears the block, sees it, and
   reads in plain words what `mph assemble --explain` says (REQ-ASM-04). *I do.*
2. **Choose.** mph offers and the learner picks: another seed, one of the parts that
   scored nearly as well (the assembler keeps up to four, REQ-ASM-03, and `--explain`
   names three), or a knob at one of a few settings. Each choice is a take, heard at
   matched loudness (REQ-FBK-01). *We do.*
3. **Shape.** The learner sets it and mph checks: pins a part, writes a pattern or a
   section, turns knobs freely (REQ-ASM-13). The checks say what changed and whether
   it still passes. *You do, with checks.*
4. **Own.** The learner does it in their DAW and brings a bounce back to Booth when
   they want it checked: loudness, peaks, the bands, a full section's floor, middle
   and top. *You do alone.*
5. **Done.** Booth stops offering help for that skill, as training wheels come off
   [19]. The learner can turn it back on [20].

Each skill moves on its own: someone can own their drums and still watch the master
being made. What each step is, with what mph has:

| Skill | Watch | Choose | Shape | Own |
|---|---|---|---|---|
| Groove | the pattern as a grid and a circle, with its syncopation | another pattern or seed | write a grid; turn swing and chance | program it in the DAW |
| Bass line | the line in a drum's rhythm (REQ-ASM-12) | which figure it plays | pin a figure; write the notes | write it in the DAW |
| Sound | the synth and its knobs | another sound part | turn its knobs | design it in the DAW |
| Form | the track as a map of sections and roles | another form | write the sections | arrange it in the DAW |
| Mix | strips, sends, the duck's curve, the bands | a mix part's takes, such as BM-SC-01's four | turn strips and sends | mix in the DAW; check the bounce |
| Master | loudness, peaks and stages | club or streaming | turn the stages | master in the DAW; check the bounce |

## What mph has, and what each part becomes

| What exists | What it becomes | What it lacks |
|---|---|---|
| The benchmarks (30 in the spec, 16 with scores so far), each with what to hear written first (REQ-BEN-02), takes and measurements | listening lessons: contrast first, then telling | a path through them, and words for a newcomer |
| Takes at matched loudness, and "Keep the playhead" (REQ-FBK-01, REQ-UX-03) | fair comparisons for ear training | exercises with an answer: which take swings more? |
| Ratings, with notes at times (REQ-FBK-02) | the learner's own judgement, and evidence of what they hear | a record of the learner |
| Ideas (REQ-FBK-08) | what the learner wants to make | a way from an idea to a brief |
| 278 parts in 12 styles, each with its why, styles, tags and stars (REQ-PRT-01) | vocabulary: each part an example of a word, such as a rolling bass or a clave | a link from each part to the lessons it shows |
| Briefs: two lines make a track (REQ-BRF-01), and a schema that describes every field (REQ-BRF-02) | the starter kit, and fields shown as the learner is ready for them | Booth's brief form (REQ-UX-16) |
| `mph assemble --explain` (REQ-ASM-04) | a worked example: why each part, what else came close, how it was fitted | plain words, in Booth |
| Knobs (REQ-PRT-04, REQ-ASM-13) | one thing to change and hear | Booth's knobs (REQ-UX-17) |
| Checks: timing, levels, the duck, loudness, syncopation, a full section (REQ-BEN-03, REQ-ASM-14) | feedback with no teacher | the same checks on a bounce from a DAW |
| 19 tutorial grades at three levels | the path, already in grades | a home in Booth, not only the terminal |
| The glossary and the research notes on syncopation, warmth and mastering | the theory, with its sources | lesson-sized pieces |
| A copy saved as a bundle, and Finalize (REQ-FBK-09, REQ-UX-18) | the way out: a Renoise song, SuperCollider code, stems, samples and the project | a map from each track to its part and lesson; SunVox (#68); other DAWs later |
| The catalogue's measurements: tempo, key, loudness, bands (spec/components/catalogue.md) | what a learner's own rhythm, line or reference track is closest to | matching for a tapped rhythm or a hummed line |
| The query tools over Booth's API (REQ-API-02) | what an assistant at level 2 or 3 reads | the assistant |
| REQ-FBK-04, the reviewer | the assistant during snippet review, much later | all of it: it was never built |

## What's needed

### Lessons as files

A lesson is a TOML file in the repo, as a part is, reviewed and versioned the same
way. It says what to hear, what to see, what to do at each hand-over step and which
check says it worked. A sketch, not a format yet:

```toml
id = "mix/ducking"
title = "Ducking: the kick makes room"
needs = ["groove/four-to-the-floor", "mix/levels"]
why = "The kick and the bass share the low end, so they take turns."

[hear]
benchmark = "BM-SC-01"
takes = ["bypass", "exaggerated", "over-the-top"]
listen = "the pad and bass dip at each kick and swell back before the next"

[see]
picture = "duck"   # the envelope REQ-BEN-12 already measures

[do]
choose = "pick the depth you like from the four takes"
shape = "set the duck's depth and release yourself"
own = "duck a pad under a kick in your DAW, and bring the bounce back"

[check]
measure = "REQ-BEN-12"
```

- A test renders each lesson's example and runs its check, as every part loads into
  a score (REQ-PRT-02), so a lesson can't point at something that no longer plays.
- `needs` makes the lessons a graph, and the path through them is drawn from the
  files, never written twice. The tutorials' grades are the first paths.
- The first lessons come from the benchmarks: four to the floor (BM-DRUM-01), the
  shuffle (BM-DRUM-02), syncopation (BM-DRUM-04), the clave (BM-DRUM-08), played
  not programmed (BM-DRUM-12), the acid line (BM-BASS-01), the bell's timeline
  (BM-AFRO-01), the jembe's feel (BM-AFRO-02), ducking (BM-SC-01) and the master
  (BM-MST-01).
- What an agent explains twice becomes a lesson, in the same pull request: the reuse
  rule (REQ-PRC-08), applied to teaching.

### A record of the learner

What each learner can do, kept by mph on their own computer, in the catalogue
beside their ratings and never sent anywhere (REQ-APP-04, REQ-APP-16). Evidence is
what they do: an exercise answered, a choice that passed its check, a part they
wrote, a bounce that passed. Bayesian knowledge tracing turns such evidence into the
chance that a skill is learnt, with four numbers per skill (known before, learnt per
try, a lucky guess, a slip) [30]. That is statistics, so it is level 1. Ear-training
items come back for review when they are due, scheduled by FSRS, which is open source
(MIT) [31]. When the evidence says so, Booth offers the next step, and the learner
says yes or no.

### Pictures of what the ear hears

Each is drawn from what mph already knows, worked out in Python and only shown by
the page (REQ-APP-02):

- a pattern as a grid and as a circle, Groove Pizza's way [7], with the weak steps
  marked as REQ-BEN-21 weighs them, and where the bass answers the kick;
- notes as a piano roll;
- a track's form as a map: sections, the roles in each, and how full each is;
- the duck's curve, as REQ-BEN-12 measures it;
- the bands of a section, their tone, width and how far they fall between hits, as
  [warmth-and-depth.md](warmth-and-depth.md) measured them, with the floor, middle
  and top of REQ-ASM-14;
- loudness and peaks against the club's targets (REQ-MST-06);
- the path of a voice: strip, sends, master and its stages.

They help Dean today as much as a newcomer, so they can come first.

### What is in their imagination

Ways to say what they want, each at level 1 unless it says otherwise:

- **Words**: a style, or a blend, chosen by ear from the styles mph's parts know,
  and the brief's `about` in their own words.
- **A reference track**: the catalogue measures it (tempo, key, loudness, bands) and
  mph proposes a brief that comes close. It is measured, not sampled.
- **Tapping**: a rhythm tapped on the laptop keys (ADR-0007) becomes a pattern part.
- **A circle**: the Groove Pizza's circle [7] as a way in as well as a picture. The
  learner turns slices on and off and hears the bar loop as they go.
- **Choosing without words**: a slider between two takes, set where it sounds
  closest, then another, until a sound is right. Sequential line search tunes many
  settings this way, one slider at a time, by Bayesian optimisation with a person in
  the loop, and its authors found that a slider tells the search more than a choice
  between two [29]. It is optimisation, so it is level 1, and the learner needs no
  word for "cutoff".
- **Humming** (Dean: yes, 2026-12-25): Spotify's Basic Pitch (Apache 2.0, on the
  Mac's own CoreML) writes notes from audio, the learner's own voice included [28].
  It is a neural model used to analyse, which the vision allows. Booth calls no
  model (REQ-APP-03), so it runs as an `mph` command beside the app (REQ-APP-26),
  and the recording stays on the learner's computer. Booth's page may ask for the
  microphone because it comes from the Mac's own address, which browsers count as a
  secure context [33].

Drum machines and MIDI controllers come later, when the time is right and a small
piece at a time (Dean, 2026-12-25). Their pads, keys and knobs stand in for the
laptop keys: ADR-0007 already keeps controls as data, so a new controller is a
binding file with no code changes, and live performance (#51) uses the same table.
Booth would read a controller on the Mac, as Renoise does, and not in the browser:
Safari has no Web MIDI [34].

### Matched to music that exists

Whatever the learner puts in, mph says what it comes closest to, among rhythms,
keys and parts that are well established. Dean, 2026-12-25: such matching "is
useful for providing context". The learner meets the name after the sound, in the
order Gordon's sound before symbol has it [12]:

- **A rhythm**, tapped or drawn on the circle: the nearest named rhythm (four on the
  floor, the backbeat, the tresillo, the son and rumba claves) and the nearest
  pattern parts. Toussaint compared ways to measure how far one rhythm is from
  another on exactly such timelines, and found the swap and chronotonic distances
  best [35]. With it come how syncopated the rhythm is, by the measure every report
  uses (REQ-BEN-21), and the class of part it plays like (REQ-BEN-22).
- **A line**, hummed or played: its key, by the profiles the catalogue finds a
  loop's key with (Temperley's), its scale, and its intervals by name, which music21
  can give [32]. When harmony's turn comes, chords are named by their place in the
  key the same way.
- **A reference track**: its tempo, key, loudness and bands, as the catalogue
  measures any track (REQ-CAT-10), and the parts and styles nearest to it.

Each match is a measurement and a comparison, so it works at level 1. It gives
context, not a verdict: "close to a son clave, with its second half moved", with
the two to hear side by side, and a lesson behind the name.

### Two journeys, one pipeline

Both follow the path a track takes in mph now, from a brief to a block, the whole
track and its release, and both end in the learner's DAW.

**The starter kit, with little direction:**
1. Choose a style, or drop in a reference track.
2. mph writes a two-line brief at level 1 and assembles it. Every sound is a synth,
   so no samples are needed (REQ-BRF-02).
3. The block renders as a trial, its master alone (REQ-BEN-26), and plays within
   minutes.
4. A tour: the map of the track, each voice with its part's why, and a link to the
   lesson behind it.
5. The way out: a bundle for their DAW.

**The long journey, directed and iterated:**
1. The brief, its fields shown as the learner is ready for them.
2. A block first, rated before the whole track renders, as Dean works now.
3. Lessons where the learner's record says they help, each at that skill's step.
4. The whole track, the mix and the master, each checked and rated.
5. Finalize (REQ-UX-18), and the DAW project, to go on with outside mph.

### The way out, to the DAW

Renoise and SuperCollider first, as Dean chose on 2026-12-25, and SunVox next. Its
plans exist: #68's third part adds a SunVox take (free, though not open source, and
opted in by default), and #92 sets up other free engines the same way. A bundle
already holds the Renoise song, the SuperCollider code, the stems, the samples and
the project (REQ-FBK-09), so the way out needs one more thing first:

- **A map in the bundle's README**: what each track is, the part it came from and
  the lesson behind it, so the learning carries on in Renoise or in the code.

For another DAW, later and only when it is wanted, the research found two ways,
kept here so nothing is lost:

1. **MIDI for every voice, a tempo map and section markers.** Every DAW reads MIDI
   and audio, and mph has every note in its scores, so it can write them itself.
   With the stems, from a render in full (REQ-BEN-26) or when asked (#107), this
   reaches every DAW.
2. **DAWproject**, an open format (MIT): a zip of XML with tracks, clips, notes,
   automation, plug-in states, a generic EQ, compressor, gate and limiter, and audio
   inside or beside it. Bitwig Studio, Studio One, Cubase, Cubasis, VST Live and
   n-Track support version 1.0, and converters reach REAPER [25]. mph knows all of
   that from the score, as it does when it writes a Renoise song, so it can write
   DAWproject from the score. A Renoise tool exports DAWproject too, but under a
   non-commercial licence and tested on macOS only [26], so it isn't one for mph to
   ship. Ableton Live isn't on that list, and in 2023 Ardour's developers said
   nobody was working on it [27]: for both, MIDI and stems.

A project changed by hand that comes back to mph is a new version of it, tied to it
by lineage (#108). That is also how Booth can see a learner working in their DAW.

### The assistant, much later

REQ-FBK-04's reviewer becomes an assistant during snippet review: it says what to
listen for and what to try (a knob, a part, a lesson), from mph's own facts through
Booth's API (REQ-API-02). At level 2 it is a local model, offline. At level 3 it is
Claude, and what it explains twice becomes a lesson. Booth itself never calls a model
(REQ-APP-03), so the assistant runs beside it, and it never rates (REQ-API-04).

## How it fits the levels

| | Level 1 | Level 2 | Level 3 |
|---|---|---|---|
| Lessons | played from files | a local model words them for this learner | Claude writes new ones, as files |
| The learner's record | statistics | the same | the same |
| Pictures | drawn from what mph measures | the same | the same |
| Suggestions | the checks, and the lesson they point to | a local model in snippet review | Claude in snippet review |
| A brief from words | styles chosen by ear | free words read by a local model | Claude, and a part made for each gap (REQ-ASM-06) |
| Ways in without words | tapping, a circle, sliders; humming through Basic Pitch, which only analyses | the same | the same |
| What they make, matched | the nearest named rhythm, key and parts, measured | the same, put in words by a local model | the same, put in words by Claude |
| The way out | Renoise and SuperCollider, then SunVox (#68) | the same | the same |

## How to tell it works

Success is mph made obsolete. It can be counted, from what mph already records:

- **The learner's share of a project's choices**: pinned parts, kept knob values,
  sections and patterns they wrote, against mph's own picks. The brief and
  `assembled.toml` hold both (REQ-ASM-02).
- **Skills handed over**: how many are at Own or Done.
- **Time to the DAW**: from a first block to a project opened in their DAW, and
  projects that come back changed by hand (#108).
- **A growing curriculum**: lessons written at level 3 that level 1 now plays, and
  tokens spent per finished track (REQ-BRF-05 logs them for briefs).

## Dean's answers

The research asked Dean four questions. Dean answered them on 2026-12-25:

1. **Who first.** For "people like me first, little music background but a passion
   for music", who learn by seeing, or in more than one way at once. So pictures and
   ways in by hand and voice come early, and every lesson can be seen and heard as
   well as read.
2. **Which DAWs.** Renoise and SuperCollider for now, then SunVox, which #68's third
   part and #92 already plan. MIDI and DAWproject stay in
   [the way out](#the-way-out-to-the-daw), for later.
3. **Humming, tapping and a circle like the Groove Pizza.** Yes: "exactly the kind
   of interactive multidimension interface I am imagining". Matching what a person
   puts in to well-established structure and theory gives them context
   ([Matched to music that exists](#matched-to-music-that-exists)). Drum machines
   and MIDI controllers come when the time is right: "Small piece at a time."
4. **Other systems.** macOS for now, and a first version that runs only on Macs with
   Apple silicon is fine, as the vision's non-goals already say. "If web app is
   limiting, we can discuss / iterate on architecture." Nothing proposed here needs
   more than a web app gives so far: the microphone works on the Mac's own address
   [33], the app draws the pictures (REQ-APP-02), and a controller can be read on the
   Mac. If something does fall short, such as playing along in time, it is a
   conversation with Dean, and an ADR, before any code.

Still assumed until Dean says otherwise: the learner's record, and any recording of
their voice, stays on their own computer; lessons are in the repo, under its
licence, as the parts are; and Booth's slices 2 to 6 (#31) are built as planned,
with this in mind.

## Possible slices, when its turn comes

One pull request each, spec first, in an order that puts seeing and doing early:

1. Spec and ADR: lessons, skills, the hand-over steps and the learner's record;
   Booth's Learn view and its journeys.
2. The pictures, on the views that exist.
3. Lessons as files, the first ten from the benchmarks, in a Learn view.
4. Ways in without words, each matched to music that exists: tapping and the circle
   first, then choosing between takes, then humming.
5. The starter kit in Booth, after the brief form and knobs (#79, Booth's slice 6).
6. The way out: the map in the bundle, for Renoise and SuperCollider. SunVox comes
   with #68's third part.
7. The learner's record: evidence, offers to hand over, spaced ear training.
8. The assistant in snippet review, at levels 2 and 3 (REQ-FBK-04).

Later, a small piece at a time: drum machines and MIDI controllers (ADR-0007, #51),
and MIDI and DAWproject for other DAWs.

## Sources

1. Ableton, [Learn music for free in your browser](https://www.ableton.com/en/blog/learn-music-in-your-browser/) (2017).
2. Ableton, [New in Learning Synths: export to Live, record your creations, and more](https://www.ableton.com/en/blog/new-in-learning-synths-export-to-live-record-your-creations-and-more/) (2022).
3. CDM, [Ableton Learn](https://cdm.link/2026/07/ableton-learn/) (July 2026).
4. Ableton, [Sets and content on Move](https://help.ableton.com/hc/articles/15338257784092).
5. Wikipedia, [Syntorial](https://en.wikipedia.org/wiki/Syntorial).
6. Hooktheory, [Hookpad 3 user guide](https://www.hooktheory.com/hookpad-3-user-guide).
7. NYU Music Experience Design Lab, [The evolution of the Groove Pizza](https://wp.nyu.edu/musedlab/?p=41).
8. Wikipedia, [EarSketch](https://en.wikipedia.org/wiki/EarSketch).
9. Strudel, [Workshop: getting started](https://strudel.cc/workshop/getting-started/).
10. Ableton, [Making Music, a book of creative strategies](https://www.ableton.com/en/blog/making-music-book-of-creative-strategies/) (2015).
11. Attack Magazine, [4 ways to break out of the loop](https://www.attackmagazine.com/technique/tutorials/4-ways-to-break-out-of-the-loop/).
12. Wikipedia, [Gordon music learning theory](https://en.wikipedia.org/wiki/Gordon_music_learning_theory).
13. Wikipedia, [Input hypothesis](https://en.wikipedia.org/wiki/Monitor_Theory), and the criticism it cites: McLaughlin (1978), Gregg (1984), White (1987).
14. Schwartz and Bransford, [A time for telling](https://www.wright.edu/sites/www.wright.edu/files/uploads/2017/Feb/event/Schwartz_Bransford_1998_TimeForTelling.pdf), *Cognition and Instruction* 16(4), 1998.
15. Wikipedia, [Expertise reversal effect](https://en.wikipedia.org/wiki/Expertise_reversal_effect) (Kalyuga, Ayres, Chandler and Sweller, 2003).
16. Puntambekar and Hübscher, [Tools for scaffolding students in a complex learning environment](https://experts.bentley.edu/en/publications/tools-for-scaffolding-students-in-a-complex-learning-environment--7/), *Educational Psychologist* 40(1), 2005.
17. Wikipedia, [Gradual release of responsibility](https://en.wikipedia.org/wiki/Gradual_release_of_responsibility).
18. Kansas State University, [Use, Modify, Create](https://textbooks.cs.ksu.edu/tlcs/4-designing-cs-lessons/04-use-modify-create), citing Lytle and others, ITiCSE 2019.
19. Nielsen Norman Group, [Training wheels user interface](https://www.nngroup.com/articles/training-wheels-user-interface/), on Carroll and others' studies.
20. Shneiderman, [Promoting universal usability with multi-layer interface design](https://www.cs.umd.edu/~ben/ACM-CUU2003.pdf), CUU 2003.
21. Resnick and others, [Scratch: programming for all](https://cacm.acm.org/?p=26730), *Communications of the ACM*, November 2009.
22. [User-centered insights into analogue and digital mixing: perspectives of novice music producers](https://pure.hud.ac.uk/en/publications/user-centered-insights-into-analogue-and-digital-mixing-perspecti/), Audio Mostly 2025.
23. Wayne Marshall, [review of Mark Butler's *Unlocking the Groove*](https://wayneandwax.com/academic/mts-butler-unlocking-groove.pdf) (2006).
24. Mixed In Key, [How to arrange a dance music track](https://mixedinkey.com/captain-plugins/wiki/how-to-arrange-a-dance-music-track/).
25. Bitwig and PreSonus, [DAWproject](https://github.com/bitwig/dawproject).
26. Renoise forum, [DAW Project export tool for Renoise 3.5+](https://forum.renoise.com/t/daw-project-export-tool-for-renoise-3-5-early-state/76981) (2025).
27. Ardour forum, [DAWproject in Ardour?](https://discourse.ardour.org/t/dawproject-in-ardour/109230) (2023).
28. Spotify, [Basic Pitch](https://github.com/spotify/basic-pitch).
29. Koyama and others, [Sequential line search](https://koyama.xyz/project/sequential_line_search/), SIGGRAPH 2017.
30. Wikipedia, [Bayesian knowledge tracing](https://en.wikipedia.org/wiki/Bayesian_knowledge_tracing) (Corbett and Anderson, 1995).
31. Open Spaced Repetition, [FSRS](https://github.com/open-spaced-repetition).
32. Cuthbert, [music21](https://github.com/cuthbertLab/music21).
33. MDN, [Secure contexts](https://developer.mozilla.org/en-US/docs/Web/Security/Secure_contexts).
34. Can I use, [Web MIDI API](https://caniuse.com/midi) (December 2026).
35. Toussaint, [A comparison of rhythmic similarity measures](https://archives.ismir.net/ismir2004/paper/000134.pdf), ISMIR 2004; and *The Geometry of Musical Rhythm* (2013).
