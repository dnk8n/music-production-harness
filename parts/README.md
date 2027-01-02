# Parts

Dean's parts: the music mph already knows, which `mph assemble` makes
projects from (spec/components/briefs.md, REQ-PRT-01 and REQ-PRT-02). Each
is a TOML file, and its id is its path here without `.toml`:
`<kind>/<group>/<name>`, where a pattern's or a sound's group is its role
(`pattern/bass/rolling-offbeat`). A part of the user's own, in a folder in
`[parts].folders`, with the same id is used instead of one of these.

| Kind | Holds | Its `body` is written as |
|---|---|---|
| `pattern` | one role's notes, and which of them are thrown into an effect | a score's voice table without its sound or mix, and its `throws` |
| `sound` | how a role sounds | a voice's `sound`, `params`, `seconds`, `gain_db` and `renoise` |
| `mix` | strips, automation, sends, sidechain, master | `voices.<role>.mix` and `.automate`, `sends`, `sidechain`, `master` |
| `form` | sections and the roles in each | a score's `sections` |

```toml
kind = "pattern"
role = "kick"
styles = { detroit-techno = 1.0 }   # how well it fits each style, 0 to 1
tags = ["four-to-the-floor"]
why = "an even, mechanical pulse"
bpm = 130                           # as it was played
bars = 1

[[source]]                          # each take it came from, or made = "..."
benchmark = "BM-DRUM-01"
variant = "supercollider"
score = "0123456789abcdef"          # the render's score hash
voice = "kick"
stars = 5                           # Dean's stars for that take

[body]
grid = "X . . . X . . . X . . . X . . ."
```

A sound that plays a recording holds only its hash and what is true of it, and
a free one also says where it is, its licence and whom to credit. A part with
a recording from a free source doesn't load without both:

```toml
kind = "sound"
role = "kalimba"
pitched = true                      # it plays notes
licence = "cc0"
credit = "A name by its maker, https://freesound.org/s/12345/"

[body.sound]
role = "kalimba"
hash = "<the file's 64 hex digits>"
from = "freesound 12345"            # mph projects fill fetches it from there
root = "C5"                         # the note it sounds at
cents = -11                         # and how far above that it is, or below
why = "one soft note"
```

A pattern that plays notes may say which key it is written in (`key = "C minor"`),
and one that isn't straight its `swing`. Say the swing of a drum that is a style's own:
a track swings as its styles' patterns do (REQ-ASM-09). Say the key of any you write by hand:
mph moves it to a track's key from there, where it would have to guess from the
notes, and one held chord fits several keys (REQ-ASM-09).

Three things let a pattern play in tracks it was never written for:

- **It can play another role's line.** With `follows = { role = "sub", octaves = 3 }` a
  bleep plays whatever bassline its track has, three octaves up, and a reese doubles it
  one up (REQ-ASM-19). Its own notes are what it plays where there is no such role.
- **It can come with others.** The roles of one player, `conga_open` and `conga_slap` or
  `piano_a` and `piano_b`, and everyone who plays the chords over a bass of their own (the
  role `roots`) are drawn together: give those patterns one name, as
  `pattern/piano-a/the-climb` and `pattern/cello/the-climb` have (REQ-ASM-18).
- **Its break is numbered the same way as every other.** A `chop` on a cut recording counts
  a bar's eighths: 1 and 6 are kicks, 3 and 7 snares, 2, 4, 5 and 8 hats or quiet strokes,
  and 9 to 16 the same of a second bar. So any chop plays on any of these breaks, once the
  sound's `cuts` are in that order (REQ-BEN-27).

A recording of rain, a crowd or birds also says how many seconds of it there are, `lasts`,
so that a track can go on in it from stroke to stroke. A background (`place`, `crackle`,
`far`) that plays in every section of its form grows through the track by itself, from under
hearing to heavy, whatever level its mix gives it (REQ-ASM-22). Write its pattern as one
stroke every eight bars or so. One that plays in some sections only marks a scene, and its
mix sets how loud.

A kick, a clap, a snare, a closed hat or a conga can be a single bar: mph writes it out over
a phrase, and turns it a little in the fourth bar and more in the eighth (REQ-ASM-21).
Write several bars where it should go its own way, as a beat worth hearing by itself does.

A form may have a `boom`, a sub drop, where a section starts. The basslines wait a bar
for it by themselves (REQ-ASM-20), so write them from the section's first bar.

How loud a sound is, is one number over or under the level of its role, its `gain_db`
(REQ-BEN-09). A synth that stands in for a recording needs the level that the recording
plays at, in the loudest tenth of a second of its stem, and not its `gain_db`: one that
starts partway is measured to its end. And an accent is worth up to 6 dB, so a line with
one on every note isn't accented, only louder.

`mph parts backfill` makes them from the takes Dean passed (REQ-PRT-03), with
the styles each score says its takes fit, and `mph parts list` lists them;
a test loads every one into a score. A score can also say which role each of its voices
plays, where a voice is one hit of a kit or one word of a line (`[roles]`), and its `key`.
One that is another version of a track says of which (`version_of`, as the free remix does
of remix 1): what the two share goes in once, and a new track takes no more from both
together than from one.
A part that several takes played fits every style of theirs. A mix tagged `production` was made to carry a whole
track, so it is the one an assembled track gets unless its brief says
otherwise. `mph assemble` adds the master's own stages, a mono low end, warmth,
glue and a clipper, unless the mix sets them (REQ-ASM-11).

Backfill also writes down the stars takes have now, where Dean rated one again. A part
counts by its best take (REQ-ASM-03), so a pattern that gets 2 stars by itself can still
have 5 from a track it is a small part of. When Dean's note is about one part, lower its fit
to that style by hand, to a quarter of what it was, and say why in its `why`, as
`pattern/chh/bm-drum-02` and `pattern/break/bm-drum-09` do. Then write what the note asks for.
Raise one by hand where a part fits a style better than its track does. The free remix is part
Detroit and part Jersey, but its kit was fitted to techno sounds, drum by drum, so that fits
Detroit techno in full. Backfill keeps the better of the two.

## Styles that can be a whole track

A brief of two lines, `level = 1` and one of these styles, makes a whole track
with nothing missing, whatever its seed (REQ-PRT-06). Each style has a form, a
mix written over it and, for every role the form names, patterns and a sound
that mph makes itself. Take the numbers as a start: a brief can ask for another
tempo, length or form.

| Style | Its form | About | What happens |
|---|---|---|---|
| `detroit-techno` | `machine-and-soul` | 124 bpm, 6:30 | a line first and its chords later; strings when the kick is out |
| `chicago-house` | `drums-chords-strings` | 124 bpm, 6:10 | drums, then a bass and its chords, then strings; one break and one dub |
| `acid-house` | `one-line-and-its-knobs` | 128 bpm, 6:15 | one 303 line, and its knobs are the tune |
| `electro` | `short-circuits` | 129 bpm, 5:15 | short blocks that switch: a bass, a tune, a machine, a night |
| `uk-garage` | `skip-and-drop` | 132 bpm, 5:05 | skippy drums and an organ, and the bass comes in with the drop |
| `speed-garage` | `two-drops` | 130 bpm, 5:55 | the first drop is drums and a bass that bends, the second everything |
| `jersey-garage` | `keys-and-a-long-vamp` | 123 bpm, 6:15 | keys, a hook with strings, a dub, and a vamp in no hurry to end |
| `dub-techno` | `fog-and-undertow` | 123 bpm, 6:45 | one chord and its echo; the drums come in a few at a time |
| `afro-house` | `hands-then-thumbs` | 124 bpm, 6:30 | hands on skins, a bass, a thumb piano, a night with no kick |
| `west-african` | `round-the-circle` | 121 bpm, 6:20 | a bell first and last, and a lead drum that calls every eighth bar |
| `tribal-techno` | `skins-and-steel` | 127 bpm, 6:35 | skins alone, a kick under them, then steel on top |
| `breakbeat` | `break-bass-rave` | 131 bpm, 5:20 | a break, a low line, stabs, then a tune with no drums at all |
| `jungle` | `two-drops-and-a-dub` | 159 bpm, 5:15 | two breaks at once over a bass at half their speed, a dub, a piano with no drums, then a hoover |
| `tech-house` | `drums-bleeps-and-a-roll` | 128 bpm, 5:15 | congas and swung hats, a bass you follow as the tune with a bleep far over it, strings with no kick |

Most of these were made by an agent from research
([forms-and-lines.md](../docs/research/forms-and-lines.md), and for the last two
[rave-production.md](../docs/research/rave-production.md)) and
measured, not heard, so they count as three stars until Dean rates a track with
them in it. `detroit-techno` also has the form of Dean's first remix, and `jungle` and
`tech-house` those of [Rave roots](../examples/projects/rave-roots/README.md), two tracks
of about three minutes that Dean gave 5 stars. A form fits a
neighbouring style too, for less, so some seeds in `chicago-house` and
`jersey-garage` borrow one.

Jungle and tech house are made of samples. mph's synths play all of it, but a brief in
either is better off with `sounds = "free"`: a live break, a real piano and strings, a
Juno's hoover, hands on a conga and a singer, each free to use, with whom to credit in
its part. `mph projects fill` fetches them. Breakbeat plays the same two live breaks then.

A blend of any two makes a whole track as well. It takes the form of one of them, the
heavier more often, or now and then a close neighbour's, and with it who plays: a 303
comes with acid house's form, a thumb piano with afro house's. The lines, the sounds and
the mix are drawn from both. To choose whose form it is, name it in the brief:
`form = "form/acid-house/one-line-and-its-knobs"`.

## Checking and using them

`mph brief check` says what a brief asks for that these can't supply yet
(REQ-BRF-03), and `mph assemble` makes its track from them
([the tutorial](../docs/tutorials/level-1/grade-07-briefs-and-parts.md)).
