<!--
Research for Dean's ideas 15 and 16 (2026-11-13, issue #49): how jungle
producers treat a break, and what set oldskool tech house's drums apart.
What mph does with it is REQ-BEN-27 and BM-DRUM-09's jungle takes, and
BM-DRUM-11, in spec/components/benchmarks.md, with REQ-REN-16 in
spec/components/renoise.md; the spec wins wherever the two differ.
-->

# Jungle breaks and oldskool tech house, checked

Dean asked for a jungle take of the breakbeat chop, "More varied chops and
pitches, echoes, other effects... take the leaf out of the Jungle and Jungle
Techno genre's book", and for a tech house pattern from the oldskool that is
unlike the patterns mph already has (ideas 15 and 16, 2026-11-13).
This page is about the drums alone. What the records put with them, the sub
bass first, is in [How rave records were made](rave-production.md).

## How jungle treats a break

| What they did | How mph does it | Evidence |
|---|---|---|
| Fast: about 160 to 180 BPM, with early jungle near 165 | the jungle takes play at 165 | Roni Size: "We go straight in at 165 bpm, sometimes variable to 150" [1]; 160 to 180, 174 the classic tempo [2]; 150 to 160 and up defined it [3] |
| A break cut into hits, then sequenced on sixteenths | `chop`: a slice on any sixteenth | old skool breaks sliced every sixteenth [4]; parts spread "across your keyboard" [1]; ReCycle (1994) made slicing quick [3] |
| Single hits pitched up and down, a sped-up break pitched up | `pitch`, sampler style | Rob Smith: "people are just blatantly pitching them up" [1]; pitch-bend individual hits, snares above all [4]; a snare roll pitched up 3 semitones [5] |
| Hits played backwards into the next | `reverse` | "The blue section is simply the green section reversed" [5] |
| Snare rolls into a new phrase, some too fast to play | `roll` | rolls "simply too fast for human fingers" [1]; snare rolls at a section's end [5] |
| Dub echo and reverb on the drums | an echo thrown on chosen snares (REQ-MIX-07) | "lots of reverb units" [1]; jungle as "postmodern dub music on steroids" (Simon Reynolds) [6] |
| Time-stretched breaks | left for later | Rob Smith: "People are time-stretching them" [1] |

The samplers were Akai's (S950, S1000, S760), sequenced from an Atari
running Cubase [1][3]. "Jungle techno" and "hardcore jungle" were names for
the music in 1992 and 1993, as hardcore met reggae sound system culture [6].

What the engines do with it:
- **SuperCollider** plays each strike with PlayBuf, from the slice's start
  at the rate that fits the break to the tempo times 2^(semitones/12), and a
  reversed one backwards from its end. This is what an Akai did: a hit
  pitched up plays faster and shorter.
- **Renoise** picks a slice by the key it is played on, so a note can't
  pitch one; its pitch commands slide rather than jump. A Renoise user
  transposes a slice, or a copy of the instrument, and reverses a copy of
  the sample. The `0B00` command on a slice plays backwards from the end of
  the whole sample unless the slice stops at its own end (Renoise forums,
  "Slices and 0Bxx Command"), so mph loads a copy that is backwards
  already (REQ-REN-16).

## What set oldskool tech house apart

London's tech house came from the Wiggle parties and, later in the decade,
The End, with DJs and producers such as Terry Francis, Nathan Coles, Eddie
Richards and Mr C [7][10][12].

| What it had | Against mph's patterns | Evidence |
|---|---|---|
| Techno's toughness, house's swing, between their tempos | 127 BPM, between house's 122 to 125 here and techno's 128 to 130 | "the toughness of techno and the swing of house"; Coles: "a groovy bassline, that had techno elements as well as a house swing", "this mid-ground between house and techno" [7] |
| Tight, highly swung percussion | 60% swing on the hats, where BM-DRUM-01 is straight and BM-DRUM-02 swings 58% | "the tight, highly swung percussion"; "the shuffle of Chicago with that stately musicality of Detroit" [8] |
| Stripped down, with a solid low end | no open hat: a closed hat accented on the offbeat, where BM-DRUM-02 and BM-DRUM-06 open one on every offbeat | "it was stripped down, had a decent low end" [8]; shorter, deeper kicks and smaller, quicker hats [10] |
| A skippy snare | one snare a sixteenth before beat 3 of each bar, where BM-DRUM-10 builds a snare roll into each phrase | chugging tech house puts a snare shot just before the third kick [11]; "skippy drums" in Calisto's "Get House" [9] |
| A tribal feel | a conga playing the rumba clave over two bars, where BM-DRUM-12's rim plays 3-3-2 in one | Eddie Richards on Swag: "a particular, tribal feel" [7]; West Coast tech house's "layers of congas, bongos, timbales" [8] |
| Rough and rolling | the title's noun: a roller | "the rolling, rhythmic, bassy hybrid" [7]; Richards: "bass-driven, rough, house music" [7] |

Mr C's tech house remixes named the sound, and DJs played techno slower and
garage dubs faster to meet in the middle [12].

## Sources

1. Roni Size, Rob Smith and others in "Earth Beats", The Mix, April 1995:
   https://www.muzines.co.uk/articles/earth-beats/12199
2. EDMProd, "How to Make Jungle Music": https://www.edmprod.com/how-to-make-jungle-music/
3. MusicRadar, "Everything you need to know about: Jungle":
   https://musicradar.com/news/everything-you-need-to-know-about-jungle
4. MusicRadar, "How to make old skool jungle-style breaks":
   https://www.musicradar.com/tuition/tech/how-to-make-old-skool-jungle-style-breaks-464788
5. Attack Magazine, "Slicing breakbeats like Nia Archives":
   https://www.attackmagazine.com/technique/beat-dissected/slicing-breakbeats-like-nia-archives/
6. Wikipedia, "Jungle music": https://en.wikipedia.org/wiki/Jungle_music
7. Mixmag, "Wiggle and the birth of tech house":
   https://mixmag.net/amp/wiggle-and-the-birth-of-tech-house
8. Beatport, "Beatport's Definitive History of Tech House":
   https://www.beatportal.com/articles/60692-beatports-definitive-history-of-tech-house
9. Mixmag, "The 10 best pre-2005 tracks that invented tech-house":
   https://mixmag.net/feature/the-10-best-pre-2005-tracks-that-invented-tech-house
10. Wikipedia, "Tech house": https://en.wikipedia.org/wiki/Tech_house
11. Attack Magazine, "Chugging tech house":
    https://www.attackmagazine.com/technique/beat-dissected/chugging-tech-house/
12. Roland, "The Tech House Story": https://articles.roland.com/the-tech-house-story/
