# Level 1, grade 9: Stems, fitted synths and disk

Three tools for remixes and sound design, all on your own computer: split
a song into stems, make derived sounds that mph can make again, and fit
one of mph's synths to a recorded sound by search. Then keep the disk they
fill in check.

**You need:** [grade 4](grade-04-your-sounds.md). Stems need Demucs and a
song of your own; [level 3, grade 4](../level-3/grade-04-remix.md) goes on
to make a remix with them.

## 1. Add a song to remix

Put finished songs in a folder named "full tracks" (any case, with a
space, underscore or hyphen) inside one of your sources, then scan and
analyse:

```sh
uv run mph catalogue scan
uv run mph catalogue analyse
uv run mph catalogue search --form track
```

Everything under that folder is a track, not a sample, and its name never
gives it a role. The analysis fits one tempo grid to the whole song: its
BPM, where its first beat falls and how far its beats stray from the grid.
A remix plays at the song's own tempo, so this is what its score uses.

More: REQ-CAT-10 in [catalogue.md](../../../spec/components/catalogue.md#req-cat-10-full-tracks).

## 2. Separate it into stems

```sh
uv run mph install demucs --yes
uv run mph catalogue derive HASH stems
```

`HASH` is the song's hash, or its first 6 or more characters, as search
prints them. Demucs splits the song into drums, bass, other and vocals, each a sound in
the catalogue that knows where it came from. It runs on the CPU and takes
about 9 minutes for a 5.5-minute song with the default model,
`htdemucs_ft`; `--model htdemucs` is about four times faster. It's run so
that the same song gives the same bytes every time, and the stems add up
to the song. Demucs works at 44.1 kHz, so a song at another rate is
refused rather than converted (REQ-AUD-01). Four stems of a 6-minute song
take about 500 MB.

More: REQ-CAT-11 in [catalogue.md](../../../spec/components/catalogue.md#req-cat-11-stems).

## 3. Trim, trace and keep what you make

```sh
uv run mph catalogue derive HASH trim --start 1.5 --end 3.25 --stash horn-hit
uv run mph catalogue lineage HASH
uv run mph catalogue stash HASH vocal-chop
```

A **derivative** is a sound made from others by a recorded, repeatable
recipe: a stem, a trim. Derivatives live in the cache and can be made
again at any time, so the cache is safe to clear. A **stash** keeps the
ones you chose out of cache purges. `lineage` shows how a sound was made.

A recording is private: a release leaves it out, unless you put it in and confirm that you
may pass it on, each time ([grade 6, step 8](grade-06-a-whole-track.md#8-release-it)). An
edit can make something of your own from it, and only you can judge when it has. Mark it
once then, and no release asks about it:

```sh
uv run mph catalogue share HASH            # how it was made, and the terms
uv run mph catalogue share HASH --agree    # it is yours to share
uv run mph catalogue share                 # everything you marked, or put into a release
```

The mark holds for that one sound, not for what it was made from or what is made from
it, and `--take-back` ends it. In Booth, open the sound under **Sounds**, **Made by mph**:
its page plays every step back to the file it began with, and **Mine to share** there
shows the same terms and marks it.

```sh
uv run mph catalogue purge-cache    # delete cached derivatives; stashes stay
uv run mph catalogue refresh        # make missing derivatives again from their recipes
```

More: the words in the [glossary](../../../spec/glossary.md), and
REQ-CAT-06 and REQ-CAT-13 in
[catalogue.md](../../../spec/components/catalogue.md#req-cat-06-provenance-and-non-destructive-refresh).

## 4. Play bars of a recording in a score

A clip voice plays whole bars of one recording, pinned by its hash, and
the sections cue them. A clip is never stretched or pitched, so the
score's tempo must be the recording's. Every render checks each cue
against the recording, so a clip that starts late or plays the wrong bars
fails.

Remix 1, Detroit x Jersey, plays the song's vocal and horn stems this way,
and its README says how to make those stems from your own copy of the
song: [love-train-remix-1-detroit-x-jersey/README.md](../../../examples/projects/love-train-remix-1-detroit-x-jersey/README.md).

More: REQ-TRK-02 in [tracks.md](../../../spec/components/tracks.md#req-trk-02-clips-of-a-recording).

## 5. Fit a synth to a recorded sound

mph can search a synth's knobs for the setting that sounds closest to a
recording, such as a song's horn or a drum from your library. A match is a
TOML file in a project's `matches/` folder: the synth and the score voice
it is for, the reference by its catalogue hash and the seconds to fit, the
notes it plays, and the knobs to search with their ranges. The free
remix's horn is the worked example:
[matches/horn.toml](../../../examples/projects/love-train-remix-1-free-synthesised/matches/horn.toml).
Its reference, and those of the free remix's drums, are sounds on Dean's
Mac, so they run only there. Your copy of the free remix
([grade 6](grade-06-a-whole-track.md#1-copy-the-free-remix)) has all seven
in its own `matches/` folder: to fit a voice of yours, copy one into a
`matches/` folder of your project, and point its `[reference]` at a sound
in your catalogue and its `score` and `voice` at a voice of yours that
plays the same synth.

```sh
uv run mph match analyse ~/Music/mph-projects/my-grooves/matches/kick.toml
uv run mph match check ~/Music/mph-projects/my-grooves/matches/kick.toml
uv run mph match run ~/Music/mph-projects/my-grooves/matches/kick.toml
```

Run them from your clone, in this order:
1. `analyse` describes the reference: where it starts and peaks, its
   level, width, place and pitch every quarter second, and its strongest
   partials. Fix the match file if its notes or times are off.
2. `check` hides a setting of the synth and must find it again. Trust a
   run only once its check passes; raise the file's `budget` if it
   doesn't.
3. `run` searches, and keeps the reference, your hand-made setting and up
   to three candidates, all at one level, in mph's data folder, to hear
   side by side. It prints the closest as `params`.

Your ear decides: the number only makes the shortlist. Pin the one you
choose in the score voice's `params`, whole, with a comment that names
the match file and the run. The reference stays out of every render.

More: [spec/components/matching.md](../../../spec/components/matching.md)
and [ADR-0014](../../../spec/decisions/ADR-0014-fit-synths-by-search.md).

## 6. Keep the disk in check

```sh
uv run mph status
uv run mph prune
uv run mph prune --list
```

`status` shows how much the renders use and what can be freed. `prune`
lists what it would delete (older renders, leftover work files, cache
entries no render uses, private files that an earlier release left out)
and deletes nothing until you add `--yes`. It only ever deletes what mph
can make again, but cached stems take minutes of Demucs to make again, so
read the list first. An older render keeps its `report.json`, so its
measurements and ratings stay.

The `[retention]` table in your config sets how much is kept:
`keep_renders` (whole renders kept per take, 1 by default), `keep_chance`
(the delivered files kept of takes that played by chance) and
`prune_after_render`.

More: [spec/components/retention.md](../../../spec/components/retention.md)
and [ADR-0010](../../../spec/decisions/ADR-0010-regenerate-renders.md).

## You can now

- add songs to remix, and separate them into stems that repeat byte for
  byte
- make, trace, stash and make again derived sounds
- fit a synth to a recorded sound, and keep the disk in check

Next: [grade 10, change mph itself](grade-10-change-mph.md), or
[level 3, grade 4](../level-3/grade-04-remix.md) to make a remix with
Claude.
