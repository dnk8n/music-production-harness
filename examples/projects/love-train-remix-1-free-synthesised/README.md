# Love Train remix 1, free: synthesised

Remix 1 of "Love Train" for everyone: the same 8-minute Detroit techno track
with a splash of Jersey garage as
[Dean's remix 1](../love-train-remix-1-detroit-x-jersey/README.md), at 120
BPM, with nothing taken from the song and no samples at all. Synths play
every sound, so anyone can render it from a fresh clone of this repo, it
sounds the same wherever it is rendered, and every render is marked
`licence:clear`. It is written up in
[spec/tracks/love-train.md](../../../spec/tracks/love-train.md), under "Love
Train remix 1, free: synthesised" (issue #68).

| Benchmark | What it is |
|---|---|
| BM-LTFS-05 | the whole track: 240 bars, 8 minutes |
| BM-LTFS-01 | bars 25-52: build, departure and groove A |
| BM-LTFS-02 | bars 53-80: pre-chorus and hook |
| BM-LTFS-03 | bars 97-128: breakdown, the horn again and the peak |
| BM-LTFS-04 | bars 173-204: dub-out, the last train and the outro |

The blocks are excerpts of BM-LTFS-05 (REQ-TRK-03), cut at the same bars as
remix 1's, so the two versions can be heard side by side.

## What is in it

- **Kept from remix 1**: the form and sections, the rolling bass, the
  Jersey organ bass, the chord stabs and the strings note for note, and the
  whole mix: the strips, the dub echo, the hall, every filter move and
  send, and the kick's 24 dB duck.
- **A 909-style kit**, synthesised: kick, clap, closed and open hats, ride,
  rim shot and a garage shaker, playing remix 1's patterns.
- **No vocals**, for now. It had wordless soul lines sung by machines (a
  talk box, a vocoder, a group and the group's shouts); Dean scrapped them
  on 2026-11-29 as worse than none (below), until synthesised voices can be
  made convincing (issue #78). The lines are in BM-LTFS-05.toml's history.
- **The train's horn**, synthesised as an air horn sounds: five chimes in a
  real horn's voicing, moved into the key (E3 G3 A3 C4 E4), that swell and
  fall a fourth across the drops at bars 34, 110 and 194.
- **Surge XT in the Renoise take**: every voice that plays in BM-LTFS-01
  plays a Surge XT patch Dean picked in the Surge XT lab (2026-12-04), named
  in BM-LTFS-05's `renoise` tables. The SuperCollider take keeps the synths
  above.

## How to hear it

From a fresh clone, with no config and no samples (the
[README](../../../README.md) has the six commands from nothing):

```sh
uv run mph bench render BM-LTFS-05        # the whole track
uv run mph bench export BM-LTFS-05        # a copy in ~/Documents
uv run mph bench serve                    # listen, rate each take, save copies
```

Without Renoise, each benchmark renders its `supercollider` take, and the
whole track's is mastered by mph's own limiter to the club master's
loudness (REQ-MST-08). With Renoise set up (`mph renoise install`) and
Surge XT installed, the Renoise takes render too, as songs you can open and
change: `renoise`, the club master; `club-glued`, the same with a compressor
before the limiter, to hear beside it; `streaming`, mastered for streaming;
and `as-written`, the parts without their played feel, kept as a reference.
In a Linux cloud copy, each block took 70 to 115 seconds to render in
SuperCollider, and the whole track about 4 minutes. On Dean's Mac, a
fresh clone gave the whole track's SuperCollider take in about 3 minutes,
Python's packages included (2026-12-13), and the whole track's Renoise take
took 40 minutes once it played Surge XT voices through the master
(2026-12-12).

## What Dean thought

BM-LTFS-01's SuperCollider take, 1 star (rating 246, 2026-11-22): "The
chords of the train horn have dissonant notes, and are too video game like.
I know there is much more potential for more sophisticated sound. The voice
substitutes don't match, we want high energy, soulful and interesting...
what we have is lethargic and low energy." Its Renoise take didn't render
then: a voice that rests in a block broke the song plan (fixed in PR #71).

Every block and the whole track, both takes, 2 stars (ratings 247 to 256,
2026-11-22, on the renders of 25e1824). One note, given on BM-LTFS-05,
stands for every section: "Better than before. It is still suspicious that
both variants sound similar. Are they really fully rendered in isolation? I
need the whole track to be a lot more Detroit Underground Techno inspired,
including automation and effects, and voices that would fit with Juan
Atkins, Jeff Mills or Robert Hood, Carl Craig, Theo Parrish and the likes.
The voices here are pretty lame. We are looking to uplift people on the
dancefloor. Save this feedback until you have the synth matching done.
Giving generic rating here. It applies throughout, all sections. I won't
repeat this message in each section." The two takes sounded alike because
each engine rendered its own take, but the Renoise take's voices were
samples that SuperCollider rendered from the same synths (REQ-REN-09):
only the sequencing, mixer and effects were Renoise's.

What Dean asked for next (2026-11-22):
- Get BM-LTFS-01 right in both engines before the rest of the track.
- In this project the Renoise take doesn't rely on SuperCollider: it is
  built as a Renoise programmer would, with chosen plug-ins and Renoise's
  own effects and features.
- The vocals aim for machine soul with high energy: talkbox and vocoder
  leads with gospel group shouts, written for energy and owning that they
  are machines, as talkbox funk does.
- A way to fit a synth to a given sound, tuned to the track's key and
  tempo, that runs on Dean's Mac without cloud credits. Dean chose to build
  it in this PR (#71).

What Dean said on 2026-11-29, answering whether to take up the Detroit
note now ("1. A": yes, now): "But scrap the current robotic/choir
synthesised voices, instrumental is better than them. We can later on have
a session learning how to produce convincing ones. The train horn is better
but I think we need way more dimensions to get an immersive fit." And:
"Focus on the Renoise Surge XT, push its new dimensions and see what sounds
come out of it, don't restrict yourself, explore! And don't limit software
A's capabilities try match Software B's... they each should be approached
individually." So:
- The track is instrumental until synthesised voices convince Dean (#78).
- The horn's fit is better, and needs far more dimensions to sound
  immersive.
- Surge XT is explored as an instrument of its own for every voice, not as
  a copy of the SuperCollider take; each engine's take is made the best it
  can be on its own terms.
- A render quits the Renoise it opened (REQ-REN-03), so nothing is left
  open on Dean's Mac.

What changed since:
- The horn is in the key, voiced as a real five-chime horn is, and built as
  an air horn sounds (a bell, air, beating chimes and the ground's
  reflection). It is built by hand, not yet fitted to the song's horn.
- The matcher is built (`mph match`, spec/components/matching.md), and its
  first match, `matches/horn.toml`, fits the horn's sound to the song's own
  horn. The score keeps its fall, a fourth to stay in the key, and the
  fall's place on the drop. The matcher heard the song's horn as one note,
  not a chord: about 163 Hz (E3, 20 cents flat), swelling for four and a
  half seconds and falling about three semitones from half a second before
  the groove, as a pickup. Here the horn plays a chord in the key and falls
  on the drop.
- The horn is fitted to the song's (2026-11-29): the matcher's closest
  patch came 29% closer than the hand-made one, and is pinned in
  BM-LTFS-05. It is darker (its upper harmonics 15 to 22 dB under the note,
  where the hand-made horn's 7th and 9th were 6 to 8 dB under, which made it
  buzzy), swells for five seconds and falls over 1.6 s. Its two reeds beat
  15.6 cents apart; the chimes keep their own spread, so the chord is tuned
  as before.
- Renoise clipped the vocals' accents as it loaded them (float samples
  above full scale); they are lowered now and given their gain back.
- The vocals are machine soul: a talk box lead sings verse 1 high and busy
  (D4 to D5, where it was low and close), the vocoder sings the same lines
  in verse 2, and the group shouts on the drops and in the verse's gaps.
  The pre-choruses, hooks, vamp and ad-libs keep their lines, now on the
  talk box, until Dean has heard the verse.
- Renoise can play plug-in instruments, such as the free Surge XT, with
  patches of their own (REQ-REN-13, 2026-11-29), so the Renoise take can
  stop borrowing SuperCollider's sounds. Its voices are next.
- The vocals are gone (2026-11-29), and the dub is one section again, as in
  remix 1, now that no vocoder bridge splits it.
- A Surge XT sound lab (`scripts/surge_lab.py`, REQ-REN-14) measures every
  patch Surge XT has, casts each voice of BM-LTFS-01 from the ones that
  suit it, turns Surge XT's own dimensions for more (suited and wild), and
  plays every candidate as an MP3 for Dean to pick from by ear.
- The horn has a place now, for an immersive fit: its fit
  (`matches/horn.toml`) also turns how far apart its reeds sit, how it
  travels across the stereo field as it passes, how much the surroundings
  diffuse it and a far wall's echo, and `mph match analyse` reports the
  song's horn's width and left-right place each quarter second. The fit is
  to run again on Dean's Mac.
- The song's horn, as `mph match analyse` hears it (2026-11-29): wide,
  as a room makes a far sound, and narrower at its loudest; on the right
  as it nears (nearly 10 dB at its peak), then crossing to the middle and a
  little left as it falls.
- The 909 kit has more to fit (2026-11-29), and match files fit each drum
  to a reference from Dean's library. There is no 909 in it, so the
  references are the nearest: Loopmasters' Deep & Raw Techno kick, clap and
  hats, a house rim shot and a dance ride.
- The matcher's search finds patches whose knobs work together now
  (REQ-MAT-04): each try moves a random candidate toward the best and turns
  most of its knobs at once. With it, every known-answer check passed on
  Dean's Mac, the horn's with all 20 of its knobs.
- The kit and the horn are fitted and pinned in BM-LTFS-05 (2026-11-30),
  each whole, as its run on Dean's Mac heard it (REQ-MAT-07). A knob a
  check barely heard is named in the score: its value is a guess.
  - The clap, 38% closer to Deep & Raw Techno's than the hand-made one:
    wide, dark noise around 540 Hz struck four times 6.6 ms apart, driven
    hard, with a short room after it.
  - The closed hat, 44% closer to an analogue one: bright, cut below
    4.2 kHz, at half the rate for a little grit. The open hat, 39% closer
    to an 808-style one, rings for nearly half a second until a closed hat
    chokes it.
  - The ride, 22% closer to a dance ride: a fuller wash, cut only below
    760 Hz, fading in half a second.
  - The rim shot, 49% closer to a house rim shot: lower (near 360 Hz and
    1.1 kHz), ringing for a quarter of a second, with a loud click, driven
    almost square.
  - The horn, 25% closer to the song's own horn than its first fit, now
    with a place: it nears from the right, wide, as a far sound is in a
    room, crosses the stereo field as it passes and falls away to the left,
    with a far wall sending it back 170 ms later. Its reeds beat 4.4 cents
    apart now (15.6 before), and its fall takes 2.2 s.
  - The kick, 30% closer to Deep & Raw Techno's tightest kick, a distorted
    one: a body driven hard, falling from about 450 Hz to its 40 Hz over
    130 ms under a burst of dark noise. Fitted freely, to that kick or to
    the pack's first pick, it held full for up to a third of a second, and
    the pump was under 1 dB in the whole mix (2 is the bar), so the match
    keeps a 909's short hold and half-second fade: its body is down 19 dB
    150 ms after it hits, and the pump is heard (2.5 dB).
- Surge XT's kit has its own fits in the lab (2026-11-30): 151 candidates
  for BM-LTFS-01's voices, with every drum fitted to the same references
  from patches that came closest.
- A lab pick reaches the Renoise take as text in the score: the patch and
  the knobs its recipe turned (REQ-REN-15, 2026-11-30). Surge XT seeds its
  chance from the clock, so many patches never play a note the same way
  twice (an oscillator that isn't retriggered, drift, noise). Asked whether
  to keep that or steady the voices, Dean chose to keep it, as picked
  (2026-11-30): such a voice plays as the lab played it, and the take's
  check that two renders match leaves it out, saying so.

What Dean said on 2026-12-04, having heard the Surge XT lab's 151
candidates for BM-LTFS-01:

> The picks of what I like:
>
> kick: 1, 3\*, 8, 10 (3 works more as a lead, than a kick though)
>
> clap: 3\* (although it doesn't seem to be a clap, all other claps are too harsh)
>
> chh: 2, 3, 4, 5, 7, 9, 10
>
> ohh: 3, 4, 5
>
> ride: 3\* , 13 (not a ride, but nice)
>
> rim: 2, 4, 12
>
> shaker: 1, 2, 5, 6, 8
>
> bass: 6, 12
>
> stabs: 1, 5, 6, 10
>
> strings: 3, 4
>
> horn: 2
>
> Most other instruments/samples are way too harsh and jarring, some were silent.

So:
- Harsh and jarring sounds are out, even where they came closest to their
  reference. A part may play a sound that isn't its drum when it sits well:
  the clap and the ride play a note of a sequence patch. Most picks (24 of
  34) are patches as they come.
- The Renoise take plays one sound per voice, each a patch as it comes, in
  BM-LTFS-05's `renoise` tables: kick 1 ("808s & More"), clap 3 and ride 3
  (both "One Note IDM"; a star is read as a favourite), closed hat 2 ("DR
  hats open VA"), open hat 4 ("DR T8 Cymbal"), rim 2 ("Happy Bass 2"),
  shaker 2 ("Shakers"), bass 6 ("Bass N4"), stabs 1 ("I See I Saw"), both
  string parts 3 ("70s fizzy string") and horn 2 ("Clarinet"). Where Dean
  liked several, the take has, of those that play as they come, the one
  that came closest to the voice's reference, or the first where the lab
  has no reference (the shaker, bass, stabs and strings), leaving out
  another voice's patch (shaker 1 is the closed hat's). The others stay in
  the lab, to swap in by number.
- Kick 3 ("Funk Feedback Lead") is kept for a lead, not the kick (#83).
- Bass 12, stabs 10 and shaker 8 can't be played again yet: the lab made
  them before it recorded the knobs it turned, so it has to make them again
  (#81).
- The silent candidates were fits (an open hat, a rim shot and five horns):
  the lab heard every try at its reference's level as it fitted, so a fit
  could fade toward silence unheard. The lab no longer keeps such fits: a
  try 20 dB quieter than its patch as it came counts as far from the
  reference as can be (REQ-REN-14).

Bass 6, "Bass N4", is made to sound two octaves under the keys it's played
on (its scene's Octave is at -2). The lab played it the score's notes, and
so did the take at first: the bass line's C2 sounded near 16 Hz and its F1
near 11 Hz, under the 30 Hz high-pass the mix gives the bass, its level
came out 7 dB apart from one take to the next, and its accent, slide and
pump checks failed. Asked on 2026-12-05 how the take should play it, Dean
chose "Two octaves up, at the written pitch": the patch stays as it comes,
and its notes move up two octaves (`transpose = 24` in its `renoise`
table), so it sounds at C2 like the SuperCollider bass.

Kick 1, "808s & More", holds full as it comes: its amp stays at full level
while a note is held and fades over about 300 ms after. In the Renoise take
that filled the moment after each hit, where the duck should be heard, and
the whole mix dipped 0.81 dB where 2 is wanted (BM-LTFS-01, 2026-12-05).
This track asks its kick's body to be down at least 12 dB 150 ms after it
hits, so its `renoise` table turns the kick's amp envelope shorter: a 160 ms
decay to 12.5%, released over 80 ms. Its body is then down 19 dB at 150 ms,
as the SuperCollider kick's is, and its tone and attack are as they were.

With the kick shortened the mix pumped 1.71 dB, still short of 2: stabs 1,
"I See I Saw", rings on through the kick (15 dB under its peak 350 ms after
a note, where the SuperCollider stab has gone by 200 ms). The score's rule
is that the kick ducks the parts that hold under it, so in the Renoise take
it ducks the stabs too (`ducked = true` in their `renoise` table), keeping
their ring; the SuperCollider take's short stabs stay as they were.
Computed from that take's stems, the pump comes to about 2.3 dB that way.

That was the first version (PR #71, 2026-12-05): BM-LTFS-01 passes in both
engines, its Renoise take playing Dean's Surge XT picks. What's next has
its own issues: Renoise's own devices and automation toward the Detroit
note, then the other blocks in Renoise (#82); the lab's three missing
picks (#81); kick 3 as a lead (#83).

Dean, later on 2026-12-05: the approach works as Dean expects for every
block and the whole track, but BM-LTFS-01 gets more rounds first, because
"musically it doesn't sound good". The target is BM-LTDJ-01, remix 1
itself without its vocals ("we are not too far off"): Surge XT fitted to
the sound already there. Measured against it, the lab had played every
drum at middle C, so the 808 kick sat above BM-LTDJ-01's and the clap,
ride and rim (pitched patches) sat around 120 to 320 Hz, where BM-LTDJ-01's
are bright; the bass was brighter and wider than its own, the hats wide
where BM-LTDJ-01's are mono, the strings heavy under 250 Hz, the shaker
6 dB loud, and the whole mix 6 dB short under 60 Hz and 4 to 5 dB short on
top. The lab now aims each voice at BM-LTDJ-01's own sound and plays each
patch at the note where it comes closest (REQ-REN-14).

The lab aimed at BM-LTDJ-01 ran on Dean's Mac on 2026-12-06: 118
candidates in 82 minutes, on a page of their own. The Renoise take now
plays each voice's closest candidate, by the lab's distance to BM-LTDJ-01's
sound on one scale for all of a voice's candidates (lower is closer):

| voice | now | before | distance now (before) |
|---|---|---|---|
| kick | "808s & More", fitted, 14 semitones down | "808s & More", its amp envelope shortened | 3.78 (10.30) |
| clap | "Tofu Delivery", 16 down | "One Note IDM" | 2.91 (7.12) |
| closed hat | "Tasty Hats", fitted, 17 down | "DR hats open VA" | 2.59 (5.34) |
| open hat | "Hi-Hat - Phase Noise", 6 up | "DR T8 Cymbal" | 1.89 (13.39) |
| ride | "Ride", 22 down | "One Note IDM" | 2.44 (not heard) |
| rim | "Happy Bass 2", fitted, 14 down | "Happy Bass 2" | 4.96 (8.88) |
| shaker | "Shaker Loop", fitted, 21 up | "Shakers" | 3.21 (13.58) |
| bass | "Acid Bassline 1", two octaves up | "Bass N4", two octaves up | 1.98 (22.83) |
| stabs | "Paraphrase" | "I See I Saw" | 3.76 (13.27) |
| strings | "Cello 2021", fitted | "70s fizzy string" | 4.88 (8.71) |

- Dean's own patch stays, fitted, where it came close: the kick, the
  closest, and the rim, where a fit of "Grandfather Clock Ticking" came a
  little closer (4.39) but Dean didn't pick that patch for the rim in the
  first lab.
- The horn stays "Clarinet". BM-LTDJ-01 plays the song's own horn, so the
  horn's reference is the one it had, and in the first lab Dean picked
  "Clarinet" over fits of "Fascinated With SK Brass" to it, which came
  closest again.
- The first lab played four of the new patches at middle C, and Dean didn't
  pick them there: "Tasty Hats" (as an open hat), "Hi-Hat - Phase Noise"
  (as a closed hat), "Ride" (as a clap: "all other claps are too harsh")
  and "Shaker Loop". Each plays at another note now, where it came closest
  to BM-LTDJ-01's. "Tofu Delivery", "Acid Bassline 1", "Paraphrase" and
  "Cello 2021" are new to Dean.
- "Acid Bassline 1" came eleven times closer than "Bass N4", with its notes
  two octaves up, as Dean chose for "Bass N4". The lab's fits of "Bass N4"
  played it two octaves under the written pitch, so none is used.
- Surge XT crashed 15 times, always with knobs turned, on three patches:
  "One Note IDM" while the clap was fitted, "DR hats open VA" and "Ride".
  The lab left each out after five crashes, for every voice, so the ride
  couldn't hear "One Note IDM" as the score played it, and the fits of
  those three came back silent (with tied distances and knobs that showed
  nothing). None of those is used.

Round 1's Renoise take (Dean's Mac, 2026-12-06) measured further from
BM-LTDJ-01 than the lab promised, for two reasons:

- **Every Surge XT voice played an octave low, in every Renoise take.**
  Renoise sends a plug-in a note's value as its MIDI note number, so C-4
  (48) reached Surge XT as MIDI's 48, an octave under middle C, and the
  bridge wrote a plug-in's notes as it writes a sample's, middle C as C-4.
  Round 1's stabs measured as Surge XT playing their part outside Renoise
  an octave down, band for band within 0.5 dB, and the bass the same. So
  Dean has heard every Surge XT pick an octave under where the lab played
  it, "Bass N4" at C1 and F0 (22 Hz) where its notes say C2 and F1. The
  bridge now writes a plug-in's notes at their MIDI numbers (REQ-REN-13),
  and renoise-check checks that Surge XT plays its notes' pitch.
- **The lab's distance misled it on the clap, the rim and the bass.** It put
  the clap 16 semitones down (G#1, most of its energy under 250 Hz, where
  BM-LTDJ-01's clap has almost none) and the rim's fit of "Happy Bass 2" 14
  down (its body near 128 Hz). Each candidate was played again the way
  Renoise plays it (the patch, then its recipe's knobs, in a fresh Surge
  XT) and measured against BM-LTDJ-01's stems with take_compare's measures:
  centroid, five bands and width, as one gap (lower is closer).

Round 2 (2026-12-06) plays the closest of those, at notes of the key, and
Dean's own stabs, strings and bass back at their written pitch:

| voice | round 2 | gap | round 1 | gap |
|---|---|---|---|---|
| kick | "808s & More", fitted, 15 down: A1 | 1.4 | the same, 14 down | 1.3 |
| clap | "Tofu Delivery", 16 up: E5 | 1.3 | the same, 16 down | 8.7 |
| closed hat | "Tasty Hats", one knob turned, 17 down | 0.6 | the same, 17 knobs | 1.3 |
| open hat | "Hi-Hat - Phase Noise", 22 down | 1.8 | the same, 6 up | 2.4 |
| ride | "Noise Make", two octaves up: C6 | 2.0 | "Ride", 22 down | 3.5 |
| rim | "Grandfather Clock Ticking", fitted, 16 up: E6 | 2.8 | "Happy Bass 2", fitted, 14 down | 12.3 |
| bass | "Bass N4", two octaves up (Dean's) | 7.0 | "Acid Bassline 1", two octaves up | 4.4 |
| stabs | "I See I Saw" (Dean's) | 2.9 | "Paraphrase" | 3.7 |
| strings | "70s fizzy string" (Dean's) | 1.2 | "Cello 2021", fitted | 1.8 |

- The kick plays at A1, not A#1, though A#1 came a little closer by its
  centroid: A# isn't in C major, and at A1 the kick sits a minor third
  under the bass's C2 and a major third over its F1, and its sub is closer.
  The clap and rim sound on E, a note of both bars' chords (Cmaj9 and
  Fmaj9, with the bass), and the ride on C. Every drum's hit is a note of
  C major.
- The shaker ("Shaker Loop", fitted, 21 up) and the horn ("Clarinet") stay.
- "Acid Bassline 1" still measures closer than "Bass N4" at the same pitch,
  but both are brighter than BM-LTDJ-01's bass, and Dean hasn't yet heard
  "Bass N4" where its notes say, so Dean's pick is back for this round.

### Round 3: a clap and a horn built in Surge XT

Dean heard round 2's clap and horn as "way off", and the SuperCollider take
as better (2026-12-06). The SuperCollider voices are mph's own synths, built
for their jobs and then fitted on a few knobs that each mean something; the
Surge XT ones were patches made for other sounds, nudged. Dean chose to build
the clap and horn in Surge XT the same way, from its plain Init Saw, and fit
them with mph's matcher (2026-12-06). Built on Dean's Mac (2026-12-12), each
plays the same every time, and both measure closer to their targets than the
SuperCollider voices (the matcher's views, on one scale for each voice; lower
is closer):

| voice | built in Surge XT | SuperCollider | round 2's pick |
|---|---|---|---|
| clap, against BM-LTDJ-01's | 2.01 | 7.37 (fitted to another clap) | 3.14 ("Tofu Delivery", 16 up) |
| horn, against the song's | 4.35 | 4.94 | 15.47 ("Clarinet") |

- The clap: FM of three sines for its noise (Surge XT's own noise differs on
  every play), a high-pass at 373 Hz and a low-pass at 3.5 kHz, strikes
  24 ms apart from an LFO on its amp, a soft waveshaper, a 12 ms delay that
  gives it BM-LTDJ-01's width, and a 70 ms room. Its bands sit within 3 dB
  of BM-LTDJ-01's clap, but the very top is 5.7 dB short.
- The horn: two reedy oscillators of two voices each, 21 cents apart,
  through a low-pass, a soft waveshaper and a second low-pass that open as
  it swells for 4.85 s, FM noise for its air, and a fall of 1.75 semitones
  over 2.3 s after each note ends; then a flanger, a reverb and an echo. Its
  pan barely moves (1.3%), where the SuperCollider horn travels across the
  field, and its pitch follows the song's horn less closely.
- The score writes each as Init Saw, its modulation routings and the knobs
  turned (REQ-REN-15). Played back the way the Renoise take plays them, each
  nulls against its build at -114 dBFS.

### Round 4: the horn passes like a train, and the master

Dean heard round 3's horn as "almost like a real stationary train horn",
and everything else as good enough for the demo (2026-12-12). Dean asked
for the physics of a train passing someone who stands beside the track, and
a final master, so the project is complete to post online. Dean chose
-14 LUFS for streaming, with true peaks under -1 dB.

The horn keeps round 3's reeds, air and effects. What it gains is one
function of time, in a Surge XT Formula modulator on each scene's LFO 3
(Lua, written into the patch, REQ-REN-15). For each moment heard, it works
out where the train was when it sent that sound, since sound takes time to
arrive, and from that:

- the Doppler pitch, f / (1 - (v/c) cos(angle)): high while it comes,
  falling through the pass, low as it goes;
- the level, falling as 1/distance;
- the air's dulling with distance;
- the pan, from right to left.

The speed is fixed so the chord falls a fourth (v/c = 0.1434, about
177 km/h; the song's own horn falls about a minor third). The fit on
Dean's Mac put the closest point 26 m from the listener, heard 5.5 s after
the note, on the drop, and wanted no extra air absorption. It measured a
little closer to the song's horn than round 3's (on one scale; lower is
closer):

| horn | against the song's |
|---|---|
| round 4, passing | 6.49 |
| round 3 | 6.68 |
| SuperCollider | 6.96 |

In BM-LTFS-01's Renoise take the horn's root holds 164 Hz as it comes,
falls through the pass and settles at 122 to 125 Hz: 5.0 semitones, a
fourth. It swells 24 dB to the closest point. Its pan barely moves, as
round 3's didn't: the reverb that makes it sound real washes the crossing
out, and it would take a drier horn to hear it cross.

The master is Renoise's Maximizer, last on the master track
(REQ-MST-01). The first whole-track take, at boost 4.5 dB and ceiling
-1.5 dB, came to -14.05 LUFS, but its true peaks reached -0.66 dBTP, so
the score now sets boost 5.2 dB and ceiling -2 dB. Delivered, the whole
track measures -14.16 LUFS with true peaks at -1.07 dBTP, with no trim
(REQ-MST-05). Both takes pass every measurement, and every sound is
synthesised, so their licence marker is clear. That marker covers the
sounds, not the song: the remix plays Love Train's own parts, which belong
to its writers and publisher, so posting it needs their permission or a
service that licenses covers and remixes.

The whole track's Renoise take, mastered: on Dean's Mac,
`~/Library/Application Support/mph/renders/BM-LTFS-05/c542f7a978f5c105/BM-LTFS-05.aiff`
(48 kHz, 24-bit, 8 minutes).

### Round 5: a ride and open hat after "The Bells"

Dean liked the final master with the passing horn (2026-12-12), and asked
for one last piece: the ride and open hat as a hypnotic Detroit techno
texture, after Jeff Mills' "The Bells". Raw 909-style metal, rich in
inharmonic, FM-like overtones, driven into warm saturation with a dense
hiss and aggressive highs. No hands on the controls: slow, evolving,
polyrhythmic movement of the pitch, the metal and resonant band-pass and
high-pass filters, so the body stretches over several bars between a
tight, piercing zing and a deeper, thicker whoosh, while every hit stays
sharp and on the beat, and a swirl of stereo width over it.

Both are built in Surge XT from Init Saw, as the clap and horn are. Scene
A is the metal: three squares at the inharmonic ratios of mph's 909 hats
(1, 1.483 and 2.546), FM'd and ring-modulated, through a soft waveshaper,
a resonant band-pass and a high-pass. Scene B is the hiss: the clap's FM
noise through a high-pass. The movement is a Formula modulator on each
scene's LFO 1, a function of the song's position in beats: one sway, over
8 bars bent by 5, carries every knob between the zing and the whoosh; on
top, each knob has a cycle of its own, 3, 5, 7, 11 or 13 bars; and a turn
every 3 beats, against the 4-beat bar, swirls the pan.

The first take moved only on the song's clock, so two renders nulled at
-132.5 dBFS, its hits were sharp (0.46 ms attacks) and on the grid. Dean
liked it but found it "too regular": it wanted more crashes, more chaos
and "true brain sizzling highs". Dean also said that repeatability is
great, "but not at the cost of options", and asked, across the board, to
lean into syncopation and into missed, double-tapped and fumbled notes.
Those two became project-wide changes of their own (ADR-0016, REQ-BEN-20,
REQ-BEN-21, PR #89). For the ride and open hat, the next take added:

- each hit's fate, drawn in the formula from where it falls in the song,
  so it repeats from take to take: about 6% go missing, 8% are struck
  twice (15 to 60 ms apart), 9% are fumbled (3 to 20 ms late), and 12%
  crash into a longer, wider, brighter ring with more drive and hiss;
- a sample-and-hold LFO that gives every hit its own pitch (up to 0.7
  semitones), filters, metal and pan, and a slow noise LFO that wanders
  the filters and the width;
- Surge XT's white noise in the metal, and an Exciter for the sizzle.

The sample-and-hold, the noise LFO and the white noise play by chance, so
the take leaves both voices out of the checks that need a repeat
(REQ-AUD-05). In BM-LTFS-01's take, from the stems:

| | ride | open hat |
|---|---|---|
| crashes | 17 of 191 hits | 10 of 96 |
| missing, doubled, fumbled | 6, 14, 12 | 2, 5, 4 |
| attack, 10 to 90% (median) | 1.6 ms | 1.5 ms |
| share of 8 to 16 kHz (BM-LTDJ-01's) | -4.6 dB (-2.2) | -4.0 dB (-3.9) |
| share of 16 to 20 kHz (BM-LTDJ-01's) | -7.4 dB (-15.0) | -6.2 dB (-16.6) |

Dean heard it as "exactly what I asked", but put together with the rest,
the ride and open hat dominated throughout, and Dean wanted them just
beneath the other elements, giving energy rather than taking over. Their
level is matched on one hit (REQ-BEN-09), and their washes and crashes
carry far more between hits than a ride's did. Measured against the rest
of the mix (each stem with its strip level added back, in LU against all
the other voices summed):

| take | kick | clap | bass | stabs | ride | open hat |
|---|---|---|---|---|---|---|
| the take Dean heard as dominating | -1.9 | -6.1 | -5.9 | -17.1 | -4.1 | -9.5 |
| BM-LTDJ-01, remix 1 | +0.7 | -6.8 | -7.1 | -13.2 | -13.3 | -16.2 |
| round 4, bars 25 to 52 | +0.9 | -4.1 | -4.0 | -14.3 | -13.7 | -27.4 |
| with the ride 7 dB and the open hat 6 dB down | +0.7 | -4.3 | -3.7 | -15.2 | -14.1 | -17.8 |

So the Renoise take's faders brought the ride 7 dB and the open hat 6 dB
under their matched levels (`gain_db` in their renoise tables,
REQ-REN-15), leaving the SuperCollider take's ride and open hat as they
were.
A crash had also jumped 5 to 7 dB over the normal hits; it now blooms in
length, width, filter and drive, with a little more hiss, and sits 1 to
2 dB over the normal hits on average. The ride now sits under the kick, clap and bass, and the open
hat under everything but the closed hat and shaker. With the sounds
playing by chance, a take's balance moves by about 1.5 dB from one take
to the next. The block's take passes every check: -13.84 LUFS, true peaks
at -0.98 dBTP, licence clear.

Dean heard that take (on Dean's Mac,
`~/Library/Application Support/mph/scratch/bells/takes/v3.3-final-940e935bd2810e5d/`)
as still a bit dominating, though less so, and asked for a further 6 to
7 dB, by standard levelling practice: each track's fader, checked by its
loudness against the rest of the mix, with the sound left as it is. The
faders now set the ride 13.5 dB and the open hat 12.5 dB under their
matched levels; a fader can go past the -30 dB a matched gain stops at.
In BM-LTFS-01's take, both now sit under every other part, 5 to 8 dB
under the closed hat, shaker and stabs:

| take | kick | clap | bass | stabs | closed hat | shaker | ride | open hat |
|---|---|---|---|---|---|---|---|---|
| 7 and 6 dB down | +0.7 | -4.3 | -3.7 | -15.2 | -12.7 | -13.3 | -14.1 | -17.8 |
| 13.5 and 12.5 dB down | +1.0 | -4.1 | -3.4 | -15.0 | -12.8 | -13.1 | -20.6 | -24.7 |

That take passes every check: -13.97 LUFS, true peaks at -1.22 dBTP,
licence clear. It is on Dean's Mac at
`~/Library/Application Support/mph/scratch/bells/takes/v3.4-quieter-32bb7392d1e0db5d/master.wav`.

Dean heard v3.4's ride and open hat as hardly quieter (2026-12-12), and
asked for the whole track to wait until the block is approved. Measured as
stems as they sit in the mix, they are 6.6 and 7.1 dB under v3.3's (-36.8
and -40.9 LUFS, against -30.2 and -33.8) and about 17 dB under the first
take's. What fills the top of the mix now is the closed hat: of the energy
above 8 kHz, it carries 59%, the clap 18%, the ride 12%, the open hat 6% and
the shaker 3%, so the mix's highs fell only 2.2 dB from v3.3 to v3.4. Two
blocks went to Dean to compare: the closed hat 4 dB down on its fader (A),
or the Bells another 6 dB down (B). A took 2.4 dB off the mix's highs
against v3.4; B only 0.5 dB, as the closed hat then carried even more of
them (69%). They also showed the Bells' level drifting: in A, with the
Bells' faders as in v3.4, the ride came out 8.6 dB lower and the open hat
1.7 dB higher, because a voice that plays by chance had its level set from
two renders of one note. mph now sets it from eight (REQ-REN-15).

Dean picked A (2026-12-12). With eight renders setting the Bells' level,
their faders as pinned put the ride's stem at -37.8 LUFS, near v3.4's
-36.8, so A's ride had come from a render that drifted low. Its fader now
sits 21.1 dB under its matched level, where Dean heard it in A, and the
closed hat's sits 4 dB under. The block with that balance and the played
feel (v3.6a2) comes to -14.10 LUFS, true peaks at -1.64 dBTP, its loudest
3 s at -12.4 LUFS and a loudness range of 4.4 LU. The ride, open hat and
closed hat stems sit at -44.8, -40.1 and -33.2 LUFS, each within 1 dB of
A's. Above 8 kHz the closed hat carries 42% of the energy, the clap 32%,
the open hat 13%, the shaker 5% and the ride 4%. Chance missed 13 of the
closed hat's 288 hits and tapped 10 twice, tapped 6 of the rim's 84 twice,
and missed 3 of the shaker's 64 and fumbled 3. It passed every check but
the choke: a double tap's second strike landed 48 ms before an open hat,
and the check's window ran up to that note, which Renoise lets in a tick
early as its Choke lifts. The open hat cut before it was silent, so the
window now stops a 64th of a beat short (BM-DRUM-06). It is on Dean's Mac
at
`~/Library/Application Support/mph/scratch/bells/takes/v3.6a2-89719dd-19ebfc5e3794fbeb/master.wav`.

### Played, not programmed

Dean asked for syncopation, and for missed, double-tapped and fumbled notes,
across the board (2026-12-12), and for main's new chances to reach this
remix (REQ-BEN-20, the `remix` skill's Feel). They start small, where a
player's hands show, and leave remix 1's patterns as written: the closed hat
misses 5% of its hits and taps 4% twice, the shaker misses 4% and fumbles
3%, and the rim taps 8% twice, each a few milliseconds loose. The kick, the
clap and the bass stay locked for the rest to pull against, and the Bells
keep the chance in their own patch. The `as-written` take plays every note
as written, so Dean can hear the feel apart from the sounds.

### Syncopation in every part

Dean approved the block in A's balance with the played feel, with two asks
(2026-12-12): bring in the club mastering research, and syncopate every
instrument, with how to syncopate each class researched first, and the
findings made the repo's method. The research is
docs/research/syncopation-by-instrument.md and the method REQ-BEN-22: the
kick holds the pulse and the low parts carry the timing, the others pull
against them in their own ways, and moderate, idiomatic figures groove best.
In this remix, the kick skips its last beat a sixteenth early every fourth
bar, the clap adds a ghost pickup there, the closed hats leave that beat
open for the open hat, the ride plays a 3-3-2 in even bars, the shaker
leaves the backbeat to the clap, the bass leaves beats 1 and 3 to the kick
and pushes the change to F a sixteenth early, and the strings bow the
Cmaj9 again on the "and" of 2 and bring the Fmaj9 in an eighth early. The
open hat, rim, organ bass, stabs and horn keep their figures, which already
syncopate. As written, the drums together go from 22.5 to 30.0 a bar, and
every part now scores above zero (REQ-BEN-21). The club mastering research
is this thread's own (docs/research/club-mastering.md): the whole track
renders its streaming master and its club master (the `club` take).

### The club master

Dean asked for claims about mastering for CDJs and clubs to be checked and
applied across the project (2026-12-12): docs/research/club-mastering.md
has each claim, its verdict and its sources. The whole track keeps its
streaming master (-14 LUFS, true peaks at or under -1 dBTP) and gains a club
master beside it (REQ-MST-06): the `club` take, the same parts through the
same master strip, at -8 LUFS with true peaks at or under -0.3 dBTP, since
it goes out lossless to DJs' players, which play it at the level it comes
at. Its Maximizer starts at boost 12 dB and ceiling -1.2 dB, to be set from
measurement once Dean approves the block.

### Played, and mastered for the club

Dean heard the block both ways (v3.7, 9c23a3f) and preferred the played one
(2026-12-12). Played, it came to -13.96 LUFS with true peaks at -1.30 dBTP,
its loudest 3 s at -12.4 LUFS and a loudness range of 3.8 LU; as written,
-13.93 LUFS and -1.55 dBTP. Both passed every check. Both whole-track
masters render from the played parts, and the `as-written` take stays as a
reference. This track keeps both masters: its streaming master, the score's
own, and the club master, the `club` take.

For later tracks, Dean asked for the played, syncopated feel by default, and
for mastering that "stays true to the final dynamic range and quality
output when played by a knowledgable and competent DJ at club through gear
such as CDJ-2000 and Xone:92 MK2", with streaming second. By the makers'
figures, the CDJ-2000 plays this track's 48 kHz / 24-bit AIFF as it comes,
and the Xone:92 is analogue with 22 dB of headroom, its guide setting each
channel by its average. So a track's main master is now its club master
(REQ-MST-06, docs/research/club-mastering.md), and the played feel the
default (REQ-BEN-22).

The whole track's streaming master, from the played parts (9c23a3f),
passed every check: -14.17 LUFS, true peaks at -1.36 dBTP, its loudest 3 s
at -12.16 LUFS and a loudness range of 4.4 LU. It is on Dean's Mac at
`~/Library/Application Support/mph/renders/BM-LTFS-05/7000235fad066070/BM-LTFS-05.aiff`.
Pushed for -8, the club master showed Renoise's Maximizer saturating: at
boost 12 dB the master came to -9.90 LUFS, its true peaks 1.64 dB over the
ceiling, and at 14.8 dB to -9.87 LUFS with 2.26 dB. So it stays at boost
12 with the ceiling at -2.1 dB, about -11 LUFS (REQ-MST-06), and a
compressor before the Maximizer is issue #91. Both passes also failed the
null test, at -60.4 and -63.4 dBFS, where the streaming master's passed at
-130.5 with the same parts: the Maximizer, working hard, magnified the
renders' tiny differences. The null test now takes its two renders before
the Maximizer (REQ-AUD-05).

Dean chose to keep the club master where the Maximizer alone puts it,
about -11 LUFS, over a compressor first and -9 (2026-12-12; the compressor
is issue #91). Its first take (29fcb13) came to -10.86 LUFS as delivered,
with true peaks at -0.27 dBTP, its loudest 3 s at -8.62 LUFS and a loudness
range of 5.0 LU, and its null test passed at -132.5 dBFS. Two checks failed
on the kick's own part, whose first hit came out 13 dB quiet. The Mac had
slept twice with its lid closed, and that part was rendered in the minute it
woke. The master was rendered before the first sleep, and its first kick is
level with the rest. So the club take was rendered again (29fcb13), and
every check passed:
- -10.81 LUFS as delivered, with true peaks at -0.37 dBTP and no trim;
- its loudest 3 s at -8.57 LUFS and a loudness range of 5.0 LU;
- timing within 0.67 ms, and the null test at -132.5 dBFS.

The Mac slept again during that take, after its parts were rendered
(docs/reference-mac.md). The take is on Dean's Mac at
`~/Library/Application Support/mph/renders/BM-LTFS-05/fa83e074c4069c8b/BM-LTFS-05.aiff`.
At 29fcb13, `scripts/renoise-check` passed, and `scripts/mac-check` passed
all 1,541 tests.

### The club master by default, and a fresh clone's take

Dean heard both whole-track masters and loved the track: "now everything
is 100%, I love it, and the Club mastering sounds far superior to the
Streaming one. That should be the default option going forward"
(2026-12-13). So BM-LTFS-05's own `[master]` is now the club master
(REQ-MST-06), and the streaming master is its `streaming` take. The blocks,
excerpts of it, keep its Maximizer without a loudness to meet.

Dean also asked for the shortest path from a clone to a freshly rendered
track in a folder of the user's, with Renoise optional, since not everyone
has its licence. A clone with no config, no samples and no Renoise rendered
the SuperCollider take in under 4 minutes in a cloud copy, but unmastered:
-15.9 LUFS with true peaks at +0.75 dBTP, delivered at -17.6 LUFS, 6.8 LU
under the club master. SuperCollider has no Maximizer, so mph now masters a
SuperCollider take with a limiter of its own, to the score's loudness
(REQ-MST-08). From a fresh clone, the take (score c30ef53ad294e80f) passed
every check in 4 minutes:

| master | as delivered | true peak | loudest 3 s | range |
|---|---|---|---|---|
| SuperCollider, mph's limiter (8.38 dB of boost) | -10.95 LUFS | -0.3 dBTP | -9.67 LUFS | 2.6 LU |
| Renoise, the Maximizer (12 dB of boost) | -10.81 LUFS | -0.37 dBTP | -8.57 LUFS | 5.0 LU |

The two land within 0.14 LU of each other, but the SuperCollider take's
range is about half the Renoise master's: flatter by the numbers, and
Dean's ear is to say by how much it's heard.
`mph bench export BM-LTFS-05` copies it to `~/Documents`, and the listening
page's "Save a copy" saves any take where you choose (REQ-FBK-09). The
README now holds just the six commands from nothing to that file
(REQ-PRJ-07), and docs/lessons-free-remix.md what this project taught. On
Dean's Mac those commands, run as written from a clone with an empty home
folder, gave the file in Documents in about 3 minutes (the render 172 s,
Python's packages included), with the same score hash, -10.95 LUFS as
delivered and every check passed, and the doctor showed nothing missing
that a render needs.

### Saved as bundles

Then Dean asked for every export to be a bundle by default, from the page
or the command line: the take with its project, its stems and, where it
played them, its samples and what they were made from, so whoever has it
can run it in the software that made it and change it there, "In Renoise
its a UI, in Supercollider its code referencing samples where applicable"
(2026-12-13). Dean asked for the take approved the day before to be saved
that way, both its Renoise and its SuperCollider variant (REQ-FBK-09,
REQ-BEN-23). Both were saved that day: the Renoise club master as Dean
approved it (fa83e074c4069c8b, rendered at 29fcb13), and the SuperCollider
take rendered again (c30ef53ad294e80f), whose code renders the whole track
in SuperCollider alone in under a minute. Every voice of both takes is a
synth, mph's own or Surge XT, so neither bundle holds sample files.

### The limiters, looked at again

Finishing Acid clave's master (2026-12-23) turned up two things about this
track's. The club master Dean approved is as it was.

**mph's limiter** held peaks on the samples but not between them, so one hat
turned the whole SuperCollider take down by 2.57 dB, and the limiter had to press
the rest to make that up (issue #105). It holds true peaks now, and the
range it had pressed out of the track is partly back:

| SuperCollider take | boost | as delivered | loudest 3 s | range |
|---|---|---|---|---|
| before | 8.38 dB | -10.95 LUFS | -9.67 LUFS | 2.6 LU |
| now | 6.58 dB | -11.0 LUFS | -9.47 LUFS | 3.6 LU |

**Renoise's Maximizer** can have Renoise's Bus Compressor before it now
(issue #91). `scripts/renoise_master.py` tried both on Dean's Mac, with the
ceiling at -2.1 dB; a threshold of -18.5 dB takes 2 dB off the loudest part.
What the Maximizer holds is read where each came out loudest:

| Maximizer's boost | compressor | loudness | loudest 3 s | range | true peak | the Maximizer holds |
|---|---|---|---|---|---|---|
| 9 dB | yes | -13.5 LUFS | -11.5 LUFS | 3.7 LU | -1.2 dBTP | 0.7 dB |
| 12 dB | yes | -11.8 LUFS | -9.7 LUFS | 4.2 LU | -0.5 dBTP | 1.4 dB |
| 15 dB | yes | -10.4 LUFS | -8.3 LUFS | 4.4 LU | +0.1 dBTP | 3.0 dB |
| 9 dB | no | -12.1 LUFS | -9.9 LUFS | 4.6 LU | -0.9 dBTP | 2.4 dB |
| 12 dB, the club master | no | -10.8 LUFS | -8.6 LUFS | 5.0 LU | -0.4 dBTP | 3.8 dB |
| 15 dB | no | -9.9 LUFS | -7.6 LUFS | 5.1 LU | +0.3 dBTP | 5.3 dB |

So at one loudness, -11 LUFS, the compressor leaves the Maximizer about 2.6 dB
to hold in the loudest part where it holds 3.5 alone, for half a LU of range. It
makes no louder master: true peaks run over 2 dB past the ceiling at 15 dB
either way, and holding them takes back what the boost brought. The
`club-glued` take is that master, to hear beside the club master, which stays
the default until Dean says otherwise. Rendered on Dean's Mac it passes every
check: -10.98 LUFS, -0.3 dBTP, its loudest 3 s at -8.9 LUFS and a range of 4.4 LU.

### Finished, and its parts for briefs

On 1 January 2027 Dean gave both takes of the whole track 3 stars, and marked both as
done. Of the Renoise take: "It's a pass". Of the SuperCollider take: "Not as good as the
Renoise one, but it is acceptable. Not going to continue working on it." So nothing more is
planned here.

A take with 3 stars or more gives its parts to tracks made from briefs (REQ-PRT-03 in
[briefs.md](../../../spec/components/briefs.md)). This one gave 21: the kit, the bass, the
stabs, the strings and the horn, each on its synth and, all but the rim shot, on its Surge
XT patch, and nine patterns. Its form and its mix are remix 1's, which briefs had already.

- **The kit** was fitted to techno sounds, drum by drum, so it fits Detroit techno in full:
  more than a quarter of that style's new tracks get this kick, and nearly half this ride.
  The word `909` asks for such a kit (`kick = ["909"]` and so on under `[tags]` in a
  brief), this one or one of the plainer ones.
- **The horn** plays only where a brief writes `horn` into a section of its form. No track
  gets a train by itself.
- **The rim shot** has its synth alone. In the Renoise takes it has been as good as silent
  since round 2 (2026-12-06), this one too: "Grandfather Clock Ticking" is 38 dB quieter than
  a rim shot's level, mph turns a sound up by 12 at most (REQ-BEN-09), and no check said so.
  It came out when two takes of a track from a brief were held side by side (2027-01-02). A
  render says it now. The take stays as Dean passed it.
- **This track and remix 1 count as one** (REQ-ASM-12), so a new track has at most half of
  its patterns from the two together. The first track made from a brief was remix 1's in its
  bass line, its mix and half of its patterns, and Dean heard it as "too similar to the
  free remix".
