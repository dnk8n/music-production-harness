# Level 1, grade 3: Tour the example projects

Dean's projects ship with the repo as text: scores, a `project.toml` and a
README that says what Dean heard and decided. They are the best way to
learn what mph can play. This grade renders them, reads their reports and
chooses which of them you see.

**You need:** [grade 2](grade-02-listen-and-rate.md).

## 1. List the projects and benchmarks

```sh
uv run mph projects list
uv run mph bench list
```

A **project** is a folder with a `project.toml` and one score per
benchmark, named by its id (`BM-DRUM-02.toml`). Dean's are in
[examples/projects/](../../../examples/projects/) and are on by default;
your own come in [grade 5](grade-05-your-first-score.md). `bench list` shows
every benchmark that is on, its tempo, its project and how its takes stand.

More: [spec/components/projects.md](../../../spec/components/projects.md).

## 2. Read what a project is and needs

```sh
uv run mph projects show drum-patterns
```

It prints what the project is for, what it needs that the repo can't hold
(samples, a recording, nothing), and its benchmarks. The project's README
says what Dean thought of each take, such as
[drum-patterns/README.md](../../../examples/projects/drum-patterns/README.md).
A project with no scores yet holds a plan: `show` lists the benchmarks its
spec describes that nobody has written.

## 3. Render every take of one benchmark

```sh
uv run mph bench render BM-DRUM-01
```

A benchmark has standard takes, and a score may add its own:

| Take | What it is |
|---|---|
| `renoise` | the score as written, rendered in Renoise (skipped without it) |
| `supercollider` | the score as written, rendered in SuperCollider |
| `synth-kit` | every part a SuperCollider synth, even where the catalogue has a sound |
| its own | anything under `[variants.NAME]` in the score, such as `fresh-take`: sounds an agent picked |

To render one take, name it. A take that names its engine renders there;
the others, such as `synth-kit`, use `--engine`, whose default, `auto`,
picks Renoise once its bridge tool is installed ([grade 8](grade-08-renoise.md)):

```sh
uv run mph bench render BM-DRUM-01 --variant synth-kit
uv run mph bench render BM-DRUM-01 --variant synth-kit --engine supercollider
```

These are trials, the master of each take alone, for your ears (REQ-BEN-26).

More: REQ-BEN-07 in [benchmarks.md](../../../spec/components/benchmarks.md#req-ben-07-variants-of-a-benchmark).

## 4. Read a report

```sh
uv run mph bench render BM-DRUM-01 --variant synth-kit --stems
uv run mph bench report BM-DRUM-01
```

The first renders the take in full, with each voice alone, since most
measurements read a voice's own part. The second prints the newest render's
report again: the sounds, every
measurement against its limit, the loudness and the licence. A part that
plays by chance also says how many notes it played, missed, doubled and
fumbled, and every report gives each part's syncopation (REQ-BEN-21): use
it to compare takes, not to judge them. Booth shows the same measurements
side by side.

More: what is measured, under "Shared measurements" in
[benchmarks.md](../../../spec/components/benchmarks.md#shared-measurements).

## 5. Render everything

```sh
uv run mph bench render --all
```

Every take of every benchmark that is on and has something new. From a
fresh clone with no samples and no Renoise it takes about a quarter of an
hour. It skips the Renoise takes, and five benchmarks say what they need
instead and make the command exit 1: remix 1 (BM-LTDJ-01 to 05) plays stems
of the song, which you make from your own copy
([grade 9](grade-09-stems-and-fitting.md)). Drums you have no samples for
play mph's synths, and so does the breakbeat that BM-DRUM-09 slices, until
[grade 4](grade-04-your-sounds.md) finds you a loop.

A take you resolved isn't rendered again; a take you haven't rated, or
left unresolved, renders again once its score, the render code or its
sounds change. `--force-rerender` renders them all anyway.

More: [getting-started.md, "Then the rest"](../../getting-started.md#then-the-rest).

## 6. Learn from each project

| Project | What it teaches |
|---|---|
| [drum-patterns](../../../examples/projects/drum-patterns/README.md) | eleven grooves from Detroit four-to-the-floor to a breakbeat chop, and BM-DRUM-12, a groove played rather than programmed |
| [bass](../../../examples/projects/bass/README.md) | an acid line with accents and slides, and takes that turn its filter |
| [sidechain](../../../examples/projects/sidechain/README.md) | the kick ducking a pad and the bass, from bypassed to far too much, and the duck Dean chose for production |
| [north-star](../../../examples/projects/north-star/README.md) | a West African bell pattern on a triplet grid over a 909, and the uneven feel of jembe drumming |
| [love-train-remix-1-free-synthesised](../../../examples/projects/love-train-remix-1-free-synthesised/README.md) | a whole 8-minute track and four blocks cut from it, every sound synthesised ([grade 6](grade-06-a-whole-track.md) works on it) |
| [love-train-remix-1-detroit-x-jersey](../../../examples/projects/love-train-remix-1-detroit-x-jersey/README.md) | the same remix with the song's own vocals and horn, for your own listening only |
| [acid-clave](../../../examples/projects/acid-clave/README.md) | a whole track that tells a story, 5:30 long, from a brief and parts with no AI model ([grade 7](grade-07-briefs-and-parts.md) makes one): real players from Freesound, a 303 with every knob turning, and what makes a track warm, each with the minute you hear it |
| [hands-in-the-fog](../../../examples/projects/hands-in-the-fog/README.md) | a whole track from the shortest brief there is, two styles and a seed, and rain that nobody notices at first and that has the end to itself |
| [rave-roots](../../../examples/projects/rave-roots/README.md) | two whole tracks made the way rave records were, 1988 to 1994: a live break cut to pads and played again, a sub written before anything else, one sampled chord moved up and down, a real hoover, each with the minute you hear it |
| [delivery-and-professional-qa](../../../examples/projects/delivery-and-professional-qa/README.md) | two minutes mastered for the club, to hear what a master does and to compare two ways out of Renoise |
| effects, vocals | plans with no scores yet: `uv run mph projects show effects` |

Each score names its spec item in its first line, where "Hear" says what
to listen for, such as BM-SC-01 in
[benchmarks.md](../../../spec/components/benchmarks.md#bm-sc-01-kick-triggered-ducking).
A score that mph made from a brief says it in its own `hear` line instead.

## 7. Choose which examples are on

mph reads `~/.config/mph/config.toml` if it exists. To see only some of
Dean's projects, or none, write one:

```sh
mkdir -p ~/.config/mph
cp config/example.toml ~/.config/mph/config.toml
```

and set `examples` in its `[projects]` table:

```toml
[projects]
examples = ["drum-patterns", "sidechain"]   # or true for all, false for none
```

`uv run mph projects list` then shows the others as off. Config comes in
layers: mph's defaults, then your file (or the one `MPH_CONFIG` names),
then a file given with `--config`. Tables merge, and a list replaces the
one under it (REQ-CFG-01). `mph doctor` reports every problem in a config
at once.

More: [spec/components/config.md](../../../spec/components/config.md), and
the defaults with their comments in
[src/mph/default_config.toml](../../../src/mph/default_config.toml).

## You can now

- list, show and render any project, benchmark or take
- read a report, and tell why a take was skipped or failed
- choose which of Dean's examples you see

Next: [grade 4, bring your own sounds](grade-04-your-sounds.md), or skip
to [grade 5](grade-05-your-first-score.md) to write music with
synthesised sounds.
