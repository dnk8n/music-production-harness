# Rain, and how a background grows

Measured on 2027-01-01 and 02, after Dean gave
[Hands in the fog](../../examples/projects/hands-in-the-fog/README.md) 2 stars for its rain:
"too intense", and "in a constant pattern". A background like it should "start at an (only
just) inaudible level and slowly build suspense by increasing in domination. Half way point
it should be only just discernable", and its filters should move as gradually.

**The short answer.** How loud a background is says little about how well it is heard. The
first rain never changed its level, and it was a fifth of all that was heard where only
hands play and a twentieth where everybody does. Measured against what plays beside it, one
slow line fits three very different tracks: under hearing at first, just heard in the quiet
section round the midpoint, and half of all that is heard at the end. And rain isn't hiss.
What makes it rain is its single drops, and that it never says the same again.

What follows from it is in the spec: REQ-ASM-22 (how a background grows) and REQ-BEN-30
(mph's rain).

## Rain isn't hiss

Sixteen seconds of each, in third-octave bands. *Level* is beside the band at 1.25 kHz.
*Peaks* is the kurtosis of the band, which says how far its loudest moments stand out: 3 is
plain noise, and more is drops. The recording is the rain in Acid clave, light rain on a
street [1], measured in five places.

| | 1.25 kHz | 3.15 kHz | 5 kHz | 8 kHz | 12.5 kHz |
|---|---|---|---|---|---|
| **level (dB)** | | | | | |
| the recording | 0 | -3 to -4 | -6 to -7 | -7 to -8 | -12 to -13 |
| what mph had | 0 | 0 | -1 | -1 | -1 |
| mph's rain now, light | 0 | -2 | -4 | -7 | -10 |
| mph's rain now, heavy | 0 | -1 | -3 | -4 | -10 |
| **peaks** | | | | | |
| the recording | 3.5 | 5 to 6 | 8 to 13 | 12 to 170 | 8 to 55 |
| what mph had | 3.1 | 3.1 | 3.1 | 3.1 | 3.0 |
| mph's rain now, light | 3.0 | 9 | 20 | 55 | 9 |
| mph's rain now, heavy | 3.0 | 7 | 14 | 33 | 12 |

So what mph had was noise from top to bottom, and its top was 6 to 12 dB too strong. In a
recording the lows are a hush, thousands of drops too far off to tell apart, and the drops
close by stand out the more, the higher one listens. Others who synthesise rain start from
single drops too, and say how many fall rather than how loud it is [2]. mph's has both: a
hush that deepens as it rains harder, and over it five streams of drops on each side, from
10 drops a second to 250.

A second ear agrees. YAMNet, which was trained to name 521 sounds, hears a waterfall in what
mph had (0.79 of 1) and next to no rain (0.01). In the recording it hears rain at 0.49, and in
mph's rain now at 0.23 when light, 0.44 halfway and 0.56 when heavy.

It was also the same fourteen seconds, every eight bars, with a hole between. A listener
learns that within a minute. Now each stroke is other rain and lasts until the next has come
in over it. Two strokes are at most 0.02 alike, and where they overlap the level dips by less
than 0.1 dB.

## When a background can just be heard

`scripts/heard.py` renders a track with and without its background, through the mix and
before the master, and holds the two beside each other as an ear would. Its ear is made like
the one in PEAQ, the standard for judging audio codecs [3] [4]:
- bands half as wide as the ear's own, from 50 Hz to 16 kHz;
- a sound hides others in the bands round its own, less by 27 dB a bark down and by 12 up,
  and for 12 to 50 ms after it has gone;
- what is hidden can just be heard from 3 dB under that, and in the top from up to 6;
- a quiet room, 50 dB under the track.

What counts is how far over that line a background is in the six bands where it stands out
most, at the median moment. The first rain of Hands in the fog was at -36.7 LUFS from the
first bar to the last:

| Bars | Who plays | Over the line | Its share of the loudness |
|---|---|---|---|
| 1-32 | a kick, a shaker, a conga and a clave | +23 to +24 dB | 21% |
| 33-80 | a bass, a clap, hats and a thumb piano with them | +6 to +11 dB | 6 to 10% |
| 81-104 | no kick, no bass | +19 to +22 dB | 13% |
| 105-152 | everybody | +4 to +6 dB | 4% |
| 153-176 | everybody but the toms, the bell and the open hat | +7 to +8 dB | 5% |
| 177-200 | the first four again | +23 to +24 dB | 21% |

It was never hidden, and it was at its most intense in the first minute, which is what Dean
heard.

## One line for every track

Its strip's level goes evenly from -34 dB at the first bar to -24 at the midpoint, and from
there to +4 at the end, while its low-pass opens from 1 to 16 kHz. Hands in the fog, a dub
techno track and a West African one with that line:

| | Hands in the fog | Dub techno | West African |
|---|---|---|---|
| The first 16 bars | -9 to -5 dB, 0% | -2 to +1, 1 to 3% | -5 to -2, 1% |
| From there to the midpoint | -20 to 0, 0 to 1% | -11 to 0, 0 to 1% | -25 to -11, 0% |
| The quiet section round it | -1 to +8, 1 to 2% | +6 to +10, 2 to 3% | +2, 1 to 2% |
| The fullest section after it | -10 to +5, 0 to 3% | +3 to +11, 1 to 6% | -5 to +8, 1 to 6% |
| The last but one | +9 to +15, 5 to 10% | +18 to +27, 9 to 18% | +13 to +15, 13 to 16% |
| The last | +31 to +36, 35 to 46% | +52 to +57, 44 to 68% | +32 to +37, 45 to 55% |

- **The start** lies just under the line, since a track starts with few voices and the line
  is low there. A few dB more, and the rain is the first thing heard.
- **The midpoint** is where these three forms go quiet, so that is where a background is
  made out for the first time. In the full section after it the drums cover it again, for
  the last time.
- **The end** is heavy because the others leave while it goes on growing. So it needs no
  more than 28 dB in the second half, one dB every three or four bars, and nobody hears it
  move. KMRU, who starts many a track from a field recording, makes changes of volume tiny
  and gradual as well [5].
- **The low-pass** keeps the drops back at first and lets them out as the rain comes closer.

## A recording as the background

A recording of rain, a crowd or birds has the same fault when one stroke of it is struck
again and again. So each stroke goes on where the last one left off, and comes in over one
second as that one goes: together the strokes are the recording itself, to within -150 dB,
until it is over, and then from another place in it. Its part says how long it is (`lasts`,
REQ-PRT-01).

Three recordings of Acid clave's on the same line, the first and the last in Hands in the
fog and the crackle in a dub techno track:

| | The first 16 bars | The quiet section round the midpoint | The last |
|---|---|---|---|
| Rain from a window | -12 to -9 dB | -3 to +4 dB | +26 to +32 dB, 26 to 35% |
| The crackle of an old record | never heard | heard 12% of the time | 91 to 98% of the time, 11 to 30% |
| A blackbird | never heard | up to 14% of the time | 63 to 78% of the time, 3 to 6% |

What comes in ticks or in phrases is heard by its loudest moments first, so for those the
part of the time says more than the median. The line does for all three what Dean asked for,
but a bird rests between its phrases and doesn't get heavy by the end. A brief that wants it
to turns it up, with `gain_db` (REQ-ASM-13).

## How far to trust it

- It is a model of an ear, and the judge is Dean's. It agrees with both notes of 2027-01-01.
  Whether its line is where Dean hears a background come in is for Dean's rating of the new
  version to say. Move `LEVELS` in `src/mph/brief/backgrounds.py` then, and this page.
- It knows nothing of attention. A listener who waits for rain hears it a few dB sooner,
  and one who dances later.
- It listens before the master, whose limiter brings a quiet section up by a few dB. That
  moves the background and the others alike.

To measure a track's own background, in about a minute for six of music:

```sh
uv run python scripts/heard.py BM-HITF-05 place
```

## Sources

1. BonnyOrbit, ["Light rain on street"](https://freesound.org/s/380651/), Freesound, CC0.
2. Shiguang Liu and Dinesh Manocha, [Sound synthesis, propagation, and rendering: a survey](https://arxiv.org/pdf/2011.05538),
   2021, sections 2.4.7 (rain from single drops) and 2.2 (falling rain by how many drops
   fall).
3. ITU-R, [Recommendation BS.1387](https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.1387-2-202305-I!!PDF-E.pdf),
   the objective measurement of perceived audio quality (PEAQ).
4. Peter Kabal, [An examination and interpretation of ITU-R BS.1387](https://www.mmsp.ece.mcgill.ca/Documents/Reports/2002/KabalR2002v2.pdf),
   McGill University, 2002, sections 2.8 (slopes) and 5.5 (the 3 dB).
5. XLR8R, [Artist tips: KMRU](https://xlr8r.com/artist-tips/artist-tips-kmru/).
