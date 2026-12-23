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
and one that isn't straight its `swing`. Say the key of any you write by hand:
mph moves it to a track's key from there, where it would have to guess from the
notes, and one held chord fits several keys (REQ-ASM-09).

`mph parts backfill` makes them from the takes Dean passed (REQ-PRT-03), with
the styles each score says its takes fit, and `mph parts list` lists them;
a test loads every one into a score. A part that several takes played fits
every style of theirs. A mix tagged `production` was made to carry a whole
track, so it is the one an assembled track gets unless its brief says
otherwise. `mph assemble` adds the master's own stages, a mono low end, warmth,
glue and a clipper, unless the mix sets them (REQ-ASM-11).

`mph brief check` says what a brief asks for that these can't supply yet
(REQ-BRF-03), and `mph assemble` makes its track from them
([the tutorial](../docs/tutorials/level-1/grade-07-briefs-and-parts.md)).
