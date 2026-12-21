# Level 1, grade 7: Briefs and parts

A brief says in a few lines what to make: a blend of styles, and anything
else you care about, such as the tempo or the length. Parts are the music
mph already knows: patterns, sounds, mixes and forms taken from the takes
Dean passed. mph will assemble a project from a brief and the parts with
no AI model at all; today it can check a brief, list the parts and make
new parts from your passed takes.

**You need:** [grade 5](grade-05-your-first-score.md) (a projects folder
in your config), and for step 5 some takes you rated 3 stars or more.

## 1. See how the pieces fit

```
 brief.toml ──┐
 parts ───────┼──▶ mph assemble ──▶ project.toml and scores ──▶ render, checks ──▶ Booth
 catalogue ───┘          │
                         └──▶ gaps: a stand-in at level 1, a local model at level 2, Claude at level 3
```

What you need to know:
- The brief's `level` says who may fill what the parts can't: at level 1
  nobody (a stand-in plays, and the gap is reported), at level 2 a local
  model, at level 3 Claude (REQ-BRF-04).
- Whatever fills a gap makes a part, so the next brief that needs it finds
  it (REQ-PRC-08).
- **Coming:** `mph assemble` itself, slice 3 of issue #79: the same brief,
  seed and parts give the same files, and `--explain` says why it chose
  each part (REQ-ASM-01 to REQ-ASM-05).

More: [spec/components/briefs.md](../../../spec/components/briefs.md) and
[ADR-0017](../../../spec/decisions/ADR-0017-projects-assembled-from-briefs.md).

## 2. Look at the parts

```sh
uv run mph parts list
```

lists every part with its styles and stars, and any that won't load. A
part is a TOML file under [parts/](../../../parts/README.md), and its id
is its path there: `pattern/chh/bm-drum-02` is
[parts/pattern/chh/bm-drum-02.toml](../../../parts/pattern/chh/bm-drum-02.toml),
the closed hat of BM-DRUM-02. Open it: its `body` is written exactly as a
score's voice is, and its `[[source]]` tables name the takes it came from
and the stars each earned.

| Kind | Holds |
|---|---|
| `pattern` | one role's notes, for a number of bars |
| `sound` | how a role sounds: a synth and its knobs, a Surge XT patch, or a pick from the catalogue |
| `mix` | strips, sends, automation, the ducking and the master |
| `form` | sections and the roles that play in each |

More: REQ-PRT-01 and REQ-PRT-02 in
[briefs.md](../../../spec/components/briefs.md#req-prt-01-a-part-is-a-file).

## 3. Write a brief

```sh
uv run mph brief new night-bus --level 1 --style detroit-techno=0.6 --style jersey-garage=0.4
```

makes a project folder, `night-bus`, in the first of your
`[projects].folders`, with a `brief.toml` of a few lines. Only `level` and
`styles` (or a song to remix, `source`) are needed; every other field has
mph's default. Add what you care about:

```toml
level = 1
styles = { detroit-techno = 0.6, jersey-garage = 0.4 }
name = "Night bus"
about = "Detroit drive with a Jersey lift, for the last hour of a set."
bpm = [124, 128]          # a tempo, or a range
key = "A minor"
length = "6:30"           # minutes, or bars
sounds = "synth"          # synth, library or free
master = "club"           # or streaming
seed = 3                  # another seed is "another one"

[parts]
bass = "pattern/bass/bm-ltdj-05"   # pin a part for a role
```

More: every field and its default, REQ-BRF-02 in
[briefs.md](../../../spec/components/briefs.md#req-brf-02-the-briefs-fields),
and the schema mph checks against,
[src/mph/brief/schema.json](../../../src/mph/brief/schema.json).

## 4. Check it

```sh
uv run mph brief check night-bus
```

It validates the brief, then lists what the parts can't supply for it: a
style no part fits, a role the form needs with no part, a pinned part that
doesn't exist, an engine that isn't installed. Each gap says what would
fill it. A ✗ means the brief can't be assembled at all, and the command
exits 1; a ! gets a stand-in or leaves the role out. It calls no model,
makes no network request and writes nothing. With no project named, it
checks every brief; `--json` gives the same for scripts.

More: REQ-BRF-03 in [briefs.md](../../../spec/components/briefs.md#req-brf-03-check-a-brief).

## 5. Make parts from your passed takes

Every take you pass (3 stars or more) can become parts: each voice's
pattern and sound, the take's mix and a track's form. Make a folder for
your own parts and add it to your config:

```toml
[parts]
folders = ["~/Music/mph-parts"]
```

```sh
mkdir -p ~/Music/mph-parts
uv run mph parts backfill --own
```

It writes only into that folder, never twice for the same body (a part it
already has gets the take added to its sources), and says what it wrote.
Name projects to backfill only those. A part of yours with the same id as
one of Dean's is used instead of it. Without `--own` it writes into the
repo's `parts/`: that's how Dean's parts are made, on Dean's Mac, and they
reach the repo by pull request.

More: REQ-PRT-03 in
[briefs.md](../../../spec/components/briefs.md#req-prt-03-a-passed-take-becomes-parts).

## 6. What comes next for briefs

All in issue #79, in this order:
- `mph assemble` writes `project.toml`, the whole track and its first
  block from the brief and the parts, beside the brief, and keeps any file
  you changed by hand (REQ-ASM-07).
- Knobs: a part declares the parameters worth turning (swing, a voice's
  drop, a filter's cutoff), Booth renders a take with a knob turned, and a
  value you keep goes into the brief's `[knobs]` (REQ-PRT-04, REQ-UX-17).
- Booth's brief form, drawn from the same schema (REQ-UX-16), and a log of
  every run (REQ-BRF-05).

## You can now

- read and list parts, and say where each came from
- write a brief and see exactly what mph can and can't make of it
- turn the takes you passed into parts of your own

Next: [grade 8, Renoise and Surge XT](grade-08-renoise.md), or
[level 2](../level-2/README.md) and [level 3](../level-3/README.md) for
what fills a brief's gaps.
