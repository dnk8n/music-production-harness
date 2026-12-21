# Level 3, grade 4: Remix a song with Claude

A remix in mph keeps a song's vocals and one or two of its signature
sounds, and builds everything else new: drums, bass, harmony, sound
design, mix and master. Claude does the mapping and writing with you,
block by block, the way Love Train remix 1 was made.

**You need:** [grade 3](grade-03-the-feedback-loop.md), level 1's
[grade 9](../level-1/grade-09-stems-and-fitting.md), and your own copy of
a song, in a "full tracks" folder of one of your sources. Remixes are for
your own listening: every render is `licence:private`.

## 1. Know the rules first

Dean's rules for a remix, from the [`remix` skill](../../../.claude/skills/remix/SKILL.md):
- keep only the vocals and a signature sound or two; everything else is
  new, written to follow the song's chords. A re-edit of the song's own
  bars isn't a remix: remix 1's first version was one, passed every
  measurement and got 0 stars from Dean;
- never stretch the vocals: the remix runs at the song's tempo;
- about 8 minutes, with short blocks rated before the whole track;
- no harsh or jarring sounds; lean into syncopation, played rather than
  programmed;
- never quote the lyrics, in the repo or in messages: name a line by where
  it sits and how long it lasts.

## 2. Ask for it

> Remix the track whose catalogue hash starts 8c1f2e as Detroit techno
> with a Jersey garage twist

Name the song by its catalogue hash, never its path (`uv run mph catalogue
search --form track` lists your tracks and their hashes). Claude then, with
you:
1. writes the song's facts into a spec file of its own under
   `spec/tracks/`: length, loudness, tempo grid;
2. separates it into stems on your Mac (`mph catalogue derive HASH stems`,
   about 9 minutes);
3. maps it: the bars and sections, the chords and bass in each bar, where
   each vocal line starts and how long it lasts, where each signature
   sound starts, peaks and ends;
4. writes the whole track as one score, with the vocal lines as clips cued
   on their own chords, the new parts, and the mix: strips, sends,
   automation, ducking;
5. cuts blocks from it as excerpts, and renders them first, in
   SuperCollider and Renoise, until every measurement passes;
6. asks you to rate each block, and answers your ratings (grade 3);
7. renders the whole track once you've passed a block, and masters it for
   the club.

More: the worked example, [spec/tracks/love-train.md](../../../spec/tracks/love-train.md)
and [love-train-remix-1-detroit-x-jersey/README.md](../../../examples/projects/love-train-remix-1-detroit-x-jersey/README.md);
the research behind it, [love-train-remix-practice.md](../../research/love-train-remix-practice.md).

## 3. Shape its sounds

For the parts that are new, Claude can explore Surge XT's patches for
every voice in the lab and print the ones you pick as Renoise tables
(level 1, [grade 8](../level-1/grade-08-renoise.md#6-find-patches-with-the-surge-xt-lab)),
or fit one of mph's synths to a sound of the song, such as its horn, with
`mph match` (level 1, [grade 9](../level-1/grade-09-stems-and-fitting.md#5-fit-a-synth-to-a-recorded-sound)).
To aim a block at one you already like, it measures each voice against
the same voice there:

```sh
uv run python scripts/take_compare.py BM-LTFS-01 BM-LTDJ-01
```

which prints each shared voice's level, brightness, bands, width and
strongest partial beside the target's, and the widest gaps first.

## 4. Make a version anyone can render

A free version keeps the remix's form, parts and mix and makes everything
that came from the song anew, so it renders from any fresh clone and is
`licence:clear`. The free remix of Love Train is one: a synthesised 909
kit and a synthesised train horn, and no vocals until synthesised voices
convince Dean ([the project's README](../../../examples/projects/love-train-remix-1-free-synthesised/README.md)).

Dean's list of remixes still to make, one at a time, is in
[docs/roadmap.md](../../roadmap.md#remixes).

## You can now

- ask Claude for a remix, and know each step it takes with you
- shape a remix's sounds with the lab, fitted synths and measured
  comparisons
- tell a remix from a re-edit, and a private remix from a free one

Next: [grade 5, turn what Claude learns into reuse](grade-05-reuse.md).
