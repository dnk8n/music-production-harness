# Briefs: projects assembled from a brief

**Status:** draft (ADR-0017; built in slices under issue #79: REQ-BRF-01 to
06, with REQ-BRF-04 for level 1, REQ-PRT-01 to 03, 05 and 06, and REQ-ASM-01 to
05 and 07 to 22 built)

A brief says in a few lines what to make. `mph assemble` makes it from the
music mph already knows, its parts, with no model call. A model adds only
what mph doesn't know yet, at the level the brief allows, and what it adds
becomes a part for every later brief (REQ-PRC-08).

```
 brief.toml ──┐
 parts ───────┼──▶ mph assemble ──▶ project.toml and scores ──▶ render, checks ──▶ Booth:
 catalogue ───┘          │                                                    listen, rate,
      ▲                  └──▶ gaps ──▶ level 2: a local model ─┐              turn knobs
      │                                level 3: Claude ────────┤
      └──────────────── new parts, rated by Dean ◀─────────────┘
```

| Level | Who fills a gap | What may run |
|---|---|---|
| 1 | Nobody: a stand-in plays, and the gap is reported | mph's own code: statistics, data science, machine learning (on the Mac's neural cores too) and optimisation, evolutionary or other. No LLM, no network |
| 2 | A local LLM in a local agent loop | Level 1, and local LLMs and decision models, alone or with level 1's methods. Nothing outside the computer |
| 3 | Claude, as agents work today | Anything. It explores, and what it learns becomes parts, rules, knobs or level-1 methods |

```
<project folder>/brief.toml           the brief (REQ-BRF-01)
<project folder>/project.toml         written by mph assemble (REQ-PRJ-01)
<project folder>/BM-<CODE>-05.toml    the whole track
<project folder>/BM-<CODE>-01.toml    its first block, an excerpt (REQ-TRK-03)
<project folder>/assembled.toml       what mph assemble made them from (REQ-ASM-02)
parts/<kind>/<group>/<name>.toml      Dean's parts, in the repo (REQ-PRT-01)
<a folder in [parts].folders>/...     the user's own parts
```

## The brief

### REQ-BRF-01: A brief is a file in its project's folder
A brief is `brief.toml` in a project's folder (REQ-PRJ-01): one of Dean's
examples or one of the user's own. It needs only a `level`, and `styles`
or a `source`; every other field has mph's default (REQ-BRF-02), so a brief
of two lines makes a track. A new brief, written in Booth or with
`mph brief new <id>`, makes a folder for its project in the first of
`[projects].folders`, its id lower-case words joined by hyphens. A folder
of that name with anything in it is left alone.
- **Why:** Dean, 2026-12-04: the user gives the system a brief that reuses
  existing skills and built features to assemble a project. A brief kept
  with the project it makes travels, is reviewed and is turned on or off
  with it (REQ-PRJ-03).
- **Verify:** test

### REQ-BRF-02: The brief's fields
| Field | What it says | Default |
|---|---|---|
| `level` | 1, 2 or 3 (REQ-BRF-04) | required |
| `styles` | a blend of styles with weights, such as `{ detroit-techno = 0.6, jersey-garage = 0.4 }`, scaled to sum to 1 | required without `source` |
| `source` | a song to remix, by its catalogue hash, and `keep`, what the remix keeps of it: at most its vocals and a signature sound, and it runs at the song's tempo (the `remix` skill's rules) | none |
| `seed` | which of equally good choices to take; another seed is "another one" | 1 |
| `name`, `about` | the track's name, and what Dean wants, in Dean's words | the folder's name; empty |
| `code` | the letters of its benchmark ids, `BM-<CODE>-NN` | made from the project's id |
| `bpm` | a tempo, or a range such as `[124, 130]` | the styles' tempos, by weight; a source's own |
| `key` | such as `"A minor"` | the key its bass plays in |
| `swing` | how late every second sixteenth plays, from `0.5` (straight) to `0.75` (REQ-BEN-13) | its styles', by weight (REQ-ASM-09) |
| `form` | a form part's id, or sections written out, each with the roles that play in it, such as `["intro 8: kick chh", "groove 32: kick clap chh ohh bass"]`; a section that names no roles plays a drum and bass groove (kick, clap, chh, ohh and bass) | the styles' forms, by weight |
| `length` | bars, or minutes such as `"6:30"` | the form's |
| `sounds` | `synth` (every sound synthesised), `library` (the catalogue's) or `free` (cleared placeholders only, REQ-PRJ-05) | `synth` |
| `engines` | `supercollider`, `renoise` | `["supercollider"]` |
| `master` | `club` (REQ-MST-06) or `streaming` | `club` |
| `[release]` | what the finished track says about itself: `artist`, `label`, `artwork` and the other fields of REQ-MST-12 | the brief's `name` as its title, its heaviest style as its genre, all of them as its tags, and the track's key |
| `played` | played, not programmed (REQ-BEN-20) | `true` |
| `block` | the bars of the first block | the form's first full groove, 16 to 32 bars |
| `[parts]` | pinned parts: a part's id for a role, or a list of its pattern and its sound, everywhere or in one section (`bass = "..."`, `drop.lead = ["pattern/...", "sound/..."]`); a drum's pattern pinned to a bass line is the rhythm it plays in (REQ-ASM-12) | none |
| `[tags]` | words a role's parts should carry, everywhere or in one section (`bass = ["rolling"]`, `intro.kick = ["sparse"]`), or the mix or the form | none |
| `[knobs]` | knob values by role and parameter, everywhere or in one section: a number holds, a list of values turns evenly through the section, and [bar, value] points turn as they say (REQ-ASM-13); the mix's sends and `master` have knobs too, and values Dean keeps go here (REQ-PRT-04) | none |

mph keeps these fields as a schema (JSON Schema, `src/mph/brief/schema.json`),
each with this table's words as its `description` and its default. `mph
brief check` validates against it and Booth draws its intake form from it
(REQ-UX-16). A test checks that the schema and this table agree. mph's own
validator reads only the keywords the schema uses, so it needs no new
library; the tests hold it to the reference validator (`jsonschema`), on
the schema itself and on good and bad briefs.
- **Why:** one place defines a brief, so the file, the check and Booth's
  form can't drift apart. The defaults are mph's default settings
  (REQ-PRJ-08), so a brief says only what differs from them.
- **Verify:** test

### REQ-BRF-03: Check a brief
`mph brief check [project]` reads a brief, validates it against the schema and lists
what the parts can't supply for it: a style no part is tagged with, a role the form
needs that has no part in the brief's meter or none that fits its styles, a form or
a mix that fits none of its styles, a tag no part of its role carries, a pinned part
that doesn't exist, two pinned patterns or two pinned sounds for one role, a source
the catalogue hasn't got, an engine that isn't installed. The roles are those it
pins, and those of its form: the one it writes out or names, or else each that a
seed would draw for it (REQ-ASM-03, REQ-ASM-17). Each gap says what would fill it.
It calls no model, makes no network request and writes nothing, and it exits
non-zero only when the brief can't be assembled at all: it breaks the schema, a
pinned part doesn't exist, is of another kind or role (but for a drum's pattern
pinned to a bass line, REQ-ASM-12) or is one of two of a kind, its source isn't in
the catalogue, none of its engines is installed, or there isn't a single part to
play. Any other gap gets a stand-in or leaves a role out (REQ-ASM-05). mph plays
four beats to the bar, so a brief's meter is 4/4.
- **Why:** Dean sees what a brief asks of mph that it doesn't know yet
  before anything is made, in the terminal or in Booth (REQ-UX-16, step 4),
  and a gap found early costs nothing. For a genre mph doesn't know, the list is
  what there is to make (REQ-BRF-06): in a dry run with forest psytrance it named
  the style and the mix, and none of the 14 patterns and sounds that stood in
  (2026-12-26). A form that no seed draws asks nothing of the parts: with one for
  each of twelve styles, looking at every form that fits a little listed gaps for 43
  of the 66 pairs of them, and none of those tracks missed anything (2026-12-26).
- **Verify:** test

### REQ-BRF-04: Three levels
A brief's `level` says what may run for it, as the table above sets out:
1. Level 1: mph's own code only, with no LLM and no network request.
   Statistics, data science, machine learning and optimisation (evolutionary
   or other) analyse, choose and fit, and statistics and evolutionary search
   may also vary a part's notes. A gap gets a stand-in (REQ-ASM-05).
2. Level 2: level 1, and local LLMs and decision models in a local agent
   loop. It calls no model outside the computer: mph refuses an endpoint
   that isn't on it (127.0.0.1, ::1 or a local socket).
3. Level 3: no limits. Claude works as agents do today (the `new-track` and
   `remix` skills), to explore, and turns what it learns into reuse
   (REQ-PRC-08).

At levels 1 and 2, neural models match, rank and tune: none generates notes
or audio. New notes come from statistics, evolutionary search, parts and
forms, or score text an LLM agent writes, as agents write scores today. At
every level `mph assemble` writes the project, and a model only adds parts
(REQ-ASM-06).
- **Why:** Dean, 2026-12-05: level 1 has "zero agent/LLM in the loop",
  level 2 adds local LLMs, and level 3 uses Claude, "more useful to explore
  limits not yet explored, and focus is on codifying new knowledge into
  reuse by 1 and 2". The same day Dean chose that neural models at levels 1
  and 2 only analyse, choose and fit, so the vision stays as it is. With the
  assembler writing every project, a part made at level 3 serves a level-1
  brief.
- **Verify:** test (with fakes: the assembler imports no HTTP client, and a
  level-1 run opens no connection and starts no other program; a level-2 run
  refuses an endpoint off the computer)

### REQ-BRF-05: Each run is logged
Each `mph assemble`, and each step an agent takes for a brief at level 2 or
3, adds a line to `briefs.jsonl` in mph's data folder: the time, the
project, its level and seed, the parts chosen (by id and hash), the gaps,
and for an agent's step what it was for, which model took it and the
tokens it used where they are known. `mph brief log [project]` prints them.
`mph assemble --explain` makes nothing, so it adds none.
- **Why:** #79 is judged by agent steps per brief (none at levels 1 and 2),
  tokens per rated block and the time from a brief to its first render, and
  those need a record. It stays out of git, as the catalogue does.
- **Verify:** test

### REQ-BRF-06: One prompt goes through a brief
The `new-track` skill (REQ-PRJ-08) writes the prompt as a brief, whatever the
genre a person names, and `mph assemble` makes the track. Where mph's parts cover
the genre, that is all. For any other it writes the brief at level 3, runs `mph
brief check`, and makes only what the gap report lists, each as a part in the
person's own parts folder: a form, a mix, and a pattern and a sound for each role
the genre needs. Its research on the genre goes into those parts (their styles,
tags and why) as well as into the project's README. No score is written by hand.
- **Why:** when the skill writes each project by hand, every track costs a
  whole conversation. Through a brief, a second track in the same genre
  needs no agent at all. Until a mix could follow any form (REQ-ASM-15), parts
  couldn't hold all that a track by hand does, so other genres were still
  written as scores.
- **Verify:** inspect

## Parts

### REQ-PRT-01: A part is a file
A part is a TOML file under `parts/` in the repo (Dean's parts) or under a
folder in `[parts].folders` (the user's own). Its id is its path under that
folder without `.toml`, such as `pattern/bass/rolling-offbeat`, and a
user's part with the id of one of Dean's is used instead of it. Each part
gives:
- `kind`: `pattern`, `sound`, `mix` or `form` (REQ-PRT-02), and for a
  pattern or a sound its `role`, the voice's name in its take (`kick`,
  `bass`);
- `styles`, how well it fits each style from 0 to 1, and `tags`, words for
  it (`rolling`, `dark`, `sparse`);
- `source`: the takes it came from, one `[[source]]` table each
  (benchmark, variant, the render's score hash, and the voice for a
  pattern or a sound), each with `stars`, that take's stars when the part
  was made, `moved = true` when it played the part in another key, or over
  other sections, than the part has, and `version_of`, the track that its
  benchmark is another version of (REQ-PRT-03); or `made`: who made it and how (a
  level-3 agent in a PR, a level-1 method). A part that was made, and then
  played in a take that passed (REQ-PRT-05), has both;
- `bpm` and `bars`: the tempo it was played at and how many bars it lasts,
  and a pattern's `swing` if its take swung, and its `key` (such as `C
  minor`) if whoever wrote it says one;
- `why`: a line on what it is for, as a pinned sound has (REQ-BEN-16);
- `licence` and `credit`, for a sound that says where its recording came
  from (`from`, REQ-BEN-16), which must have both: the licence as the
  catalogue writes it (`cc0`, `cc-by`), and the recording's name, who made it
  and its page;
- `lasts`, for a recording: how many seconds of it there are, which a background
  goes on in from stroke to stroke (REQ-ASM-22);
- `form`, for a mix whose automation moves and that came with no form: the id
  of the form part its bars are counted in (REQ-ASM-15);
- `follows`, for a pattern whose notes are another role's line: that role, and how
  many octaves over it (`{ role = "sub", octaves = 1 }`, REQ-ASM-19);
- `body`: what it holds, as a score writes it (REQ-PRT-02).

A part holds only text: it names a sound by its catalogue hash, or by role
and words (REQ-BEN-05), and never holds a copy. The score made from a part
credits its recording in the voice's comment.

`mph parts list` lists the parts with their styles and stars, and any that won't
load. Words after it keep those that have every one of them, in their id, their
styles or their tags: `mph parts list bass uk-garage`.
- **Why:** Dean, 2026-12-05: parts are data files in the repo, reviewed and
  versioned like the scores, and in every fresh clone (REQ-PRJ-07). Where a
  part came from, and the stars it earned there, say how far to trust it. A
  track made from a free recording can only be published by someone who knows
  its licence, and a CC-BY one has to name who made it, so both travel with
  the part (2026-12-22). With more than 400 parts, an agent that wants a bass for
  one style shouldn't pay to read them all (Dean, 2026-12-04, on token spend).
- **Verify:** test

### REQ-PRT-02: The kinds of part
| Kind | Holds | Written as |
|---|---|---|
| `pattern` | one role's notes, for a meter and a number of bars, with its syncopation class (REQ-BEN-22) | a score's voice table without its sound or mix: `grid` or `notes` and their rows, or `phrases`, its feel (`drop`, `double`, `fumble`, `nudge_ms`, REQ-BEN-20) and its `throws` (REQ-MIX-07) |
| `sound` | how a role sounds: a SuperCollider synth and its settings, a Surge XT patch as REQ-REN-15 writes it (Init Saw, its routings and the knobs turned), or a pick from the catalogue | a voice's `sound`, `params`, `seconds`, `gain_db` and `renoise`; `pitched` says whether it plays notes |
| `mix` | channel strips, sends, automation and the sidechain (REQ-MIX-01 to REQ-MIX-03, REQ-BEN-12), the knobs its track turned, and the master | each role's `mix` and `automate` under `voices`, with its synth's `knobs` (REQ-BEN-24) and the `synth` they turn, and a score's `[sends]`, `[sidechain]` and `[master]` tables |
| `form` | sections and their bars, which roles play in each and how hard, cues and phrases (REQ-TRK-01, REQ-TRK-07, REQ-TRK-08), and the moves between them | a score's `sections`, with roles where a score has voices |

A part's body is what a score holds, so a part written into a score plays
as it did in its take. A test loads every part into a score. Heard on its
own, a part gets stand-ins for what it lacks, each a SuperCollider synth
for its role: a sound for a pattern, a pattern for a sound (notes if it is
pitched, its slices in order if it is a break, a pulse if not), and both for
each role a mix or a form names. A pattern that throws its hits into an effect
gets an echo to throw them into. A pattern's meter is 4/4, as every score's is.
- **Why:** parts reuse the score format, so there is nothing new to learn,
  check or render, and any part can be heard on its own.
- **Verify:** test

### REQ-PRT-03: A passed take becomes parts
`mph parts backfill [project ...]` turns each passed take (3 stars or more, REQ-FBK-02) of
the projects that are on into parts: each voice's pattern and sound, the take's mix, and a
track's form. A part whose body is already there isn't written twice: the take is added to
its sources, and where an agent wrote what Dean had heard already, to the sources of the
one that has takes. Dean may have rated a take otherwise since, so each part also gets the
stars its takes have now (REQ-FBK-02), whichever projects were asked for. A part stays when
its take no longer passes, with the stars it has. Backfill writes only under `parts/` or
the user's parts folder, and says what it wrote. It runs where the ratings are, on Dean's
Mac (REQ-PRC-06), and its parts reach the repo by a pull request like any other change.
`--own` writes into the first of `[parts].folders` instead.

A take's variant is applied first, so each part is what Dean heard: its
changes to the voices, sidechain and master, a plug-in only in the Renoise
take, and the sound the take actually played, pinned by its hash when it
came from the catalogue (REQ-BEN-16). A rating that stands for a take's
newest render only because it stood for the render before (REQ-FBK-06)
doesn't make it a passed take: Dean hasn't heard what it plays now. Nor does a
take give the sound of a voice that stayed under its level in it, by enough for
its report to say so (REQ-BEN-09): it was hardly heard there, and would be as
quiet in the next track. For a plug-in voice of a take from before reports said
so, the note that its render kept tells. A voice that plays a recording's clips
gives no parts. A part takes its styles and tags from its score's
`styles` and `tags`, top-level keys that only parts read (an excerpt's from
its track), so each of Dean's scores says the styles its takes fit; a variant's own
stand in for them in its take. A score may say its `key` the same way, such as
`key = "F minor"`, and then so does each pattern of its that plays notes (REQ-PRT-01). A part
that more than one take played fits what each of them does: it has every
style of theirs, at the most any of them gives it, and every tag.

A voice is a role of its name, unless its score says which role it plays: `roles`,
a top-level table that only parts read, such as `weight = "kick"`. Several voices may
play one role. Where a section plays them at once, those with the same rows are
layers of one sound: each gives its own, as loud by itself as all of them were
together (REQ-BEN-09), and the first of them in the score the pattern. Any others are
pieces of what they play together, such as the words of a sung phrase or the hits of a
break, and give neither. A part whose voice isn't named like its role has the voice's
name in its id. A pattern starts where the first section that plays it does. One whose
recording is of a chord (REQ-BEN-25) writes that chord down, so that another sound plays
it too, and a line that strikes every note of a lower one with it, whole octaves over
it, `follows` that one's role (REQ-ASM-19).

A form says when each role plays. Where a voice's strip is silent for the
first bars of a section, or its last, counted in blocks of four, the form has
two sections there, one without it. In a mix, a role with several voices does in each
section what the first of them that plays there does. Voices that take turns in a role,
one to a section, give sounds as loud as the first's, and the mix moves the role by what
the score asks of each beside that: where one bass is softer in the breakdown than
another in the last chorus, so is the one bass of a new track. A take of a score that
`mph assemble` wrote is made of parts already, and what it gives is in REQ-PRT-05.

What two takes share is one part, though they write it differently. A SuperCollider take
plays a voice's synth where the Renoise take plays a plug-in in its place (REQ-REN-15):
that sound is one part, with the plug-in, and both are its takes. And a score may be
another version of a track, `version_of = "BM-LTDJ-05"`, which names the first of them in a
top-level key that only parts read. Its form is that track's when its sections have the same
names and bars, whoever plays in them. Its mix is, when it treats each voice that both have
the same, and the sends, the sidechain and the master too, however loud each was made
(REQ-MST-06); the part then gains the strips of the voices it hadn't got.

The mix of a whole track is tagged `production`, since it was made to carry
a track (REQ-ASM-11). A variant's own `tags` stand in for its score's in its
take, so a take can be tagged that way too: the sidechain's `exaggerated`
take, Dean's pick for production, is. Only its mix carries that tag, which
says nothing of a pattern or a sound. A sound played by the synth kit
(REQ-BEN-05) keeps the settings the kit played it with, such as an open
hat's longer decay, since the synth alone plays a closed one.

A recording that mph downloaded keeps where it came from, its licence and its
credit (REQ-PRT-01), and one the score pins keeps what the score says of it
(`start`, `root`, `cents`, `bpm`; REQ-BEN-16, REQ-BEN-25). Where a synth
stood in for it, the part is that synth. A knob that turned (REQ-BEN-24)
belongs to the track, so the part holds it at the middle (the median) of
where it stood.
- **Why:** the library is half built already: each take Dean passed is a
  small, tested pattern, kit or mix with Dean's stars on it, and a
  remix's whole-track score is a form. Dean passing a take is what makes it
  worth reusing. The styles of every take count: slice 2 kept only the first
  take's, so the four to the floor that Dean passed in takes of nine styles
  fitted Detroit techno alone, and 19 of the 222 parts said too little
  (2026-12-22). Dean's two rave tracks, 5 stars each, have a voice for every hit of a
  break and every word of a hook, as a sampler's pads do. Without `roles` they gave 145
  parts, most of them one hit or one word, a form with 45 roles that no other track has,
  and a mix for nobody else; with them they give 99, and a form and a mix that any
  jungle track can use (2027-01-01). A new track has one voice for a role: of the three
  layers that are the chord of BM-RAVE-01 it plays one, which was 8 dB too quiet, and its
  one bass was as loud in the breakdown as after it, where Dean's track has two. Most who
  use the parts have no catalogue, so the stars a part records are all they see. On
  2027-01-01 BM-DRUM-09's first takes went from 5 stars to 2 and their parts still said 5.
  The free remix is remix 1 without its recordings. Its two takes, 3 stars each that day,
  gave 31 parts: 8 were its kit and its horn a second time, without their plug-ins, and
  its form and its mix were remix 1's but for a voice, a siren and the horn. With all of
  those in, 37 Detroit tracks of 60 had that one form where 30 had had it before; with
  what the two versions share in once, 30 have (2027-01-02). Its rim shot is as good as
  silent in the Renoise take, which Dean passed, so a Detroit track that drew that part was
  missing its rim there and had it in SuperCollider (2027-01-02).
- **Verify:** test

### REQ-PRT-04: Parts declare their knobs
A part may declare parameters, each with a value, a range, a unit and the
fields of its body it sets (the swing, a voice's `drop`, a strip's level, a
filter's cutoff). An assembled score carries each knob's value and the part
it belongs to. A knob turned in Booth renders the take with the new value
and changes no file (REQ-UX-17); a value Dean keeps goes into the brief's
`[knobs]` (REQ-ASM-13), so it stays when the project is assembled again.
- **Why:** most of Dean's notes on a take ask for more or less of
  something (#79). A knob answers them with a render instead of an agent's
  turn, and the brief stays the one place a project's choices are kept.
- **Verify:** test

### REQ-PRT-05: A brief's track gives its parts back
Backfill (REQ-PRT-03) doesn't copy what a passed take of an assembled score
plays. While the score is as `assembled.toml` says `mph assemble` wrote it:
- each pattern, sound, form and mix the record lists, if it still has the hash
  there, gains the take and its stars, whatever was done to fit it (its key,
  the feel it borrowed, the brief's knobs). One that an agent made keeps its
  `made`. One that only lent its feel, its rhythm or a strip gains nothing, and nor
  does a sound that stayed under its level (REQ-PRT-03), or a part in another folder
  than the one backfill writes to;
- a form the brief wrote out becomes a form part, its voices written as the
  roles they play;
- a mix the brief turned (REQ-ASM-13) becomes a mix part. A role with a voice of
  its own in some sections gets one strip, which moves from section to section
  as its voices did, and the knobs of its synth go with it. It names the form
  its bars are counted in (`form`): the one the track was given or, where the
  track had another length, one made from its sections;
- a line that played in a rhythm of its own (REQ-ASM-12) becomes a pattern, in
  the track's key.

A score that someone changed since gives parts as any other does, each under
the role its voice played, and a bar that was written out over a phrase (REQ-ASM-21) as
the one bar it was.
- **Why:** a brief's track that Dean loves is what later briefs should be made
  of. In the first trial (2026-12-25, Acid clave at 5 stars) backfill copied the
  track instead: 22 of the 35 parts that gained the take no longer loaded, since
  a part was either made or played, and never both; second voices became roles
  nobody asks for (`bass-bloom`, `cello-air`); and a hat that had only borrowed
  its feel became another hat.
- **Verify:** test

### REQ-PRT-06: A whole track in every style
Each style that one of mph's own forms fits can be a whole track at level 1,
with synths alone: a mix made for production fits it, and so do a pattern and
a synthesised sound for every role its forms name. A brief of two lines in that
style, whatever its seed, assembles with nothing left out, no stand-in
(REQ-ASM-05) and a full section that is full (REQ-ASM-14). All it may be told is
that it is close to a take Dean knows (REQ-ASM-12). So does a blend of any two of
them. A form written for a style lasts five minutes or more at its own tempo, and one
from a take that Dean passed is as long as that take. parts/README.md lists the
styles.

What Dean's takes don't cover is written at level 3, from research that names
its sources (docs/research/): how each style is laid out, what its bass and
chords do, and how its mix moves. A line there is mph's own, written in the
style, and never one copied from a record.
- **Why:** until this slice, a brief of two lines in any style got remix 1's form,
  its stabs and its organ, with 4 to 29 gaps (2026-12-25), so a level-1 brief was
  a choice of one. Dean, 2026-12-26: "continue on adding more parts for briefs". A DJ
  mixes in and out of a track, which needs the room. Dean's two rave tracks, at 3:12
  and 2:46, got 5 stars as they are, so their forms stay so (2027-01-01).
- **Verify:** test, listen

## Assembling

### REQ-ASM-01: Assemble writes the project
`mph assemble [project]` reads the project's brief and writes, beside it,
`project.toml` (REQ-PRJ-01, with the `[release]` its finished track carries,
REQ-MST-12), the whole track as `BM-<CODE>-05.toml` and its first block as `BM-<CODE>-01.toml`, an excerpt of the track (REQ-TRK-03),
as the `new-track` skill lays a project out. The brief describes both, so
`project.toml` names it as their `spec`. With no project named it
assembles every brief in the user's own projects that are on; an example is
assembled only when it is named, since it stays as Dean left it
(REQ-PRJ-04). For each section
and role the form asks for, it takes a part of each kind it needs
(REQ-ASM-03), fits it (REQ-ASM-09 to REQ-ASM-11) and writes it into the
score, with a comment that names the part, its hash, the take it came from
and its stars, and says how it was fitted. The files load as scores before
any is written. It calls no model and makes no network request, at any
level.

The sections are the brief's own, written out, or its form part's, and
with no form part at all a groove of 32 bars stands in. A `length` shorter
than the form ends it early; a longer one makes its fullest section, the
first where the most roles play, last longer. The first block is the start
of the fullest section, 16 to 32 bars of it, and it runs on into the
sections after when that one is shorter. A role plays one voice through the
track. A section that pins its own part for a role, asks for its own tags or
sets its own knobs has a voice of its own for it, named after the role and
the section. A role with a knob that turns anywhere plays its knobs on one
voice, since the turn carries it from one section into the next (REQ-ASM-13).
A track renders at the delivery rate (`rate`, REQ-TRK-06), as the remixes its
mixes come from do.

A brief that remixes a song (`source`) isn't assembled yet, and says so: the
`remix` skill makes remixes, at level 3.
- **Why:** the project comes out the same whoever chose its parts, so it
  renders, is checked and plays in Booth as any score does, and a part made
  later fits in without an agent. One voice for a role keeps a track's
  score as short as one written by hand, and its sound the same from start
  to end, unless the brief asks for a change. A voice's level is set by its
  loudness at the rate it renders at (REQ-BEN-09), and at 96 kHz more than
  half the hiss of mph's own hats is above hearing: the first example's hats
  and shaker came out 4 dB under the levels its mix was made for
  (2026-12-22).
- **Verify:** test

### REQ-ASM-02: The same brief gives the same project
The same brief, seed, parts and stars give the same files, byte for byte.
Another seed gives another project that still meets the brief. Other parts and
stars leave a project that is there already as it is (REQ-ASM-16).
`assembled.toml`, beside the brief, records the parts (by hash) and stars
the files were made from, and each file's hash, so an assembly that comes
out different later says what changed: a part, a star or the brief, or else
mph itself or its config.
- **Why:** repeatable by default (ADR-0016): comparing two assemblies hears
  the change, not chance, and "another one" is a seed anyone can see and
  undo.
- **Verify:** test

### REQ-ASM-03: How a part is chosen
For each slot the candidates are the parts of the right kind, role and meter, with
the sounds the brief allows, on the track's grid. A brief whose `sounds` is `free`
allows synths, and recordings whose part says they are CC0, public domain or CC-BY
(REQ-CAT-07). A track plays on one grid, sixteenths or triplets (REQ-BEN-13): each
style says the one that most of its patterns are written on, each counted by the
style's share of all it fits, and the brief's weights decide. A role that has
nothing on it keeps the other. A line's sound that only a declared variant's take
gave (REQ-BEN-07), such as the 303 with its cutoff pushed to one end of its range
(BM-BASS-01), is a candidate only when there is no other. Each candidate has a score
from 0 to 1, three things multiplied:
- how well it goes with the brief's blend: how well it fits each of the styles,
  by their weights in the brief;
- its stars out of five: the best of the standing ratings in the catalogue
  of the takes it came from, or of the stars it recorded where there are
  none. A part nobody has rated counts as 3, a pass and no more
  (REQ-ASM-06);
- the tags the brief asks for (`[tags]`): a part with all of them counts in
  full, one with some of them for less, and one with none isn't a candidate.
  A tag counts for the kinds of part that carry it, so
  `bass = ["rolling", "dark"]` can ask for a rolling pattern and a dark sound.

The choice is drawn by seed from the best few: up to four parts that score
at least half as much as the best, each as likely as its score. So parts
that fit equally well take turns, and a part that fits only one of two
styles gets a turn now and then. Each draw has random numbers of its own,
made from the seed and the slot, so a change to one slot leaves the others
as they were. A pinned part is taken as it is. A form is chosen the same
way, when the brief names none. Four things count besides styles, stars and tags: a
form that the parts can play (REQ-ASM-17), a mix with a place for the voices there
are, lines that go together (REQ-ASM-18), and a hat that fills the top where it is
alone there (REQ-ASM-14).

At level 1 mph's own methods may also vary a part (statistics or
evolutionary search over its notes, seeded, scored against the measurements
and the stars), and the score names each variation as one. The first of them
gives a bass line a rhythm of its own (REQ-ASM-12).
- **Why:** styles, stars and tags are what Dean and the backfill know about a part.
  Drawing from the best few gives variety without straying from what Dean passed,
  and the seed makes it repeat. At first a style counted up to its weight, so a part
  that only borrowed from the lighter style counted as much as that style's own: of
  1,056 tracks of two styles, 272 took their form, and with it who plays, from a
  third one (2026-12-26). With no rule on the grid, 2 of 12 seeds of the first
  two-style brief drew a shaker in triplets over hats in sixteenths (2026-12-22).
  With the grid that most patterns of the whole blend are on, a track three fifths
  West African and two fifths breakbeat took breakbeat's sixteenths and played West
  Africa's drums over them in triplets. A variant that pushes a control isn't held
  to accents that sound brighter, and a track is: one acid house brief in four drew
  a 303 too open to answer an accent, and failed its checks (2026-12-26).
- **Verify:** test

### REQ-ASM-04: Explain the choices
`mph assemble --explain` prints, for each voice and the sections it plays
in, the parts it chose, the take each came from and its stars, its score
against the brief and up to three others that scored best, and how each was
fitted; the same for the form, the mix and the rhythm a bass line plays in;
the take the track is closest to (REQ-ASM-12); and for each gap, what was
asked for and what stands in. It writes nothing.
- **Why:** Dean can see why a track sounds as it does and pin a part or turn
  a knob, and an agent reads the gaps instead of working the reasons out
  again.
- **Verify:** test

### REQ-ASM-05: Gaps and stand-ins
A gap is a slot that no part fits: a style no part is tagged with, a role
or meter with no parts, a sound the brief's `sounds` rules out. The
assembler fills it with the nearest part it has: one with the tags asked
for, whatever its styles. It names the part as a stand-in in the score's
comment, in `--explain` and in the log (REQ-BRF-05). A role with a pattern
but no sound the brief allows plays mph's own synth for it, and a role with
no pattern at all is left out. A tag that no part of its role carries doesn't
count. Each says so, and so does a pin, a tag or a knob for a section or a
role the form hasn't got, and a track that mostly plays what one take
already plays (REQ-ASM-12). A level-1 brief stops there; at level 2 a local
agent loop, and at level 3 Claude, may make the missing part (REQ-ASM-06).
- **Why:** a level-1 brief always gives something to hear, and the gaps say
  exactly what mph doesn't know yet, which is all that is left for a model
  to do.
- **Verify:** test

### REQ-ASM-06: What an agent does for a brief
At level 2 or 3 an agent works from the gap report with mph's own tools:
`mph brief check`, `mph assemble`, `mph bench render` and `report`, and the
query tools through MCP or Booth's API (REQ-API-02). It makes each missing
part as a part file (REQ-PRT-01), renders it to check it, and assembles
again. It doesn't edit the assembled scores. A part an agent made has no
stars until Dean rates a take that plays it.
- **Why:** what an agent makes then outlives its conversation: the next
  brief that needs it finds it among the parts instead of asking a model
  again (REQ-PRC-08).
- **Verify:** test (with a fake agent: the gap is filled by a part file, and
  only the assembler writes the scores)

### REQ-ASM-07: Hand edits are kept
`mph assemble` overwrites only the files it wrote that nobody has changed
since; their hashes are in `assembled.toml` (REQ-ASM-02). A file someone
edited is left as it is, and the assembler says which and how to keep the
change: as a pin, a tag or a knob in the brief, or as a part. `--force`
overwrites it. The `project.toml` that `mph brief new` starts a project with
counts as one of its own.
- **Why:** Dean or an agent may fix a score by hand, and assembling again
  must never lose that unseen; the brief and the parts are where such a
  change lasts.
- **Verify:** test

### REQ-ASM-08: An assembled block passes
A block assembled from parts renders in SuperCollider, and in Renoise when
the brief asks for it, passes every check its takes have (REQ-BEN-03:
timing, levels, chokes, the sidechain's dip, loudness), and earns 3 stars
or more from Dean. The first is a 32-bar drum and bass block in a blend of
styles, made from parts alone, that doesn't sound like a track Dean already
has (#79, slice 3).
- **Why:** the assembler is worth having only if what it makes passes, by
  the checks and by ear. The first block Dean heard passed every check and
  was turned down by ear (2026-12-22), which is where REQ-ASM-12 comes from.
  Acid clave, made from a brief, has 5 stars (Dean, 2026-12-26).
- **Verify:** measure, listen

### REQ-ASM-09: Parts are fitted to each other
The chosen parts were made for different tracks. They are fitted to play as
one:
- **Tempo:** the brief's. Without one it is the styles', by weight: each
  style's is the mean tempo of the patterns that fit it, each counted by that
  style's share of all it fits, to a whole bpm. A range in the brief holds
  it.
- **Key:** patterns that were played together, in one take or through another
  pattern they share takes with, stay in tune with each other: they move as one. A
  take that moved a pattern to another key (`moved`, REQ-PRT-01) says nothing of how
  it was written, so it isn't counted. The track's key is the brief's. Without one,
  patterns that were all played together stay as they were written; otherwise those
  played with the bass set the key, by how long each of their notes sounds (the
  profiles the catalogue finds a loop's key with), and stay as they are. The rest
  move to it by up to six semitones either way, and only as far as fitting it better
  is worth; time spent on notes outside the key's scale counts against a move. A
  take's patterns are heard together for this, those the track leaves out too. A
  pattern that says its `key` isn't guessed at: it moves from that key to the
  track's by the shorter way, or, where one is major and the other minor, to the key
  with the same notes.
- **Bars:** a pattern repeats from the track's first bar to each section's
  end, which cuts it. For a section that starts partway through a repeat its
  bars are turned, so that it starts with the section, in a voice of its own.
- **Swing:** the brief's. Without one, the track's one swing (REQ-BEN-13) is its
  styles', by weight, as its tempo is, to a whole hundredth. Each style's is the mean of
  the patterns that fit it at least half as well as can be, each counted by that style's
  share of all it fits and by the notes it plays on the sixteenths that swing moves. A
  pattern that was written, not played (`made`), counts only if it says how much it
  swings.
- **One chord:** mph's pad synth plays a minor triad on every note, and so do its
  electric piano and its rave stab, each its own chord. Under a
  pattern that writes its own chord they play the notes alone, and a pad's
  pattern without a chord brings that triad to any other synth. A recording of a
  chord (REQ-BEN-25) plays that chord and no other. So it is drawn for a pattern whose
  chord is minor or major as its own is, or that writes none.
- **A break's pieces:** a break's pattern numbers the pieces its own break was cut to
  (REQ-BEN-27). On a recording cut to fewer, a number past the last plays the one
  eight before it, the same eighth of the bar; where there aren't eight, it goes
  round.
- **Drums that ring:** a conga or a tom that mph synthesises is tuned to the
  nearest note of the key's own chord, unless its sound says how it is tuned
  (`tune`, in semitones).
- **Weather:** each stroke of mph's rain (REQ-BEN-30) lasts until the pattern's next
  has come in over it, whatever its sound says (`length`), so it never stops.
- **Hats:** one that mph synthesises plays at a hat's level (REQ-BEN-09), the
  closed one as `hat` and the open one as `hat_open`, unless its sound names a
  role itself. A track that already had it keeps it as loud as it was
  (REQ-ASM-16).
- **Knobs:** the brief's go in last (REQ-ASM-13).
- **Why:** each part was right in its own take, at that take's tempo, key and
  swing. In the first trial each pattern moved on its own, and the remix's
  stabs and strings ended up a semitone above the bass they were written with
  (2026-12-22). Four to the floor fits most styles, so counted in full it
  would pull every style's tempo towards the same number, and a straight kick
  would pull a swung hat straight. One held chord fits several keys as well as
  its own: strings on E flat, G and B flat, written in C minor, were moved up
  to A flat, and a bass line round four roots down to G, so a part can say
  what it is in; and nine new patterns that nobody had played pulled a track's
  swing from 0.514 to straight. mph's conga rings at 320 Hz, halfway between D
  sharp and E, under strings that held a D sharp (all 2026-12-23). One line of a
  take says less of its key than all of them do: remix 1 is plainly in C major,
  but its bass alone was taken for F minor, and its stabs and strings each went
  somewhere else when a track drew them without it. All of them went to D flat
  in F minor, a note outside its scale, and not to A flat, which has the same
  notes (2026-12-26). The synth kits' hats, made for drum patterns of their own,
  name no role for their level, so in mixes made for others a closed one came
  out 4 dB too loud and an open one 3 dB (2026-12-26). Each rave track's chords are
  recordings of a piano's, minor and major, and a major one under another track's
  minor pattern would have played it in the wrong key (2027-01-01). And with Acid clave rated 5
  stars, two blends drew its pattern of eight bars for a rain of 30 seconds, whose
  second stroke came in 13% too loud over the end of the first (2026-12-27). Cut short
  to be gone by then, it left a hole every eight bars, which Dean heard (REQ-ASM-22). A
  track's swing was that of the patterns its seed drew, so a brief for Jersey garage
  gave anything from 53% to 60%, where the style's own makers say 58 to 63 and up to 65
  (docs/research/forms-and-lines.md), and swing is, in Dean's words, part of "what makes
  the Jersey Shuffle interesting" (2027-01-01).
- **Verify:** test

### REQ-ASM-10: An assembled track is played
Unless the brief says `played = false`, a pattern of the classes that are
first to play by chance (REQ-BEN-22: closed hats and shakers, then rims,
toms, congas and the like) that was written without any chance borrows it:
the `drop`, `double`, `fumble` and `nudge_ms` (REQ-BEN-20) of a passed
pattern of its class that was played, its own role's where there is one,
drawn by the seed as every part is. A pattern with a feel of its own keeps
it. A drum that rings (a tom, a conga, a cowbell, an open tone) borrows no
double taps. A kick, clap, snare or bass borrows nothing, and nor does a bell
or a clave: they hold the time for the others to pull against. One pair of
hands plays the hats, so a closed hat with a feel rests on each step where
the open hat it chokes plays. With `played = false` the score says
`chance = false`, and every note plays as it was written (REQ-BEN-20), with no turn at
the end of a phrase (REQ-ASM-21).
- **Why:** Dean, 2026-12-12: played and syncopated by default. Most passed
  patterns were written before mph could play by chance, so a track of them
  alone sounds programmed; a feel Dean has passed says how loose each class
  may be. A closed hat played a few milliseconds late on the open hat's own
  step cut it off as it started, and the take failed its level and choke
  checks (2026-12-22); a drummer wouldn't play both there either. A conga's
  second tap, half a step later, landed on the first while it still rang,
  and was heard 2.7 ms off (2026-12-22): a double tap is a hat's or a rim's.
- **Verify:** test

### REQ-ASM-11: The mix and the master fit the track
A track's mix is a mix part tagged `production` (REQ-PRT-03), chosen as every
part is (REQ-ASM-03); the brief can ask for other tags or pin one. One that
doesn't fit the styles stands in (REQ-ASM-05) before a mix that was only a
trial, and with no mix part at all each voice plays at its role's level. The
mix is fitted to the voices there are:
- a role's strip goes to each of its voices, and a send is kept when one of
  them, or another send that is kept, feeds it;
- a pattern that throws some of its strokes into an effect (REQ-MIX-07) throws them into
  the mix's send of that name, by as much as its strip feeds it, or at 0 dB when it
  doesn't. Where the mix has no such send, or moves that level itself, nothing is
  thrown;
- a role it has no strip for borrows one from another mix made for production,
  as it stands: its filters, its place and its level, and those of its sends
  that this mix has too, but nothing that moves. It is drawn as every part is, and a mix
  that has more of the missing roles is likelier, so that they share a room;
- the sidechain's trigger is its role's voice in the fullest section, and it
  ducks its targets, or every voice that plays notes when none of them is
  here. When all of them rest through the sixteenth after each of its hits, its ghost
  notes aside, there is no pump to hear, only room for the trigger (`pumps = false`,
  REQ-BEN-12);
- one that is there to be heard pumping also ducks each voice that plays notes
  in a role its mix hasn't got, and the drums that keep time over the hats: the
  ride, the shaker and the tambourine. A voice that sings is ducked only where
  the mix names it: it rides on top of the pump;
- its automation moves with the track's sections (REQ-ASM-15), and the brief's
  knobs go in last (REQ-ASM-13).

The master has the mix's own strip and Maximizer, where it has them, at the
config's club or streaming targets (REQ-MST-06), and it settles where the
limiter saturates (REQ-MST-08). Its low end is mono under 120 Hz (REQ-MST-09),
and it works in stages before the limiter: 1.5 dB of warmth, 2 dB of glue and
2 dB of clipper (REQ-MST-10), unless the mix sets its own.
- **Why:** the `exaggerated` duck is Dean's pick for production, "above all
  else" (examples/projects/sidechain/README.md). Drawn from every mix that
  fits, one of the first six trial blocks took the 12 dB duck instead, and
  moved the whole mix by 1.84 dB where its check asks for 2 (REQ-BEN-12). A brief's track had
  a limiter and nothing before it, which is one of the reasons Dean's tracks
  "sound cold, one dimensional and empty even though the beat is good"
  (2026-12-23; docs/research/warmth-and-depth.md). Under the remix's duck, a new
  bass line that plays only between the kicks failed its check, since nothing
  was there to pump right after them (2026-12-26). A mix says what it ducked in
  its own track, and another track has other lines and other drums: under the two
  mixes that pump, six Detroit tracks of sixteen moved by less than 2 dB, one of
  them with its strings, which the mix had never had, at full level under the kick
  (2026-12-26). In a blend of dub techno and Afro house, five of twelve voices had no
  strip, so they played dry and in the middle. It fell 24 dB between its hits, as far as
  the version of Acid clave that Dean heard as cold and empty (2026-12-26,
  REQ-MST-11). The jungle take of BM-DRUM-09 throws a snare into an echo, and few mixes
  feed their break to one, so a track with both was no score at all (2027-01-01).
- **Verify:** test

### REQ-ASM-12: A track of its own
An assembled track plays a bass line of its own, and mph says which take the
track is closest to.
- **The line:** a bass line (the roles `bass` and `acid`) that no other
  project's take has played is this track's own, and plays as it was written.
  One that another has keeps its notes, in their order and each with its accent,
  and plays them in the rhythm of a drum: the figure of a bell, clave, conga,
  cowbell, dunun, rim, slap, tom or tone pattern in sixteenths that plays 3
  to 9 notes in every bar, not counting its ghost and maybe notes. With no
  such pattern among the parts, the line plays as it was written.
- **The rhythm:** the figure is drawn by the seed as every part is
  (REQ-ASM-03), and its score also counts how well it answers the kick: a
  note on a kick counts for nothing, one a sixteenth after it for half, and
  any later one in full. It is turned by whole eighth notes to where it
  answers the kick best without playing what a drum of the track already
  plays, and in every fourth bar to the next best place, so that a phrase
  comes round. A line has one rhythm wherever the track plays it.
- **The notes:** each bar of the line keeps its own notes, so a chord stays
  in its bar. A note rings until a sixteenth before the next. In a line that
  slides, a note that slid leads into the next one from the sixteenth before
  it, and notes that touch slide, but for an accent into a note without one: the
  slid note would drop in level (BM-BASS-01).
- **Pins:** a line that the brief pins plays as it was written. A drum's
  pattern pinned to a bass line, such as `bass = "pattern/clave/bm-drum-08"`,
  is the rhythm it plays in.
- **The closest take** is the benchmark that plays the most of the track's
  patterns together, not counting a line in a rhythm of its own or one that
  follows another role's (REQ-ASM-19). The versions of one track (REQ-PRT-03) count
  as one. When it plays at least four of them and
  more than half, that is a gap (REQ-ASM-05), and it says what takes the track
  further away: another seed, another blend or a pinned pattern.
- **Half at most:** so a benchmark gives way before it comes to that. A pattern of
  its, which with those it has given and those that come with this one
  (REQ-ASM-18) would be more than half, counts for a fifth: it is drawn only
  where no other fits nearly as well.
- **Why:** Dean, 2026-12-22, on the first track made from a brief: it "sounds too
  similar to the free remix, use parts completely differently". Its bass line and
  sound, its mix and four of its other six patterns were remix 1's, and nothing had
  said so. A track is known by its bass line, and mph's parts held only two; the
  figures of drums that Dean has passed make many more of them. A line written for
  its style has the style's own rhythm, so the first track to play it keeps it
  (2026-12-26). Notes that keep their order stay in the line's key, and in a figure
  turned by whole eighths a note between two eighths stays between two. Three
  patterns in common are anybody's kick, clap and hats, but four of the five in a
  drum and bass groove are one take's groove. Jungle and tech house have one 5-star
  take of Dean's each, which has a pattern for every role: it gave 14 to 19 of the 25
  in a jungle track, and 22 of 23 in tech house. With patterns beside them and the
  half, 1 track in 16 is still told so. Of 336 in the other twelve styles and their
  blends 4 had been, and now none is (2027-01-01). What Dean heard as the free remix was
  made of remix 1's parts: to an ear, two versions of a track are one. Counted apart,
  they gave a Detroit track up to 9 of its 13 patterns between them (2027-01-02).
- **Verify:** test, listen

### REQ-ASM-13: A brief's knobs
A brief turns a knob for a role, through the whole track (`[knobs.acid]`) or
in one section (`[knobs.climb.acid]`). A value is one of:
- a number, which holds: `accent = 0.9`;
- a list of values, which turns evenly from the section's first bar to its
  end: `cutoff = [240, 420, 900]`;
- a list of `[bar, value]` points, their bars counted from the section's
  first, which turns as they say. Two points on one bar are a jump:
  `cutoff = [[1, 420], [5, 1300], [5, 500], [9, 2600]]`.

Between two values a frequency turns evenly in octaves and anything else
evenly in its own units, as in a score (REQ-BEN-24, REQ-MIX-03). So a
frequency can't be 0: one that isn't from 10 to 30,000 Hz is an error that
names the knob. In a section that says nothing of a knob it goes on as the mix
moves it (REQ-ASM-15), or rests where its part left it, and while the voice
doesn't play it stays where the last section left it.

A knob goes to the first of these that has it:
1. the voice's own field: `gain_db`, `seconds`, `humanise`, or a chance
   (`drop`, `double`, `fumble`, `nudge_ms`, `maybe`; REQ-BEN-20). These only
   hold, but for a recording's `seconds`;
2. its strip's `highpass`, `lowpass`, `level` and `pan`;
3. a control of its synth, or of what plays its recording (`cutoff`, `rate`);
4. its strip's `resonance`, where its synth has none of its own, and the
   mix's sends by their names, for how much of the voice goes there
   (`echo = [-8, 0]`).

The mix's sends have knobs under their own names (`[knobs.air.echo]`): the
effect's settings, of which those that can move (REQ-MIX-06) may turn, and the
return's strip. `[knobs.climb.master]` turns the master's strip, and
`[knobs.master]` also holds its stages: `mono_below`, `warmth`, `glue` and
`clipper` (REQ-MST-09, REQ-MST-10). A knob that nothing has is a gap
(REQ-ASM-05), and so is a turn of one that only holds.
Each voice's comment says what was turned.
- **Why:** Dean, 2026-12-22, on Acid clave's first version: "We can get more
  twisty with the effects and acid knobs too." Which knob turns where is the track's own idea,
  so it belongs in the brief, by section, where a level-1 brief can say it in
  one line and Dean can change it.
- **Verify:** test, listen

### REQ-ASM-14: A full section is full
A beat leaves the room empty between its hits. In the section where the most
voices play, `mph assemble` looks for three things that fill it, and says
which of them nobody there plays:
- a **floor**: a line that goes under C3;
- a **middle**: a note above that held for half a bar or longer, or a
  recording that lasts as long;
- a **top**: hats, a shaker, a ride or a tambourine that between them play on
  eight steps or more of an ordinary bar (the median of theirs, since they may rest where
  a phrase turns, REQ-ASM-21), or a played loop of one.

A background that grows through its track (REQ-ASM-22) is none of them: it can hardly be
heard there.

It says so after the gaps (REQ-ASM-05), with what would fill it, and assembles
the track all the same. Where the form leaves the top to hats and a ride, with no
shaker or tambourine, a closed hat is drawn for it: one that plays on fewer than eight
steps of a bar counts for less (REQ-ASM-03), by the square of its share of them.
- **Why:** Dean, 2026-12-23: the tracks "sound cold, one dimensional and empty
  even though the beat is good". Between its hits, Acid clave's second version
  fell 23 dB, averaged over the octaves from 60 Hz up, where both remixes, which
  Dean loves, and a record Dean plays fall 15 to 17: it had drums and a 303, and
  nothing held (docs/research/warmth-and-depth.md). No mix or master puts back what
  nobody plays, and a brief can miss it at level 1, where no one listens before Dean
  does. Of 396 tracks of two styles, 13 had a closed hat that played only between the
  beats and nothing finer beside it (2026-12-26).
- **Verify:** test

### REQ-ASM-15: A mix moves with the track's sections
A mix's automation (REQ-MIX-03) was written over the bars of its own track, so it
is read by that track's form: the form part that shares a take with the mix, or
the one the mix names (`form`, REQ-PRT-01). In a track with that form, no longer
than it was, it moves exactly as it did there. In any other, each section of the
track moves as a section of the mix's own track did:
- **Which one:** the one most like it: by whether a kick or a break plays in
  both, how full each is beside the fullest of its own track and where each falls
  in it, and half as much by the roles they share. A voice takes its moves from the
  most alike of the sections its role was heard in, and the sends and the master
  from the most alike of them all. When the track has the mix's own form, made
  longer, each section moves as itself.
- **In a longer or a shorter section:** a move over in less than a bar (an echo
  thrown on a word, a breath before the drop) keeps its length and its place in
  the bar, and stays at the section's start or its end if it was there. A longer
  turn stretches or shrinks with the section, and its points keep their places in
  the bar and fall on lines of four bars where they fit.
- **Not when a part comes in:** a strip's level that was silent for a bar or
  longer isn't silent here, since when a role plays is the form's to say. It
  takes the level next to the silence.
- **A synth's knobs** (REQ-BEN-24) that a mix holds for a role turn the same way,
  for a voice that plays the synth they were turned on.

A background that plays all the way through doesn't move with the sections. It grows
(REQ-ASM-22).

The brief's own knobs go in last (REQ-ASM-13): they say what a knob does in their
sections, and in the others it goes on as the mix moves it. With no form to read
it by, a mix that moves holds each control at the middle (the median) of the
values it had. The score's comment and `--explain` say which section each of the
track's moves as.
- **Why:** a filter that opens over 240 bars means nothing in a track of 48, so
  until this slice a mix's moves were held still in every track but its own, and
  nothing in a track made from a brief moved but what the brief turned by hand.
  What carries over is what a mix does in a kind of section: the filter that
  opens in a build, the echo thrown at the end of a phrase, the tops that fall
  away in a break. It was also all that a track written by hand could do and one
  made from a brief couldn't (REQ-BRF-06).
- **Verify:** test, listen

### REQ-ASM-16: A track keeps its parts
`assembled.toml` also records what the seed drew for each slot, the tempo and the swing
the styles gave and the grid. Assembled again, a project keeps them while the brief
has the same styles, `sounds` and seed: a slot whose tags are the same plays the
same part, though new parts have come or stars have changed. So a change to the
brief changes what it is about and nothing else. A part that stood in for one
mph hadn't got (REQ-ASM-05) gives way as soon as one fits. Nor does a rule that came to
mph later change a part that the track had: its hats stay as loud as they were
(REQ-ASM-09), and its drums play the bars they played (REQ-ASM-21). `--fresh` draws every
part again, as another seed does, and then every rule holds.
- **Why:** each pull of mph brings parts and each rating changes stars, and either
  changes what a seed draws. So assembling a loved track again to turn one knob
  would have written another track over it: this slice's parts alone would have
  changed the tempo and the hats of Acid clave, which Dean gave 5 stars
  (2026-12-26).
- **Verify:** test

### REQ-ASM-17: A form and a mix that the parts can fill
A form counts in full (REQ-ASM-03) when every role it names has a pattern on the
track's grid and a sound that fit the brief's styles, of the sounds it allows, or a
part the brief pins. One with a role that nothing fits counts for half the square of the share of
its roles that are covered, so it plays only when no other comes near. A mix counts
by the share of the track's roles that it has a strip for.
- **Why:** a form is a cast as much as a plan. Acid clave's asks for a saxophone, a
  singer and a cello, which a brief for synths alone could only leave out or fake:
  at half the share itself, one brief in five for electro and acid house still drew
  it, with 16 of its 31 roles missing. The mix that Dean picked "for the production
  sound" is a duck and not one strip, since its take was a kick and a pad: a
  two-line brief for Detroit techno drew it for thirteen voices, and none of them
  had a place (2026-12-26).
- **Verify:** test

### REQ-ASM-18: Lines that go together
The lines of a track are drawn in the order it first plays them. Those that can't give
way, since the brief pins them or nothing else fits their role, count as there from
the start. Each line counts for less the more it clashes with those there already, of
other roles that play in some section with it, once all of them are in one key
(REQ-ASM-09): twice the share of the time they sound together in which a note of one
is a semitone above a lower note of another, whatever the octave. That share is taken with all of them and with each, and
the largest counts. A minor chord's own third over its ninth is no clash, as long as its root
sounds below them. So of two lines that fit equally well, one that clashes for a
quarter of the time is drawn half as often, and one that does for half of it only
when there is nothing else. Lines that one take played together don't count
against each other.

Some roles go together. One player's do, whose names are the same up to an
underscore: a pianist's hands (`piano_a`, `piano_c`), two halves of a string section,
the strokes of one pair of hands on the congas (`conga_open`, `conga_slap`). In a
track with a bass under its chords (the role `roots`), so does everyone who plays
them: the piano, the keys, the strings, the cello, the pad and the roots. Their
patterns go together when one take played both, or both have one name. Each after the
first is drawn from those that go with it, when there are any, so the first counts
for no more than the best of those does. A chord that some of its players have no
part of counts for less: for the share of them that has, cubed. And one chord is one
line, whoever plays it: the root in the cello is under the third in the strings.

Of two sounds that one take has for one role, a line gets the one that played notes as
long as its own there: the one whose longest note is the fewest doublings from the line's.
- **Why:** with one bass line a style, every line was heard with it before Dean
  passed it. With several, two bars of the root under two of the fourth can meet
  a chord that stays where it is, and nobody at level 1 listens before Dean does.
  Of the 648 pairs of lines that some style could draw together, 12 clash for
  more than 30% of the time they share, such as Acid clave's A flat chord over a
  pad that holds C minor (2026-12-26). A semitone above a lower note is the one
  interval that sounds wrong in every key and in every style here; the ninth
  under a minor third is what makes a house chord sound like one. Of 396 tracks of two
  styles, 8 still had stabs that clashed for up to half their time, with the only pad
  that fitted, drawn after them. A pad that rubs against every other stab does so for
  little of its own time, so its share alone said nothing (2026-12-26). Dean's jungle
  track has eight lines of one row of chords, and a piano with no bass under it that
  never meets the riffs. Drawn each by itself, one track got two chords of Acid clave's
  over a pad and a bass of two others (2027-01-01). Its two basses under the chords differ
  by 3.5 dB, the one that holds a bar being lower. The first jungle track that a brief made
  held its notes at the other's level, and its breakdown came out louder than the drop
  after it (-6.6 and -7.3 LUFS, 2027-01-01).
- **Verify:** test

### REQ-ASM-19: A line that follows another role's
A pattern that `follows` a role (REQ-PRT-01) plays the line which that role has in the
track, so many octaves over it: its notes, its rhythm and its accents, in the track's key
and in the rhythm the track gave it (REQ-ASM-12). It lets go of each note no later than it did
of the longest in its own take, so a bleep stays one. It follows what plays in the same section, or, where that role
rests, what it plays first in the track. It plays as it was written beside the very
line it was written with, when the brief pins it, and in a track without that role.
It is the other's line, so it says nothing of the key (REQ-ASM-09), never clashes
with the lines the other goes with (REQ-ASM-18), and isn't a beat that Dean knows by
itself (REQ-ASM-12).
- **Why:** in bleep and bass the bleep is the sub's own tune, octaves up, and a reese
  in jungle doubles the sub, so that a small speaker hears the bassline
  (docs/research/rave-production.md). Both of Dean's rave tracks do so, and as parts of their own
  those lines would have met another track's sub with a tune in another rhythm
  (2027-01-01).
- **Verify:** test, listen

### REQ-ASM-20: A sub drop falls alone
In each bar of a track where a `boom` strikes, its basslines (`sub`, `roots` and
`bass`) are silent, by the level of their strips, and come in with the next bar as the
mix has them. Whatever form the track has, and whatever its brief turns, they wait.
- **Why:** a boom is one long note that falls onto the note its bassline starts on, and
  both at once are one pitch twice. In the first bar of the drop they beat against each
  other: in a track from a brief the two together were up to 5 dB under the louder of
  them, and 5 dB over it a moment later (2027-01-01). Dean's two rave tracks wait a bar
  for it in their mixes, and a track with another form didn't, since a form says in which
  section a role plays and not how the first bar of it goes.
- **Verify:** test, listen

### REQ-ASM-21: A phrase comes round
A kick, clap, snare, closed hat or conga whose pattern is a single bar is written out
over a phrase of eight bars, and turns in it twice, each as its class does (REQ-BEN-22):

| part | in the fourth bar | in the eighth |
|---|---|---|
| kick | a ghost note on the last eighth, or, when its last stroke is that near the next bar, without that stroke | the same |
| clap, snare | a ghost note on the last sixteenth | a ghost note and a hit on the last two |
| closed hat | rests for the last eighth | rests for the last beat |
| conga | ghost notes where it rested in the last beat | ghost notes where it rested in the last two |

The other bars play as they were written, and a phrase starts with its section
(REQ-ASM-09). The score says of each voice how it turns. These go on as they are:
- a pattern of several bars, which goes somewhere already;
- one with a `ramp` or `velocities` of its own, which count its strokes;
- a backbeat that isn't on 2 and 4, or that picks up in every bar;
- what keeps time over the others: shakers, rides, open hats, bells and claves;
- a pattern the brief pins, every one with `played = false`, and one the track had before
  mph did this (REQ-ASM-16).
- **Why:** Dean, 2027-01-01, of a Jersey garage shuffle at 2 stars, one bar from start to
  end: "Don't repeat the same bar over and over for a phrase, make some variation". Most of
  the drums that passed first are one bar each, and a brief's track was made of them: in
  one of Detroit techno, 23 phrases of 30 were one bar eight times over, and in one of
  electro, all 19. The two rave tracks, which Dean gave 5 stars, have 7.8 and 5.5 different
  bars in eight (REQ-BEN-29): BM-RAVE-02 turns its kick and its clap in just these ways in
  every fourth bar, and BM-RAVE-01 its snare in the fourth and more in the eighth. Playing
  by chance (REQ-ASM-10) moves a few strokes of every bar alike, so it says nothing of
  where a phrase ends. The kick turns alike both times: it is the pulse, and one that comes
  round every four bars is one voice in more sections, which the sidechain needs, as it
  follows one (REQ-ASM-11).
- **Verify:** test (in the first tracks of every style, and of every two blended, no beat
  plays one bar more than three times in a row), listen

### REQ-ASM-22: A background grows through its track
Rain, a crowd, birds or the crackle of a record (the roles `place`, `crackle` and `far`)
is the air a track is in, not a part that comes in. One that plays in every section of
its track:
- **never stops, and never says the same again.** Each stroke of its pattern comes in as
  the last one goes, and is another: mph's own rain is other rain at every stroke
  (REQ-BEN-30), and a stroke of a recording goes on in it where the last one left off,
  and from another place once it is over. Its part says how much of it there is (`lasts`,
  REQ-PRT-01), and one that doesn't say plays as its part has it. A pattern that waits for
  longer than its recording lasts is struck twice as often, until it doesn't.
- **grows, by its strip.** Its level goes evenly from -34 dB at the first bar, where
  nobody can make it out, to -24 dB at the track's midpoint, where it can just be heard,
  and from there to +4 dB at the end, where it is heavy. Its low-pass opens as evenly from
  1 kHz to 16 kHz, or to where the mix has it if that is lower.
- **outlasts the last beat:** it stays as loud for one bar more, and is gone in the next.

So the level its mix gives it doesn't count, nor do the moves the mix makes of its level
and its low-pass. Its high-pass, its width and its sends do. A mix that moves either over
the bars of its own form keeps to that in a track with that form (REQ-ASM-15), since that
is how it was rated. The brief's knobs still go in last (REQ-ASM-13): `level` and
`lowpass` say what the strip does instead, and `gain_db` turns all of it up or down.

A background that comes and goes marks a scene, as Acid clave's rain does, and plays as
its mix has it. So does one that a track opens on alone, which is there to be heard.
- **Why:** Dean gave Hands in the fog 2 stars for its rain (2027-01-01): "The rain is too
  intense and comes in too predictably in a constant pattern. It would be more interesting
  if it started out light in the track, hardly noticeable until the midpoint of the track,
  and then heavy at the end." And of its first block: "With foley like this background rain
  it is better to start at an (only just) inaudible level and slowly build suspense by
  increasing in domination. Half way point it should be only just discernable. Play with
  frequency filters or other effects in an equally gradual manner." Its rain had been
  loudest in the first 32 bars, where only hands play: a fifth of all that was heard there,
  and the same 14 seconds of it came back every 15 with a hole between. The numbers are
  from a model of what a listener can make out (docs/research/rain-and-backgrounds.md),
  eight bars at a time. One line fits tracks as unlike as Hands in the fog, a dub techno
  and a West African one: in each the rain is at or under the level at which it can be
  heard for the first 80 bars of about 200, a few dB over it in the quiet section around
  the midpoint, and half of what is heard in the last eight bars.
- **Verify:** test, measure (`scripts/heard.py`), listen

## Later in #79

These come with their own spec items in later slices of #79:
- a runner on Dean's Mac that runs named jobs (`scripts/mac-check`,
  `scripts/renoise-check`, renders) for the repo's own branches and posts
  one line back to the pull request, in place of Remote Control for
  routine runs;
- gap reports written as GitHub issues;
- decision models such as Jev as level-2 choosers (which model, filter or
  effect to try next, which knobs to open), and a Surge XT search over
  every parameter from neutral, building on Init Saw (#87). #79 has the
  plan for both.
