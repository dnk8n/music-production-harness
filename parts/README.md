# Parts

Dean's parts: the music mph already knows, which `mph assemble` makes
projects from (spec/components/briefs.md, REQ-PRT-01 and REQ-PRT-02). Each
is a TOML file, and its id is its path here without `.toml`:
`<kind>/<group>/<name>`, where a pattern's or a sound's group is its role
(`pattern/bass/rolling-offbeat`). A part of the user's own, in a folder in
`[parts].folders`, with the same id is used instead of one of these.

| Kind | Holds | Its `body` is written as |
|---|---|---|
| `pattern` | one role's notes | a score's voice table without its sound or mix |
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

`mph parts backfill` makes them from the takes Dean passed (REQ-PRT-03), with
the styles each score says its takes fit, and `mph parts list` lists them;
a test loads every one into a score. A part that several takes played fits
every style of theirs. A mix tagged `production` was made to carry a whole
track, so it is the one an assembled track gets unless its brief says
otherwise (REQ-ASM-11).

`mph brief check` says what a brief asks for that these can't supply yet
(REQ-BRF-03), and `mph assemble` makes its track from them
([the tutorial](../docs/tutorials/level-1/grade-07-briefs-and-parts.md)).
