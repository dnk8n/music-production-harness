# Hands in the fog

A night of hands on skins, a low bass and a thumb piano, in the fog of dub techno. It
rains from the first bar, too softly to notice. Halfway you might, and at the end the rain
has the night to itself. 200 bars at 124 BPM, 6:31 with the rain that is left (#79,
slice 4).

mph made it from two styles, how much of each, and a seed: [brief.toml](brief.toml) says
nothing else of the music. `mph assemble` chose the form, the notes, the sounds and the mix
from [parts](../../../parts/README.md), fitted them to each other and wrote the scores, with
no AI model. How it does is in
[spec/components/briefs.md](../../../spec/components/briefs.md) (REQ-ASM-01 to
REQ-ASM-22). [Acid clave](../acid-clave/README.md) is the other kind of brief, which says
when each player comes in and which knob turns.

| Benchmark | What it is |
|---|---|
| BM-HITF-05 | the whole track: 200 bars, mastered for the club |
| BM-HITF-01 | bars 105-136 of it, the first 32 bars with everybody in: the block to judge first (REQ-ASM-08) |

## The night

| At | Section | What happens |
|---|---|---|
| 0:00 | Hands | A kick, a shaker, a conga and a clave. It rains, but nobody hears that yet |
| 1:02 | Ground | The bass, long notes off the beat, and a clap that answers itself in every other bar |
| 1:33 | Thumbs | A thumb piano in the clave's gaps, and hats made of air |
| 2:35 | Night | The kick and the bass stop, and with them the clap, the clave and the hats. A warm pad closes slowly under the conga and the thumb piano, and the rain can just be made out |
| 3:21 | Fire | Everybody, with a bell, a fill on the toms every eight bars, and the pad opening again. The drums cover the rain until about 4:25 |
| 4:54 | Thumbs again | The toms, the bell and the open hat leave, and the rain is closer than it was |
| 5:41 | Hands again | The four it began with, and the rain takes over from them |
| 6:27 | | The last beat, and two more bars of rain |

## The rain

The first rain stood out most where it should have been hardly there, and the same fourteen
seconds of it came back every fifteen, with a hole between ("What Dean thought", below). This
one grows through the whole track, by its strip alone: its level and its low-pass go up on
one even line. [scripts/heard.py](../../../scripts/heard.py) measures how far a background is
over the level at which it can just be heard (or under it), and what share of the loudness
is its own:

| | The first rain | its share | This one | its share |
|---|---|---|---|---|
| Hands | +23 to +24 dB | 21% | -9 to 0 dB | under 1% |
| Ground, Thumbs | +6 to +11 | 6 to 10% | -20 to -17 | nothing |
| Night | +19 to +22 | 13% | -1 to +8 | 1 to 2% |
| Fire | +4 to +6 | 4% | -10 to +5 | 0 to 3% |
| Thumbs again | +7 to +8 | 5% | +9 to +15 | 5 to 10% |
| Hands again | +23 to +24 | 21% | +31 to +36 | 35 to 46% |

And it is other rain. What mph had was nearly plain hiss. This has single drops, as a
recording of rain does, and no stroke of it is like another (REQ-BEN-30). Every brief with
a background that plays all the way through gets the same (REQ-ASM-22), and what was
measured is in
[docs/research/rain-and-backgrounds.md](../../../docs/research/rain-and-backgrounds.md).

## What is in it

13 voices, all mph's own synths, so the track is free to publish as it is
(`licence:clear`). The nearest take is BM-ACL-05, Acid clave, which plays 5 of them too.

| Role | Notes from | Sound |
|---|---|---|
| kick | BM-DRUM-01, four to the floor | its synth kit's |
| shaker | new: three strokes and a rest | BM-DRUM-08's synth kit |
| conga, clave | BM-DRUM-08 | its synth kit's |
| clap | new: two and four, and an answer in every other bar | new: short and soft |
| closed hat | BM-DRUM-01 | new: a soft tick |
| open hat | new: some of the offbeats | new: short and airy |
| bass | new: long notes off the beat | new: dark and long |
| thumb piano | Acid clave's, three semitones lower | new: wood and air |
| pad | new: one chord held for four bars | new: warm and slow |
| toms | Acid clave's fill every eight bars | new: a low skin |
| bell | new: two hands on an agogo | new: small and bright |
| rain | Acid clave's, a stroke every eight bars | new: a courtyard at night |

"New" is a part an agent made at level 3 for slice 4, from studies of records in the two
styles ([docs/research/forms-and-lines.md](../../../docs/research/forms-and-lines.md)). The
form is Afro house's (`hands-then-thumbs`) and the mix dub techno's
(`echoes-and-a-slow-filter`): a 3/16 echo that feeds back more in the quiet sections, and a
hall that opens there from 4.5 to 7.5 seconds.

## How to hear it

```sh
uv run mph bench render BM-HITF-05 --variant supercollider   # its master, to try it
uv run mph app                              # listen, and rate it
uv run mph deliver BM-HITF-05               # the finished file, checked and tagged, with all that made it
```

It needs no samples and no Renoise. For another night, change the `seed` and run
`uv run mph assemble hands-in-the-fog`. `--explain` says why each part was picked, and what
else might have been.

## What was measured

In SuperCollider, in a cloud copy (2027-01-02), the whole track passes every check a master
answers to (REQ-MST-03): -8.0 LUFS as delivered with true peaks at -0.3 dBTP, nothing
clipped, its two channels 0.999 alike below 120 Hz, and all of its 6571 hits in time. In
its loudest minute, which starts at 4:21, it falls 15.8 dB between hits, where Acid clave
falls 16.6 (REQ-MST-11).

## What Dean thought

- 2027-01-01, 2 stars, of its rain: "The rain is too intense and comes in too predictably in
  a constant pattern. It would be more interesting if it started out light in the track,
  hardly noticeable until the midpoint of the track, and then heavy at the end."
- The same evening, 2 stars for its block: "Good feeling, but the rain is too predictable
  in its intervals. With foley like this background rain it is better to start at an (only
  just) inaudible level and slowly build suspense by increasing in domination. Half way
  point it should be only just discernable. Play with frequency filters or other effects in
  an equally gradual manner."
- This version is the answer, and it waits for Dean's ears. Only the rain is different: every
  other voice plays what it played, where it played it.
