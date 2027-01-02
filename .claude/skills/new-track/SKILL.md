---
name: new-track
description: Set mph up on someone's own computer from a clone URL and make them a track in the genre they name, from one prompt such as "Install <url> and use default settings to create a forest psytrance track". Covers installing, a config without Dean's example projects, researching the genre, writing a brief and only the parts mph lacks for it, rendering until every check passes, and saving the track as a bundle.
---

# A track of your own, from one prompt

Someone asked their agent something like: "Install
https://github.com/you/music-production-harness and use default settings to
create a forest psytrance track" (REQ-PRJ-08). This is the whole route. It
all runs on their computer: the cloud copies, Remote Control and pull
requests in CLAUDE.md are for changing mph itself, not for making a track
with it. The docs say "Dean" because it is Dean's repo; read it as the
person you're working for.

**Default settings** mean mph's defaults: no samples (every sound
synthesised in SuperCollider), Renoise only if it's already installed (then
install Surge XT too, which is free: some of mph's sounds play it there), the
club master (-8 LUFS, or as near it as the limiter gets without flattening the
track, true peaks at or under -0.3 dBTP, REQ-MST-06), delivered as a
48 kHz / 24-bit AIFF. Ask only what you can't decide: their
genre is given, and a name for the track can wait until it plays.

## 1. Install and check

On a Mac, with [Homebrew](https://brew.sh):

```sh
brew install uv ffmpeg git
brew install --cask supercollider
git clone <the URL they gave> music-production-harness   # https or ssh
cd music-production-harness
uv run mph doctor
```

A ✗ in the doctor is something a render needs; a ! is optional (Renoise,
SoX and the rest, REQ-PRJ-07). On Linux SuperCollider takes render too, but
sclang needs a display or `QT_QPA_PLATFORM=offscreen` (the `cloud-checks`
skill). Check the clone works before writing anything: `uv run mph bench
render BM-DRUM-02 --variant supercollider --stems` renders a 17-second drum
pattern, with every check, in under a minute.

## 2. A config with their projects, not Dean's

They go straight to their own track: Dean's example projects stay off
until they ask for them (REQ-PRJ-03). Write `~/.config/mph/config.toml` if
there isn't one (if there is, change only the tables below, after saying so):

```toml
[projects]
examples = false                      # true, or a list of names, brings Dean's back
folders = ["~/Music/mph-projects"]

[parts]
folders = ["~/Music/mph-parts"]       # parts of their own, beside mph's
```

Then `mkdir -p ~/Music/mph-projects ~/Music/mph-parts`.

## 3. Write a brief

Every track goes through a brief, whatever the genre (REQ-BRF-06): a few lines
that say what to make, which `mph assemble` makes from parts. Steer it in the
brief and in the parts. Never write its scores by hand.

First see whether mph knows the genre. The table in
[parts/README.md](../../../parts/README.md) lists the styles that can be a whole
track. When theirs is one of them, or a blend of a few, this is all there is to it:

```sh
uv run mph brief new night-bus --level 1 --style detroit-techno=0.6 --style jersey-garage=0.4
uv run mph brief check night-bus
uv run mph assemble night-bus
```

with the track's own id for `night-bus`. Go on at step 5.
[Grade 7 of the tutorial](../../../docs/tutorials/level-1/grade-07-briefs-and-parts.md)
has every field and every way to steer.

**For any other genre**, learn it before writing a note: tempo, form and the length
of its sections, the kick and the bass, the other parts and their roles, typical
sounds and how they move, the mix (what sits where, sends, what ducks) and how loud
it is mastered. Use more than one source, and prefer producers' own words and
bar-by-bar studies of real tracks, back to the records that started the style.
[docs/research/forms-and-lines.md](../../../docs/research/forms-and-lines.md) is an
example, and its first section holds for most club music;
[docs/research/rave-production.md](../../../docs/research/rave-production.md) is one for
rave, with what jungle, hardcore, bleep and early tech house need. Write what you found,
with the sources, into the project's `README.md` under "What the genre asks", and say
there which of mph's defaults it overrides and why. Then:

```sh
uv run mph brief new moss --level 3 --style forest-psytrance=1
uv run mph brief check moss
```

The check says that no form and no mix fits. Write the form first (step 4) and check
again: now it lists every role the form names that has no pattern or no sound for
this style. That list is what there is to make, and nothing else is.

A blend with a genre mph knows has that one's form already, and the check goes by it.
To give the track the new genre's form, name it in the brief once it is written:
`form = "form/forest-psytrance/<name>"`.

## 4. Make what the check lists, as parts

A part is a small TOML file in their parts folder, at `<kind>/<group>/<name>.toml`;
[parts/README.md](../../../parts/README.md) has the format, and
`uv run mph parts list bass uk-garage` finds examples to open: the parts that have
both words. Each says its `styles` (the genre's name, `1.0`; a neighbour less), a
`why`, the `bpm`, and `made = "by an agent at level 3, from the project's README"`.

1. **A form**, `form/<genre>/<name>.toml`: its sections, their bars and who plays in
   each. Bars in eights, one or two voices in or out at a time, the kick out once or
   twice, and an end that undoes the start. Its fullest section needs a floor (a line
   under C3), a middle (something held for half a bar or longer) and a top (hats, a
   shaker or a ride on eight steps of the bar), or it will sound empty (REQ-ASM-14).
   The intro may be dry, but from the second or third block on let something ring
   between the hits: open hats, a ride, an echo on the chords.
2. **A pattern and a sound for each role.** Where a plain one will do, such as four to
   the floor, pin one of mph's in the brief instead: `kick = "pattern/kick/bm-ltdj-05"`
   under `[parts]`. One of each makes one track. If they'd like more tracks in the
   genre, make two or three basses, chords and hats, so that another seed makes another.
3. **A mix**, `mix/<genre>/<name>.toml`, tagged `production`: a strip for every role,
   the sends, what ducks, and the moves. It names the `form` its bars are counted in,
   so it can move with other forms too (REQ-ASM-15).

A line, its sound, and a strip that moves:

```toml
# pattern/acid/roots-under-bark.toml
kind = "pattern"
role = "acid"
styles = { forest-psytrance = 1.0 }
why = "A line that twists round two notes of the root's chord."
made = "by an agent at level 3, from the project's README"
bpm = 150
key = "E minor"                # always say it: mph moves the line to the track's key

[body]
notes  = "E2 E2 G2 E2 -  E2 B2 E2 E3 E2 -  G2 E2 F2 E2 -"
gate   = "x  x  x  x  .  x  x  x  x  x  .  x  x  x  x  ."     # x starts, - holds, . rests
accent = ".  .  .  X  .  .  .  .  X  .  .  .  .  .  X  ."
slide  = ".  .  S  .  .  .  .  .  .  .  .  .  .  S  .  ."     # into the next step's note
```

```toml
# sound/acid/bark-and-sap.toml, below the same first lines and pitched = true
[body.sound]
synth = "mph_acid"             # its controls are in src/mph/bench/synthdefs.scd
why = "wet and resonant"

[body.params]
cutoff = 380
resonance = 0.8
envmod = 1.2
```

```toml
# in mix/forest-psytrance/mist-and-echo.toml
[body.voices.acid]
synth = "mph_acid"             # the synth its knobs belong to

[body.voices.acid.mix]
highpass = 120
send = { echo = -9 }

[body.voices.acid.knobs]
cutoff = [[17, 250], [33, 900], [41, 400], [65, 2200]]   # [bar, value]; a bar twice is a jump
```

What Dean's tracks taught, each rule with its Why. The genre's research overrides
them only where it says otherwise (a psytrance bass plays every sixteenth but the
kick's, straight, where REQ-BEN-22's leaves strong beats open); say so in the part's
`why` and in the README:
- `spec/components/benchmarks.md`: the score format, which a part's `body` is
  written in; REQ-BEN-20 (played, not programmed) and REQ-BEN-22 (each part
  syncopates by its class: a locked kick, a bass answering it off the strong beats,
  hats leaving steps open).
- `spec/components/mix.md` (levels, sends, automation, sidechain) and
  `spec/components/mastering.md` (REQ-MST-06 and REQ-MST-08, the club master).
- [docs/research/warmth-and-depth.md](../../../docs/research/warmth-and-depth.md):
  why a good beat can still sound cold, and what fills it.
- [docs/lessons-free-remix.md](../../../docs/lessons-free-remix.md): how a whole
  track was made, in one page.
- `examples/projects/acid-clave/`: a track Dean loves, made from a brief. Its README
  says when each thing is heard and which requirement writes it: a synth's knobs
  turning (REQ-BEN-24), words thrown into an echo (REQ-MIX-07), a chorus and a strip's
  width (REQ-MIX-08), a phaser, a drive and an echo that bends (REQ-MIX-06).
- `examples/projects/hands-in-the-fog/`: the shortest brief there is, two styles and a
  seed, and rain that grows through the whole track.
- `examples/projects/rave-roots/`: breaks, sub bass and sampled chords, written by hand,
  with its rules in `spec/tracks/rave-roots.md`. A live break cut to pads and played
  again, whole or in pieces beside a second one (REQ-BEN-27), `mph_sub`, `mph_reese`,
  `mph_rave`, `mph_hoover` and `mph_siren` (REQ-BEN-28), and a recording of a whole
  chord played as a note (REQ-BEN-25).

What parts have got wrong before, so that a check failed or a track fell flat
(2026-12-26):
- **One bar over and over.** A beat with one got 2 stars: "Don't repeat the same bar over
  and over for a phrase, make some variation" (Dean, 2027-01-01). Write the drums that are
  the genre's own over four bars or eight, with a turn at the end, and say their `swing`:
  the track swings as its styles' drums do (REQ-ASM-09). mph turns a kick, a backbeat, a
  closed hat or a conga of one bar by itself (REQ-ASM-21).
- **A snare that only plays softly** round the claps came out 5 dB under them, which is no
  secret. Its strip takes it down to about 8.
- **Hats:** the closed hat chokes the open one (`chokes = ["ohh"]`), and two open hats
  need a closed one between them or more time than one rings.
- **A background**, such as rain, birds or crackle, that plays in every section is the
  air of the track: mph lets it grow by itself, from under hearing to just heard halfway
  to heavy at the end (REQ-ASM-22), from what Dean said of one that was loud from the first
  bar. Write its pattern as one stroke every eight bars or so, and say how many seconds its
  recording `lasts`; leave its level to mph. One that marks a scene plays only in that
  scene's sections, at the level its mix gives it. To know how well one is heard, don't
  guess: `uv run python scripts/heard.py BM-<CODE>-05 place`.
- **A ringing drum**, such as a conga, takes no other stroke right after a hit, least of
  all a ghost note.
- **An accent** has to sound brighter, not only louder. A stab that is short and already
  open can't: give it a `cutoff` of 900 or less and an `envmod` of 3 or 4. Nor can a 303
  whose envelope is already wide open: keep its `envmod` near 1.
- **A slide** leads into an accent, not out of one, or the note it lands on drops.
- **A duck** that only makes room says `pumps = false`. One that doesn't must pull the
  whole mix down by 2 dB, 100 to 200 ms after the kick, so mph has it duck the ride,
  the shaker and any line its mix has no strip for as well. Under a deep one (24 dB)
  the kicks stay an eighth or more apart, or the way back is too steep. A bass that
  leaves the kick's steps needs none.
- **Chords and basses** stay on the tonic for their first two bars, so that any of them
  go together. mph counts a line down when it clashes with those it has (REQ-ASM-18).
- **A breakdown** is about 3 dB quieter than the fullest section. Take the bass's floor
  away with the kick (`highpass` to 120 for those bars, and a jump back at the drop):
  otherwise the master makes it as loud as the drop, and nothing drops.

## 5. Get a block right, then the track

`mph assemble` writes the track, a block of up to 32 bars from its fullest section,
and the record of the parts it used. Render the block first: it takes under a minute,
the whole track a few.

```sh
uv run mph bench render BM-<CODE>-01 --variant supercollider
uv run mph bench render BM-<CODE>-01 --variant supercollider --stems
uv run mph bench report BM-<CODE>-01
```

The first is a trial, the master alone, for listening while you work. The
second, once it sounds right, renders each voice alone too and runs every
check (REQ-BEN-26).

Every check must pass (timing, levels, chokes, the sidechain's dip,
determinism, loudness). A check that fails says what's off; change the
part or the brief, not the check, and assemble again. Read each voice's syncopation in
the report against its class (REQ-BEN-21), and how many bars of a phrase are different
ones (`variety`, REQ-BEN-29). When the block passes, ask them to listen to
it (`uv run mph app` opens Booth) before the whole track, as Dean asks; if they said to
go ahead without them, go on.

Steer it in the brief: another `seed`, a pinned part, a tag, or `[knobs]` for a level,
a filter or a synth's control, still or turning. A track keeps the parts it has when
others are added later; `--fresh` draws them all again (REQ-ASM-16).

Then render the whole track as a trial, `--variant supercollider` (and `renoise` too if
they have Renoise). Its report has a `shape` line, with a word and a hint for a master
that is thin, dull, narrow or empty (REQ-MST-11): answer it in the brief or the mix.

## 6. Deliver it

Ask what name the track should carry, and put it in `[release]` in their
config (`artist`; a `label` and an `artwork` image if they have them), and
`title`, `genre` and `key` in the project's own `[release]` (REQ-MST-12). Without
an artist the file says "Unknown Artist". Then:

```sh
uv run mph deliver BM-<CODE>-05
```

takes the render they heard, stops if one of its checks failed, and saves it in
`~/Documents` with what made it: the finished AIFF, tagged for a DJ's player, its
master, the SuperCollider code that renders it without mph (`supercollider/`,
REQ-BEN-23), or the Renoise song, the project and a README (REQ-FBK-09, REQ-MST-02).
`--stems` adds each voice on its own, which takes longer. The recordings it plays are
private, and so are their stems: they are left out, and mph lists where they are
(REQ-REL-11, REQ-REL-12). Say so, and why. Tell them where it is, how loud it came out,
what the genre research changed from mph's defaults, and how to listen, rate and
ask for changes on the listening page. If they want to release it, open Booth at
the track, `uv run mph app /benchmarks/BM-<CODE>-05`, where **Finalize** asks for its
tags and a cover, writes the text for its Bandcamp page and makes one zip (REQ-UX-18).
Offering a drawn cover to Setart is public, so that switch is theirs. So is their word on
what they may pass on: never mark a sound as theirs to share for them (REQ-CAT-13), nor
confirm that something private may go into a release, with `--agree CODE` or in Booth
(REQ-REL-13). Say once that
Dean's example projects, the free remix of Love Train among them, are there whenever they
want them: `examples = true` in the config.

Keep the project in a git repository of their own if they'd like one; it
is only text. Their ratings and ideas live in mph's catalogue in its data
folder, which is worth backing up (docs/getting-started.md, "Where things
are").
