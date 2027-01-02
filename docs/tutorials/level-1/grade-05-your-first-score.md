# Level 1, grade 5: Write your own groove

Write a score: a short TOML file that says what each voice plays and how
it sounds. You'll change one of Dean's first, then write one from nothing,
give it takes of your own, make it play like a person and pin the sounds
you like.

**You need:** [grade 3](grade-03-the-examples.md). Samples
([grade 4](grade-04-your-sounds.md)) are optional: a voice with no sound
in your catalogue plays a SuperCollider synth.

## 1. Make a folder for your projects

Add it to `[projects]` in `~/.config/mph/config.toml`:

```toml
[projects]
folders = ["~/Music/mph-projects"]
```

```sh
mkdir -p ~/Music/mph-projects
```

Your projects can live in a git repository of your own: they are only text.

## 2. Change one of Dean's

```sh
uv run mph projects copy drum-patterns
```

copies the project into the first of your folders. The copy keeps the
example's benchmark ids, so mph now uses your copy instead of Dean's. Open
`~/Music/mph-projects/drum-patterns/BM-DRUM-02.toml`, change `swing = 0.58`
to `swing = 0.64`, and render it, with every voice alone so that its swing is
measured too:

```sh
uv run mph bench render BM-DRUM-02 --variant supercollider --stems
```

The report's swing line now wants 0.64, and in Booth the hats skip harder.
To keep both versions, rename your copy's file and the `id` inside it.

More: REQ-PRJ-04 in [projects.md](../../../spec/components/projects.md#req-prj-04-reuse-a-project-by-copying-it).

## 3. Write a score from nothing

A project needs a `project.toml`:

```toml
# ~/Music/mph-projects/my-grooves/project.toml
name = "My grooves"
about = "Drum patterns of my own."
needs = "Nothing: drums the catalogue lacks play SuperCollider synths."
```

and one score per benchmark, named by its id. An id is `BM`, two to five
capital letters and two digits, joined by dashes; the repo's docs write
made-up ones ending in `-00`, as here:

```toml
# ~/Music/mph-projects/my-grooves/BM-MINE-00.toml
id = "BM-MINE-00"
title = "My first groove"
hear = "a four-on-the-floor kick, a clap on 2 and 4, and swung sixteenth hats."
project = "My grooves"
bpm = 124
bars = 4
swing = 0.56

[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { role = "kick" }

[voices.clap]
grid = ". . . . X . . . . . . . X . . ."
sound = { role = "clap" }

[voices.chh]
grid = "x x x x x x x x x x x x x x x x"
sound = { role = "hat" }
```

```sh
uv run mph bench render BM-MINE-00
```

What each line means:
- A **grid** is one bar of sixteen steps: `X` an accented hit, `x` a hit,
  `.` a rest. A grid of several bars puts `|` between them, and the
  pattern repeats for `bars`.
- `swing` is where every second sixteenth falls: 0.5 is straight, 0.56 a
  light shuffle.
- `sound = { role = "kick" }` asks your catalogue for its best kick, and
  plays a SuperCollider kick if there is none. `hear` is what you should
  hear: write it before you listen.
- `mph projects list` shows the new project, and `mph bench render` gives
  it the standard takes: `supercollider`, `synth-kit`, and `renoise` with
  Renoise.

More: the score format, REQ-BEN-04 to REQ-BEN-07 in
[benchmarks.md](../../../spec/components/benchmarks.md#req-ben-04-scores-are-data-checked-against-this-file),
and [getting-started.md, step 6](../../getting-started.md#6-start-your-own-projects).

## 4. Add takes of your own

A take changes some voices and keeps the rest. Add these to the score:

```toml
[variants.909]
title = "a synthesised 909 kit"

[variants.909.voices.kick]
sound = { synth = "mph_kick909" }

[variants.909.voices.clap]
sound = { synth = "mph_clap909" }

[variants.909.voices.chh]
sound = { synth = "mph_hat909" }
```

```sh
uv run mph bench render BM-MINE-00 --variant 909
```

A take can change a voice's `sound`, `gain_db`, synth `params` and `grid`,
and the score's `seed`, `feel` or chances. Takes you already rendered
aren't rendered again unless they changed. mph's synths are in
[src/mph/bench/synthdefs.scd](../../../src/mph/bench/synthdefs.scd), from
`mph_kick` to `mph_horn`.

## 5. Play it like a person

A drum grid takes four more symbols, and a voice can leave its notes to
chance:

| Write | It plays |
|---|---|
| `g` | a ghost note, at 45%: felt more than heard |
| `?` | a maybe note: it plays in about half its bars |
| `d` | a double tap: the hit, then a softer second strike half a step later |
| `f` | a fumble: a soft hit, 10 to 30 ms late |
| `drop`, `double`, `fumble` | on a voice, each note's chance (0 to 1) of being missed, doubled or fumbled |
| `nudge_ms` | on a voice, how far each note may fall early or late, up to 10 |

```toml
[variants.loose]
title = "hats played by a person: a few missed, doubled or late"
seed = 7

[variants.loose.voices.chh]
drop = 0.1
double = 0.05
fumble = 0.05
nudge_ms = 3
```

What you need to know:
- Chance repeats. Every roll comes from the score's `seed` and the note's
  place, so a take renders the same every time. For another performance,
  change the seed.
- `chance = false` in a take plays every note as written: keep one as a
  reference when a feel is new.
- Start small: 5 to 10% on hats and percussion and a few milliseconds of
  nudge read as a player. The kick and the backbeat usually stay locked.
- BM-DRUM-12 is the worked example, with `tight` and `wild` takes:
  [BM-DRUM-12.toml](../../../examples/projects/drum-patterns/BM-DRUM-12.toml).

More: REQ-BEN-20 in
[benchmarks.md](../../../spec/components/benchmarks.md#req-ben-20-played-not-programmed).

## 6. Syncopate each part in its own way

Each kind of part pulls against the beat in its own way: the kick holds
the pulse, the backbeat stays on 2 and 4, hats leave steps open, the bass
answers the kick off its strongest beats, stabs sit on the offbeats.
Every report gives each part's syncopation (REQ-BEN-21), so you can see
what a change did. Aim for medium, not the most.

More: REQ-BEN-22 in
[benchmarks.md](../../../spec/components/benchmarks.md#req-ben-22-each-part-syncopates-in-its-own-way),
and the research behind it,
[syncopation-by-instrument.md](../../research/syncopation-by-instrument.md).

## 7. Pin a sound you like

When you find a sound you want (search, Booth or the browser), pin it by
its full hash, and say why:

```toml
[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { role = "kick", hash = "<the sound's 64-character hash>", why = "a round, warm kick with a soft click" }
```

`uv run mph catalogue sound PREFIX` prints the full hash. The render plays
exactly that sound, and its report shows your why. If the sound goes
missing, the voice falls back to its search and says so.
[BM-DRUM-02.toml](../../../examples/projects/drum-patterns/BM-DRUM-02.toml)'s
`fresh-take` pins a whole kit this way.

For a sound from Freesound, add where it is, so that anyone with your score
can fetch it with `mph projects fill`: `from = "freesound 331047"`, the
number in its page's address. `start = 0.4` begins that many seconds into it,
such as one word of a sentence.

More: REQ-BEN-16 in
[benchmarks.md](../../../spec/components/benchmarks.md#req-ben-16-fresh-takes-sounds-an-agent-picked).

## 8. Go further

Each of these is a working score in Dean's examples, and a requirement
that says how it behaves:

| To write | Read the score | And the spec |
|---|---|---|
| a melodic line with notes, gates, accents, slides and synth knobs | [BM-BASS-01](../../../examples/projects/bass/BM-BASS-01.toml) | REQ-BEN-17 |
| a hat that cuts another short (`chokes`), and how long a hit rings (`seconds`) | [BM-DRUM-02](../../../examples/projects/drum-patterns/BM-DRUM-02.toml) | BM-DRUM-06 |
| triplets against sixteenths, and an uneven feel | [BM-AFRO-01](../../../examples/projects/north-star/BM-AFRO-01.toml), [BM-AFRO-02](../../../examples/projects/north-star/BM-AFRO-02.toml) | REQ-BEN-13 |
| a breakbeat cut to single strokes and played again (`cuts`, `chop`) | [BM-DRUM-09](../../../examples/projects/drum-patterns/BM-DRUM-09.toml) | REQ-BEN-27 |
| a take with a swing, a mix and voices of its own (`whole`) | [BM-DRUM-02](../../../examples/projects/drum-patterns/BM-DRUM-02.toml)'s `phrase` | REQ-BEN-07 |
| a synth whose knobs turn from bar to bar (`knobs`) | [BM-ACL-05](../../../examples/projects/acid-clave/BM-ACL-05.toml)'s acid | REQ-BEN-24 |
| a tune, or chords, played on one recorded note (`root`, `cents`) | the same track's violin, strings and upright bass | REQ-BEN-25 |
| chords moved in parallel | [BM-LTFS-05](../../../examples/projects/love-train-remix-1-free-synthesised/BM-LTFS-05.toml)'s stabs | REQ-BEN-18 |

## You can now

- copy and change one of Dean's scores, or write your own from nothing
- add takes that change sounds, knobs and feel
- make parts play like people, repeatably, and pin the sounds you choose

Next: [grade 6, arrange, mix and master a track](grade-06-a-whole-track.md).
