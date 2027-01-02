# How mph got here

A short history of the project, so a newcomer (or a fresh agent) knows what
was tried, what Dean decided, and why things are the way they are. The spec
holds the rules with their Why; this page holds the story that connects
them. Pull request numbers link the work.

## How the work was done

Dean set the goals, listened, and rated. The code was written by Claude Code
agents, one cloud thread per piece of work, each on its own branch and pull
request, with a coordinator keeping the order of work. Anything that needed
Dean's Mac (Renoise, Demucs, the Keychain, Dean's samples) ran there over
Remote Control, a Claude Code session on the Mac started from the thread.
Dean merged every pull request himself. What the agents learned was first
kept in the project's memory, then written into the spec, the skills and
these docs, so the repo alone is enough (Dean, 2026-11-15 and 2026-11-21).

## 2026-11-08: the spec, then the catalogue

- **Spec first.** Dean wanted a system whose value is its spec and a
  deterministic toolchain, where every sound traces back to a sample, a synth
  patch or a pattern, and no neural model makes music (spec/vision.md). The
  first PR (#1) laid down the spec, config, Keychain secrets, `mph doctor`
  and the installers, and CI.
- **Benchmarks before tracks.** The first milestone was a set of listening
  benchmarks for Dean's ear (ten drum patterns, an acid line, effects,
  sidechain, vocals), plus professional checks. No track gets a spec until
  they pass.
- **The catalogue.** A read-only scanner with name hints and audio analysis
  (#17), recipes and a rebuildable cache (#18), a sample browser (#19), and
  downloads from Freesound, the Internet Archive and LibriVox with their
  licences (#20). Sources are never written to; everything derived lives in
  the data folder and can be made again.
- **Credentials.** A bare "password" prompt confused Dean, so every
  credential now asks for each field and says where to find it (REQ-SEC-05).
- **Audio.** Dean's rule: convert once. Samples stay at their own rate,
  synths may render higher, and the only conversion is to 48 kHz / 24-bit
  AIFF at delivery (ADR-0003).

## 2026-11-08 to 11-10: drums, Renoise and the listening page

- **Drum benchmarks** rendered in SuperCollider, measured and delivered,
  with a page to judge them (#21).
- **Renoise holds the patterns.** Pure SuperCollider renders felt closed to
  Dean, who wants to open a song and change it by hand. Each benchmark
  became a small Renoise song with one track per voice, built by a Lua tool
  from a JSON plan and rendered unattended (#22, ADR-0009). Dean's first
  real Renoise render passed by ear. mph refuses to use a Renoise it didn't
  start, so it can never touch a song Dean has open (#23).
- **Takes.** Dean asked for each benchmark made several ways, each rated on
  its own (#23). There is no "main" take: all are equal, and benchmarks are
  grouped into projects that fold away (#28).
- **The page.** Takes play from the top and loudness-matched, because a
  louder take sounds better whatever else differs (REQ-FBK-01).
- **The acid line** (BM-BASS-01, #24). One hat, `BHG2_Analogue_Hat_17`, made
  seven patterns sound wrong to Dean: it rings at a few pitches instead of
  hissing, so kits now pass over tonal hats and cymbals (REQ-BEN-05).
- **Keep only fresh renders** (#25, ADR-0010). Renders are deterministic, so
  mph keeps the newest of each take and makes older ones again on demand.
  96 kHz float renders had filled tens of gigabytes in days.
- **Checks.** Two PRs that each passed CI broke main together (#26), and
  Linux CI hid Mac-only gaps. Since #27: pre-commit hooks that match CI,
  pinned CI runners, and `scripts/mac-check` for every test on the Mac,
  where a skipped test fails the check.

## 2026-11-11 to 11-12: sidechain, the query channel, the north star

- **Sidechain** (BM-SC-01, #29). Dean couldn't hear a 6 dB, 200 ms duck, and
  the whole-mix measurement agreed. The release turned out to matter more
  than the depth, because Dean's kick masks the first 100 ms. Dean's pick
  for production is the `exaggerated` take (24 dB, 430 ms), and an
  over-the-top take (36 dB with a hold, #43) is for short moments around
  build-ups and drops.
- **The query channel** (#32, ADR-0011). One command, `mph mcp install`,
  gives Claude read-only tools for the catalogue, benchmarks, renders,
  ratings and health, so a cloud thread can ask about Dean's library through
  a session on the Mac without being able to change anything.
- **One take per software.** Dean's rule: every benchmark project gets a take
  for each piece of software, built the way that software's users would do
  it, not copied from the other (issue #30).
- **The north star** (#38): benchmarks from the palette of Dean's first
  track (spoken word, Detroit techno, a Jersey garage twist, West African
  drums mixing machines with recordings), starting with a bell pattern on a
  triplet grid and the uneven feel of jembe drumming.
- **Labels.** File and folder names give labels, but genre and artist names
  don't give a role (#42, #45). A names change relabels thousands of sounds
  at the next scan, so each one is checked on the Mac with
  `scripts/kit-diff` before it merges.
- **A pass is a pass** (#44). A take Dean passed never renders again unless
  something it depends on changed, and it keeps the sounds Dean heard.

## 2026-11-13: stars, fresh takes, scratch songs

- **Renoise asked to save** after renders; it doesn't any more (#46,
  REQ-REN-08).
- **Stars replace verdicts** (#47, ADR-0012). Dean rates each take 0 to 5
  stars (3 or more is a pass) and marks it resolved or unresolved. Resolved
  means done, or not worth more work; unresolved is the agents' to-do list,
  read through the `feedback` tool. Dean adds ideas for projects,
  benchmarks and takes on the same page. Of 46 takes rated that day, 45
  were resolved.
- **Fresh takes** (#53, #54). Dean asked for a fresh take of every
  benchmark, with sounds picked using the newest tools. An agent picked them
  through the query channel and pinned each by its hash, with the reason,
  so the render is repeatable. A kick that swells in was timed late, so
  hits are now found by their shape.

## 2026-11-14 to 11-21: Love Train, remix 1

- **The source.** The catalogue learned whole songs and their stems (#56):
  Love Train sits on an exact 120 BPM grid from 0 s, and Demucs on the CPU
  gives the same stems byte for byte. The catalogue also reads what files
  say about themselves: tags, loop tempos and sampler notes, trusted only
  where they fit the file (#60).
- **Version 1** (#58): arranged scores, clips of a recording, and rating a
  track in blocks. It was a re-edit: a new intro, then the source's own
  bars. Every measurement passed and Dean gave every block 0 stars. Dean's
  rule since: a remix keeps only the vocals and a signature sound, and
  builds the rest new, with real sound design.
- **Disk.** Test temp folders and an unfinished render filled the Mac's disk
  (#61); passing tests now delete their folders (#62).
- **Version 2** (#66): the vocals and the train horn woven through new
  Detroit parts, with a mix of sends, automation and a sidechain. Dean:
  "great for now". Its Renoise version builds and renders unattended, after
  fixes for Renoise's "may be busy" dialog and LuaJIT's limit of 65,536
  constants in one function. Merged 2026-11-21.

## 2026-11-21: everything into the repo

Dean asked for the repo to hold everything needed to reach the same state on
another Mac: Dean's projects as examples that can be turned off, placeholder
sounds from free sources, and all the context that had lived only in the
agents' memory and chats. That is this page, the rest of `docs/`, and
`examples/` (spec/components/projects.md).

## 2026-11-21: remix 1 for everyone

The first variant of issue #68: remix 1 with nothing from the song and no
samples, so a fresh clone renders it the same anywhere and every render is
`licence:clear`. Version 2's form, parts and mix stay; a 909 kit, a soul
singer (formant), a machine (vocoder), a group and the train's horn are new
synths, singing wordless lines written as phrases (REQ-TRK-08) with a
syllable per note (REQ-BEN-19). Two things learned on the way, now in the
spec: a legato note can't be timed against its template, because the note
before still sounds over its start (REQ-BEN-01); and the first singing
synths were so quiet that level matching held them at +12 dB, 17 dB under
their target, until they were made louder at the source (REQ-BEN-09). On
the way, measuring a whole track's hi-hat chokes went from 17 minutes to
under a second, so the whole track renders in 5 minutes in a cloud copy.

## 2026-11-22: machine soul

Dean rated the free remix's first block 1 star: the horn's chord was
dissonant and "too video game like", and the voices "lethargic and low
energy". Dean asked to get that block right in both engines first, chose
machine soul for the vocals (a talk box and a vocoder with gospel group
shouts, owning that they are machines), asked for the Renoise take to be
built as a Renoise programmer would, without SuperCollider, and for a way
to fit a synth to a given sound, running on Dean's own Mac. The horn was
rebuilt as an air horn sounds, in the key, and the vocals as machine soul.
On the way, the whole-mix pump check learned to leave out synth vocals as
it left out a remix's recorded ones (REQ-BEN-12): sung lines ride on top.
And Renoise turned out to clip a float sample above full scale as it loads
it, which had flattened the vocals' accents in the Renoise take: a voice's
hot samples are now lowered to full scale together, and the gain goes back
on the sample's volume (REQ-REN-09).

## 2026-11-22: fitting synths to sounds

For that fit, the matcher (`mph match`, ADR-0014) searches a synth's knobs
by differential evolution: each candidate renders in SuperCollider as the
track would play it, and five classic views of the sound score it against
the reference. Reinforcement learning, a trained network, a differentiable
synth and a local LLM turning knobs were each weighed and set aside, as
none of them is better at one sound and each would choose the sound
itself. Known answers come first: with the real horn, a search found six
hidden knobs to within 0.1% in a minute. The first match fits the free
remix's horn to the song's own, which stays on Dean's Mac; only pinned
knobs reach the score. On 2026-11-29 it came 29% closer than the hand-made
horn, after a known-answer check found 14 of 15 hidden knobs within 5% in
ten minutes on Dean's Mac, and that patch is pinned for Dean to hear.

## 2026-11-29 to 12-05: Surge XT for the Renoise take

Dean took up the Detroit note on 2026-11-29: the free remix's sung voices
went (instrumental is better until synthesised voices convince, #78), and
Surge XT was to be explored freely, each engine on its own terms. The
matcher fitted the 909 kit to the nearest drums in Dean's library and gave
the horn a place in the stereo field, each fit pinned whole (REQ-MAT-07). A
Surge XT lab (`scripts/surge_lab.py`, REQ-REN-14) measured every patch on
Dean's Mac, cast and varied them for each voice of BM-LTFS-01, fitted the
drums and the horn, and played 151 candidates. Dean picked by ear on
2026-12-04: harsh sounds out, and a sound that isn't its drum in when it
sits well. The Renoise take now plays those picks as Surge XT patches named
in the score (REQ-REN-15), with no SuperCollider. Getting it to pass taught
four things, each now in the spec. Surge XT seeds its chance from the
clock, and Dean chose to keep such voices as picked (2026-11-30), so the
checks that hold one render to another leave them out. A patch can sound
away from the keys it's played on: Bass N4 sat two octaves down, and Dean
chose to move its notes up rather than change the patch. A plug-in hears
an accent as velocity, so a voice's level comes from a plain note. And
whatever rings into the moment after the kick hides the pump, in Surge XT
as with samples: the kick's envelope is turned shorter in the score, and
the Renoise take ducks the stab, which rings on where SuperCollider's is
short. With that, BM-LTFS-01 passed in both engines on 2026-12-05: the
first version of the free remix (PR #71).

## 2026-12-12: repeatable by default, and played, not programmed

- **Repeatability gives way to options** (#88, ADR-0016). The free remix's
  Surge XT voices play by chance (Surge seeds its randomness from the
  clock), and Dean found its Bells take "too regular". Dean: repeatability
  is great, "but not at the cost of options". Renders still repeat by
  default. A sound that plays by chance is used when it is the better
  sound, named in the report and left out of the checks that need a
  repeat, and its delivered file is kept when it is pruned, because a Bells
  take Dean liked was pruned within the hour (REQ-RET-08).
- **Played, not programmed** (REQ-BEN-20, BM-DRUM-12). Scores gained ghost,
  maybe, double-tapped and fumbled notes, chances for any voice, and
  nudges, all seeded so a take repeats. Every report says how syncopated
  each part is (REQ-BEN-21), so agents can lean into syncopation as Dean
  asked, aiming for medium rather than the most. Dean merged it (PR #89),
  rendered every benchmark with it the same day and rated them all 5 stars.
- **Two masters** (REQ-MST-06, docs/research/club-mastering.md). Dean
  collected claims about mastering for CDJs and clubs and asked for them to
  be checked and applied. Most held: dance releases measure about -8.3 LUFS,
  DJs' players don't even out loudness, and club files go out lossless, so
  their true peaks may come close to full scale. Two needed correcting: the
  -1 dBTP rule is streaming's, for lossy codecs, and the -9 to -11 LUFS
  short-term figure belongs to a quieter master than -8 integrated. A track
  that's played out now gets a club master (-8 LUFS, -0.3 dBTP) beside its
  streaming master (-14 LUFS, -1 dBTP), and every report gives a master's
  loudest three seconds and loudness range (REQ-MST-07), so the club
  master can be heard against the streaming one before it is squashed.
- **Each part syncopates in its own way** (REQ-BEN-22,
  docs/research/syncopation-by-instrument.md). Dean asked for syncopation in
  every instrument, researched class by class, as method for the repo. The
  studies agree that low sounds carry the timing and that moderate,
  idiomatic syncopation grooves best, so the kick holds the pulse and turns
  only at a phrase's end, the bass answers it off the strong beats and
  pushes chord changes early, hats and shakers leave steps open, pads push
  their changes and a lead anticipates. The free remix of Love Train was the
  first to get it: every part now syncopates, the drums together from 22.5
  to 30.0 a bar.
- **Played by default, mastered for the club** (REQ-BEN-22, REQ-MST-06).
  Dean preferred the free remix's played block to its as-written one, and
  asked for later tracks to be syncopated by default and mastered to stay
  true to their dynamic range and quality when a competent DJ plays them
  out on gear such as the CDJ-2000 and the Xone:92 MK2, with streaming
  second. By the makers' figures, the CDJ-2000 plays 48 kHz / 24-bit AIFF
  as it comes, and the Xone:92 is analogue, with 22 dB of headroom, and its
  guide has the DJ set each channel by its average, as streaming services
  level tracks. So a track's main master is now its club master, at -8 LUFS
  and no louder, opening up to -9 rather than squashing its drops, and a
  streaming master is made only for a track that goes to streaming. The
  free remix keeps both masters, and its as-written take as a reference.
  Pushed for -8, its club master's Maximizer saturated near -9.9 LUFS, its
  true peaks 1.6 to 2.3 dB over its ceiling, so the master stays at the
  boost where it saturated, about -11 LUFS, until a compressor before the
  Maximizer (issue #91). Dean chose that over a compressor first and -9.
  Its null test failed at -60 dBFS where the
  streaming master's passed at -130 with the same parts, since a limiter
  working hard magnifies the tiny differences between two renders, so the
  null test now renders its pair before the Maximizer (REQ-AUD-05).

## 2026-12-13: the club master by default, and a track from a fresh clone

Dean heard both whole-track masters of the free remix and loved it: the
club master "sounds far superior to the Streaming one", so it is the free
remix's own master and the default going forward (REQ-MST-06), with the
streaming master a take beside it. Before merging, Dean asked for the
shortest way from a clone to a freshly rendered track in a folder of the
user's, with Renoise optional, since not everyone has its licence. A clone
with no config already rendered the free remix in SuperCollider, in under
4 minutes in a cloud copy, but unmastered: 6.8 LU quieter than the club
master. So mph masters a SuperCollider take with a limiter of its own, to
the score's loudness (REQ-MST-08), the doctor warns rather than fails
without Renoise, `mph bench export` and the listening page's "Save a copy"
copy a take to a folder of the user's (REQ-FBK-09), and the README shrank
to six commands (REQ-PRJ-07). On Dean's Mac those commands, run as written
from a clone with an empty home folder, gave the mastered file in Documents
in about 3 minutes, Python's packages included. What the free remix taught
is in [lessons-free-remix.md](lessons-free-remix.md); other free engines
are issue #92.

Later that day Dean asked for more from an export: by default, a bundle of
the take with its project, stems and the samples it played, so that whoever
has it can open the take in the software that made it and change it there.
A take saved from the page or `mph bench export` is now that bundle
(REQ-FBK-09), and a SuperCollider render writes the take as SuperCollider
code (REQ-BEN-23): its score as sclang, a bundle of OSC messages a line, and
a file that renders it with scsynth as mph does. Run with the real
SuperCollider, that code gave a mixed take's master sample for sample. Two
things needed care: sclang truncates a time to its OSC time tag where mph
rounds it, and mph's own `synthdefs.scd` couldn't change, since its text
names the compiled synths' folder and so every SuperCollider take's score
hash. Dean also asked that someone could go from one prompt to their agent,
such as "Install <fork> and use default settings to create a forest
psytrance track", to a track of their own; the `new-track` skill is that
route (REQ-PRJ-08), with Dean's example projects off until they're wanted.

## 2026-12-18: Booth, slice 1

Dean asked on 2026-12-05 for the site to be much easier to find one's way
round, built with a sturdy architecture and standard UI practice, its user
experience in the spec and end-to-end tests that match it. Its spec and
ADR-0015 came first (PR #84), and Dean named the app Booth. The first slice
of the build, `mph app`, has the frame (header, navigation, search,
breadcrumbs and a player bar that keeps playing between views) and the
Projects, Project and Benchmark views, where takes are heard side by side
and rated. Every view has an address an agent can link to, and nothing a
page shows is worked out in the browser: what a rating means and the level
a take plays at come from mph's own Python (`mph.bench.ratings`,
`mph.bench.listening`). `mph app --demo` serves a made-up library, which
the tests, the Components view and the pictures for the docs use, so they
never show Dean's own files or ratings. Each journey in the spec has an
end-to-end test in a real browser, axe-core checks every view against WCAG
2.2 AA in light and dark at desktop and phone widths, and the spec gate
asks an end-to-end test of each journey once the spec is built.

Dean's first try, on 2026-12-19, found four things, fixed before the
merge. "Keep the playhead" kept the moment only while a take played, though
comparing one spot means pausing on it and switching takes, as the old page
allowed. A take's parts always started from the top, though they share its
timeline; now they keep the moment too, so one part can be followed from
take to take. `mph app`, run again right after Ctrl-C, sometimes found its
port still held by the old app's closing connections. And BM-LTFS-05's
"sound" buttons did nothing: a Surge XT voice's hash names its patch, not a
sound in the catalogue (the old page has the same fault). Booth now plays
the sound the render made for a synth or plug-in voice, and a sound or part
that isn't on disk has its button off, with the command that makes it
again, which for a rendered take must force the render: Booth's note for a
pruned take, and `mph bench export`'s, named a plain render, which skips a
take that hasn't changed.

## 2026-12-21: tutorials for each level

Before #79's third slice, Dean asked for step-by-step tutorials: a suite
for each level, broken into grades, covering what a person does with mph
and linking to the repo for depth rather than repeating it. They are in
[tutorials/](tutorials/README.md): level 1 (you and mph) in ten grades,
from a first track to changing mph; level 2 (local models) in three, thin
because most of it is still to be built; and level 3 (with Claude) in six.
Their main steps were tried in a fresh copy on Linux first: the first
track, the whole free remix, a block changed and rendered again, a score of
one's own, briefs and parts, the catalogue, Booth's demo library and the
read-only tools. A test now reads every Markdown file in the repo and fails
on a link that leads nowhere or an `mph` command that doesn't parse
(REQ-ENG-11), so the tutorials can't quietly go stale.

## 2026-12-22: a track from a brief

#79's third slice is `mph assemble`: a brief of a few lines and the parts
from Dean's passed takes become a whole project, with no AI model. The
first was Detroit Jersey groove, drums and a rolling bass that blended
Detroit techno with a splash of Jersey garage. It passed every check, and
Dean heard the free remix in it: "too similar", so "use parts completely
differently for a new example". Its bass line and sound, its mix and four of
its other six patterns were indeed the remix's, and mph's parts held no other
bass line to choose. So a bass line now plays in a rhythm of its own, the
notes of one part where a drum from another would play, and mph says which
take a track is closest to and warns when it is mostly that one (REQ-ASM-12).
[Acid clave](../examples/projects/acid-clave/README.md) took its place: an
electro beat, Afro house hand percussion and a 303 that plays in the clave's
rhythm, with nothing from the remix. Its 32-bar block is the one Dean rates
to say whether the slice is right (REQ-ASM-08).

Trial tracks from a dozen briefs and seeds, rendered in SuperCollider in a
cloud copy, set most of the rules in
[briefs.md](../spec/components/briefs.md): parts that were played together
move key together, a track keeps to one grid, hats and shakers written
straight borrow a feel Dean has passed, the production duck is the default,
and a master stops where the limiter would only squash it. They also found
three faults nobody had noticed. SuperCollider cut the working file of an
8-minute track short at 4 GB and said nothing, so such a render now stops
before it starts (REQ-TRK-06). A master made at 96 kHz read 0.4 LU louder
than the file it became, for hiss nobody hears, so loudness is measured on
what is delivered (REQ-MST-05). And for that same hiss mph's own hats play
about 4 dB under their level in a take at 96 kHz. An assembled track
renders at 48 kHz, as the remixes do, where they don't (REQ-ASM-01);
whether the benchmarks Dean has rated change too is Dean's call (issue
#103). Acid clave's trials found two more. A conga that borrowed double taps
struck again while it still rang, so a drum that rings borrows none
(REQ-ASM-10); and the check on levels compared a short 303 note with the ring
of a long one, and read it as half as loud (REQ-BEN-01).

Dean heard Acid clave's block the same evening: "It's great", but it should
have vocals and "a voice/instrument from freesounds", show off everything mph
does, and "get more twisty with the effects and acid knobs". mph couldn't do
most of that yet: a synth's settings were fixed for a whole track, its two
effects stood still, and a recording played only as a drum, a break or bars
of a song. Now a score turns any knob of a synth (REQ-BEN-24) and plays a
tune on one recorded note (REQ-BEN-25); the mix has a phaser and a drive, and
effects that move (REQ-MIX-06); a line throws single words into the echo
(REQ-MIX-07); and a brief says which knob turns when, section by section
(REQ-ASM-13). A sound says where it came from, so `mph projects fill` fetches
the very recordings Dean heard. The second Acid clave plays all of it, and
[its README](../examples/projects/acid-clave/README.md) says in which bars.

Two things worth keeping came out of it. Seven drum breaks tagged CC0 on
Freesound were the Amen and the Apache, cut from commercial records: a
licence tag is a claim, so a break now comes from someone who says they
played it. And tests with the real SuperCollider found what the fake one
couldn't: the echo of a thrown hit lost its attack, since a strip takes 5 ms
to open a send, so a throw now opens that much early.

## 2026-12-23: warmth, a story, and a finished file

Dean on the second Acid clave: "The core is there and approved". The rest was a
list. "In general the tracks sound cold, one dimensional and empty even though the
beat is good"; the voice that looped and climbed before a drop was "cheesey", with
"less EDM vibes and more timeless rave classic" wanted; no robot choir, "rather focus
on real samples, tell a story and extend the somg to at least 5 minutes"; and the open
mastering and delivery issues (#10, #91, #94, #105) solved in the same pull request.
Soon after: "except for final delivery don't render stems/parts because they are so
time consuming."

**What cold was.** Measured beside both remixes, which Dean loves, and a record Dean
plays, Acid clave fell 23 dB between its hits where they fall 15 to 17, in every
octave, and had the narrowest mids: it had drums and a 303, and nothing held. Its low
end was as light as the remixes' Renoise masters, so that wasn't it
([research/warmth-and-depth.md](research/warmth-and-depth.md), with what the makers of
"Chime", "Pacific State" and others say they did). So part of the answer is in the parts:
a brief's track says when its fullest section has no floor, nothing held or nothing on
top (REQ-ASM-14). The rest is in the mix and the master: a chorus and a strip's width
(REQ-MIX-08), a duck that makes room without a pump (REQ-BEN-12), a low end summed to
mono, and warmth, glue and a clipper that take a little each before the limiter
(REQ-MST-09, REQ-MST-10). Every render's report now says in a word what its master is
short of, against lines that go round the masters Dean loves (REQ-MST-11).

**The third Acid clave** is one night in 5:30, from rain on a street to a blackbird.
Strings, an upright bass, a soprano sax, an electric piano, congas and somebody's hummed
lullaby come from Freesound, a woman asks whether you remember your dreams, and the 303
wakes, flies and falls asleep. The robot, the choir, the climbing word and the snare roll
are out of the parts too.

**A finished track is one command.** `mph deliver` renders a mastered take once in full,
stops if a check fails, writes what the track is into its AIFF for a DJ's player, and
saves its bundle (REQ-MST-02, REQ-MST-03, REQ-MST-12). Every other render is a trial, the
master alone (REQ-BEN-26). BM-MST-01, two minutes made to be mastered, tries it all in
both engines, and paid for itself at once: a hard-limited kick left mph's limiter with
the middle of its wave off zero, 2 dB from the limit, and Renoise's Maximizer with it
8 dB past, which no track had shown. mph centres both now. A second meter found the last
fault: Acid clave's hats were as loud over 20 kHz as under it, and that made its finished
file read 0.6 dB higher on ffmpeg's true-peak meter than on mph's. What nobody hears is
taken off before the limiter now (REQ-MST-08).

**Two ways out of Renoise measure the same** (BM-MST-03, Dean's Mac): one song through
mph from 96 kHz float, and straight to 48 kHz / 24-bit by Renoise, came to the same
loudness and the same tone up to 11 kHz. Tracks keep leaving through mph, which needs
the unrounded master for its mono low end, so ADR-0003 is accepted after six weeks as a
bet. That day's curves also showed that the ceiling of Renoise's Maximizer only turns
the finished master down, which mph had been counting as limiting (REQ-MST-01). A
compressor before it (#91) spares the free remix's Maximizer a dB of work at the same
loudness, and buys no more loudness: its `club-glued` take waits for Dean's ear.

**A long track of many voices renders in full.** Acid clave's 38 voices over 5:30 need
5.6 GB in one pass, more than a WAV holds, and that first full render also caught two
hits sharing one source of noise. A pass is an RF64 now, its parts are measured one at a
time, and every hit has a random generator of its own (REQ-TRK-06, REQ-AUD-05).

## 2026-12-23: a release, and a cover of its own

Dean on the third Acid clave: "I am happy with this". Before its stars came one more
thing, to "build ... into Booth app as part of a finalization workflow": a form, open at any
point, that asks for what a DJ's player shows and for the artwork, and gives back one zip,
with a text for the track's Bandcamp page (#94, REQ-UX-18, spec/components/release.md).
"No need for the 'How', just the 'What'", and "Less is more, I don't want placeholders when
the info is not applicable."

**A cover comes from the arrangement.** Dean's [Setart](https://github.com/dnk8n/setart)
makes covers out of code, one album at a time. It now reads a track as facts, who plays in
which bars, its key and its tempo, and draws from those: a sheet of paper for each family of
sounds, as high as the family is busy, round a disc with the rhythm that leads. mph sends it
no colours, and no model draws anything (ADR-0018). A cover that was used goes back to
Setart as a pull request, as Dean asked, from the user's own GitHub login.

**What mph renders is a first step.** "I don't plan to release exactly what you output... it
becomes the first step in the process (the whole point of mph is that I can continue to
configure without AI in the loop)." So a release also takes the file somebody finished by
hand, with the song it came from (REQ-REL-10), and a text they changed stays as they left it.

**The text is plain.** Bandcamp shows a description as it is typed and makes links of the
addresses in it, so there is no bold and no named link in it, and it still reads as
Markdown. Every recording is credited from the catalogue, and a link into the repo is given
only when GitHub has that very commit (REQ-REL-04).

**One way to release.** Booth's form runs `mph cover` and `mph deliver` beside the page, as a
terminal would, so the app itself still has no network code and calls no model (REQ-APP-26).
Building it showed that "Discard changes" had been on every rating form since slice 1 with
nothing to discard: its `hidden` lost to the button's own style, and no test had looked for
what shouldn't be there.

**Booth is tested in the browsers people have.** Dean tried the form in Firefox, pressed
"Choose", and "it went to a blank or another page". Booth's pages keep their address to
themselves, so Firefox says `Origin: null` with every change, and Booth took that for
another site: no button in it had ever worked there, a rating's neither. Every browser test
had run in Chrome. They run in Chrome, Firefox and Safari's engine now (REQ-APP-17,
REQ-APP-23).

## 2026-12-25: finish what was started, and tests side by side

On 2026-12-23 Dean asked to finish what had already been started, easiest first, before
anything new, and approved the order on 2026-12-25 (the [roadmap](roadmap.md)). Finalize
(#106) merged that morning. The small fixes came next, in one pull request:

**A note stays until Dean rates again.** When Claude changed a take's score, its new render
had no rating of its own, so Dean's unresolved note dropped out of the agents' list, the
very list it was written for (#76). An unresolved rating now stands for the take's next
render until Dean rates it, which shows as rendered again since it was rated (REQ-FBK-06).
A resolved one stays with its render, and no part is made from a rating that Dean gave an
earlier render (REQ-PRT-03).

**A project's copy is whole.** `mph projects copy` left the free remix's match files behind
in their subfolder (#102, REQ-PRJ-04).

**A retired item keeps its ID.** Issue 8 closed without REQ-FBK-03, unresolved ratings made
into issues, since agents read them through the `feedback` tool. Striking it through showed
that the spec gate read a struck-through heading as no item at all (REQ-PRC-01). Its other
half, REQ-FBK-04, the advisory reviewer, stays: Dean wants it much later.

**Tests side by side.** One after the other, the 2,449 tests took CI's main check close to
its limit of 10 minutes, and on 2026-12-23 into it (#109). They run on every core now
(REQ-ENG-12). In a cloud copy with four cores the suite took 13:29 one test at a time, and
6:30 side by side until each worker's numpy was kept to one thread; then 4:25. CI's check,
8:24 on main that morning, took 3:14, 4:19 and 2:40 in three runs, every test passing with
the same coverage; the second run's tests took 3:34 and the same code's next run 2:00, so
the machines still differ that much. Its limit went from 10 minutes to 8. The ten
slowest tests rendered no more audio than they needed. What they repeated was the waste:
one worked out an 8-minute track's notes again for each voice (40 s for four blocks, now
2 s), the demo library made every drum hit again for each take (its big library took 14 s,
now 4 s), and the fake Surge XT played all three of its oscillators for every note. A match
test's second run, which checks the files a run leaves and not its fit, searches 24
patches instead of 360.

## 2026-12-25: a release holds only what may be passed on

Dean looked at Finalize on 2026-12-23 and answered with a list before merging it. The first
three things on it are built. A project that somebody changed by hand, coming back as a new
version of itself (#108), and a notice in the Inbox when long work is ready (#112) come later.

**Recordings stay home** (#110). "External sounds and stems from external sounds (freesound
and private samples) are always private and never for sending to anyone." The first release of
Acid clave had all of them inside. A release is sorted voice by voice now: what mph
synthesised goes in, and a recording stays, its stem and a Renoise song that holds it too,
whatever its licence says. Dean asked for "a manifest (maybe M3U8 playlist format using all
useful features) of their final location (alongside, not inside, the zip)", so a playlist lies
beside it that a player opens (REQ-REL-11, REQ-REL-12). A stem goes when a newer render is
done, so a release keeps a second name for each file it lists, which takes no room until then
(REQ-RET-09).

**Stems wait to be asked for** (#107). A delivery is the render Dean has just heard, with none
in between. Stems are a box in the form, or "Render stems" where a take's parts are listed,
which runs beside the page like any long work (REQ-MST-02, REQ-UX-03). In a cloud copy Acid
clave's zip took 20 seconds that way, and is 0.2 GB. With every stem and every recording in it,
it had been 1.2 GB, after a render of ten minutes.

**An edit can be the user's own** (#111). "It is up to the user to be honest": a sound edited in
mph can be marked as the user's to share, once they agree that the judgement is theirs. The
mark holds for that one sound, can be taken back, and is never made by an agent (REQ-CAT-13).
Trying it with sounds that can't be marked showed that a trim that cuts nothing off gave the
same file back, so the sound was recorded as made from itself, and its lineage had no end. Such
an edit is refused now (REQ-CAT-06).

**What else told too much.** A last look at what a release holds found two older things. A
project that is a git repository of its own went along with its whole history, name and address
of its maker included, and a square photo for a cover kept the place where it was taken. Neither
goes out now (REQ-FBK-09, REQ-REL-06). The songs on Dean's Mac showed a third on 2026-12-30:
Renoise writes into a song which folder each of its samples came from, and shows that to
nobody. The song in a release keeps the files' names alone (REQ-REL-11).

## 2026-12-25: Booth, slice 2: the sounds

Booth's second slice brings in the sample library. Sounds searches the
catalogue by words and filters with the search that `mph catalogue search`
and the agents use, and the address keeps the search; a filter it can't
read is named beside its field, and nothing is searched. Each sound plays,
says why it was found, and has a + that adds it to the selection beside
the list, which plays its sounds one after another, or together from one
start, each at its own level, and stays through a reload. A sound's page
is the `sound` answer laid out: its files, its labels and where each came
from, its analysis, what the file says about itself, its licence and the
takes that played it, with how mph made it, step by step, each step with
its own play button. Made by mph lists what mph cut or parted into stems,
and says how to make again one whose cache was emptied.

It fixed #63, which had been closed with its bug still there: the old
page's made list wrote every setting as a number, so a song's stems, whose
model and part are words, broke it. One function now writes a recipe
wherever one is shown, and a test looks at each of those places. The demo
library gained a sound of every kind these views show, so the tests and
the pictures never need Dean's own.

It took in what Dean's feedback on Finalize had brought meanwhile (above).
A sound's page says what its licence allows as a release goes by it, so a
sample pack's sound is fine in a track, though not by itself. A sound that
was edited in mph can be marked there as the user's to share. A trim has
the licence of the file it was cut from, on its page and in a render's
report, where it had been "unknown" (REQ-TRK-05).

## 2026-12-25: Booth's north star, a pre-DAW

The same day Dean gave Booth a north star, for later: a "pre-DAW" with music's structure
and theory built in, which takes a person from zero to their own DAW, with a starter kit
out of the box or a longer guided journey, and hands over a project to carry on with.
Success is when mph is no longer needed, and nothing built is thrown away
([spec/vision.md](../spec/vision.md#north-star-booth-as-a-pre-daw)). The research behind
it ([research/pre-daw-learning-platform.md](research/pre-daw-learning-platform.md)) found
that mph already holds most of a learning platform: a benchmark is a listening lesson, a
part a named example, `mph assemble --explain` a worked example and a knob one thing to
change and hear. It proposes a second dial beside the levels, for how much the learner
decides, skill by skill, from Watch to Done.

Dean answered its questions later that day. It is for people like Dean first, with little
music background and a passion for music, who learn by seeing. Tapping, humming and a
Groove Pizza-like circle are the ways in Dean imagined, each matched to well-established
structure and theory for context; drum machines and MIDI controllers come later, a small
piece at a time. Renoise and SuperCollider come first, then SunVox (#68, #92), and it
stays on macOS with Apple silicon, the architecture discussed if the web app limits it.
Building it waits its turn (#114).

## 2026-12-25: shorter command output for agents

Before #49, Dean asked whether rtk, a popular tool that shortens what shell commands print
before a coding agent reads it, suits the way agents work here, what else does the same,
and for a trial (#119). Its source showed a hook that rewrites an agent's Bash commands,
two local stores and telemetry that a build from source can't send. On this repo's own
commands it shortened test runs, lint, pre-commit and `git status` by 67%, and gave a
failing run of the whole suite in a ninth of the characters with every failure's reason,
where the excerpt Claude Code keeps of the raw output had none. On diffs, commit messages
and listings it cut what an agent may need, and on reading files it saved nothing. So a
hook hands rtk only what it shortens well, wherever rtk is installed (REQ-PRC-09), and
measuring it on real threads comes next
([research/agent-output-tools.md](research/agent-output-tools.md)). On 2026-12-26 Dean
chose to try it in cloud threads first: a cloud environment for this repo,
music-production-harness, has rtk and the audio tools ready when a thread starts, and
Dean's Mac follows once the numbers show it helps.

## 2026-12-25: Booth, slice 3: the Inbox

Booth now opens on an Inbox of what needs Dean: the takes waiting for an ear,
rendered again since they were rated first, then the long work that runs or
has ended, how many ideas are open and how many problems the doctor found,
and the takes an agent works on. Dean asked for it with Finalize (#112): "the
form should be instant and a job happens in the background with notification
in inbox when ready". So everything that takes long waits in one line, one
job at a time, since a release and a render at once would both slow down; the
header of every view says what runs; and what ended stays in the Inbox, and
in `data_dir/booth/ended.jsonl` through a restart, until Dean opens it or
takes it off. A failed job says why and can be tried again with the same
commands.

A take whose audio was pruned, or that was never made, renders from its own
page, as `mph bench render` with its id and variant, the command its page
shows for the terminal, so only its master is made (REQ-BEN-26). Play on a
pruned take renders it first and plays it when it is ready, so keeping only
fresh renders (ADR-0010) never sends Dean to the terminal (REQ-RET-06).
Ideas are added where they would go, kept while they are typed, and dropped
with Undo; an Ideas view lists them all, and the search box finds them, so
the old page is no longer needed for ideas. Health shows what `mph doctor`
says, each problem with its fix to copy. The doctor starts each tool to see
that it works, which takes seconds, so it checks beside the app from when it
starts, and the page opens at once (REQ-APP-15).

Found on the way: once the header asked about long work by itself, a page
said "Booth isn't answering" again each time a refused question followed
one that was answered, so the test now refuses all that the page asks, as a
stopped Booth would. Buttons such as Take off now begin their names with the
words they show (WCAG 2.5.3). A drop that couldn't be done answered as if it
had been, and Try again on an old failure would have rendered a take that
had already been rendered again. A take that rendered but failed a check was
called not rendered, because `mph bench render` ends with the same code for
both, so the take's own files say now whether it is there: when its render
ends, and when its turn comes, since one rendered in the terminal meanwhile
needs no other.

A take's stems, rendered from its page since #107, wait in the same line, so
a take has one render in it at most: with its stems when they are asked for.
A render of its master that was asked for before its stems would have come
after them and taken them away, so it leaves the line (REQ-APP-20).

## 2026-12-26: a break chopped the jungle way, and oldskool tech house

Dean's ideas 15 and 16 (2026-11-13, #49) were built once the rtk trial was up for review.
A jungle take had to do more than put a break's eight slices in another order, so a break
can now be chopped on sixteenths, each slice pitched up or down, played backwards or
rolled, as jungle producers did on their samplers
([research/jungle-and-oldskool-tech-house.md](research/jungle-and-oldskool-tech-house.md)).
SuperCollider plays a slice faster or slower, or backwards from its end; Renoise, whose
slices are keys and can't each be pitched, plays a copy of the sliced break for each pitch,
and the first bar written backwards for a reversed slice (REQ-REN-16). A declared take can
now have its own tempo and mix, and start from another's changes, so BM-DRUM-09's jungle
takes chop the same Think break at 165 BPM, with a dub echo on the snare that ends every
fourth bar, in Renoise and in SuperCollider (REQ-BEN-07). The new measurement compares
each pitched or reversed slice with the recording's slice, changed the same way by mph,
below 4 kHz: real SuperCollider scored 0.997 or more, on a made-up break and on a live
kit, and a slice a quarter of a semitone out of tune about 0.85 on the first and under 0.4
on the second, so the limit is 0.9. BM-DRUM-11, the Tech house roller, takes the number
kept for it: hats swung hard and accented on the offbeats, a skippy snare before beat 3,
and a conga playing the rumba clave over two bars. Every score that chops nothing keeps its
hash, so a take Dean resolved stays as it is; any other renders once more, as the code that
renders it changed.

Dean asked to hear them before the Mac could render them, so both were rendered in the
cloud and shared as MP3s: the roller on mph's own drums, and the jungle take on Acid
clave's live kit, sped up. That was the chop's first real recording, and it showed two
things a made-up break hadn't. mph cut five of the bar's eight slices 12 to 26 ms into their
hits, so a snare lost its crack and the slice before it ended on it; a chop now cuts where
each hit starts, and the takes Dean rated keep their cuts (REQ-BEN-27). And the echo could
hardly be heard under the break it rings into, so it was turned up.

## 2026-12-26: not a beat, a record

Dean heard both on the road: "I think we need to step up the research effort to produce
viable results. These don't cut it. Look into rave history from late 80s and early 90s for
their techniques. Combine with sub base and other sounds that combine. Don't optimize for
a phone, keep to the club. Do a mastered sample so I can hear it in its fullness." mph's own
measurements had called one loop thin and empty and the other narrow and empty (REQ-MST-11),
and nobody had read them before sharing.

So the research went back to the people who made the records, in their own words: LFO,
Unique 3, 4hero, 2 Bad Mice, The Prodigy, Rob Playford and others
([research/rave-production.md](research/rave-production.md)). A bare break was never the
record. The sub came first, the break was cut to pads and played like an instrument, and
over them went one chord, one voice and one sound nobody knew. The two ideas were made again
that way, as whole tracks: [Rave roots](../examples/projects/rave-roots/README.md) holds
**All night long**, jungle techno at 160 BPM, and **It's a beat**, bleep and bass on tech
house drums at 127.

What mph gained: a break cut to pads from anywhere in its recording, softer hits and a
tuning of its own (REQ-BEN-27); a sub, a reese, a rave stab, a hoover and a siren
(REQ-BEN-28); and a recording of a whole chord that says which notes it holds, so that a
copy of mph without the recording plays the same harmony (REQ-BEN-25). Both were rendered
and mastered in the cloud from Freesound's public previews, and shared as FLAC and MP3.

The first files Dean got had no crash cymbal. mph took the crash for a whistle, because a
preview holds nothing near the top of what was measured, then found the same recording by
searching and played the drum fill at its beginning instead. The render's list of sounds
said so, but only its checks had been read. Both causes were fixed the same day (REQ-BEN-05,
REQ-BEN-16), and both tracks were sent again.

Four days later they were rendered on Dean's Mac from the original recordings, and that
showed what no test and no cloud render had. Two voices of "All night long" were called
`piano_m` and `piano_M`, which a Mac's disk keeps as one file, so it couldn't render there
(REQ-BEN-04). The crash was taken for a whistle again, this time in its original
(REQ-BEN-05). The crowd's original is an MP3, which SuperCollider can't play, so a synth
played instead (REQ-PRJ-05). And the first analysis on that new install crashed, as did
every one after it, because two processes had compiled the same function at once
(REQ-CAT-04).

The two patterns got their due the same day. The jungle takes chopped the real Think break,
in Renoise too, with every slice what a sampler would have made of it; and the tech house
roller got a take on Dean's own sounds, picked by measuring 361 one-shots, since the first
ones a search finds were poor (#52).

## 2026-12-26: a form and a cast for every style

Dean gave Acid clave 5 stars and asked for more parts for briefs (#79). Until then a brief
of two lines, in any style, became a cousin of the free remix: mph knew one form, three bass
lines, and mixes that stood still in any track but their own. Before anything was written, a
trial put the 5 stars in a copy of the catalogue, and two things broke that nobody had
asked about. The rating's own parts wouldn't load, 22 of 35, and Acid clave, assembled again,
would have been another track: new parts change what a seed draws. So a track now keeps the
parts it has (REQ-ASM-16), and one that Dean rates gives its form, its mix and its lines back
as parts for others (REQ-PRT-05).

**A cast for each style.** From bar-by-bar studies of records people still play
([research/forms-and-lines.md](research/forms-and-lines.md)), each of the twelve styles mph
knows got a form, a mix that moves over it, two or more bass lines, something held, chords or
a thumb piano in most, and every drum its form names: 160 parts, all with synths alone
(REQ-PRT-06). A mix moves with a form it didn't come with now, each section as the one most
like it (REQ-ASM-15), which was the last thing a track written by hand could do and one from
a brief couldn't. So the `new-track` skill writes every track as a brief, and an agent makes
only the parts a new genre lacks (REQ-BRF-06).

**Parts that had never met.** With one line a style, every line had been heard beside the
others. With several, mph has to listen for itself: it counts a line down when it rubs against
those a track has (REQ-ASM-18), and a form or a mix that the parts can't fill (REQ-ASM-17).
Blends were the harder test. Of 396 tracks of two styles, 32 had a line that clashed, hats too
thin for the room, or triplets over straight drums; and one in four took its form, and with it
who plays, from a third style that nobody had named. Now none of the first do, and only close
neighbours lend a form (REQ-ASM-03, REQ-ASM-10). Tests hold all 66 pairs to it.

**What the renders found.** Every style's whole track and hundreds of blocks were rendered and
measured before anyone heard them. With the kick gone, the club master lifted the breakdowns to
within half a decibel of the drops, so a line's floor now leaves with the kick, and they fall
2 to 5 dB, as they do in the track Dean loves. mph's own hats, made for drum patterns of their
own, came out 4 dB too loud in every other mix (REQ-ASM-09). And Dean's pump, 24 dB deep, was
too weak to hear in 6 Detroit tracks of 16: it ducked only what it had ducked in the remix, so
it takes along new lines, and what keeps time over the hats (REQ-ASM-11).

**Passing isn't sounding good.** With every check passed, the report called tribal techno
and a blend "empty", by the measure made when Dean heard Acid clave as cold (REQ-MST-11). The
blend had five voices of twelve that its mix knew nothing of, dry and in the middle, so a role
without a strip now borrows one from another mix (REQ-ASM-11). And the forms held their hats
and rides back too long: beside the free remix, whose ride comes in at bar 9, there was silence
between the hits. They come in earlier now, and ring longer. Afro house and the West African
circle, the driest two, got the air of a place, as Acid clave has its rain.

**Acid clave gives its parts back.** On 2026-12-30 its 5 stars went into Dean's catalogue, and
its form, its mix and the 303 line made for it came out as parts, while the 71 parts it plays
gained the take. A cloud copy, given the same take and stars, wrote the same files byte for
byte. With them in, many a seed draws another track than it did the week before, which is what
a rating is for; a track that is already assembled keeps its parts (REQ-ASM-16).

## 2026-12-30: one table for a release

Dean tried Finalize again, in the demo, before merging what the first answer had led to (PR
#115), and nothing came out of it. No Finder window opened, and the bundle "was no where to be
found despite saying it was done". The demo stood in for the Mac's windows, and read a typed
`~` as its own home folder, which goes when the demo stops. It opens the Mac's own windows now,
and saves where a person says. Only the tests have somebody made up who chooses (REQ-APP-25).

**What comes out of the demo has to be real too.** With its files in Dean's hands, two that had
only stood in for something showed: "The incorrect cover art makes it into the track metadata,
although it is correct as .jpg file. And when I try open the renoise project it crashes
Renoise." The tag had another made-up picture, and the song was an empty one. The person's own
ffmpeg makes the tag's picture now, and a take of the demo has a small real song, with its
sounds and notes in it (REQ-APP-25). In Dean's Renoise the first of these crashed as well, for
want of a mixer in its tracks, so `scripts/renoise-check` opens one from now on.

**One table in place of three parts.** A box for the stems, a part for what stays on the
computer and the marks for sounds to share each said some of what a zip leaves out. "A single
tabular format for what is included / excluded in the zip is a less confusing to the user."
So everything that a release can hold is a row, in the bundle or excluded, and `mph deliver`
works by the same list (REQ-REL-11).

**The user has the last word.** "They can override and include anything but each time need to
confirm that they are allowed to. Track this event in the DB." mph still leaves out every
recording by itself. Its user can put one in, and says for that release that they may pass it
on. The word is given for what was shown, by the recordings' hashes, so it can't be taken for
others after a new render, and each one stays on record with its wording and its time
(REQ-REL-13).

**What was left out is a table too,** with where each thing is, a button to copy each cell and
one to show each place in the Finder. The playlist, which used to come with every zip, is a
download for those who want it (REQ-REL-12).

## 2027-01-01: two styles out of two tracks

Dean gave both tracks of Rave roots 5 stars, "Amazing!", and had asked for more parts for
briefs (#79). Taken apart as they stood, the two gave 145 parts, and most were one hit of a
break or one word of a song: in a sampler's track every pad is a voice. So a score can now
say which role each of its voices plays (REQ-PRT-03), and 99 came out instead, under names
that other tracks know: a kick of two layers, one hook, one pair of hands on a conga.

**Lines that only make sense together.** A bleep that copies its own bassline is a second
tune over anybody else's, so a pattern can follow a role, and plays whatever line that role
has in its track (REQ-ASM-19). A piano, a cello and two violins share one row of chords over
a bass of their own, and drawn one by one they came out of three songs, so now they come
together, as the five strokes of the conga do (REQ-ASM-18). And one recording of a singer
holds four lines, so a sound can say where a note on it ends (REQ-BEN-25).

**A track of its own.** With one 5-star take in each style, a brief made that take again: 14
to 19 of 25 patterns were its own in jungle, 22 of 23 in tech house. So 93 parts were written
beside them, from the same research: breaks, basslines, rows of chords, a form of five
minutes each, and a synth for every recording. And a take that has given a track half its
patterns gives way to others (REQ-ASM-12). One track in 16 is still told that it sounds like
one of the two. Of 336 tracks in the other twelve styles and their blends, 323 came out note
for note as before (until the drums below), and 4 that had been too close to Acid clave no
longer are.

**What their first renders said.** A track of each style was made from a brief of a few
lines and rendered with every voice alone, and each role was held beside the same one in
Dean's two (`scripts/take_compare.py`, REQ-MIX-05). That showed what reading the parts had
not. One layer of a chord was 8 dB quieter than the three it came from, and the one bass of
a track as loud in the breakdown as in the last chorus (REQ-PRT-03). The long notes of the
breakdown were played by the bass made for short ones (REQ-ASM-18). The bassline started
together with the sub drop, on the same pitch, which Dean's tracks leave to fall alone
(REQ-ASM-20). A line with an accent on every note was up to 6 dB louder than Dean's, which
has none. And one check failed on a track that was right: a soft touch of the conga, struck
while the last stroke still rang, was measured with that ring in it (REQ-BEN-01).

**A phrase, not a bar.** The same evening Dean rated eighteen takes in Booth. The jungle
takes of BM-DRUM-09 got 5 stars and the Tech house roller 3, so both gave their parts, 18
of them new. Dean's own version of the Jersey garage shuffle, one bar from start to end
with the most swing mph has, got 2: "Not enough swing or groove or syncopation, which is
what makes the Jersey Shuffle interesting. Don't repeat the same bar over and over for a
phrase, make some variation". Held against that, the drums of briefs failed in five styles
of fourteen. In a Detroit track 23 phrases of 30 were one bar eight times over, and in an
electro track all 19, because most of the drums that passed first are one bar long, and
playing by chance moves a few strokes of each bar alike. The two rave tracks turn in every
fourth bar. So now a brief's drums do: the kick pushes, the clap picks up and then fills,
the hats leave room, a hand fills in (REQ-ASM-21), and each report says how many different
bars a phrase has (REQ-BEN-29). Jersey garage got drums of its own from four studies of
them, and a track swings as its styles do, whatever its seed draws: 62% there, where it had
been 53 to 60 ([research/forms-and-lines.md](research/forms-and-lines.md)). A track from
before all this keeps its drums and its swing (REQ-ASM-16): Acid clave comes out as Dean
rated it.

**Stars taken back.** BM-DRUM-09's first takes had 5 stars in December, and got 2 beside
the jungle ones: "I think we can do better with current capabilities". Their chop was still
the best-rated part for breakbeat, so six in ten of its tracks were built on it. Now
`mph parts backfill` also writes down what takes are rated since (REQ-PRT-03). But the same
chop, quiet under other drums, is part of Acid clave, whose 5 stars would have kept it in
front. Which part a note is about takes reading it, so an agent lowers that part's fit by
hand and says why in the part, as for the hats of the shuffle
([parts/README.md](../parts/README.md)). Breakbeat has chops of its own now, from studies of
the style ([research/forms-and-lines.md](research/forms-and-lines.md)).

## 2027-01-02: a break on a sampler's pads

BM-DRUM-09's first three takes played a break's eight eighths in another order, straight and
with nothing under them. Beside the jungle takes Dean gave them 2 stars: "I think we can do
better with current capabilities". So they are another beat now. The break is cut to single
strokes and played again over eight bars that differ, a drum machine's kick and snare stand
under it, and a room goes round it all. BM-DRUM-02, the Jersey garage shuffle, got two takes
that do what Dean missed in their own version of it: more swing, strokes between the beats, and
a phrase that changes ([research/forms-and-lines.md](research/forms-and-lines.md)).

**A take of its own.** A take could change the sounds, levels, notes, tempo and mix of its
benchmark's score, but not its swing, nor which instruments play. And what it didn't change
followed the score: a new beat there would have given the jungle takes a kick and a swing,
and taken away the 5 stars they had just got. So a take can be written out whole
(REQ-BEN-07), and the jungle takes are, note for note as they were.

**One clean kick.** Every stroke of both breaks was measured on Dean's Mac before a row was
written. What the jungle chop's notes called three kicks is one: the Think break has a single
clean kick in its bar, then hats. So a chop can list one piece of a recording on several pads
(REQ-BEN-27), and tuning a break back up belongs to the recording that was cut, not to
whatever plays where that one isn't.

**Cut late.** Cuts written by hand for the two live breaks of Rave roots came 5 to 28 ms into
their strokes, later the further into the recording: they were counted in milliseconds that
were 44 samples long, and at 44,100 samples a second a millisecond is 44.1. No check could see
it, since a slice is held against itself. Both tracks have 5 stars, so they stay as they are.
`scripts/break_strokes.py` now finds the strokes, writes the cuts and says of a score's own how
late they are. On Dean's funk break it, and a closer look at the sound before each cut, found
two that had lost the first 14 to 17 ms. A third, a kick, has a light stroke 24 ms before it,
which the script took for its start until it learned to leave a softer one out.

**Two renders at once.** Rendering takes side by side, to save time, showed two faults that a
single render hides. Two takes of one benchmark made their synths' sounds in one folder, and
the first to finish cleared it away; and two renders that both found no compiled synths wrote
them over each other (#122). Each has folders of its own now (REQ-BEN-06).

**Renoise, the real one.** All of it passed with the stand-in for Renoise that the tests have,
and with Dean's own sounds in SuperCollider. In real Renoise two takes of three failed, for
three reasons:

- A piece of a break with a gap after it was ended by a note-off, which fades over 8 to 11 ms,
  so the funk break's pads let the start of the recording's next stroke through. Each piece's
  end is marked now, as its start is (REQ-REN-16).
- The check on a cut hat had waited 8 ms, less than that fade takes (BM-DRUM-06).
- The one snare that plays backwards began with a click: its cut ended half a millisecond into
  the next hit, which SuperCollider's fades had hidden. `scripts/break_strokes.py` now ends
  every stroke where it doesn't click, either way round (REQ-BEN-27), and both breaks are cut
  again with it.

The stand-in fades as Renoise does since then. A take with a new trick in it is tried in real
Renoise before its pull request, on a copy of Dean's library.

**A test that opened the real library.** The whole check on Dean's Mac ran a new test that asks
`scripts/break_strokes.py` for a sound that doesn't exist. The script opened the catalogue as a
command does, and the tests' settings named no data folder, so what it opened was Dean's own
library, and that upgraded it two versions past Dean's checkout. Nothing in it was lost, but
the mph tools that Claude uses there refused to answer. The script only reads now, and every
test has settings and a library of its own (REQ-ENG-03).

Dean hasn't heard these takes yet. They were set by measurement: the break leads, 3 to 4 dB
over the machine's kick, since the jungle takes' stars are for a break alone.

## Outside the repo

Some things are kept on Dean's Mac, on purpose:

- Dean's catalogue (`catalogue.sqlite`) with every rating, note and idea.
- Renders, which can be made again from the scores.
- Three throwaway Renoise songs from 2026-11-09, made before mph could build
  songs, as a progress check: a 13-minute sketch, a second version with
  vocal chops and sound design, and a 3:27 radio cut. They were written
  straight as Renoise XML and are binary, so they stay on the Mac, in
  `/Users/dean/dj/mph-snapshots/`.
