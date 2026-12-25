# Roadmap

Where the work stands and what comes next, as of 2026-12-23. GitHub issues
hold the detail and are the live list; this page keeps the order and the
reasons, so a newcomer can pick up the next thing without asking. Update it
when an item ships or the order changes.

## The plan

| Step | Outcome | Status |
|---|---|---|
| 1 | Spec, config, Keychain secrets, doctor and installers, CI | done |
| 2 | Sample catalogue and search engine | done |
| 3 | Benchmark kit and the listening page | most benchmarks built; effects, vocals and the rest of the north star to go |
| 4 | Renoise bridge and mastering | bridge built for drums and arranged tracks; mastering, delivery and releases done (#10, #94, 2026-12-23); melodic parts in Renoise (#30) to go |
| 5 | The first track, a 13-minute piece in the north star palette | waits for step 3 |
| later | Live performance from the laptop keyboard, then MIDI controllers | after full tracks render |

Benchmarks come before tracks (spec/vision.md): the first track's spec is
written only once Dean has passed the benchmarks it depends on.

## Next, in order

Agreed with Dean on 2026-11-13; agents take the next item unless Dean
reorders. On 2026-12-05 Dean put a first version of the free remix (item 5:
#68's part 1, PR #71) ahead of the rest. Dean merged it on 2026-12-18, so
item 1 is next. On 2026-12-19, with Booth's first slice merged, Dean made
#79 the focus.

1. **#31** Rebuild the catalogue and benchmark site as mph's local companion
   app, a prerequisite for #79: much easier to navigate, with a robust
   architecture and standard UI practice. The spec codifies its user
   experience and end-to-end tests match it, with unit and functional tests
   in the backend and frontend (Dean, 2026-12-05). It keeps its API for
   exploring samples with an LLM, as an optional extra. Its spec
   (spec/components/companion-app.md) and ADR-0015 are in, and Dean named
   it Booth. It is built in six slices, one PR each; the spec's "Built so
   far" says which are done. Slice 1 (2026-12-18): `mph app`, the frame,
   and the Projects, Project and Benchmark views. Out of its turn, at Dean's
   word (2026-12-23): Finalize, which makes a mastered track into a release.
   Then **#79**, the focus since 2026-12-19: projects built from a brief at
   one of three levels (Dean, 2026-12-05): with no LLM (established patterns and templates, plus local
   statistics, machine learning and optimisation), with local LLMs, or with
   Claude, whose findings become reuse for the first two. Its parts are data
   files in the repo, `mph assemble` builds the project, a runner on Dean's
   Mac renders it, and Booth has its knobs and intake form. It uses what
   the remix work taught, and explores decision models such as Jev for
   Surge XT sound design, with every parameter in the search and most left
   at neutral (Dean, 2026-12-12). Its spec is spec/components/briefs.md
   (ADR-0017), built in slices, one PR each: the spec; `mph brief check`
   and parts made from passed takes; `mph assemble` for a drum and bass
   block; forms and mixes from the remixes; the Mac runner; knobs in Booth;
   gap reports and Booth's brief form. Slice 2 is PR #100: `mph brief
   new|check`, parts as files, and `mph parts backfill`, with the styles
   each of Dean's scores fits. Before slice 3, Dean asked for step-by-step
   tutorials for each level (2026-12-21): [tutorials/](tutorials/README.md).
   Slice 3 (2026-12-22) is `mph assemble`, with `--explain` and `mph brief
   log`, and a project made from a brief,
   [acid-clave](../examples/projects/acid-clave/README.md), whose block Dean
   is to rate (REQ-ASM-08). Dean turned down the first one, which sounded too
   much like the free remix, so a bass line now plays in a rhythm of its own
   (REQ-ASM-12). Dean called acid-clave great and asked for vocals, a sound
   from Freesound and more twisted effects, so a brief now turns knobs section
   by section (REQ-ASM-13). Then Dean heard that mph's tracks "sound cold, one
   dimensional and empty", and asked for a story told with real samples: so every
   assembled track now gets a warm master made in stages, with a mono low end, and a
   word when its fullest section has a hole in it (REQ-ASM-11, REQ-ASM-14), and
   acid-clave is a finished track of 5:30 (2026-12-23). Slice 4 is next: parts
   from the free remix (its fitted 909
   kit, its mix), once Dean has rated its blocks; more bass lines, since the
   parts hold three; forms other than the remix's; and a mix whose automation
   can follow a form it didn't come with, so the `new-track` skill can write
   every track as a brief (REQ-BRF-06).
2. **#49** A jungle take of the breakbeat chop (BM-DRUM-09) and an oldskool
   tech house pattern: Dean's ideas 15 and 16.
3. **#7** Vocals: fit a local vocal, and spoken word from the Internet
   Archive (Demucs). Then the north star's **#39** (borrowed conga groove,
   layered kick) and **#40** (Detroit parallel stabs, Jersey organ bass).
4. **#50** Effects benchmarks: delay throw, filter build, reverb wash, beat
   repeat. Then **#30**: Renoise takes for the acid line and the sidechain,
   and for what only SuperCollider plays so far: knobs that turn, a tune on a
   recording, a strip's width, the chorus, the phaser, the drive and effects that
   move.
5. **#68** Remix 1 for everyone: a free version with no private sounds, so a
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
- **#8** Unresolved ratings as GitHub issues, and an advisory AI reviewer.
  Maybe not worth building now that agents read ratings through the
  `feedback` tool.
- **#51** Live performance. A late phase on purpose (Dean, 2026-11-10): only
  after full tracks render, when the live setup is designed.
- **#52** Search ranking when no tempo is given, and one-shots tagged as
  loops. Dean hasn't decided; don't build it unasked.
- **#63** A bug: the derivatives page on the site doesn't open.
- **Finalize, next** (Dean, 2026-12-23: "future issues, don't do now"): **#107**,
  stems only when the form asks for them, so a release needs no render in full;
  then **#108**, a version continued by hand kept as a version of its track, with
  words, a cover, stems and lineage of its own.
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
  [research/pre-daw-learning-platform.md](research/pre-daw-learning-platform.md).

## Remixes

Dean's list for Love Train, one at a time, each finished before the next:
Detroit techno with Jersey garage (remix 1, done for now), Afro with acid
techno, jungle with djembe, clean Detroit, dub techno and acid tech. The
research in [research/love-train-remix-practice.md](research/love-train-remix-practice.md)
has a plan for each, and spec/tracks/love-train.md has Dean's rules.
