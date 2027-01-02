# Level 1, grade 6: Arrange, mix and master a track

A track is one long score arranged in sections, with a mix, ducking and a
master, and short blocks cut from it that you rate first. The quickest
way to learn one is to change one that works: here, your own copy of the
free remix of Love Train. Every change is heard first in a block that
renders in under a minute, before the whole track takes several.

**You need:** [grade 5](grade-05-your-first-score.md) (a projects folder
in your config).

## 1. Copy the free remix

```sh
uv run mph projects copy love-train-remix-1-free-synthesised
```

Your copy keeps the ids, so mph renders yours from now on. It holds:

| File | What it is |
|---|---|
| `BM-LTFS-05.toml` | the whole track, 240 bars: its sections, every voice, the mix, the ducking and the master |
| `BM-LTFS-01.toml` to `04` | four blocks of 28 to 32 bars, each an excerpt of the whole track |
| `project.toml` | the project's name and what it is |
| `README.md` | what Dean heard and chose in each round |
| `matches/` | seven match files, which fitted its synths to recorded drums and a horn ([grade 9](grade-09-stems-and-fitting.md#5-fit-a-synth-to-a-recorded-sound)) |

More: [the project's README](../../../examples/projects/love-train-remix-1-free-synthesised/README.md),
and the track's spec, [spec/tracks/love-train.md](../../../spec/tracks/love-train.md).

## 2. Read the sections

Near the top of `BM-LTFS-05.toml`, `sections` lists the track from bar 1
to bar 240, each section with its bars and the voices that play in it:

```toml
{ name = "Build", bars = [25, 32], play = ["kick", "chh", "rim", "ride", "ohh", "bass", "clap", "stabs"] },
```

A voice plays only in the sections that list it. Its pattern runs on
underneath, so when it comes back it plays what it would have played
there. The sections follow each other with no gaps or overlaps.

More: REQ-TRK-01 in [tracks.md](../../../spec/components/tracks.md#req-trk-01-sections).

## 3. Change the track, hear it in a block

`BM-LTFS-01.toml` is bars 25 to 52 of the track:

```toml
excerpt = { of = "BM-LTFS-05", bars = [25, 52] }
```

A block plays exactly what the track plays in its bars, so a change to the
track reaches every block that covers it. Render the block as it is, and
save a copy of it from Booth
([grade 2](grade-02-listen-and-rate.md#6-save-a-copy-from-the-page)):

```sh
uv run mph bench render BM-LTFS-01 --variant supercollider
```

Then take `"stabs"` out of the Build section at bars 25 to 32, and run the
same command again. The block's first eight bars now build without the
stabs: play your saved copy beside it to hear the difference. This is how
Dean works on a track: one block right, in every engine, before the whole
track renders.

More: REQ-TRK-03 in [tracks.md](../../../spec/components/tracks.md#req-trk-03-excerpts),
and [lessons-free-remix.md](../../lessons-free-remix.md#working-with-dean-on-a-track).

## 4. Shape the mix

Each voice has a channel strip, `[voices.NAME.mix]`: high-pass and
low-pass filters, resonance, level, pan, and what it sends to each send.
The sends are shared effects under `[sends.NAME]`: a tempo-synced delay, a
hall reverb, or, in SuperCollider, a chorus, a phaser or a drive.
`[voices.NAME.automate]` moves a strip's controls over the bars, as
`[bar, value]` points:

```toml
[voices.bass.mix]
highpass = 30
lowpass = 250
resonance = 0.35

[voices.bass.automate]
lowpass = [[1, 250], [17, 250], [25, 1400], [33, 2000]]
```

Try a longer echo: in `[sends.echo]`, raise `feedback` from 0.45 to 0.6,
render the block again, and listen to the stabs' tails.

To echo one word or one hit and leave the rest dry, throw it: a `throws` row
on the voice opens a send only on the steps marked `X`. And in SuperCollider
`[sends.NAME.automate]` moves an effect's own settings, such as an echo's
`feedback` and `beats`.
[Acid clave](../../../examples/projects/acid-clave/README.md) does both, and
its README says when.

A mix that sounds flat and cold is mostly missing three things: a bass under the
kick, something held between the hits, and width in the mids. For width, send
chords and strings to a chorus, which leaves everything under 150 Hz where it is:

```toml
[sends.chorus]
kind = "chorus"
rate = 0.4                 # sweeps a second

[voices.stabs.mix]
send = { chorus = -6 }     # dB
width = 1.3                # 0 is mono, 1 leaves it, 2 doubles its sides
```

Keep the kick and the bass out of it. A score with a chorus or a `width` renders
only in SuperCollider so far.

More: REQ-MIX-01 to REQ-MIX-03 and REQ-MIX-06 to REQ-MIX-08 in
[mix.md](../../../spec/components/mix.md), and what makes a club track warm and
full, [warmth-and-depth.md](../../research/warmth-and-depth.md).

## 5. Duck the bass under the kick

```toml
[sidechain]
trigger = "kick"
targets = ["bass", "organ", "strings_a", "strings_b"]
depth_db = 24.0
attack_ms = 2.0
release_ms = 430.0
```

Each kick starts a dip at its exact sample, so the ducking follows the
pattern rather than a detector, and the targets come back over the
release. The render measures each target against a render with the
ducking bypassed (the dip must reach its depth within 5 ms of the hit and
come back smoothly), and the whole mix just after each kick, so a pump
nobody can hear fails. 24 dB over 430 ms is the duck Dean chose for
production; the
[sidechain project](../../../examples/projects/sidechain/README.md) has
takes from bypassed to far too much. Duck only parts that hold under the
kick: a clap on 2 and 4 would lose its hit.

A pump is a style. For a track that should breathe without one, make only
room for the kick: a shorter, shallower duck on the low parts alone, and
`pumps = false`, which tells the checks that nobody is meant to hear it. Acid
clave ducks its sub and bass by 9 dB and lets them go in 150 ms.

More: REQ-BEN-12 in [benchmarks.md](../../../spec/components/benchmarks.md#req-ben-12-sidechain-ducking).

## 6. Master it

```toml
[master]
highpass = 25
maximizer = { boost = 12.0, ceiling = -2.1 }
loudness = -11
true_peak = -0.3
```

A track's own master is its club master, for a DJ playing it out on club
gear: -8 LUFS and no louder, with true peaks at or under -0.3 dBTP. It
gets there without squashing the drops: if its loudest three seconds go
much past -6 LUFS, it settles at -9, and if the limiter stops gaining
before that, it stays where it stopped. This one stopped at about -11. The
`maximizer` is Renoise's; a SuperCollider take is mastered to the same
`loudness` by mph itself. A track that goes to streaming services
gets a master of its own, at -14 LUFS and -1 dBTP, as the score's
`streaming` take shows.

A limiter that does all of the work presses a track flat. Four more settings
share it out, each doing a little, and Acid clave's master has them all:

```toml
mono_below = 120   # everything under 120 Hz in the middle, as a club's subs play it
warmth = 1.5       # dB of soft, tape-like curve on the highest peaks: harmonics, and a softer top
glue = 2           # dB a bus compressor takes off the loudest part
clipper = 2        # dB a soft clipper takes off the tallest peaks, before the limiter
```

They are asked for as what they take off, so they fit a mix at any level. They
work on a whole track's SuperCollider take, `mono_below` on a Renoise take too;
[grade 8](grade-08-renoise.md#7-master-a-renoise-take) has Renoise's own.

Render the whole track to hear its master. The report gives the loudness, the true
peak, the loudest three seconds and the loudness range, and its `shape` line
says how the loudest minute is spread, with a word and a hint for what is out of
line, such as thin, dull, narrow or empty:

```sh
uv run mph bench render BM-LTFS-05 --variant supercollider
```

More: REQ-MST-05 to REQ-MST-11 in
[mastering.md](../../../spec/components/mastering.md#req-mst-06-a-track-is-mastered-for-the-club),
and the research, [club-mastering.md](../../research/club-mastering.md).

## 7. Deliver it

Every render so far was a trial, its master alone. When the track sounds right, say
who made it, in `~/.config/mph/config.toml` for all your music:

```toml
[release]
artist = "Your name"
label = "Your label"
artwork = "~/Pictures/cover.png"   # any image: mph makes a small square JPEG of it
```

and what only this track has, in its `project.toml`:

```toml
[release]
title = "Loco Motion"
genre = "Detroit techno"
key = "C major"
original_title = "Love Train"      # a remix credits what it remixes
original_artist = "PillowTalk x Soul Clap"
```

Then:

```sh
uv run mph deliver BM-LTFS-05 --variant supercollider
```

It takes the render you last heard, or makes one if something has changed since, and
refuses to go on if any check fails: the loudness and the true peaks, nothing clipped,
no offset, a mono low end, a start with no gap. Then it writes your words into the
file, with the tempo and the year, and saves it in `~/Documents` with what made it. It
says where each value came from, and what nobody has said yet. Changed your mind about
the title? Change the table and deliver again: nothing needs rendering. `--stems` adds
each voice on its own, and renders them if they aren't there yet.

A CDJ or a laptop then shows the track by its name, and mph checks that every
CDJ since the first CDJ-2000 can play the file. It can ask that of any AIFF you
have:

```sh
uv run mph deliver --check "~/Documents/a track.aiff"
```

More: REQ-MST-02, REQ-MST-03, REQ-MST-12 and REQ-MST-13 in
[mastering.md](../../../spec/components/mastering.md#req-mst-02-one-command-hands-over-a-finished-track).

## 8. Release it

`mph deliver` hands you the file. **Finalize**, in Booth, makes the whole release: the
file, a cover, the text for its Bandcamp page and everything that made it, in one zip.
Open the track and press it, beside "Save a copy":

```sh
uv run mph app /benchmarks/BM-LTFS-05
```

![Booth's Finalize page, with the demo library](../../images/booth-finalize.jpg)

| Part of the page | What to do there |
|---|---|
| On a DJ's player | Check the title, artist, genre and key, which a CDJ shows. Each field says where its value comes from, and one you change counts for this release alone. What you leave empty is left out, everywhere |
| Cover | **Draw six covers** has [Setart](https://github.com/dnk8n/setart) draw them from the track itself: its key, its tempo and who plays in which bars. Pick one, or draw six more. Or use a picture of your own, at least 1400 x 1400 pixels for Bandcamp |
| On Bandcamp | Read the text for the track's page: what it is about, every recording with who made it and a link, its synths, and where its score is. Change what you like. A text you changed is yours, and stays |
| What to export | Choose mph's own render, or a file you finished from it yourself, in Renoise or anything else. Then say what goes into the bundle (below), and which folder to save it in |

**Finalize** at the bottom then checks the track, rendering only what is missing, and saves
the zip. The page says how far it is, and you can leave it and come back. When it is done it
shows where the zip is, with the text, the tags and the credits to copy into Bandcamp's own
fields.

**One table says what goes in.** Everything the zip can hold has a row there, either in the
bundle or excluded from it, and you can change every row but the finished file and its README.
Two kinds of things start excluded:

- **The stems**, each voice on its own. They are most of the zip, and may have to be rendered
  first, which takes minutes.
- **What is private:** every recording, whether from Freesound or from your own library, and
  what has one inside, such as its stem or a Renoise song. A sample pack lets you use its
  sounds in a track, and rarely lets you pass them on by themselves, and a stem with one
  sample in it is that sample. The free remix plays only synths, so it has nothing private.

**Some of it you may pass on after all,** such as a recording you made yourself. Put it in
the bundle, and confirm that you are allowed to. Only you can judge that, and mph takes no
responsibility for it. Every release asks again, and mph keeps what you said, and when:
`uv run mph catalogue share` lists it.

![What goes into a release, with the demo library](../../images/booth-contents.png)

**What was excluded stays with you.** Once the release is made, a second table lists all of
it, with where each thing is on your computer. Copy any cell, or press **Show in Finder**
beside a place. **Download the playlist** saves the audio among it as one `.m3u8` file, to
play in a player such as VLC. Neither the table nor the playlist is in the zip.

![What a release left out, with the demo library](../../images/booth-excluded.png)

When you have edited a recording in mph so far that it is your own, you can mark it as yours
to share, once
([grade 9, step 3](grade-09-stems-and-fitting.md#3-trim-trace-and-keep-what-you-make)). It
isn't private then, and no release asks about it.

A cover that Setart drew goes back to Setart as a pull request from your own GitHub login,
code and no picture, unless you turn that off. It takes the GitHub CLI (`brew install gh`,
then `gh auth login`). To send covers to a fork, and draw with it, name it in your config:

```toml
[artwork]
setart = "you/setart"
```

The command line does the same:

```sh
uv run mph cover BM-LTFS-05              # six covers to choose from
uv run mph cover BM-LTFS-05 --pick 3     # the one that is its artwork from now on
uv run mph deliver BM-LTFS-05 --contents # what the zip can hold, and what of it goes in
uv run mph deliver BM-LTFS-05 --zip      # add --stems for each voice on its own too
uv run mph cover BM-LTFS-05 --offer      # the pull request, once you're happy with it
```

`--include NAME` and `--exclude NAME` change a row of that list, such as `--exclude master.wav`.
With something private put in, mph saves nothing yet: it shows what you are to confirm, and a
code to say so with. It prints the list of what was excluded, and `--playlist` saves the
playlist too.

A mix that you finished by hand goes out the same way, with the song it came from:

```sh
uv run mph deliver BM-LTFS-05 --zip --own ~/Music/my-mix.wav --project-file ~/Music/my-mix.xrns
```

Before you publish it: Booth names any sound whose licence doesn't allow a release, but it
can't tell you who wrote the song. Love Train belongs to its writers, so a remix of it needs
their yes. And a shop has rules of its own: Bandcamp doesn't take music that is made wholly
or in large part by AI ([its words](https://blog.bandcamp.com/2026/01/13/keeping-bandcamp-human)).

More: [release.md](../../../spec/components/release.md), and the form's steps, REQ-UX-18 in
[companion-app.md](../../../spec/components/companion-app.md#req-ux-18-finalize-a-track).

## 9. Write a track of your own

The [`new-track` skill](../../../.claude/skills/new-track/SKILL.md) lays a
track out from nothing, and you can follow it by hand: a project with the
whole track as `BM-<CODE>-05.toml` and its first block as
`BM-<CODE>-01.toml`, where `<CODE>` is two to five capital letters of your
own. Start the score from this one: its sections, voices, mix, sidechain
and master are a template. Two more things a track can do:

- **Phrases:** melodic lines written once and cued in sections, like the
  horn here (REQ-TRK-08).
- **Clips:** whole bars of a recording, such as a song's vocal stem, cued
  by section and never stretched (REQ-TRK-02). They need the recording in
  your catalogue: [grade 9](grade-09-stems-and-fitting.md).

Or start from a brief of a few lines: `mph assemble` writes a track's
scores from it and the parts mph knows, with no model, and what it writes
is yours to change as above ([grade 7](grade-07-briefs-and-parts.md)).

## You can now

- arrange a track in sections and hear each change in a block
- set strips, sends, width, automation and ducking
- master a track for the club in stages, and hear what it is short of
- deliver it as one finished file, tagged for a DJ's player
- release it, with a cover of its own and the text for its page

Next: [grade 7, briefs and parts](grade-07-briefs-and-parts.md).
