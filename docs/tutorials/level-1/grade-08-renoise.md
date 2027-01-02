# Level 1, grade 8: Renoise and Surge XT

With Renoise, mph builds each take as a Renoise song you can open, play
and change by hand, and renders it there. Renoise is the last creative
tool in mph: it holds the patterns, the mixer and the master
([ADR-0009](../../../spec/decisions/ADR-0009-renoise-holds-the-patterns.md)),
and its takes can play Surge XT, a free synth, where SuperCollider plays
mph's own synths.

**You need:** [grade 3](grade-03-the-examples.md), and Renoise 3.5 or
later, which needs a licence. Surge XT is free. Everything else in mph
works without either.

## 1. Install Renoise and Surge XT

```sh
uv run mph install renoise              # says where to get it: it's a licensed app
uv run mph install surge-xt --yes       # or: brew install --cask surge-xt
uv run mph doctor --stage renoise
```

More: [reference-mac.md](../../reference-mac.md#the-tools) lists the
versions Dean's Mac runs.

## 2. Install the bridge tool

```sh
uv run mph renoise install
uv run mph renoise status
```

`install` copies mph's Lua tool into Renoise's Tools folder. It is how mph
drives Renoise: it hands the tool a job, and the tool builds the song,
saves it and renders it. Run it again after updating mph, then restart
Renoise; `status` says whether the installed tool matches this checkout.

More: REQ-REN-03 in
[renoise.md](../../../spec/components/renoise.md#req-ren-03-scripted-render-through-a-job-folder).

## 3. Render a Renoise take

Save and quit your own Renoise first: mph starts its own copy for each
render, refuses to render while one it didn't start is open, and quits the
one it started when its renders are done.

```sh
uv run mph bench render BM-DRUM-02 --variant renoise
uv run mph bench render BM-DRUM-01 BM-DRUM-02 BM-DRUM-03 --variant renoise
```

Render several in one command, so Renoise starts once for them all. Once
the tool is installed, takes that don't name their engine, such as
`synth-kit`, render in Renoise too, unless you add `--engine
supercollider`. A take is measured the same way in either engine.

What you need to know:
- A whole track's Renoise take takes much longer than its SuperCollider
  one: about 40 minutes in full for the free remix with Surge XT on Dean's Mac, and
  a trial (without `--stems`) a fraction of that. Keep the Mac awake, lid open
  and on the charger.
- Benchmarks with a sidechain or a melodic voice render in SuperCollider
  only, until issues #30 and #50 build their Renoise takes; an arranged
  track always has a Renoise take (REQ-BEN-07).

## 4. Open a take in Renoise

In Booth, a take that saved a song has **Open renoise in Renoise** (the
button names the take). A take's bundle holds the same song,
`<id>.xrns`, with its samples and plug-in settings inside.

Inside, each voice is a track and an instrument, a synth part is a sampled
instrument, the sends are send tracks, and the duck is Gainer automation
(REQ-REN-09 to REQ-REN-11). Change what you like and save it as your own.

What you need to know: mph doesn't read your changes back. A song is built
from the score every time, so keep what you like by writing it into the
score; otherwise the next render replaces it (REQ-REN-01). A song that you
finish in Renoise and render there yourself is still a release: Finalize takes
your file in place of mph's
([grade 6](grade-06-a-whole-track.md#8-release-it), REQ-REL-10).

More: REQ-UX-09 in
[companion-app.md](../../../spec/components/companion-app.md#req-ux-09-open-a-take-in-renoise).

## 5. Play Surge XT in a take

A voice can say how the Renoise take plays it: a Surge XT patch, and the
knobs turned on it.

```toml
[voices.bass.renoise]
plugin = "Surge XT"
patch = "patches_3rdparty/Damon Armani/Basses/Bass N4.fxp"
transpose = 24     # its maker set it two octaves down
```

The SuperCollider take keeps the voice's own synth. Many patches play a
little differently each time (a free-running oscillator, drift, noise):
the take plays them as picked, leaves them out of its renders-match check,
and keeps that render's file, since it can't be made again (REQ-AUD-05,
REQ-RET-08). The free remix's
[BM-LTFS-05.toml](../../../examples/projects/love-train-remix-1-free-synthesised/BM-LTFS-05.toml)
plays a Surge XT patch on every voice of its Renoise take, and brings those patches
along where a track from a brief uses one of its sounds
([grade 7](grade-07-briefs-and-parts.md)).

More: REQ-REN-15 in
[renoise.md](../../../spec/components/renoise.md#req-ren-15-a-voice-that-plays-surge-xt-in-the-renoise-take).

## 6. Find patches with the Surge XT lab

The lab plays every Surge XT patch, measures it, and offers each voice of
a block the candidates that fit it, with variations, in a page to listen
to. It runs on the Mac, outside Renoise:

```sh
uv run python scripts/surge_lab.py --block BM-LTFS-01
uv run python scripts/surge_lab.py --block BM-LTFS-01 --picks "bass 3, kick 2"
```

The second prints the Renoise tables for the candidates you picked, to put
under each voice in the score. `--target BM-LTDJ-01` aims every voice at
the sound the same voice plays in another benchmark.

More: REQ-REN-14 in
[renoise.md](../../../spec/components/renoise.md#req-ren-14-a-sound-lab-for-surge-xt),
and how Dean's picks went, in
[lessons-free-remix.md](../../lessons-free-remix.md#building-sounds-in-surge-xt).

## 7. Master a Renoise take

A Renoise take is mastered in Renoise, by two devices at the end of its master track
that you can open and turn: the Bus Compressor, which holds the loudest parts
together, then the Maximizer, which makes it loud.

```toml
[master]
mono_below = 120                      # mph does this one, on the finished render
compressor = { threshold = -16 }      # Renoise's Bus Compressor: 2 to 1, before the Maximizer
maximizer = { boost = 12.0, ceiling = -0.8 }
loudness = -8
true_peak = -0.3
```

The boost makes the master loud, and the ceiling then turns all of it down, by just
enough to keep the peaks between samples under `true_peak`. The right threshold,
boost and ceiling depend on the mix, and one run finds them. Save and quit Renoise,
then:

```sh
uv run python scripts/renoise_master.py BM-MST-01
```

It renders the take's song through a row of each device, one setting at a time,
prints what every setting did to the loudness, the range and the peaks, and ends with
the lines to put in `[master]`. A long track takes its own length several times
over, so give it fewer settings to try, such as
`--thresholds=-24,-16 --boosts=9,12`, or find the threshold on a block.

A render in full says how much the Maximizer takes off the loudest three seconds
(`held_db` in its report): the less, the better a hit keeps its shape.

More: REQ-MST-01 in
[mastering.md](../../../spec/components/mastering.md#req-mst-01-mastering-in-renoise-first).

## You can now

- render takes in Renoise beside SuperCollider ones, and compare them
- open a take in Renoise and keep your changes in the score
- give a voice a Surge XT patch, and find patches with the lab
- master a take with Renoise's own compressor and Maximizer

Next: [grade 9, stems, fitted synths and disk](grade-09-stems-and-fitting.md).
