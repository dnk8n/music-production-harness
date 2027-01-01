# Projects

**Status:** built

A project is a folder of scores that are judged together: the benchmarks of
one kind (drum patterns, a sidechain test) or the blocks of one track (a
remix). Dean's projects ship with the repo as examples. Anyone who clones it
can turn them on or off, copy one to make it their own, and keep projects of
their own beside them.
Implementation: `src/mph/bench/projects.py` (finding projects),
`src/mph/bench/fill.py` (placeholder sounds) and
`src/mph/bench/project_commands.py` (`mph projects`).

```
examples/projects/<project id>/   Dean's projects, in the repo (text only)
  project.toml                    name, what it is, its spec, what it needs
  README.md                       what Dean thought of it, and how to hear it
  BM-....toml                     its scores (REQ-BEN-04, spec/components/tracks.md)
<your folder>/<project id>/       your own, in [projects].folders
```

### REQ-PRJ-01: A project is a folder
A project is a folder that holds a `project.toml` and the score of each of
its benchmarks, one `<benchmark id>.toml` each (REQ-BEN-04). `project.toml`
gives the project's `name`, which the listening page groups by (REQ-BEN-11),
and may say what the project is (`about`), where its benchmarks are
described (`spec`), what it needs that the repo can't hold (`needs`) and what its
finished tracks say about themselves (`[release]`, REQ-MST-12). The
folder's name is the project's id. Its brief, `brief.toml`, and
`assembled.toml` (spec/components/briefs.md) are not scores. A score may leave out its `project`, and
then it belongs to its folder's. A score that names another project is
refused, and so is a benchmark id found in two projects of the same kind
(two examples, or two of the user's own).
- **Why:** a folder per project is something a person can read, copy,
  share and turn on or off without mph, and a name given in one place can't
  disagree with itself.
- **Verify:** test

### REQ-PRJ-02: Dean's projects are examples
Every project Dean and the agents made lives in `examples/projects/`, in a
folder named by its project id: lower-case words joined by hyphens, as
REQ-FBK-08 makes them. Each spec section that describes benchmarks has an
example project of the same name, even before any of its scores exist, so a
planned benchmark already has a place. Only text goes there: scores, project
files and notes. Renders, Renoise songs and sounds stay in `data_dir`, and a
score names a sound it pins by its hash (REQ-BEN-16), never by a copy.
- **Why:** Dean, 2026-11-21: anyone who clones the repo should be able to
  learn from Dean's projects and render a demo of them, and no binary render
  may reach git.
- **Verify:** test

### REQ-PRJ-03: Inherited projects can be turned off
`[projects]` in the config says which example projects are on: `examples =
true` (all of them, the default), `false` (none, a clean slate) or a list of
project ids. `folders` lists folders that hold the user's own projects.
mph lists, renders, serves and answers about only the projects that are on,
and shows the spec's planned benchmarks only for example projects that are
on. A project of the user's own that has a benchmark id an example also has
is used instead of that example. `mph projects list` shows every project,
on or off, with its benchmarks and what it needs.
- **Why:** Dean, 2026-11-21: a new user can start from a clean, personal
  slate, or look through Dean's projects and reuse them.
- **Verify:** test

### REQ-PRJ-04: Reuse a project by copying it
`mph projects copy <project> [--to FOLDER]` copies a project's text files
(`.toml`, `.md` and `.txt`), those in its subfolders too, such as its match
files in `matches/` (REQ-MAT-01), into a folder of the user's own: `--to`,
or else the first of `[projects].folders`. Hidden files and folders stay
behind. It never overwrites a file, never writes inside a source
(REQ-CAT-01), and says how to keep the copy and the example apart.
- **Why:** reuse starts from a copy the user owns and can change, while the
  example stays as Dean left it. Until 2026-12-25 only the top of the
  folder was copied, so the free remix's copy lost the seven match files
  that fitted its synths to recorded drums and a horn (issue #102).
- **Verify:** test

### REQ-PRJ-05: Placeholder sounds from free sources
`mph projects fill [project ...]` lists each sound the projects that are on
need and the catalogue can't give (REQ-BEN-05): every role and form a voice
asks for, what it plays meanwhile (a synth, or nothing, so it can't render)
and what mph would look for. With `--yes` it downloads up to `--limit`
sounds for each from a free source: Freesound with the user's keys, or the
Internet Archive. It takes only CC0, public domain and CC-BY sounds
(REQ-CAT-07) of the right length for a one-shot or a loop, labels each with
the role it was found for, analyses them, and says what is still missing.
A sound whose score says where it came from (`from`, REQ-BEN-16) needs no
search: it is listed by its id there and fetched by that id, whatever its
length, as long as its licence is still one of those. `--limit` doesn't count
it. Where a Freesound original is in a format that SuperCollider can't play, such as
MP3, its OGG preview is fetched instead, even beside an original that is here.
A voice that plays a recording (a clip, REQ-TRK-02) can't be filled, so the
list names the recording it needs.
Where there are no keys, as in a cloud copy, `scripts/freesound_previews.py`
fetches the public previews of Freesound sounds named by their numbers, and
records each as a download of that sound, so a score that says it came `from`
there plays it (REQ-BEN-16).
- **Why:** a demo of Dean's projects should render from a fresh install with
  real sounds, not only synths, without Dean's sample packs. Free,
  publishable placeholders do that, and the user can swap in their own later.
  A track made of free sounds should play the very ones Dean heard, and any
  spoken line of the right length is no stand-in for its words (2026-12-22).
  One of Rave roots' 18 recordings, its crowd, is an MP3 at Freesound: with
  Dean's sign-in it was fetched, could never play, and a synth played in its
  place, though anyone without a sign-in heard the crowd (2026-12-30).
  Dean asked to hear tracks while the Mac was out of reach (2026-12-26), and
  only the previews let a cloud copy play their recordings.
- **Verify:** test

### REQ-PRJ-06: Doctor and status see the projects
`mph doctor` says how many projects are on, and reports each problem with
them with its fix: a folder that isn't there, a broken `project.toml`, a
score that names another project, or a benchmark id in two projects.
`mph status` gives a one-line count.
- **Why:** a broken or missing project should show at a glance, not later
  as a benchmark that has gone missing.
- **Verify:** test

### REQ-PRJ-07: A fresh clone renders a finished track
A fresh clone, with uv, SuperCollider and nothing else (no config, no
samples, no Renoise), renders the free remix of Love Train with `mph bench
render BM-LTFS-05`: its SuperCollider take, mastered by mph's limiter to the
club master's loudness (REQ-MST-08), every check passing, delivered as
48 kHz / 24-bit AIFF (REQ-AUD-03). The takes that need Renoise are skipped
with a line that says so, and `mph doctor` warns about Renoise rather than
failing (REQ-DOC-03). The README is the shortest path from a clone to that
file in a folder of the user's (`mph bench export`, REQ-FBK-09), and
docs/getting-started.md the whole guide. Other free and open-source engines
are to be set up the same way, outside the box (issue #92).
- **Why:** Dean, 2026-12-13: "The readme should be be the shortest set of
  instructions to have a freshly rendered track in their filesystem", which
  "will today render Supercollider version out of the box unless they
  configure renoise (not everyone needs to as they might not have the
  license)". A clone with no config rendered it, mastered, in 4 minutes in
  a cloud copy, every check passing (2026-12-13). On Dean's Mac, the
  README's commands as written, from a clone with an empty home folder,
  gave the file in Documents in about 3 minutes, Python's packages
  included, with the same score hash and loudness.
- **Verify:** measure (the README's commands, as written, on a fresh clone),
  test (the doctor warns about a missing Renoise)

### REQ-PRJ-08: One prompt to a track of your own
Someone with a Mac and an AI agent that works in a terminal (Claude Code,
or another that reads a repo's instructions) can ask it in one prompt to
install mph from a URL, this repo or a fork of it, and make a track in a
genre, such as "Install https://github.com/you/music-production-harness and
use default settings to create a forest psytrance track". The README and
`AGENTS.md` send the agent to `.claude/skills/new-track/SKILL.md`, which
takes it from nothing to a rendered track of the user's own:
- install what a render needs (REQ-PRJ-07), clone the URL and check the
  setup with `mph doctor`;
- write a config with Dean's example projects off (`[projects] examples =
  false`), a folder for the user's projects (`~/Music/mph-projects`) and one for
  their parts (`~/Music/mph-parts`, REQ-PRT-02), so the user goes straight to
  their own track; `examples = true`, or a list, brings the examples back
  whenever they like (REQ-PRJ-03);
- write the prompt as a brief (REQ-BRF-06), in a project of the user's own
  (REQ-PRJ-01). Where mph's parts cover the genre, there is nothing else to write;
- for any other genre, research it (tempo, form, groove, sounds, mix and loudness),
  write what it found, with its sources, into the project's README, and make only
  the parts that the brief's check lists;
- start those from what mph knows (each part played and syncopated by its class,
  REQ-BEN-20 and REQ-BEN-22; the club master, REQ-MST-06; the rest of the
  spec), and where the genre asks otherwise, such as a psytrance bass's
  straight sixteenths or a louder master, override it in the part or the
  brief and say why there and in the README;
- assemble the track, and render a short block of its fullest section first,
  then the whole of it, in SuperCollider, or in Renoise too if the user has it,
  until every check passes; then export it as a bundle (REQ-FBK-09) to the
  user's Documents and ask them to listen, rate and say what to change.

"Default settings" mean mph's defaults: no samples (every sound
synthesised), SuperCollider, the club master, 48 kHz / 24-bit AIFF.
- **Why:** Dean, 2026-12-13: "users might also quickstart in a different
  way. They should be able to get the complete project up locally on their
  side with a simple prompt on their Claude, e.g. 'Install
  http/ssh://path/to/fork/of/mph and use default settings to create a
  forest psytrance track'. This should be enough to setup fresh from their
  laptop, making use of all we have learned wrt syncopation, mastering.
  Their Claude or other agent is free to e.g. learn some forest psytrancs
  information and apply/override existing knowledge. With this route they
  skip the free remix and out of the box projects and go straight into
  their track project, they have an option to later include starting
  projects."
- **Verify:** inspect (the skill covers every step above); measure (its
  steps, followed from a fresh clone with an empty home folder, give a
  project of the user's own whose takes render and pass every check)
