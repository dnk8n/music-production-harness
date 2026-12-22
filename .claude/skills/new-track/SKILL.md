---
name: new-track
description: Set mph up on someone's own computer from a clone URL and make them a track in the genre they name, from one prompt such as "Install <url> and use default settings to create a forest psytrance track". Covers installing, a config without Dean's example projects, researching the genre, writing the track as a project from what mph knows, rendering until every check passes, and saving the track as a bundle.
---

# A track of your own, from one prompt

Someone asked their agent something like: "Install
https://github.com/you/music-production-harness and use default settings to
create a forest psytrance track" (REQ-PRJ-08). This is the whole route. It
all runs on their computer: the cloud copies, Remote Control and pull
requests in CLAUDE.md are for changing mph itself, not for making a track
with it. The docs say "Dean" because it is Dean's repo; read it as the
person you're working for.

**Default settings** mean mph's defaults: no samples (every sound
synthesised in SuperCollider), Renoise only if it's already installed, the
club master (about -11 LUFS, true peaks at or under -0.3 dBTP, REQ-MST-06),
delivered as a 48 kHz / 24-bit AIFF. Ask only what you can't decide: their
genre is given, and a name for the track can wait until it plays.

## 1. Install and check

On a Mac, with [Homebrew](https://brew.sh):

```sh
brew install uv ffmpeg git
brew install --cask supercollider
git clone <the URL they gave> music-production-harness   # https or ssh
cd music-production-harness
uv run mph doctor
```

A ✗ in the doctor is something a render needs; a ! is optional (Renoise,
SoX and the rest, REQ-PRJ-07). On Linux SuperCollider takes render too, but
sclang needs a display or `QT_QPA_PLATFORM=offscreen` (the `cloud-checks`
skill). Check the clone works before writing anything: `uv run mph bench
render BM-DRUM-02 --variant supercollider` renders a 17-second drum
pattern in under a minute.

## 2. A config with their projects, not Dean's

They go straight to their own track: Dean's example projects stay off
until they ask for them (REQ-PRJ-03). Write `~/.config/mph/config.toml` if
there isn't one (if there is, change only its `[projects]` table, after
saying so):

```toml
[projects]
examples = false                      # true, or a list of names, brings Dean's back
folders = ["~/Music/mph-projects"]
```

Then `mkdir -p ~/Music/mph-projects/<track>` and check with `uv run mph
projects list` that it's the only project on, once it has a score.

## 3. Learn the genre

First see whether mph knows it already. `uv run mph parts list` names the
styles its parts fit. When the genre is one of them, or a blend of a few,
a brief makes the track with nothing written by hand (REQ-BRF-06):

```sh
uv run mph brief new night-bus --level 1 --style detroit-techno=0.6 --style jersey-garage=0.4
uv run mph brief check night-bus
uv run mph assemble night-bus
```

with the track's own id for `night-bus`. The last one says which block to
render first. Render it and let them hear it, and steer it in the brief
(`form`, `seed`, pinned parts, knobs), not in the scores;
`docs/tutorials/level-1/grade-07-briefs-and-parts.md` has every step. Then
render the whole track and go on at step 6. The rest of this step, and
steps 4 and 5, are for a genre the parts don't cover, or for what they
can't do yet.

Research it before writing a note: tempo, form and its section lengths,
the kick and bass pattern, the other parts and their roles, typical
sounds and how they move, the mix (what sits where, sends, sidechain) and
how loud it's mastered. Use more than one source and prefer producers'
own words and analyses of real tracks. Write what you found, with the
sources, into the project's `README.md` under "What the genre asks", and
say there which of mph's defaults it overrides and why.

## 4. Start from what mph knows

Read these first. They are what Dean's tracks taught, each rule with its
Why, and the genre's research overrides them only where it says otherwise:
- [docs/lessons-free-remix.md](../../../docs/lessons-free-remix.md): how a
  whole track was made, in one page.
- `spec/components/benchmarks.md`: the score format (voices, grids, notes
  and gates, sections, excerpts), REQ-BEN-20 (played, not programmed) and
  REQ-BEN-22 (each part syncopates by its class: a locked kick, a bass
  answering it off the strong beats, hats leaving steps open).
- `spec/components/mix.md` (levels, sends, automation, sidechain) and
  `spec/components/mastering.md` (REQ-MST-06, the club master, and
  REQ-MST-08, mph's own limiter for SuperCollider takes).
- `spec/components/projects.md`: a project is a folder with a
  `project.toml` and one score per benchmark.
- The worked example: `examples/projects/love-train-remix-1-free-synthesised/`.
  `BM-LTFS-05.toml` is a whole track with every sound synthesised (its
  `sections`, voices, mix, `[master]` and `[sidechain]` are a template),
  and `BM-LTFS-01.toml` to `04` are blocks cut from it with `excerpt`.
- For voices, twisted effects and acid: `examples/projects/acid-clave/`. Its
  README lists each thing a SuperCollider take can do and the bars where it is
  heard: a synth's knobs turning (REQ-BEN-24), words thrown into an echo
  (REQ-MIX-07), a phaser, a drive and an echo that bends (REQ-MIX-06), and a
  thumb piano and a choir on one recorded note each (REQ-BEN-25).

A genre can override any of it: a psytrance bass plays every sixteenth but
the kick's, straight, where REQ-BEN-22's bass leaves strong beats open; a
genre that's mastered louder can set its own `loudness`. Say so in the
score's comments and the README, as the example does. An override can
make another rule moot: a bass that already leaves the kick's steps needs
no `[sidechain]` on it, and the sidechain's check fails when it finds
nothing under the kick to duck (seen in a psytrance sketch, 2026-12-13).

## 5. Write the track, a block first

1. `project.toml` with `name`, `about` (the genre and the plan) and `needs`
   ("Nothing: every sound is synthesised").
2. The whole track as one score, `BM-<CODE>-05.toml` (an id is `BM`, two
   to five capital letters, such as FPSY for forest psytrance, and two
   digits), with its `sections`, every voice, the mix, `[sidechain]` and the
   club master:
   `[master]` with `loudness = -11` and `true_peak = -0.3` (and a
   `maximizer`, as the example's, for a Renoise take). Played and
   syncopated by default (REQ-BEN-22).
3. A block of it, `BM-<CODE>-01.toml` with `excerpt = { of = "BM-<CODE>-05",
   bars = [first, last] }`: 16 to 32 bars where the main groove plays.
   Render it and get it right before the whole track; a block renders in
   about a minute, the whole track in several.

```sh
uv run mph bench render BM-<CODE>-01 --variant supercollider
uv run mph bench report BM-<CODE>-01
```

Every check must pass (timing, levels, chokes, the sidechain's dip,
determinism, loudness). A check that fails says what's off; change the
score, not the check. Read each voice's syncopation in the report against
its class (REQ-BEN-21). When the block passes, ask them to listen to it
(`uv run mph bench serve` opens the listening page) before the whole track,
as Dean asks; if they said to go ahead without them, go on.

4. Render the whole track the same way, `--variant supercollider` (and
   `renoise` too if they have Renoise). Render the blocks again when the
   track changes: they play what it plays in their bars.

## 6. Deliver it

```sh
uv run mph bench export BM-<CODE>-05
```

saves the newest take of each take as a bundle in `~/Documents`: the AIFF,
its master and stems, the SuperCollider code that renders it without mph
(`supercollider/`, REQ-BEN-23), or the Renoise song, the project and a
README (REQ-FBK-09). Tell them where it is, how loud it came out, what the
genre research changed from mph's defaults, and how to listen, rate and
ask for changes on the listening page. Say once that Dean's example
projects, the free remix of Love Train among them, are there whenever they
want them: `examples = true` in the config.

Keep the project in a git repository of their own if they'd like one; it
is only text. Their ratings and ideas live in mph's catalogue in its data
folder, which is worth backing up (docs/getting-started.md, "Where things
are").
