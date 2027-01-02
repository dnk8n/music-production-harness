# Getting started

This guide takes you from a fresh Mac to a mastered track in a folder of
yours, then through everything else mph can use: Renoise, your own samples,
free sounds from the web, and Claude. The [README](../README.md) is the
short version: six commands to a rendered track. With an AI agent such as
Claude Code, one prompt can do it all instead, and make a track of your own
in a genre you name: see the README's "Or ask your agent" and the
[`new-track` skill](../.claude/skills/new-track/SKILL.md) it follows
(REQ-PRJ-08). To learn mph one step at a time, take the
[tutorials](tutorials/README.md): a suite for each level, in grades that
start where this guide does and go on to briefs, Renoise, stems, Claude and
changing mph itself.

It assumes a Mac like Dean's ([reference-mac.md](reference-mac.md)): Apple
Silicon, macOS and some free disk space. mph runs on macOS; its code checks
also run on Linux (`scripts/cloud-check`). Everything here is safe to run
more than once. mph never writes inside your sample folders, keeps its own
files in one data folder, and keeps passwords and API keys in the macOS
Keychain only.

## 1. Clone the repo

Install [Homebrew](https://brew.sh) first, then:

```sh
brew install uv git
git clone https://github.com/dnk8n/music-production-harness.git
cd music-production-harness
```

There is nothing to build: `uv run mph ...` sets up its own Python and
packages the first time it runs.

## 2. Install and connect

### What every render needs

```sh
brew install ffmpeg
brew install --cask supercollider
uv run mph doctor
```

SuperCollider (3.13 or later) makes every sound of a SuperCollider take.
FFmpeg reads your samples, and decodes renders for the listening page.
`mph doctor` lists every tool mph knows, whether it's installed, and how to
install what's missing: `uv run mph install NAME` prints the steps for one
tool, and `--yes` runs the ones that can run unattended. A ✗ is something a
render needs; a ! is optional.

| Tool | Needed for | Install |
|---|---|---|
| SuperCollider 3.13+ | every SuperCollider take | `brew install --cask supercollider` |
| FFmpeg | reading samples; playing renders on the listening page | `brew install ffmpeg` |
| Renoise 3.5+ | Renoise takes: songs you can open and change by hand | a licensed app; `mph install renoise` says where |
| Surge XT | Renoise takes of the free remix, and of tracks from briefs that use its sounds; the Renoise template | `brew install --cask surge-xt` |
| sc3-plugins | extra filters some synths use | `mph install sc3-plugins` (by hand) |
| Demucs | separating a song into stems, for remixes | `mph install demucs --yes` |
| LuaJIT | the Renoise bridge's tests, for developers | `brew install luajit` |
| gh | sending a cover that Setart drew back to it | `brew install gh`, then `gh auth login` |
| SoX, Ollama, Tidal, UVR | optional extras | see `mph doctor` |

### Renoise (optional)

Renoise is the one paid tool, and you don't need it. Without it, every take
renders in SuperCollider (REQ-BEN-10, REQ-PRJ-07), and a take only Renoise
can make is skipped with a line that says so. With it, mph builds each take
as a Renoise song you can open and change by hand, and renders it there.
Install the bridge tool once, and again after updating mph, then restart
Renoise:

```sh
uv run mph renoise install
```

mph starts its own copy of Renoise for each render, and refuses to render
while a Renoise it didn't start is open, so save and quit yours first.

### Your samples (optional)

mph reads `~/.config/mph/config.toml` (or the file in `MPH_CONFIG`, or
`--config FILE`). With no config file, it uses the defaults: no samples, all
of Dean's example projects on, and the data folder
`~/Library/Application Support/mph`. To use your own samples, start from
[config/example.toml](../config/example.toml):

```sh
mkdir -p ~/.config/mph
cp config/example.toml ~/.config/mph/config.toml
```

Point `[[sources]]` at your sample folders, one table per folder:

```toml
[[sources]]
id = "dj-samples"
kind = "local"
path = "/Users/you/dj/samples"   # read-only: never written to
license = "commercial-pack"
```

Dean's own config, the one the examples were made with, is
[examples/config/dean.toml](../examples/config/dean.toml). Then build the
catalogue:

```sh
uv run mph catalogue scan      # index every source (read-only, incremental)
uv run mph catalogue analyse   # tempo, key, loudness, form; cached
uv run mph catalogue stats
uv run mph app /sounds         # search, play and layer sounds in Booth
```

The scan reads file names, folders and what each file says about itself
(tags, loop and sampler chunks) as labels, and the analysis measures the
rest. A first scan and analysis of a library like Dean's (about 4,000
sounds) takes a while; later runs only look at what changed.

![Booth's Sounds view, with the demo library](images/booth-sounds.png)

### Freesound (optional)

Freesound gives free sounds for placeholders (step 5). Make an app at
<https://freesound.org/apiv2/apply/>, then:

```sh
uv run mph secrets set freesound          # asks for each field, says where it is
uv run mph catalogue auth freesound       # once, in a browser: original files
uv run mph secrets list                   # what's set, never the values
```

Without the browser sign-in, Freesound gives its OGG previews instead of
the original files. The Internet Archive needs no keys. `mph secrets set
gemini` adds an optional AI reviewer, which falls back to a local Ollama
model.

### Claude (optional)

```sh
uv run mph mcp install    # once: read-only tools for every Claude Code session on this Mac
uv run mph mcp call overview
```

Claude Code sessions on the Mac can then look up sounds, labels,
benchmarks, renders, your ratings and ideas, and health, without being able
to change anything. In this repo, Claude follows [CLAUDE.md](../CLAUDE.md)
and the skills in [.claude/skills/](../.claude/skills/). The docs say
"Dean" because it is Dean's repo; on your own Mac, read it as you.

## 3. Render the example projects

Dean's projects ship with the repo in [examples/projects/](../examples/projects/),
as text only: scores, a `project.toml` and a README that says what Dean
heard and decided. No sounds or renders are in the repo, so every render is
made fresh on your Mac.

### Start with the free remix

```sh
uv run mph bench render BM-LTFS-05    # its master, to listen to
uv run mph deliver BM-LTFS-05         # the finished file, checked and tagged, with all that made it
```

BM-LTFS-05 is the whole of
[Love Train remix 1 for everyone](../examples/projects/love-train-remix-1-free-synthesised/README.md):
8 minutes of Detroit techno with every sound synthesised, so it renders
from any fresh clone, and every render of it is `licence:clear`. Its parts
are played, not quantised: notes pushed ahead of the beat, and a few left
out, doubled or fumbled, by chance drawn from the score's seed
(docs/research/syncopation-by-instrument.md). It is mastered for a DJ
playing it out on club gear, at about -11 LUFS with true peaks under
-0.3 dBTP (REQ-MST-06): Dean found that master "far superior" to the
streaming one.

Without Renoise you get its `supercollider` take, which mph
masters itself to the same loudness (REQ-MST-08). With all of its stems and every
check that took about 3 minutes on Dean's Mac from the clone to the file in
Documents, Python's packages included, and it takes less without. With Renoise
and Surge XT you also get its Renoise takes: `renoise` (the club master,
with Dean's Surge XT voices), `club-glued` (the same with a compressor before
the limiter), `streaming` (-14 LUFS) and `as-written` (the parts as written, for
reference). A Renoise take of the whole track takes about 40 minutes in full on
Dean's Mac. Keep the Mac awake and its lid open, on the charger: sleep pauses a
render ([reference-mac.md](reference-mac.md)).

`bench render` makes a **trial**: the master alone, as a 48 kHz / 24-bit AIFF,
with the checks a master can answer (its loudness, its true peaks, nothing
clipped, a mono low end) and a line on its shape. `--stems` renders the take in
full: each voice alone too, and every check (timing to the millisecond, swing,
chokes, a second render that must match bit for bit, leaving out any sound that
plays by chance). `mph deliver` hands over the take you heard, with no new render
when nothing has changed since, and refuses one that fails a check. It takes
`--stems` too, and in Booth **Render stems** makes them on a take's page
(REQ-BEN-26, REQ-MST-02, REQ-UX-03). Each command prints its measurements and where
the files are.

### Then the rest

```sh
uv run mph projects list
uv run mph bench list
uv run mph bench render --all        # everything that's on; skips resolved takes
uv run mph bench render BM-DRUM-01   # every take of one benchmark
uv run mph bench render BM-DRUM-01 --variant synth-kit --stems   # just one take, with every check
```

```text
  on     acid-clave                            2 benchmarks  Acid clave  (example)
  on     bass                                  1 benchmark  Bass  (example)
  on     delivery-and-professional-qa          1 benchmark  Delivery and professional QA  (example)
  on     drum-patterns                        12 benchmarks  Drum patterns  (example)
  on     effects                               0 benchmarks  Effects  (example)
  on     hands-in-the-fog                      2 benchmarks  Hands in the fog  (example)
  on     love-train-remix-1-detroit-x-jersey   5 benchmarks  Love Train remix 1: Detroit x Jersey  (example)
  on     love-train-remix-1-free-synthesised   5 benchmarks  Love Train remix 1, free: synthesised  (example)
  on     north-star                            2 benchmarks  North star  (example)
  on     rave-roots                            2 benchmarks  Rave roots  (example)
  on     sidechain                             1 benchmark  Sidechain  (example)
  on     vocals                                0 benchmarks  Vocals  (example)
33 benchmarks on. `mph projects show NAME` says what a project is and needs. Turn examples on or off with [projects] in your config (spec/components/projects.md).
```

From a fresh clone with no samples and no Renoise, `render --all` took
12 minutes in a cloud copy that was busy with other work (2026-12-23): 59
SuperCollider takes of 23 benchmarks passed every check of a trial, and the 35
Renoise takes were skipped. Five benchmarks say what they need instead, and
the command exits 1 for them: remix 1 itself (BM-LTDJ-01 to 05) plays stems of
the song, which you make from your own copy (its README says how). Drums with
no samples play SuperCollider's synths, the breakbeat of BM-DRUM-09 too, so
they sound like a drum machine until you add yours.

A project with no benchmarks yet holds a plan: `mph projects show` lists
the benchmarks its spec section describes that have no score yet.

## 4. Listen, and save a copy

```sh
uv run mph bench serve      # opens the listening page
```

Booth, the app that will replace this page, is being built (issue #31):
`uv run mph app` opens it on its Inbox, the takes waiting for your ear and
the long work that runs or has ended. There you hear, compare and rate
takes, render a take from its page, search, play and layer your samples,
add ideas and see mph's health. `uv run mph app --demo` shows it with a
made-up library, without touching yours.

![Booth's Inbox, with the demo library](images/booth-inbox.png)

![Booth's benchmark view, with the demo library](images/booth-benchmark.png)

It fits a phone's width too, and follows the system's dark mode:

![Booth on a phone, in dark mode](images/booth-phone-dark.png)

Every rendered take of every benchmark is there, grouped by project, to
play and switch between. The page plays each take at the loudness of the
quietest, so a louder one doesn't win by being louder, and shows its
measurements, the sounds it used, and each sound's part on its own.

![The listening page](images/benchmarks-page.png)

**Save a copy** sits under the player while a take plays, and beside each
take in its list. It saves the take as a bundle, one zip named for the
benchmark and take; **audio only** beside it saves just its AIFF. In Chrome
or Edge it asks where to save, and says how far along it is; in Safari and
Firefox it downloads. The command line does the same, as a folder:

```sh
uv run mph bench export BM-LTFS-05                        # every take, to ~/Documents
uv run mph bench export BM-LTFS-05 --variant supercollider --to ~/Music/mph
uv run mph bench export BM-LTFS-05 --render c30ef53ad294e80f   # any render still kept, by its hash
uv run mph bench export BM-LTFS-05 --audio-only           # just each take's AIFF
```

A copy is for you, and has everything in it. A finished track is delivered instead,
which is for others: its file is named for its title and tagged for a DJ's player, and
goes with as much of that bundle as may be passed on.

```sh
uv run mph deliver BM-LTFS-05
```

Any recording the take plays, from Freesound or from your own library, is private, and so
is its stem: a delivery leaves them out, and lists where each one is. `--contents` shows all
that it can hold and what of it goes in, `--include` and `--exclude` change that, and
something private goes in once you confirm that you may pass it on (REQ-REL-11 to
REQ-REL-13).

What the file says about itself comes from `[release]` in the project's
`project.toml`, then `[release]` in your config, where your artist name, label
and cover go; mph fills in the tempo and the year, and says what nobody has set
(REQ-MST-02, REQ-MST-12;
[the tutorial](tutorials/level-1/grade-06-a-whole-track.md#7-deliver-it)).

To release it, press **Finalize** beside a mastered take in Booth. It asks for what a
DJ's player shows, draws covers from the track to choose from or takes your picture, has
the text for its Bandcamp page ready with every sound credited, has one table for what goes
into the bundle, and saves all of it as one zip (REQ-UX-18;
[the tutorial](tutorials/level-1/grade-06-a-whole-track.md#8-release-it)).

A copy's bundle holds the take as it was made (the AIFF, its master, its stems if it was
rendered in full, each sound alone, its report), what made it, and what it takes to
change it (REQ-FBK-09):

| In the bundle | What it is |
|---|---|
| `README.md` | what the take is, what each file is, and how to open, change and render it again |
| `<id>.xrns` | a Renoise take's song, its samples and plug-in settings inside: open it in Renoise |
| `supercollider/` | a SuperCollider take as code: `sclang <id>.scd` there renders it again without mph, sample for sample, before mph's limiter (REQ-BEN-23) |
| `samples/` | the sound files the take played, and the files mph made them from |
| `project/` | its project as it was rendered, to render it again with mph |

Save a take you want to keep: mph keeps only the newest render of each take,
and makes it again when needed (spec/components/retention.md). `export`
never overwrites: a different take with the same name is saved beside it as
"name 2", and the same take already there isn't saved again.

On the page you rate each take 0 to 5 stars (3 or more is a pass) and mark
it resolved or unresolved, with notes. A resolved take renders again only
with `--force-rerender`; an unresolved one renders again once its score,
the render code or its sounds change, and agents find it through the
`feedback` tool. A take rated a pass keeps the sounds you heard.

![Rating a take](images/take-rating.png)

You can add ideas there too: a new project, benchmark or take, which an
agent can then build.

![Adding an idea](images/project-idea.png)

Your takes won't sound exactly like Dean's: scores with samples pick from
your sounds, not Dean's, though the measurements still have to pass. Your
ratings and ideas live in your catalogue (`catalogue.sqlite` in the data
folder) and nowhere else, so back that file up. `uv run mph prune` shows
what can be freed and deletes nothing; `--yes` deletes it.

## 5. Fill what your library lacks

The scores ask for sounds by role (a kick, a closed hat, a breakbeat loop)
and pick the best match from your catalogue. Where your catalogue has none,
a drum plays a SuperCollider synth instead, and a few voices can't play at
all (a ride, a breakbeat). `mph projects fill` shows what is missing, and
with `--yes` downloads free placeholders for it:

```sh
uv run mph projects fill                  # the list; downloads nothing
uv run mph projects fill --yes            # Freesound, 2 sounds per missing kind
uv run mph projects fill drum-patterns --yes --from archive --limit 3
uv run mph catalogue credits              # who made each sound, and its licence
```

It makes one search per missing kind of sound, takes only CC0, public domain
and CC-BY sounds of the right length, labels each with the role it was found
for, and analyses it so the next render finds it. CC-BY sounds need their
credit if you ever publish a render. Recordings can't be replaced by a
placeholder: the Love Train remix plays stems of a commercial song, and its
README says how to make them from your own copy. Its free version needs
neither.

## 6. Start your own projects

`[projects]` in the config decides which of Dean's example projects you see,
and where yours are:

```toml
[projects]
examples = true                       # all of them (the default)
# examples = false                    # none: a clean slate
# examples = ["drum-patterns", "sidechain"]
folders = ["~/Music/mph-projects"]    # your own projects, if any
```

A project is a folder with a `project.toml` and one score per benchmark
([spec/components/projects.md](../spec/components/projects.md)):

```sh
mkdir -p ~/Music/mph-projects
uv run mph projects copy drum-patterns --to ~/Music/mph-projects
```

Add the folder to `[projects].folders`, change the copy, and render it. A
copy keeps the example's benchmark ids, so mph uses your copy instead of
Dean's; rename a score file and the `id` inside it to keep both. To start
from nothing, write a `project.toml`:

```toml
name = "My grooves"
about = "What this project is for."
needs = "What it needs that the repo can't hold, or nothing."
```

and a score next to it, named after its benchmark id plus `.toml`. An id
has the same form as Dean's BM-DRUM-01: `BM`, two to five capital letters
and two digits, joined by dashes. The score format is in
[spec/components/benchmarks.md](../spec/components/benchmarks.md), and the
scores in `examples/projects/` show every feature. Set `examples = false` to
see only your own. `uv run mph status` shows your setup on one screen.

## Where things are

| What | Where | Kept by |
|---|---|---|
| Spec, code, tests, docs, example projects | this checkout | git |
| Your config | `~/.config/mph/config.toml` | you |
| Your own projects | the folders in `[projects].folders` | you (a git repo of your own works well) |
| Copies of takes you saved | `~/Documents`, or where you chose | you |
| Catalogue, ratings and ideas | `<data_dir>/catalogue.sqlite` | you: back it up |
| What you typed for a release, your picture and the covers drawn | `<data_dir>/releases/` | you: back it up |
| The stems, songs and cached sounds that a release left out | `<data_dir>/releases/<id>/private/` | mph; only those of the newest release of each take |
| Downloads, cache, stashes, mph's copy of Setart | `<data_dir>/downloads/`, `cache/`, `stashes/`, `setart/` | mph; rebuildable |
| Renders and their reports | `<data_dir>/renders/` | mph; only the newest of each take |
| Renoise jobs and scratch songs | `<data_dir>/renoise/` | mph; throwaway |
| Passwords and API keys | the macOS Keychain | `mph secrets` |
| Logs of the Mac checks | `~/Library/Logs/mph/` | mph |

`data_dir` is `~/Library/Application Support/mph` unless your config says
otherwise. `uv run mph prune` shows what can be freed and deletes nothing;
`--yes` deletes it (cached stems included, which take minutes to make
again).
