<!--
Research for Dean's request of 2026-12-26 on PR 121: "Look into rave history
from late 80s and early 90s for their techniques. Combine with sub base and
other sounds that combine. Don't optimize for a phone, keep to the club."
What mph does with it is REQ-BEN-27 and REQ-BEN-28 in
spec/components/benchmarks.md, and the two tracks of
examples/projects/rave-roots; the spec wins wherever they differ.
-->

# How rave records were made, 1988 to 1994

Researched on 2026-12-26. Dean had heard a chopped break and a tech house beat,
each on its own: "I think we need to step up the research effort to produce viable
results. These don't cut it."

**The short answer.** A bare break was never the record. The people who made these
tunes say the same few things in different words. The bass comes first, chosen by how
it shakes a room, and it moves at half the speed of the drums. The break is an
instrument: cut to single hits, laid out on a sampler's keys, played again with more
than one break at once, and roughened on purpose. Over them sits one sampled chord,
played up and down like a note, one voice, and one sound nobody has heard before.
About seven things play at a time. Something changes every eight bars, mostly by
muting. And it was made for one place: tested on a club's system, on an acetate, and
changed when the floor didn't move.

## The low end

| What they did | Evidence |
|---|---|
| Chose the bass by what it did to a room, and wrote round it | LFO's "LFO" pairs a high note with the heaviest sub tone the group could find, and was changed after club plays; its cut blew the cutting system's fuses [1][2]. 4hero picked the notes that "make the room shake the most" [6] |
| Made the bass the tune | Unique 3's "The Theme" copies its bassline's rhythm in the bleeps over it [3][4]. Housey Doingz' dub basslines are the riff [43] |
| Played it at half the drums' speed | DJ Krust: "The basslines come from everywhere, they're played at half speed" [8]; reggae lines at half the break's tempo [10]; Reynolds in 1995: nearly everything but the breaks moves "at half-speed or slower" [35] |
| Made it from almost nothing | an 808 kick sampled and played as a note, with light overdrive [10]; feedback from a mixer, recorded [3]; a sub from a Roland MC-202 on Altern-8's records [9]; a sine under everything else |
| Put a moving bass an octave over the sub | the Reese: two or more saws a little apart, a low-pass filter, some drive [12][13], reused in "Terrorist" [14]. 2 Bad Mice copied theirs from "Energy Flash" [20], whose sub sits on a low A flat and whose bass waits until bar 25 [15] |
| Kept it where a club's boxes work | keys that put the bass at about 45 to 55 Hz [11]; a mastering engineer's weight at "About 60 Hz", nothing under 30, and "keep your bass-end mono" [40]; no reverb down there, and 250 to 500 Hz cut where it clouds [42] |

## The break

| What they did | Evidence |
|---|---|
| Cut it to single hits, laid them out on keys, and played them again | 2 Bad Mice put slices on a keyboard and started "Bombscare" from its snare [20][21]; Howlett joined pieces of several loops [16][17] |
| Ran more than one break at once | the "Valley of the Shadows" break plays three times over itself [23]; an Amen under a Think break in "Terrorist" [14]; two copies panned apart [11] |
| Layered a kick under it | Howlett: a booming kick on top of the break's own [16][18] |
| Tuned it, each hit on its own as well | pitch-bent down as far as 12 semitones [20]; one break sampled at several pitches [7]. A break moved to another tempo changes by 1731 x ln(new/old) cents [27] |
| Roughened it | Playford: "add some noise to them, give them some horrible EQ, distort them" [19]; resampled through reverb and distortion, over and over [26]; 12-bit samplers and 8-bit Amigas [28]. "in big studios the sound is too clean", said Nightmares on Wax [25] |
| Spread it | a break as two mono files moving round the stereo field [19] |
| Rolled snares by hand and by machine, stretched time | time-stretch came with the Akai S950 [24]; Goldie and 4hero pitched drums through an H3000 [7][22] |

## Over the top

| What they did | Evidence |
|---|---|
| Sampled one chord and played it up and down, so every note has the same shape | parallel chords, "sampled chords" [30] |
| Stacked that stab from several sources | an analogue brass, an organ, a piano, short, with a pitch drop or a filter [31] |
| The hoover | the Roland Alpha Juno's preset "What the": a saw and a square with pulse width moving, a sub two octaves down, chorus, and pitch that falls into the note [32] |
| Piano played hard and even, in chords that jump | cut near 500 Hz, lifted near 2.5 kHz, driven, a short room [33]; "octave-skipping piano oscillator-riffs" and "frenetically staccato synth-stabs" [35] |
| Took a voice from somewhere else | sped up with the tempo; a ragga line in "On a Ragga Tip" [34]; "We Are I.E." from an Algerian record [36]; spoken voices in "Valley of the Shadows" [23] |
| One string note, one arpeggio, a long delay | 4hero, four hours' work [23]; Derrick May laid strings over a drum machine for warmth [29] |
| The room itself | Altern-8 listed "crowd noises, sub bass, breakbeats, acidy sounds" [9] |

## The form

- **A change every eight bars, a new riff every sixteen.** "Out of Space" (148 BPM):
  strings for 8 bars, the melody at 9, drums at 17, a gap at 33, the drop at 35, and
  something new every 8 bars after that [37]. Acen: "big riff changes every 16 bars" [38].
- **Written full, then carved.** Build eight bars with 20 to 30 parts, copy them out
  and take parts away [39]. Unique 3's tracks were made by muting channels [5].
- **Few things at once.** "Terrorist" has about seven [14].
- **The drop is a gap, not a riser.** The drums stop, a voice or a chord is left
  hanging in its echo, and the bass comes back with everything.
- **Tempos seen:** 118 to 125 BPM in 1988 to 1990, 130 to 148 in 1991 and 1992, 158 to
  165 in 1993 and 1994. Roni Size: "We go straight in at 165 bpm" [8].

## The master

"We master straight onto DAT", said Krust [8]. The loudness came from the cut: a
dubplate made at a house such as Music House, played out the same night, and the mix
changed after it [14][41]. mph's club master (REQ-MST-06) stands in for that, with
everything under 120 Hz mono, as a lacquer needs it.

## What mph does with it

| Technique | In mph | Hear it |
|---|---|---|
| a break cut to pads, from anywhere in a recording | `cuts` on a break's sound, played by its `chop` (REQ-BEN-27) | BM-RAVE-01 from bar 17 |
| each hit softer, up, down, backwards, rolled | `soft`, `pitch`, `reverse`, `roll` (REQ-BEN-27) | the last bar of every eight |
| the whole break tuned, whatever the tempo | `tune` in the break's `params` (REQ-BEN-27) | BM-RAVE-01's is 4.3 semitones up, where the tempo alone would make it 8.6 |
| two breaks at once, panned apart | a second recording, struck at its own speed (REQ-BEN-24) | BM-RAVE-01's `top_a` to `top_g` |
| a sub that is felt, and driven on its accents | `mph_sub` (REQ-BEN-28) | both tracks |
| a Reese an octave over the sub | `mph_reese` | BM-RAVE-01 from bar 97, BM-RAVE-02 from bar 57 |
| the sampled chord | a melodic voice with a `chord`, or a recording of a whole chord with its `root` (REQ-BEN-25) | the stabs, both pianos, the Rhodes |
| the hoover | a real Juno-2 from Freesound; `mph_hoover` without it | BM-RAVE-01 from bar 65 |
| bleeps that copy the bass's rhythm | `mph_sub` played high, dying away (`fade`) | BM-RAVE-02 from bar 17 |
| grit | the `drive` send under the drums (REQ-MIX-05) | all through |
| dub echo at a dotted eighth | the `delay` send, turned up where a part leaves (REQ-MIX-06) | the gaps before both drops |
| a change every eight bars, by muting | `sections` and `level` turning (REQ-TRK-04, REQ-MIX-03) | all through |

## What the numbers say

The loudest part of each, measured as in
[warmth-and-depth.md](warmth-and-depth.md) (REQ-MST-11). *Lows* and *top* are how far
the ends stand over or under a line falling 4.5 dB an octave.

| | lows | top | sides against the middle | falls between hits |
|---|---|---|---|---|
| All night long (BM-RAVE-01) | +1.6 dB | -3.6 dB | -6.2 dB | 11.9 dB |
| It's a beat (BM-RAVE-02) | +4.5 | -2.9 | -9.7 | 16.6 |
| the jungle break alone, which Dean turned down | -2.6 | +3.0 | -6.9 | 21.1 |
| the tech house pattern alone, the same | +4.2 | -2.2 | no sides at all | 74.7 |
| Acid clave, 5 stars | +2.2 | -3.6 | -8.8 | 16.6 |
| the free remix's club master, in Renoise | -0.6 | -3.4 | -5.4 | 15.0 |
| remix 1, in Renoise | +0.8 | +0.4 | -10.4 | 15.6 |
| the Love Train record | +5 | -0.5 | -8 | 16.5 |

mph says of the two loops what Dean heard in them. The break is "thin" and "empty", and
the pattern "narrow" and "empty" (REQ-MST-11). So read a render's `shape` before
sending it to anyone.

## What making them taught

- **A sub drop sounds alone.** The falling note and the line's own first note were the
  same pitch at once, and partly cancelled: up to 5 dB weaker than one of them. The
  line now starts a bar later, and so does any that a brief makes (REQ-ASM-20).
- **A stroke cut out of a longer take comes out quiet.** mph sets a sound's level from
  where it starts to the end of its recording, not only the piece that plays, so a soft
  conga touch with a loud hit after it sat 27 dB low (#124). Read each stem's level, and
  set the voice's `gain_db` by it.
- **A gain isn't a level.** So nothing that stands in for such a stroke can take its gain:
  a synth conga given the recorded touch's would play 27 dB over it. It is set by how loud
  the recorded one plays, in the loudest tenth of a second of its stem.
- **An accent on every note is no accent.** It is a line up to 6 dB louder, which is what
  happened to long basses and sung lines written for briefs beside these tracks, whose own
  have none. Accent the note that the others lean on.
- **Layers are one sound.** The chord of "All night long" is three instruments, and each of
  them alone is 2 to 7 dB quieter than the three. A part made from one plays as loud as all.
- **A sung word lands later than its file starts.** "All night long" is struck a
  sixteenth early, so that its first word is on the beat.
- **A sampled chord fits only some of its key.** An A minor seventh on a Rhodes moved to
  F and G clashed over an A minor bass; on D and E it doesn't. A stab may clash, as the
  records do, because it is gone at once.
- **A stretched string sounds like a game.** The high strings were a viola note played up
  to ten semitones faster. A sound tagger (YAMNet) gave the breakdown twice as much
  "Video game music" as Acid clave's. With a violin section's own note in their place, it
  gave them the same.
- **A ride hides where a hit starts.** Cuts found by the strongest rise were late or early
  beside a ringing ride, so a live kit's pads were cut by hand, 2 or 3 ms before each hit.
- **Read what played, not only what passed.** Both tracks passed every check without their
  crash: mph had turned the recording down and played something else, and said so in one line
  of 45. A crash that marks a section stands about level with the hats above 3 kHz for its
  first half second.

## Left for later

- **Time-stretch.** The grainy one of an S950, as an effect of its own: nothing in mph
  stretches time yet.
- **The recordings are clean ones.** The famous breaks (Amen, Think, Funky Drummer)
  are other people's records, so these tracks play a drummer who gave the playing
  away. Dean's own library can take their place on the Mac (REQ-BEN-16).
- **An ear on a big system.** The numbers say the sub is there. Only a club says
  whether it is the right one.

## Sources

1. Join the Future, "Bleepography #19: LFO": https://jointhefuture.net/2022/08/13/bleepography-19-lfo-lfo/
2. "LFO: Frequencies": https://ghostdeep.substack.com/p/lfo-frequencies
3. Join the Future, "Bleepography #16: Unique 3, The Theme":
   https://jointhefuture.net/2020/04/09/bleepography-16-unique-3-the-theme/
4. MusicRadar, "The beginner's guide to: bleep":
   https://www.musicradar.com/news/the-beginners-guide-to-bleep
5. Music Technology, February 1991, on Unique 3:
   https://www.muzines.co.uk/articles/dial-0274-for-bass/778
6. Resident Advisor on 4hero: https://ra.co/reviews/33882
7. Red Bull Music Academy Daily, the Reinforced interview:
   https://daily.redbullmusicacademy.com/2016/04/reinforced-interview/
8. "Earth Beats", The Mix, April 1995: https://www.muzines.co.uk/articles/earth-beats/12199
9. Mark Archer of Altern-8, interviewed:
   https://inn8.net/interview-mark-archer-the-man-behind-the-mask/
10. Renoise forum, "Old skool jungle production":
    https://forum.renoise.com/t/old-skool-jungle-production/42025
11. Attack Magazine, Lone's "Dragonrush" taken apart:
    https://www.attackmagazine.com/technique/deconstructed/lone-dragonrush/
12. Attack Magazine, Reese's "Just Want Another Chance":
    https://www.attackmagazine.com/technique/deconstructed/reese-just-want-another-chance/
13. MusicRadar, a Reese bass like Renegade's:
    https://www.musicradar.com/how-to/classic-reese-bass-renegade-terrorist
14. DJ Mag, "How Renegade's 'Terrorist' created a blueprint for jungle":
    https://djmag.com/longreads/how-renegades-terrorist-created-blueprint-jungle
15. Attack Magazine, Joey Beltram's "Energy Flash":
    https://www.attackmagazine.com/technique/deconstructed/joey-beltram-energy-flash/
16. MusicRadar, Liam Howlett and the W-30:
    https://www.musicradar.com/news/the-prodigy-liam-howlett-sampling-w30
17. "Prodigious Talent": https://theprodigy.info/articles/prodigious-talent.html
18. "The Lone Raver": https://www.muzines.co.uk/articles/the-lone-raver/1012
19. Sound on Sound, Rob Playford on producing Goldie:
    https://www.soundonsound.com/people/rob-playford-producing-goldie
20. MusicRadar, 2 Bad Mice on Kaotic Chemistry:
    https://www.musicradar.com/news/classic-album-2-bad-mice-on-kaotic-chemistry
21. Test Pressing, "2 Bad Mice: how we made Bombscare":
    https://www.testpressing.org/magazine/2-bad-micehow-we-made-bombscare
22. Line Noise on 4hero: https://linenoise.substack.com/p/4-hero-are-jungle-legends-part-one
23. Resident Advisor on "Valley of the Shadows": https://ra.co/reviews/24963
24. Dancecult, on samplers in hardcore and jungle:
    https://dj.dancecult.net/index.php/dancecult/article/download/369/459/1590
25. "Waxing Lyrical", Nightmares on Wax: https://www.muzines.co.uk/articles/waxing-lyrical/872
26. "The Rhythm Method", Rhythmatic: http://www.muzines.co.uk/articles/the-rhythm-method/930
27. "Tuning Your Breakbeats": https://www.muzines.co.uk/articles/tuning-your-breakbeats/10583
28. Charlie Fracture, on the Amiga: https://charliefracture.substack.com/p/amiga-amigo-and-flobama
29. "Techno Rhythim", Derrick May: https://www.muzines.co.uk/articles/techno-rhythim/452
30. Attack Magazine, on chords:
    https://www.attackmagazine.com/technique/passing-notes/parallel-chords/,
    https://www.attackmagazine.com/technique/passing-notes/sampled-chords/
31. MusicRadar, three rave stabs:
    https://www.musicradar.com/tuition/tech/how-to-build-a-classic-90s-rave-stab-in-kontakt-622498,
    https://www.musicradar.com/how-to/rave-chord-stab,
    https://www.musicradar.com/tuition/tech/how-to-create-a-layered-rave-stab-using-korgs-m1-636595
32. The hoover: https://www.gearnews.com/roland-alpha-juno-synth/,
    https://thesynthsource.com/roland-alpha-juno-story/,
    https://en.wikipedia.org/wiki/Hoover_sound
33. MusicRadar, 90s rave piano:
    https://www.musicradar.com/how-to/how-to-make-90s-rave-style-piano-chords
34. SL2: https://ra.co/reviews/35223,
    https://djmag.com/features/how-sl2s-ragga-tip-became-90s-uk-rave-cultures-most-enduring-anthem;
    and Foul Play: https://hardcorejunglism.com/interview-john-morrow-foul-play/
35. Simon Reynolds, 1995:
    https://energyflashbysimonreynolds.blogspot.com/2013/05/normal-0-false-false-false-en-us-x-none.html
36. Lennie De Ice on "We Are I.E.":
    https://www.thesocial.com/an-extract-who-say-reload-paul-terzulli-eddie-otchere-lennie-de-ice-on-we-are-i-e/,
    https://en.wikipedia.org/wiki/We_Are_I.E.
37. Attack Magazine, The Prodigy's "Out of Space":
    https://www.attackmagazine.com/technique/deconstructed/prodigy-out-of-space/
38. The Wire, Acen interviewed:
    https://www.thewire.co.uk/in-writing/interviews/lunar-personality-an-interview-with-acen
39. "Dance Music Sequencing Techniques", Sound on Sound, June 1993:
    http://www.muzines.co.uk/articles/dance-music-sequencing-techniques/10605
40. Stuart Hawkes, lecture:
    https://www.redbullmusicacademy.com/lectures/stuart-hawkes-wino-made-me-do-it/
41. DJ Mag, on dubplates:
    https://djmag.com/longreads/how-dubplates-fuelled-rise-drum-bass-90s
42. "Bass: How Low Can You Go?":
    https://www.muzines.co.uk/articles/bass-how-low-can-you-go/1117?theme=1
43. 5 Magazine, Housey Doingz reissued:
    https://5mag.net/tracks/new-releases/housey-doingz-tech-house-sillybration-sushitech/;
    and Terry Francis: https://xlr8r.com/features/hi-five-terry-francis/
