# What the free remix taught

The free remix of Love Train (issue #68, PR #71,
[its project](../examples/projects/love-train-remix-1-free-synthesised/README.md))
took three weeks of rounds with Dean, from a 1-star first block to a track
Dean loves, mastered for the club. This page keeps what it taught, for the
next track. Each lesson says where its detail is: the project README holds
each round and what Dean heard, and the spec holds each rule with its Why.

## Working with Dean on a track

- **Get one block right before the whole track.** A block is a minute; the
  whole track in Renoise took 40 minutes on Dean's Mac. Dean asked for the
  block to be approved before any whole-track render (2026-12-12; the
  `remix` skill).
- **Measure first, then let Dean's ear decide.** The numbers said where a
  sound stood, but only Dean's ear said whether it was right: round 1's
  closest picks from the Surge XT lab came out worse in the track than the
  lab promised, and round 2's clap and horn were "way off" to Dean. Two
  takes to compare (A or B) settled the Bells' balance in one go.
- **Repeatability is welcome, never at the cost of options** (Dean,
  2026-12-12, ADR-0016). A sound that plays by chance is used when it's
  the better sound; it is left out of the checks that need a repeat, and
  its take keeps its audio (REQ-AUD-05, REQ-RET-08).
- **Keep the reference takes.** The `as-written` take plays every note as
  written, so Dean could hear the feel apart from the sounds; the
  streaming master stayed beside the club master until Dean had heard both.

## Building sounds in Surge XT

- **Renoise sends a plug-in a note's value as its MIDI number.** The bridge
  had written plug-in notes an octave down, so every Surge XT voice of
  every Renoise take played an octave low until REQ-REN-13 fixed it. Check
  a plug-in's pitch against its notes before judging its sound.
- **Build a voice from Init Saw rather than nudge a patch made for
  something else.** Round 3's clap and horn, built from Surge XT's plain
  Init Saw and fitted with mph's matcher, came much closer to their
  targets than round 2's picks, and closer than the SuperCollider voices
  (REQ-REN-15, issue #87). The score writes the patch
  as Init Saw, its modulation routings and the knobs turned.
- **A Formula modulator can play physics.** The horn passes like a train:
  one Lua function of time works out the Doppler pitch, the 1/distance
  level, the air's dulling and the pan (round 4). The Bells move on the
  song's clock the same way, with each hit's fate drawn from where it falls
  (round 5).
- **Surge XT seeds its chance from the clock.** A patch with any chance in
  it never plays a note the same way twice, so its level is set from eight
  renders of a note, not two, or the balance drifts by several dB
  (REQ-REN-15).
- **A patch can sound away from its keys.** Bass N4 sat two octaves down,
  and Dean chose to move its notes rather than the patch.

## Feel and the mix

- **Played, not programmed.** Missed, doubled and fumbled notes, small and
  seeded, where a player's hands show; the kick, clap and bass stay locked
  for the rest to pull against (REQ-BEN-20). Dean preferred the played
  block (2026-12-12), and played is the default for later tracks.
- **Each part syncopates in its own way.** The kick holds the pulse and
  turns only at a phrase's end, the bass answers it off the strong beats
  and pushes chord changes early, hats leave steps open, pads push their
  changes (REQ-BEN-22, docs/research/syncopation-by-instrument.md).
- **Level by the stems, against the rest of the mix.** When Dean heard the
  Bells as dominating, each stem's loudness against all the other parts
  summed showed why: the ride sat 9 LU higher than remix 1's. Later, what
  filled the top of the mix turned out to be the closed hat, with 59% of
  the energy above 8 kHz. Turn the fader, not the sound, as Dean asked.
- **A check's window must allow for a double tap.** A double tap's second
  strike landed just before an open hat, inside the choke check's window,
  so the window now stops a 64th of a beat short of the next note.

## Mastering

- **Master for the club; streaming second.** A DJ levels each track by ear
  and meter, as streaming services do, so loudness bought with limiting
  buys nothing in the booth (REQ-MST-06, docs/research/club-mastering.md).
  Dean, having heard both masters: the club master "sounds far superior to
  the Streaming one" (2026-12-13), so it is the default.
- **Renoise's Maximizer saturates.** Pushed for -8 LUFS, the free remix's
  stopped near -9.9 LUFS, with only its true peaks still rising. Dean kept
  it where the Maximizer alone puts it, about -11 LUFS.
- **A compressor before it saves its sound, not its loudness.** With 2 dB of
  glue first, the Maximizer had about 2.6 dB to hold at -11 LUFS where it had
  3.5, but peaks between samples still went over 2 dB past its ceiling when
  pushed, so the ceiling had to give back what more boost brought (the
  `club-glued` take, #91). A SuperCollider take's master has a clipper for those
  peaks, and a limiter that reads between the samples (REQ-MST-08, REQ-MST-10).
- **The ceiling is a turn-down, so set it last.** The Maximizer holds sample
  peaks at full scale and then lowers the whole master by its ceiling, and
  true peaks run over that, by a dB or two on this track. So the ceiling goes
  under the true-peak limit by as much as they do and no more: a lower one only
  asks for more boost. The delivery trims what's left at the rate it delivers at
  (REQ-MST-01, REQ-MST-05).
- **A limiter working hard magnifies tiny differences.** The same parts
  nulled at -130 dBFS through the streaming master and -60 through the club
  master, so the null test takes its renders before the limiter
  (REQ-AUD-05).
- **A SuperCollider take is mastered too.** mph's own limiter brings it to
  the club master's loudness (REQ-MST-08), so a user without Renoise hears
  the track as it is meant to be heard; its range comes out flatter than
  the Renoise master's (2.6 LU against 5.0). Holding true peaks where they are,
  rather than turning the whole file down for them, gave it 1 LU of that back
  (3.6, 2026-12-23).
- **Warmth is in the parts before it is in the master.** Dean loves the free
  remix, and heard Acid clave's second version, a good beat with a 303 over it, as
  "cold, one dimensional and empty". Measured side by side, the remix fell 15 dB between
  its hits where that fell 23, in every octave, and its mids were 5 dB wider: a bass
  under the kick, strings that hold and a ride on top
  (docs/research/warmth-and-depth.md). The report's `shape` line now says when one
  of those is missing (REQ-MST-11).

## Rendering on a Mac

- **App Nap slows a hidden Renoise.** Started in the background with nobody
  at the Mac, a full-length render of the free remix took about 70 minutes
  instead of about 2, so mph starts its Renoise with App Nap off
  (REQ-REN-03).
- **A closed MacBook lid sleeps the Mac, whatever `caffeinate` says.** Only
  closed-display mode, on the charger with an external display, keeps it
  awake. A whole-track take crept along in the Mac's brief wakes for 2.5
  hours, and one part rendered in the minute the Mac woke came out wrong.
  Leave the lid open, on the charger ([reference-mac.md](reference-mac.md),
  the `mac-work` skill).
- **mph keeps only the newest render of a take.** A Bells take Dean liked
  was pruned within the hour, so a take that plays by chance keeps its file
  (REQ-RET-08), and `mph bench export` or the page's "Save a copy" copies
  any take out to keep (REQ-FBK-09). Set `retention.keep_work = true` to
  keep a render's work files when a check needs looking into (REQ-RET-03).

## A fresh clone

- **A clone renders a finished track out of the box.** With uv and
  SuperCollider, and no config, samples or Renoise, `mph bench render
  BM-LTFS-05` renders the free remix in SuperCollider, mastered by mph's
  limiter: about 3 minutes on Dean's Mac, Python's packages included
  (REQ-PRJ-07). Renoise is optional, as it needs a licence; other free
  engines are issue #92.
- **Test the README as a stranger would.** Run its commands as written, from
  a clone in a folder of its own with `HOME` set to an empty one, so nothing
  of Dean's (config, data folder, uv's cache) helps it along. Testing it
  that way, on Dean's Mac and in a cloud copy, found two things the unit
  tests hadn't: the listening page answered a HEAD request with 501, and
  mph's limiter, Surge XT's patches and the SuperCollider mix weren't part
  of a take's `inputs`, so a change to them alone wouldn't have rendered a
  take again (REQ-BEN-14, now checked by a test that walks every module a
  render runs).
- **The sounds are clear, not the song.** Every sound is synthesised, so
  its renders are `licence:clear`, but Love Train belongs to its writers
  and publisher: posting a remix of it needs their permission, or a service
  that licenses covers and remixes.
