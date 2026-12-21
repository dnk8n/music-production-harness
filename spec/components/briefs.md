# Briefs: projects assembled from a brief

**Status:** draft (ADR-0017; built in slices under issue #79: REQ-BRF-01 to
03 and REQ-PRT-01 to 03 built)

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
`[projects].folders`, its id lower-case words joined by hyphens.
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
| `key` | such as `"A minor"` | the styles' keys, by seed |
| `form` | a form part's id, or sections written out, such as `["intro 16", "groove 32"]` | the styles' forms, by weight |
| `length` | bars, or minutes such as `"6:30"` | the form's |
| `sounds` | `synth` (every sound synthesised), `library` (the catalogue's) or `free` (cleared placeholders only, REQ-PRJ-05) | `synth` |
| `engines` | `supercollider`, `renoise` | `["supercollider"]` |
| `master` | `club` (REQ-MST-06) or `streaming` | `club` |
| `played` | played, not programmed (REQ-BEN-20) | `true` |
| `block` | the bars of the first block | the form's first full groove, 16 to 32 bars |
| `[parts]` | pinned parts: a part's id for a role, everywhere or in one section (`bass = "..."`, `drop.lead = "..."`) | none |
| `[knobs]` | knob values Dean kept (REQ-PRT-04), by role and parameter, everywhere or in one section | none |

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
`mph brief check [project]` reads a brief, validates it against the schema
and lists what the parts can't supply for it: a style no part is tagged
with, a role the form needs that has no part in the brief's meter, a pinned
part that doesn't exist, a source the catalogue hasn't got, an engine that
isn't installed. Each gap says what would fill it. It calls no model, makes
no network request and writes nothing, and it exits non-zero only when the
brief can't be assembled at all: it breaks the schema, a pinned part
doesn't exist or is of another kind or role, its source isn't in the
catalogue, none of its engines is installed, or there isn't a single part
to play. Any other gap gets a stand-in or leaves a role out (REQ-ASM-05).
mph plays four beats to the bar, so a brief's meter is 4/4.
- **Why:** Dean sees what a brief asks of mph that it doesn't know yet
  before anything is made, in the terminal or in Booth (REQ-UX-16, step 4),
  and a gap found early costs nothing.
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
- **Verify:** test (with fakes: a level-1 run imports no HTTP client and
  calls no model; a level-2 run refuses an endpoint off the computer)

### REQ-BRF-05: Each run is logged
Each `mph assemble`, and each step an agent takes for a brief at level 2 or
3, adds a line to `briefs.jsonl` in mph's data folder: the time, the
project, its level and seed, the parts chosen (by id and hash), the gaps,
and for an agent's step what it was for, which model took it and the
tokens it used where they are known. `mph brief log [project]` prints them.
- **Why:** #79 is judged by agent steps per brief (none at levels 1 and 2),
  tokens per rated block and the time from a brief to its first render, and
  those need a record. It stays out of git, as the catalogue does.
- **Verify:** test

### REQ-BRF-06: One prompt goes through a brief
Once `mph assemble` is built, the `new-track` skill (REQ-PRJ-08) first
writes the person's prompt as a brief at level 3, then runs `mph brief
check` and `mph assemble`, and writes by hand only what the gap report
lists, each as a part. Its research on the genre goes into those parts
(their styles, tags and why) as well as into the project's README.
- **Why:** today the skill writes each project by hand, so every track
  costs a whole conversation. Through a brief, a second track in the same
  genre needs no agent at all.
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
  was made; or `made`: who made it and how (a level-3 agent in a PR, a
  level-1 method);
- `bpm` and `bars`: the tempo it was played at and how many bars it lasts,
  and a pattern's `swing` if its take swung;
- `why`: a line on what it is for, as a pinned sound has (REQ-BEN-16);
- `body`: what it holds, as a score writes it (REQ-PRT-02).

A part holds only text: it names a sound by its catalogue hash, or by role
and words (REQ-BEN-05), and never holds a copy.
- **Why:** Dean, 2026-12-05: parts are data files in the repo, reviewed and
  versioned like the scores, and in every fresh clone (REQ-PRJ-07). Where a
  part came from, and the stars it earned there, say how far to trust it.
- **Verify:** test

### REQ-PRT-02: The kinds of part
| Kind | Holds | Written as |
|---|---|---|
| `pattern` | one role's notes, for a meter and a number of bars, with its syncopation class (REQ-BEN-22) | a score's voice table without its sound or mix: `grid` or `notes` and their rows, or `phrases`, and its feel (`drop`, `double`, `fumble`, `nudge_ms`, REQ-BEN-20) |
| `sound` | how a role sounds: a SuperCollider synth and its settings, a Surge XT patch as REQ-REN-15 writes it (Init Saw, its routings and the knobs turned), or a pick from the catalogue | a voice's `sound`, `params`, `seconds`, `gain_db` and `renoise`; `pitched` says whether it plays notes |
| `mix` | channel strips, sends, automation and the sidechain (REQ-MIX-01 to REQ-MIX-03, REQ-BEN-12), and the master | each role's `mix` and `automate` under `voices`, and a score's `[sends]`, `[sidechain]` and `[master]` tables |
| `form` | sections and their bars, which roles play in each and how hard, cues and phrases (REQ-TRK-01, REQ-TRK-07, REQ-TRK-08), and the moves between them | a score's `sections`, with roles where a score has voices |

A part's body is what a score holds, so a part written into a score plays
as it did in its take. A test loads every part into a score. Heard on its
own, a part gets stand-ins for what it lacks, each a SuperCollider synth
for its role: a sound for a pattern, a pattern for a sound (notes if it is
pitched, a pulse if not), and both for each role a mix or a form names. A
pattern's meter is 4/4, as every score's is.
- **Why:** parts reuse the score format, so there is nothing new to learn,
  check or render, and any part can be heard on its own.
- **Verify:** test

### REQ-PRT-03: A passed take becomes parts
`mph parts backfill [project ...]` turns each passed take (3 stars or more,
REQ-FBK-02) of the projects that are on into parts: each voice's pattern
and sound, the take's mix, and a track's form. A part whose body is already
there isn't written twice: the take is added to its sources. It writes only
under `parts/` or the user's parts folder, and says what it wrote. It runs
where the ratings are, on Dean's Mac (REQ-PRC-06), and its parts reach the
repo by a pull request like any other change. `--own` writes into the
first of `[parts].folders` instead.

A take's variant is applied first, so each part is what Dean heard: its
changes to the voices, sidechain and master, a plug-in only in the Renoise
take, and the sound the take actually played, pinned by its hash when it
came from the catalogue (REQ-BEN-16). A voice that plays a recording's
clips gives no parts. A part takes its styles and tags from its score's
`styles` and `tags`, top-level keys that only parts read (an excerpt's from
its track), so each of Dean's scores says the styles its takes fit.
- **Why:** the library is half built already: each take Dean passed is a
  small, tested pattern, kit or mix with Dean's stars on it, and a
  remix's whole-track score is a form. Dean passing a take is what makes it
  worth reusing.
- **Verify:** test

### REQ-PRT-04: Parts declare their knobs
A part may declare parameters, each with a value, a range, a unit and the
fields of its body it sets (the swing, a voice's `drop`, a strip's level, a
filter's cutoff). An assembled score carries each knob's value and the part
it belongs to. A knob turned in Booth renders the take with the new value
and changes no file (REQ-UX-17); a value Dean keeps goes into the brief's
`[knobs]`, so it stays when the project is assembled again.
- **Why:** most of Dean's notes on a take ask for more or less of
  something (#79). A knob answers them with a render instead of an agent's
  turn, and the brief stays the one place a project's choices are kept.
- **Verify:** test

## Assembling

### REQ-ASM-01: Assemble writes the project
`mph assemble [project]` reads the project's brief and writes, beside it,
`project.toml` (REQ-PRJ-01), the whole track as `BM-<CODE>-05.toml` and its
first block as `BM-<CODE>-01.toml`, an excerpt of the track (REQ-TRK-03),
as the `new-track` skill lays a project out. For each section and role the
form asks for, it takes a part of each kind it needs, fits it (REQ-ASM-03)
and writes it into the score, with a comment that names the part and its
hash. It calls no model and makes no network request, at any level.
- **Why:** the project comes out the same whoever chose its parts, so it
  renders, is checked and plays in Booth as any score does, and a part made
  later fits in without an agent.
- **Verify:** test

### REQ-ASM-02: The same brief gives the same project
The same brief, seed, parts and stars give the same files, byte for byte.
Another seed gives another project that still meets the brief.
`assembled.toml`, beside the brief, records the parts (by hash) and stars
the files were made from, and each file's hash, so an assembly that comes
out different later says what changed: a part, a star or the brief.
- **Why:** repeatable by default (ADR-0016): comparing two assemblies hears
  the change, not chance, and "another one" is a seed anyone can see and
  undo.
- **Verify:** test

### REQ-ASM-03: How a part is chosen and fitted
For each slot the candidates are the parts of the right kind, role and
meter. Each is scored by how well its styles fit the brief's blend, by its
stars (the catalogue's stars for takes that played it, where there are any,
or else the stars it recorded) and by the tags the brief or the form asks
for. A pinned part is taken as it is. The choice is drawn by seed from the
best few, weighted by their scores, so parts that fit equally well take
turns. The chosen part is then fitted: moved to the brief's key, played at
the brief's tempo, cut or repeated to the section's bars, with its knobs set
from the brief. At level 1 mph's own methods may also vary a part
(statistics or evolutionary search over its notes, seeded, scored against
the measurements and the stars), and the score names each variation as one.
- **Why:** styles, stars and tags are what Dean and the backfill know about
  a part. Drawing from the best few gives variety without straying from
  what Dean passed, and the seed makes it repeat.
- **Verify:** test

### REQ-ASM-04: Explain the choices
`mph assemble --explain` prints, for each section and role, the part it
chose, the take that part came from and its stars, its score against the
brief and the runners-up; and for each gap, what was asked for and what
stands in. It writes nothing.
- **Why:** Dean can see why a track sounds as it does and pin a part or turn
  a knob, and an agent reads the gaps instead of working the reasons out
  again.
- **Verify:** test

### REQ-ASM-05: Gaps and stand-ins
A gap is a slot that no part fits: a style no part is tagged with, a role
or meter with no parts, a sound the brief's `sounds` rules out. The
assembler fills it with the nearest part it has, letting go of the styles
first and the tags next, and names it as a stand-in in the score's comment,
in `--explain` and in the log (REQ-BRF-05). A slot with no part of its kind
and role at all leaves that role out, and says so. A level-1 brief stops
there; at level 2 a local agent loop, and at level 3 Claude, may make the
missing part (REQ-ASM-06).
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
change: as a pin or a knob in the brief, or as a part. `--force` overwrites
it.
- **Why:** Dean or an agent may fix a score by hand, and assembling again
  must never lose that unseen; the brief and the parts are where such a
  change lasts.
- **Verify:** test

### REQ-ASM-08: An assembled block passes
A block assembled from parts renders in SuperCollider, and in Renoise when
the brief asks for it, passes every check its takes have (REQ-BEN-03:
timing, levels, chokes, the sidechain's dip, loudness), and earns 3 stars
or more from Dean. The first is a 32-bar drum and bass block in a blend of
two styles, made from existing parts only (#79, slice 3).
- **Why:** the assembler is worth having only if what it makes passes, by
  the checks and by ear.
- **Verify:** measure, listen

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
