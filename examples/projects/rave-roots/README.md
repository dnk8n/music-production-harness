# Rave roots

Two whole tracks made the way the rave records of 1988 to 1994 were: sampled breaks
played again off pads, a sub written before anything else, one chord on a sampler, one
voice, and a drop that is a gap. They are Dean's ideas 15 and 16 (issue #49), first
made as drum patterns on their own and then, at Dean's word, as records.

| Benchmark | What it is |
|---|---|
| BM-RAVE-01 | **All night long**: jungle techno, F minor, 160 BPM, 128 bars, 3:13 |
| BM-RAVE-02 | **It's a beat**: bleep and bass on tech house drums, A minor, 127 BPM, 88 bars, 2:47 |

Each is mastered for a club: -8 LUFS, true peaks at -0.3 dBTP, mono under 120 Hz. What
they should be, and why, is in
[spec/tracks/rave-roots.md](../../../spec/tracks/rave-roots.md). How the records were
made, with 43 sources, is in
[docs/research/rave-production.md](../../../docs/research/rave-production.md).

## All night long

| At | Section | What happens |
|---|---|---|
| 0:00 | outside | You can hear it from the car park: the break, the kick and the bass through a wall, a crowd, somebody singing |
| 0:12 | doors | The doors open over eight bars, and the chord's rhythm comes through. Then nothing, for half a bar |
| 0:24 | drop | The sub falls two octaves and lands by itself. Two drummers at once over it, and a bar later the bass line starts |
| 0:36 | stabs | The chord: a 1983 Roland, a real piano and an organ as one sound |
| 0:48 | all night | Janie Joelle sings it, and the last word goes into the echo |
| 1:12 | lights | No drums. A piano, a cello, the crowd |
| 1:24 | strings | Violins, long bass notes, and the second drummer coming back from far off |
| 1:36 | hoover | A kick on every beat under the break, and a real Roland Juno-2 opening up over sixteen bars |
| 2:00 | hands up | The piano, the strings and the voice, over all of that |
| 2:24 | dub | Half the speed: a new bass line, a chop on the piano, a siren into the echo |
| 2:48 | out | One by one, until only the crowd is left |

## It's a beat

| At | Section | What happens |
|---|---|---|
| 0:00 | drums | A kick, a hat that swings hard, and a conga under somebody's hands |
| 0:08 | in | The clap, more of the conga, a Rhodes chord behind a filter |
| 0:15 | bass | The sub falls and lands by itself. Then it is the tune, with a live break rolling under the drum machine |
| 0:30 | | A bleep joins, four octaves over the bass, in the bass's own rhythm |
| 0:45 | voice | Janie Joelle again: it's a beat |
| 1:16 | strings | No kick. The violins and a cello move under one note that doesn't |
| 1:31 | back in | The kick from far off, then the break and the hats |
| 1:46 | roll | Everything, with a reese an octave over the sub |
| 2:16 | full | The strings come back over it |
| 2:31 | out | The drums, and the Rhodes closing |

## Tricks worth stealing

| Listen for | At | Who did it | How it is written |
|---|---|---|---|
| a break cut to single hits and played again as something else | 1 from 0:24 | 2 Bad Mice, The Prodigy | `cuts` and `chop` (REQ-BEN-27) |
| two breaks at once | 1 from 0:24 | Renegade's "Terrorist" | the `top_` voices, each a hit of a second recording (REQ-BEN-24) |
| a kick of your own under the break's | 1 from 0:24 | Liam Howlett | the `weight` voice |
| the sub falling into the drop | 1 at 0:24, 2 at 0:15 | an 808's long kick | `boom`: `mph_sub` with `drop = 24` (REQ-BEN-28) |
| bass at half the drums' speed | 1 at 2:24 | DJ Krust: "they're played at half speed" | the `sub_dub` notes |
| a bleep that copies the bass's rhythm | 2 from 0:30 | Unique 3's "The Theme" | `bleep`: `mph_sub` again, dying away (`fade`) |
| one chord moved up and down | 1 from 0:36 | everybody with a sampler | a recording of a chord with its `root` (REQ-BEN-25) |
| the hoover | 1 at 1:36 | Second Phase's "Mentasm" | a real one, with a filter opening (REQ-MIX-03) |
| the voice sped up into the track's key | 1 from 0:48 | the hardcore records | `rate = 1.386`, five and a half semitones (REQ-BEN-24) |
| the last word thrown into an echo | both | dub | the `echo` send turned up where a line ends (REQ-MIX-06) |

## The recordings

Every one is from Freesound, free to use, and played by a person or a real machine.
None is cut from a famous record. The repo holds only each one's hash and number, and
`mph projects fill` fetches it.

These ask for credit, so anything made with them has to give it. Here all of them were
cut, tuned and mixed:

| Sound | On Freesound | Licence |
|---|---|---|
| the voice in All night long | "Janie Joelle.All night long" by juskiddink, who asks: credit Janie Joelle and Freesound ([108856](https://freesound.org/s/108856/)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| the voice in It's a beat | "Janie Joelle.It's a beat" by juskiddink, who asks the same ([108854](https://freesound.org/s/108854/)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| the piano's chords | "piano F Minor chord.4th octave.wav", "piano F Minor chord.3rd octave.wav" and "piano F Major chord.4th octave.wav" by juskiddink ([112567](https://freesound.org/s/112567/), [112566](https://freesound.org/s/112566/), [112564](https://freesound.org/s/112564/)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| the congas | "CONGA LOOP 8BARS 100BPM.wav" by sandyrb, played by Jana Heyer ([86660](https://freesound.org/s/86660/)) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| the Rhodes | "Cminor7.wav" by RealRhodesSounds ([4197](https://freesound.org/s/4197/)) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |

These are CC0, which asks for nothing. Here it is all the same:

| Sound | On Freesound |
|---|---|
| All night long's two breaks | "Drums Funk Groove 7 Ride" and "Drums Breakbeat 3 No Kick" by RutgerMuller ([50722](https://freesound.org/s/50722/), [50714](https://freesound.org/s/50714/)) |
| It's a beat's break, and its light snare | "Drums Funk Groove 6" by RutgerMuller ([50721](https://freesound.org/s/50721/)) |
| the crash | "Drum Fill 1 (toms, snare, kick, crash, hihats)" by RutgerMuller ([478554](https://freesound.org/s/478554/)) |
| the hoover | "Hooooover.wav" by woowah, sampled from a Roland Juno-2 ([11506](https://freesound.org/s/11506/)) |
| the stab | "Roland JX-3P - Rave Stabbing - E#4" by modularsamples ([307100](https://freesound.org/s/307100/)) |
| the piano's single notes | "Upright Piano Remeau up close XY - C4" by Sadiquecat ([794435](https://freesound.org/s/794435/)) |
| the singer with no words | "Beautiful Soul Woman Vocal Shots" by CVLTIV8R, with vocals by Kait Rayn ([817609](https://freesound.org/s/817609/)) |
| the strings: a cello and a violin section | "vibrato sustain" notes by sgossner ([372839](https://freesound.org/s/372839/), [374592](https://freesound.org/s/374592/)) |
| the crowd | "Crowd of 30,000 People with Whistles, Applause and Cheering V9" by sophia.hussain ([729994](https://freesound.org/s/729994/)) |

Everything else is synthesised by mph: the subs, the reese, the siren, the organ under
the stab, the bleep and the drum machines.

## How to hear them

```sh
uv run mph projects fill rave-roots --yes   # once: the recordings, from Freesound
uv run mph bench render BM-RAVE-01 --variant supercollider
uv run mph bench render BM-RAVE-02 --variant supercollider
uv run mph app                              # listen, and rate them
```

The first command needs Freesound's keys
([grade 4 of the tutorials](../../../docs/tutorials/level-1/grade-04-your-sounds.md)
sets them up). Without the recordings both still render, in the same key and with the same
notes, on mph's own synths, and pass every check. Play them on something with real low
end: the bass is a sine, mostly from 44 to 65 Hz, and a phone has nothing down there.

The scores pin each recording by the hash of its original, which that command fetches: all
but the crowd, whose original is an MP3 that SuperCollider can't play, so its preview is
pinned and fetched. The tracks were made with the public previews, in a cloud copy, and
either file of a recording plays in the other's place (REQ-BEN-16): each original was
measured on Dean's Mac beside its preview (2026-12-30), and starts when it does, to 0.02 ms,
and is as loud, to 0.2 dB. The previews need no keys:

```sh
uv run python scripts/freesound_previews.py DATA_DIR 50722_179538 50714_179538 \
  50721_179538 478554_179538 11506_31243 307100_2050105 794435_5287430 817609_2520418 \
  729994_15427678 372839_2475994 374592_2475994 112564_649468:cc-by 112566_649468:cc-by \
  112567_649468:cc-by 108856_649468:cc-by 108854_649468:cc-by 86660_14771:cc-by 4197_7740:cc-by
```

## What was measured

In SuperCollider, in a cloud copy (2026-12-26), both pass every check a master answers to
(REQ-MST-03), with every part rendered alone and checked too:

| | loudness | lows | top | sides against the middle | falls between hits |
|---|---|---|---|---|---|
| All night long | -8.0 LUFS | +1.6 dB | -3.6 dB | -6.2 dB | 11.9 dB |
| It's a beat | -8.0 LUFS | +4.5 | -2.9 | -9.7 | 16.6 |

The masters Dean loves are beside them in the
[research](../../../docs/research/rave-production.md#what-the-numbers-say). From the
original recordings, on Dean's Mac (2026-12-30), both pass the same checks, and every
number is within 0.1 dB of these.

## What Dean thought

- 2026-12-26, of the jungle break and the tech house pattern, each a loop on its own:
  "I think we need to step up the research effort to produce viable results. These don't
  cut it. Look into rave history from late 80s and early 90s for their techniques. Combine
  with sub base and other sounds that combine. Don't optimize for a phone, keep to the
  club. Do a mastered sample so I can hear it in its fullness."
- These two are the answer. They were balanced by measurement and by a sound tagger, not
  by ear. The first files Dean was sent lacked their crash cymbals (REQ-BEN-16 says why);
  the second ones, the same day, have them.
- 2027-01-01, of both, rated in Booth: 5 stars each, "Amazing!". Dean asked for no change.
  What they are made of are parts now, so a brief of two lines makes a track of the same
  kinds: `jungle`, or `tech-house` ([parts/](../../../parts/README.md), #79).
