# Level 1, grade 7: Briefs and parts

A brief says in a few lines what to make: a blend of styles, and anything
else you care about, such as the tempo or the length. Parts are the music
mph already knows: patterns, sounds, mixes and forms, taken from the takes
Dean passed or written from research on a style. `mph assemble` makes a track
from a brief and the parts, with no AI model at all.

**You need:** [grade 5](grade-05-your-first-score.md) (a projects folder
in your config), and for step 9 some takes you rated 3 stars or more.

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
- The same brief and parts always give the same track. Another `seed` is
  "another one" (REQ-ASM-02).

One of the example projects is made this way,
[acid-clave](../../../examples/projects/acid-clave/README.md): its brief, and
everything mph made from it. To hear it, render its block, or the whole track,
which takes a few minutes. The first command fetches its recordings, the
strings, the saxophone, the voices and the rest, from Freesound
([grade 4, step 9](grade-04-your-sounds.md#9-fill-what-your-library-lacks)
sets up the keys); without it, mph's own synths play them:

```sh
uv run mph projects fill acid-clave --yes
uv run mph bench render BM-ACL-01
uv run mph bench render BM-ACL-05
```

More: [spec/components/briefs.md](../../../spec/components/briefs.md) and
[ADR-0017](../../../spec/decisions/ADR-0017-projects-assembled-from-briefs.md).

## 2. Look at the parts

```sh
uv run mph parts list
```

lists every part with its styles and stars, and any that won't load. There are
hundreds, so say what you're after: `uv run mph parts list bass uk-garage` lists
those that have both words in their id, styles or tags. A
part is a TOML file under [parts/](../../../parts/README.md), and its id
is its path there: `pattern/chh/bm-drum-02` is
[parts/pattern/chh/bm-drum-02.toml](../../../parts/pattern/chh/bm-drum-02.toml),
the closed hat of BM-DRUM-02. Open it: its `body` is written exactly as a
score's voice is, and its `[[source]]` tables name the takes it came from
and the stars each earned. One that says `made` instead came from research, and
counts as three stars until a take with it is rated.

| Kind | Holds |
|---|---|
| `pattern` | one role's notes, for a number of bars |
| `sound` | how a role sounds: a synth and its knobs, a Surge XT patch, or a pick from the catalogue |
| `mix` | strips, sends, automation, the ducking and the master |
| `form` | sections and the roles that play in each |

Fourteen styles have all of these, for a whole track with synths alone: the table in
[parts/README.md](../../../parts/README.md) says what each one's track is like, and
[forms-and-lines.md](../../research/forms-and-lines.md) and
[rave-production.md](../../research/rave-production.md) where its form and lines
come from. `jungle` and `tech-house` are made of samples, so give those two
`sounds = "free"` in the brief: free recordings of real players.

More: REQ-PRT-01, REQ-PRT-02 and REQ-PRT-06 in
[briefs.md](../../../spec/components/briefs.md#req-prt-01-a-part-is-a-file).

## 3. Write a brief

```sh
uv run mph brief new night-bus --level 1 --style detroit-techno=0.6 --style jersey-garage=0.4
```

makes a project folder, `night-bus`, in the first of your
`[projects].folders`, with a `brief.toml` of a few lines. Only `level` and
`styles` are needed, and in one of the fourteen styles they already make a track of five
minutes or more. Every other field has mph's default. Add what you care about:

```toml
level = 1
styles = { detroit-techno = 0.6, jersey-garage = 0.4 }
name = "Night bus"
about = "Detroit drive with a Jersey lift, for the last hour of a set."
code = "DEMOB"            # its scores are BM-DEMOB-05 and BM-DEMOB-01
bpm = [124, 128]          # a tempo, or a range
key = "A minor"
swing = 0.55              # how late every second sixteenth plays: 0.5 is straight
form = [                  # each section, its bars and the roles that play in it
  "intro 16: kick chh rim",
  "groove 32: kick clap chh ohh rim shaker bass",
  "break 8: rim shaker bass pad",
  "drop 32: kick clap chh ohh rim shaker bass stabs pad",
  "outro 16: kick chh rim",
]
master = "club"           # or streaming
seed = 3                  # another seed is "another one"

[parts]
rim = "pattern/rim/bm-drum-12"   # pin a part for a role

[release]                 # what the finished file says about itself
artist = "Your name"
```

With no `form`, mph takes one from the parts that fit the styles, and a
`length` (bars, or minutes such as `"6:30"`) makes it shorter or longer. With no
`swing`, the track swings as its styles do.

More: every field and its default, REQ-BRF-02 in
[briefs.md](../../../spec/components/briefs.md#req-brf-02-the-briefs-fields),
and the schema mph checks against,
[src/mph/brief/schema.json](../../../src/mph/brief/schema.json).

## 4. Check it

```sh
uv run mph brief check night-bus
```

It validates the brief, then lists what the parts can't supply for it: a
style no part fits, a role the form needs with no part or none for your styles, a
pinned part that doesn't exist, an engine that isn't installed. Each gap says what would
fill it. A ✗ means the brief can't be assembled at all, and the command
exits 1; a ! gets a stand-in or leaves the role out. It calls no model,
makes no network request and writes nothing. With no project named, it
checks every brief; `--json` gives the same for scripts.

More: REQ-BRF-03 in [briefs.md](../../../spec/components/briefs.md#req-brf-03-check-a-brief).

## 5. Assemble it, and hear the first block

```sh
uv run mph assemble night-bus
```

writes four files beside the brief: `project.toml`; the whole track,
`BM-DEMOB-05.toml`; its first block, `BM-DEMOB-01.toml`, up to 32 bars from the
fullest section; and `assembled.toml`, the record of the parts it used. It
says which bars the block is, and any gaps. It also says what the fullest
section lacks, if it has no bass under C3, nothing held or nothing busy on top:
those are what make a good beat sound empty, and no master puts them back
(REQ-ASM-14). Render the block, check it and listen in Booth:

```sh
uv run mph bench render BM-DEMOB-01 --variant supercollider
uv run mph bench report BM-DEMOB-01
uv run mph app
```

Get the block right first. When you like it, render the whole track, which
mph masters in stages, warm and with a mono low end, as loud as it goes without
flattening it (REQ-ASM-11). Then deliver it, checked, tagged and saved with all
that made it ([grade 6, step 7](grade-06-a-whole-track.md#7-deliver-it)):

```sh
uv run mph bench render BM-DEMOB-05 --variant supercollider
uv run mph deliver BM-DEMOB-05
```

or release it with a cover and the text for its page, from Booth
([grade 6, step 8](grade-06-a-whole-track.md#8-release-it)). That text starts with the
brief's `about`, and its tags are the brief's styles.

With no `code` in the brief the scores are named after the project's id:
`night-bus` gives `BM-NB`.

More: REQ-ASM-01 in
[briefs.md](../../../spec/components/briefs.md#req-asm-01-assemble-writes-the-project).

## 6. See why it chose what it chose

```sh
uv run mph assemble night-bus --explain
```

writes nothing, and says for each voice which pattern and sound plays it:

```
  chh: in intro, groove, drop, outro
    pattern  pattern/chh/bm-drum-06  (0.52, 5 stars, BM-DRUM-06 renoise and 13 more)
             others: pattern/chh/bm-drum-01 0.60, pattern/chh/bm-drum-12 0.48, pattern/chh/bm-drum-12-tight 0.48
    sound    sound/chh/bm-drum-01-synth-kit  (1.00, 5 stars, BM-DRUM-01 synth-kit and 8 more)
             others: sound/chh/tight-909 0.29, sound/chh/a-soft-tick 0.19
    fitted   as loud as any closed hat
    fitted   leaves the end of every fourth bar open
    fitted   played with the feel of pattern/chh/bm-drum-12 (drop 0.1, double 0.05, fumble 0.05, nudge_ms 3)
```

The number is a part's score, from 0 to 1: how well it fits your blend, times
its stars, times how many of your tags it carries. The seed
draws from the best few, and the better a part scores the more often it is
drawn. `fitted` says what mph did to make the parts play as one: moved to the
key, played loosely instead of on the grid, turned at the end of a phrase so that one
bar doesn't go round and round, set to the level such a drum should have, or a control
of the mix held still.
A `strip` line, which a blend may have, says that the track's mix had no place for that
voice, and which mix lent it one.

A bass line gets one more part, its rhythm, so your track doesn't sound like
the one its notes came from: mph plays them, in their order, where a drum
would play.

```
  bass: in groove, break, drop
    pattern  pattern/bass/bm-ltdj-05  (0.52, 5 stars, BM-LTDJ-05 renoise and 9 more)
    rhythm   pattern/rim/bm-ltdj-05  (0.48, 5 stars, BM-LTDJ-05 renoise and 9 more)
    fitted   its notes in the rhythm of pattern/rim/bm-ltdj-05, 4 eighths later (6 eighths later every fourth bar)
```

And the line that starts with `closest`, near the top, names the take that
already plays the most of your track's patterns together. When that is most
of them, `mph assemble` warns you, and says what takes the track further
away.

More: REQ-ASM-03 (choosing), REQ-ASM-09 (tempo, key and swing), REQ-ASM-10
(how it is played), REQ-ASM-11 (the mix) and REQ-ASM-12 (a track of its own)
in [briefs.md](../../../spec/components/briefs.md#req-asm-03-how-a-part-is-chosen).

## 7. Steer it

Change the brief, assemble again and render the block again. What was only
drawn by chance changes with the seed; what you pin stays:

| To | Write in the brief |
|---|---|
| hear another one | `seed = 4` |
| keep a part you like | `chh = "pattern/chh/bm-drum-06"` under `[parts]`, with the id from `--explain`; a list pins its pattern and its sound |
| change one section only | `drop.kick = "pattern/kick/bm-ltdj-05"` under `[parts]` |
| give the bass line another rhythm | a drum's pattern, such as `bass = "pattern/clave/bm-drum-08"`, under `[parts]` |
| play a bass line as it was written | `bass = "pattern/bass/bm-ltdj-05"` under `[parts]` |
| turn something up, down or brighter | `kick = { gain_db = -1 }` or `drop.stabs = { cutoff = 900 }` under `[knobs]` |
| turn it while it plays | `drop.stabs = { cutoff = [300, 2400] }`: evenly, from the section's first bar to its end |
| turn it bar by bar | `drop.stabs = { cutoff = [[1, 300], [5, 2400], [5, 600], [33, 900]] }`: its value at each bar of the section, and a jump where a bar has two |
| turn an effect of the mix, or the master | `break.echo = { feedback = [0.4, 0.8] }`, `drop.master = { highpass = [260, 25] }` |
| turn the rain up, in a style that has some | `place = { gain_db = 4 }` under `[knobs]`; it grows from under hearing to heavy by itself, and `place = { level = -22 }` keeps it still |
| play free recordings too, such as strings or spoken words | `sounds = "free"` |
| play it straighter, or looser | `swing = 0.5`, or up to 0.75 |
| ask for a kind of part | `kick = ["909"]` under `[tags]`, a word the parts carry: `mph parts list 909` shows a whole kit of them |
| play every note as written, with no turn at a phrase's end | `played = false` |

A synth's knobs are its controls in
[synthdefs.scd](../../../src/mph/bench/synthdefs.scd), and a send's are its
settings. Each voice also has its strip's `level`, `pan`, `highpass` and
`lowpass`, and each send by its name, for how much of the voice goes there. A
knob that nothing has is listed as a gap.
[Acid clave's brief](../../../examples/projects/acid-clave/brief.toml) turns
nearly all of them.

A track keeps the parts it has: when mph learns new ones, or you add your own,
assembling it again changes only what you changed in the brief. To let it draw from
all there is now, add `--fresh`.

`mph assemble` then says what is different since the last time, and `mph
brief log` lists every run:

```sh
uv run mph brief log night-bus
```

More: REQ-BRF-02 for the fields, REQ-ASM-13 for the knobs, REQ-ASM-16 for what a
track keeps, REQ-ASM-22 for rain and other backgrounds, and REQ-BRF-05 for the log in
[briefs.md](../../../spec/components/briefs.md#req-asm-13-a-briefs-knobs).

## 8. Change a score by hand

The files it writes are scores like any other: you can edit `BM-DEMOB-05.toml`
as in [grade 5](grade-05-your-first-score.md), and its block follows. mph
never writes over a file you changed: the next `mph assemble` keeps it and
says so. To have both your change and a new assembly, put the change in the
brief (step 7) or in a part of your own (step 9). `--force` writes over it.

More: REQ-ASM-07 in
[briefs.md](../../../spec/components/briefs.md#req-asm-07-hand-edits-are-kept).

## 9. Make parts from your passed takes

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

A score's `styles`, at its top, say which briefs its parts are for; the
scores `mph assemble` writes carry the brief's. When you make another version of a
track, say so at the top of its score, as the free remix does:
`version_of = "BM-LTDJ-05"`. What the two share then becomes a part once.

A track made from a brief gives its parts back too. Rate it, run the same command, and
every part it was made from gains the take and its stars, so they are drawn more often;
and what the track made of them becomes parts of its own: the form you wrote out, the
mix with your knobs in it, and a bass line in the rhythm it got.

More: REQ-PRT-03 and REQ-PRT-05 in
[briefs.md](../../../spec/components/briefs.md#req-prt-03-a-passed-take-becomes-parts).

## What comes next for briefs

**Coming**, all in issue #79:
- knobs: a part declares the parameters worth turning (swing, a voice's
  drop, a filter's cutoff), Booth renders a take with a knob turned, and a
  value you keep goes into the brief's `[knobs]` (REQ-PRT-04, REQ-UX-17);
- Booth's brief form, drawn from the same schema (REQ-UX-16).

## You can now

- read and list parts, and say where each came from
- write a brief, make a track from it with no model, and say why it sounds
  as it does
- steer it with seeds, pins and knobs, and keep what you change by hand
- turn the takes you passed into parts of your own

Next: [grade 8, Renoise and Surge XT](grade-08-renoise.md), or
[level 2](../level-2/README.md) and [level 3](../level-3/README.md) for
what fills a brief's gaps.
