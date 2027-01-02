# Roadmap

Where the work stands and what comes next, as of 2027-01-02. GitHub issues
hold the detail and are the live list; this page keeps the order and the
reasons, so a newcomer can pick up the next thing without asking. Update it
when an item ships or the order changes.

## The plan

| Step | Outcome | Status |
|---|---|---|
| 1 | Spec, config, Keychain secrets, doctor and installers, CI | done |
| 2 | Sample catalogue and search engine | done |
| 3 | Benchmark kit and the listening page | most benchmarks built; effects, vocals and the rest of the north star to go |
| 4 | Renoise bridge and mastering | bridge built for drums and arranged tracks; mastering, delivery and releases done (#10, #94, 2026-12-25); melodic parts in Renoise (#30) to go |
| 5 | The first track, a 13-minute piece in the north star palette | waits for step 3 |
| later | Live performance from the laptop keyboard, then MIDI controllers | after full tracks render |

Benchmarks come before tracks (spec/vision.md): the first track's spec is
written only once Dean has passed the benchmarks it depends on.

## Next, in order

Dean approved this order on 2026-12-25, after asking on 2026-12-23 to
finish what has already been started first, easiest items first, before
anything new. Agents take the next item unless Dean reorders, one at a time,
in the thread that already owns it.

1. **Finalize in Booth** (#94, PR #106): a mastered track made into a
   release, with the tags a DJ's player shows, a cover drawn by Setart, a
   Bandcamp text and one zip (spec/components/release.md, ADR-0018). Merged
   on 2026-12-25.
2. **Small fixes** (PR #113): mypy 2.5 (PR #99); Dean's note stays in the
   agents' list when its take's score changes (#76); `mph projects copy`
   takes a project's subfolders too (#102); and the tests run side by side,
   in CI and in the push hook (#109). Merged on 2026-12-25.
3. **Dean's feedback on Finalize** (2026-12-23 and 2026-12-30, PR #115): one
   table says what goes into a release. Recordings, and stems with one
   inside, start excluded and go in on their user's word, given each time,
   and what was left out is listed with where it is (#110); stems are
   rendered only when somebody asks for them (#107); and a sample edited in
   mph can be marked as its user's to share, once they agree to terms
   (#111). Built on 2026-12-25, and the table on 2026-12-30; merged on
   2027-01-02.
4. **#31** Booth's next two slices (PR #117 and PR #118, merged on
   2026-12-31): Sounds (the Sounds, Sound and Made by mph views, which take
   over from the old page's sample browser, and with it the derivatives view
   whose fault #63 found: slice 2, 2026-12-25), then the Inbox (with Ideas,
   Health and the render queue), including **#112**, which has the Inbox say
   when a release, stems or covers are ready. Booth is the
   catalogue and benchmark site rebuilt as mph's local companion app, a
   prerequisite for #79: much easier to navigate, with a robust
   architecture and standard UI practice. The spec codifies its user
   experience and end-to-end tests match it, with unit and functional tests
   in the backend and frontend (Dean, 2026-12-05). It keeps its API for
   exploring samples with an LLM, as an optional extra. Its spec is
   spec/components/companion-app.md (ADR-0015), and Dean named it Booth. It
   is built in six slices, one PR each; the spec's "Built so far" says which
   are done. Slice 1 (2026-12-18): `mph app`, the frame, and the Projects,
   Project and Benchmark views. Finalize came out of its turn, at Dean's
   word (2026-12-23). Slice 2 (2026-12-25): Sounds, a sound's page and Made
   by mph, with the selection beside them that plays sounds in order or
   together; #63's fault is fixed on the old page too. A sound's page also
   marks an edited sound as the user's to share (#111, REQ-UX-13). Slice 3
   (2026-12-25): the Inbox, which Booth opens on, Ideas, Health, and a take
   rendered from its page, with #112: one line for all long work, and a word
   in the header and the Inbox when some of it ends.
5. **#79** Slice 4, more parts for tracks made from briefs (PR #123, merged
   on 2026-12-31). It came forward at Dean's word on 2026-12-26, with 5
   stars for Acid clave. Each style mph knows has a form, a mix, basses,
   chords, drums and sounds of its own now, so every style, and every blend
   of two, is a whole track from a brief of three lines
   ([research/forms-and-lines.md](research/forms-and-lines.md)). A mix
   moves with a form it didn't come with (REQ-ASM-15), a track keeps its
   parts when others arrive (REQ-ASM-16), a track Dean rates gives its own
   back (REQ-PRT-05), and the `new-track` skill writes every track as a
   brief (REQ-BRF-06). With Dean's 5 stars for the two tracks of Rave roots
   (2027-01-01) came two styles more, `jungle` and `tech-house`, out of
   their parts and as many written beside them: a line that follows another's
   (REQ-ASM-19), chords that come with their bass and hands that stay one
   player's (REQ-ASM-18), and a track that is at most half one take
   (REQ-ASM-12). And what Dean said of a Jersey garage shuffle the same
   evening ("Don't repeat the same bar over and over for a phrase") made
   every brief's drums turn at the end of a phrase (REQ-ASM-21), and its
   swing its style's own (REQ-ASM-09). What Dean said of the rain in
   [Hands in the fog](../examples/projects/hands-in-the-fog/README.md)
   made every background grow through its track (REQ-ASM-22). And the free
   remix, which got 3 stars ("It's a pass") and is finished, gave its 909
   kit, its lines and its horn; its form and its mix are remix 1's, which
   briefs had already (REQ-PRT-03). #79 builds projects from a
   brief at one of three levels (Dean, 2026-12-05): with no LLM
   (established patterns and templates, plus local statistics, machine
   learning and optimisation), with local LLMs, or with Claude, whose
   findings become reuse for the first two. Its parts are data files in the
   repo, `mph assemble` builds the project, a runner on Dean's Mac renders
   it, and Booth has its knobs and intake form. It uses what the remix work
   taught, and explores decision models such as Jev for Surge XT sound
   design, with every parameter in the search and most left at neutral
   (Dean, 2026-12-12). Its spec is spec/components/briefs.md (ADR-0017),
   built in slices, one PR each: the spec; `mph brief check` and parts made
   from passed takes; `mph assemble` for a drum and bass block; forms and
   mixes from the remixes; the Mac runner; knobs in Booth; gap reports and
   Booth's brief form. Slice 2 is PR #100: `mph brief new|check`, parts as
   files, and `mph parts backfill`, with the styles each of Dean's scores
   fits. Before slice 3, Dean asked for step-by-step tutorials for each
   level (2026-12-21): [tutorials/](tutorials/README.md). Slice 3 (PR #104,
   2026-12-23) is `mph assemble`, with `--explain` and `mph brief log`, and
   a project made from a brief,
   [acid-clave](../examples/projects/acid-clave/README.md). Dean turned
   down the first one, which sounded too much like the free remix, so a
   bass line now plays in a rhythm of its own (REQ-ASM-12). Dean called
   acid-clave great and asked for vocals, a sound from Freesound and more
   twisted effects, so a brief now turns knobs section by section
   (REQ-ASM-13). Then Dean heard that mph's tracks "sound cold, one
   dimensional and empty", and asked for a story told with real samples: so
   every assembled track now gets a warm master made in stages, with a mono
   low end, and a word when its fullest section has a hole in it
   (REQ-ASM-11, REQ-ASM-14), and acid-clave is a finished track of 5:30
   (2026-12-23).
6. **#108** A project changed by hand comes back as a new version of it,
   tied to it by lineage, with a form for what changed, on the project's
   page and not in Finalize (Dean, 2026-12-23).

Then the other open issues, in the order they had (agreed with Dean on
2026-11-13, with the free remix put first on 2026-12-05 and merged on
2026-12-18). Before #49, at Dean's word (2026-12-25): **#119**, rtk, which
shortens what commands print before an agent reads it. The hook is in
(REQ-PRC-09). Dean chose on 2026-12-26 to try it in cloud threads first, on
the cloud environment music-production-harness, which builds rtk; Dean's Mac
follows once the numbers show it helps
([research/agent-output-tools.md](research/agent-output-tools.md)).

7. **#49** A jungle take of the breakbeat chop (BM-DRUM-09) and an oldskool
   tech house pattern: Dean's ideas 15 and 16. Built (2026-12-26): a break
   chopped on sixteenths, with slices pitched, reversed and rolled
   (REQ-BEN-27, REQ-REN-16), BM-DRUM-09's `jungle` and
   `jungle-supercollider` takes at 165 BPM with a dub echo, and BM-DRUM-11,
   the Tech house roller. Heard on their own they "don't cut it" (Dean,
   the same day), so both ideas were made again as whole tracks with their
   sub bass, researched and mastered for a club: the project
   [Rave roots](../examples/projects/rave-roots/README.md). All of it was
   rendered and checked on Dean's Mac on 2026-12-30, and BM-DRUM-11 has a
   take on Dean's own sounds. Merged on 2027-01-01 (PR #121), the day Dean
   gave both tracks 5 stars: "Amazing!". That evening BM-DRUM-09's jungle
   takes got 5 stars too and BM-DRUM-11 3 ("Good."). Next: BM-DRUM-09's
   three older takes, 2 stars beside the jungle ones ("I think we can do
   better with current capabilities"), and a Jersey garage shuffle over four
   bars (BM-DRUM-02), from what Dean said of a version of it.
8. **#7** Vocals: fit a local vocal, and spoken word from the Internet
   Archive (Demucs). Then the north star's **#39** (borrowed conga groove,
   layered kick) and **#40** (Detroit parallel stabs, Jersey organ bass).
9. **#50** Effects benchmarks: delay throw, filter build, reverb wash, beat
   repeat. Then **#30**: Renoise takes for the acid line and the sidechain,
   and for what only SuperCollider plays so far: knobs that turn, a tune on a
   recording, a strip's width, the chorus, the phaser, the drive and effects that
   move.
10. **#68** Remix 1 for everyone: a free version with no private sounds, so a
    fresh install can render the remix. Dean's answers (2026-11-15): CC-BY is
    fine, and two variants. Three PRs, in order:
    1. the fully synthesised variant: a 909 kit and the horn, all synths
       (`love-train-remix-1-free-synthesised`, BM-LTFS-01 to 05; PR #71),
       instrumental since Dean scrapped its machines' voices (2026-11-29;
       a vocals session is #78). Merged on 2026-12-18, it has the kit and
       the horn fitted to sounds Dean chose (`mph match`, ADR-0014), Surge XT
       explored for every voice (`scripts/surge_lab.py`), a Renoise take that
       plays Dean's Surge XT picks without SuperCollider, and parts played
       and syncopated rather than programmed. Dean loved it (2026-12-13): its
       club master is its own and the default going forward, and a fresh
       clone renders it in SuperCollider, mastered, in about 3 minutes. Its
       follow-ups have their own issues: Renoise's own devices and automation
       toward the Detroit note, then the other blocks in Renoise (#82); the
       lab's three missing picks (#81); kick 3 as a lead (#83); and voices
       built from Init Saw in the lab (#87). A compressor before the Maximizer
       (#91) is built: its `club-glued` take waits for Dean's ear;
    2. the cleared-samples variant: vocal samples from Freesound and other
       free sources, with a command that fetches them and a track-analysis
       command;
    3. SunVox takes of both. Other free engines, each set up the same way
       and optional, are #92.

## Later

- **#65** Read a loop's tempo from its beats over its length (they matched
  the names on every loop checked). It changes kit picks, so it needs its
  own `scripts/kit-diff` on the Mac.
- **#67** Resample samples with libsoxr instead of SuperCollider's cubic
  interpolation? Research, and Dean's call.
- **#41** The sermon and talking drum benchmarks (blocked on #7 and #30).
- **#9** Renoise plug-ins with an install check, and other ways to drive
  Renoise.
- **#51** Live performance. A late phase on purpose (Dean, 2026-11-10): only
  after full tracks render, when the live setup is designed.
- **#52** Search ranking when no tempo is given, and one-shots tagged as
  loops. Dean hasn't decided; don't build it unasked.
- **#97** Booth: switch between a take and its parts without a gap (Dean,
  2026-12-19: later, not a priority now).
- **#103** mph's own hats and shakers play 4 dB under their level in takes
  at 96 kHz. Dean's call.
- **#122** Two first renders at once can break each other's synth voices.
  Rare, and best fixed with the next change to the render code.
- **REQ-FBK-04** The advisory reviewer, which answers a rating with a
  proposed change. Kept for much later (Dean, 2026-12-25), perhaps as an
  assistant that makes suggestions while a person reviews snippets.
- **Feel, after #88** (Dean, 2026-12-12: lean into syncopation, and into
  missed, double-tapped and fumbled notes, across the board). #88 gave
  scores seeded chance (REQ-BEN-20) and every report a syncopation number
  (REQ-BEN-21), heard first in BM-DRUM-12. Still to do: loosen the remixes'
  own parts the same way, each with a `chance = false` take to compare;
  write the feel into #79's briefs when their schema is written (how
  syncopated and how loose each part plays, leaning into syncopation by
  default); and Renoise's own maybe-trigger (`Yxx`), so a song stays alive
  when Dean plays it live, on ADR-0016's terms.
- **#114** Booth's north star (Dean, 2026-12-25): a pre-DAW that takes a person
  from zero to their own DAW, with a starter kit out of the box or a longer
  guided journey, built from what mph has and throwing nothing away. After
  everything above; the research and a proposal are in
  [research/pre-daw-learning-platform.md](research/pre-daw-learning-platform.md),
  with Dean's answers: for people like Dean first, Renoise and SuperCollider
  then SunVox, and Macs with Apple silicon.

## Remixes

Dean's list for Love Train, one at a time, each finished before the next:
Detroit techno with Jersey garage (remix 1, done for now), Afro with acid
techno, jungle with djembe, clean Detroit, dub techno and acid tech. The
research in [research/love-train-remix-practice.md](research/love-train-remix-practice.md)
has a plan for each, and spec/tracks/love-train.md has Dean's rules.
