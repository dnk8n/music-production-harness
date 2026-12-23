# Level 3, grade 1: One prompt to a track of your own

One sentence to Claude Code, and it installs mph on your computer,
researches the genre you name, writes a track of your own from what mph
has learned, renders it until every check passes and saves it in your
Documents. You listen, and ask for changes in words.

**You need:** a Mac with [Homebrew](https://brew.sh) and
[Claude Code](https://claude.com/claude-code). Nothing from level 1: this
grade does level 1's [grade 1](../level-1/grade-01-first-track.md) for
you, and more.

## 1. Give the prompt

In Claude Code, in a folder where the clone may go:

> Install https://github.com/dnk8n/music-production-harness and use
> default settings to create a forest psytrance track

Use your fork's URL if you have one, and any genre. "Default settings"
are mph's own: no samples (every sound synthesised in SuperCollider),
Renoise only if it's already installed, and the club master, delivered as
a 48 kHz / 24-bit AIFF (REQ-PRJ-08).

## 2. Know what Claude does

It follows the [`new-track` skill](../../../.claude/skills/new-track/SKILL.md),
all on your computer:
1. installs uv, FFmpeg and SuperCollider, clones the repo, runs the doctor
   and renders a short pattern to check the clone works;
2. writes a config that turns Dean's example projects off and makes a
   folder for yours, `~/Music/mph-projects`;
3. researches the genre from more than one source (tempo, form, the kick
   and bass, the other parts, the mix, how loud it's mastered) and writes
   what it found, with the sources, into the project's README;
4. writes the whole track and a block of its main groove as scores,
   starting from what mph knows: what Dean's tracks taught, each rule with
   its Why, overridden only where the genre says otherwise;
5. renders the block until every check passes, asks you to listen, then
   renders the whole track;
6. asks what name to put on it, delivers it, checked and tagged for a DJ's
   player, as a bundle in `~/Documents`, and tells you where it is, how
   loud it came out, and what the genre changed from mph's defaults.

Claude asks only what it can't decide. Say at the start if it should go
on without waiting for you to hear the block.

More: what it reads first, [lessons-free-remix.md](../../lessons-free-remix.md).

## 3. Listen, and ask for changes

```sh
uv run mph app
```

Open the track and its block in Booth, rate them (level 1,
[grade 2](../level-1/grade-02-listen-and-rate.md)), and tell Claude what
you want in words: "the bass is too busy in the breakdown", "another one
with a darker lead". Claude changes the score, never the checks, renders
again and sends you a link to the take.

## 4. Keep it

Your project is text in `~/Music/mph-projects`: put it in a git repository
of your own. Your ratings live in mph's catalogue in its data folder, so
back that up. Dean's example projects come back whenever you want them,
with `examples = true` in the config.

A genre mph's parts already cover, such as Detroit techno or Jersey garage,
needs no writing: Claude puts your prompt in a brief, and mph makes the
track from its parts. You can do that without Claude too (level 1,
[grade 7](../level-1/grade-07-briefs-and-parts.md)).

**Coming** (issue #79): for any other genre, Claude writes the brief too,
assembles what mph already knows and writes by hand only what the gap
report lists, each as a part. A second track in the same genre then needs
no agent at all (REQ-BRF-06).

## You can now

- go from one sentence to a mastered track of your own
- listen, rate and ask for changes in words
- keep what you made, and bring Dean's examples back

Next: [grade 2, ask Claude about your library and takes](grade-02-ask-claude.md).
