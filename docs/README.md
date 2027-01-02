# Docs

What the spec doesn't say: how to get going, the Mac it all runs on, how the
project got here, what comes next, and the research behind it. The spec in
[spec/](../spec/README.md) is still the source of truth for how mph behaves;
where a page here and the spec differ, the spec wins.

| Page | For |
|---|---|
| [getting-started.md](getting-started.md) | a fresh clone to a rendered track, then Renoise, your samples, the other example projects and projects of your own |
| [tutorials/](tutorials/README.md) | step by step through everything mph does: one suite per level (1: you and mph, 2: local models, 3: with Claude), each in grades from a first track to changing mph |
| [lessons-free-remix.md](lessons-free-remix.md) | what the free remix of Love Train taught: working on a track with Dean, building sounds in Surge XT, feel, mixing, mastering and rendering on a Mac |
| [reference-mac.md](reference-mac.md) | Dean's Mac, tools and sample library, and how long renders take |
| [history.md](history.md) | what was built, in what order, and what Dean decided along the way |
| [roadmap.md](roadmap.md) | the order of the next work, and why |
| [preferences.md](preferences.md) | Dean's standing choices, and where each one is written down |
| [research/love-train-remix-practice.md](research/love-train-remix-practice.md) | how remixes are made, and a plan for six Love Train remixes |
| [research/club-mastering.md](research/club-mastering.md) | how to master for a competent DJ playing out on a CDJ-2000 and a Xone:92, and for streaming, each claim checked against its sources |
| [research/warmth-and-depth.md](research/warmth-and-depth.md) | how producers make club tracks warm, full and human, what ours lacked against two records Dean loves, and what mph does about it |
| [research/forms-and-lines.md](research/forms-and-lines.md) | how twelve club styles lay out a track and what their basses and chords do, from bar-by-bar studies of records, and the forms, mixes and lines mph made from it |
| [research/rain-and-backgrounds.md](research/rain-and-backgrounds.md) | what rain is made of and how mph's measures beside a recording, when a background can just be heard, and the line it grows on |
| [research/syncopation-by-instrument.md](research/syncopation-by-instrument.md) | how to syncopate each class of instrument, from groove studies, dance-music theory and practice |
| [research/jungle-and-oldskool-tech-house.md](research/jungle-and-oldskool-tech-house.md) | how jungle producers chop, pitch, reverse, roll and echo a break, and what set oldskool tech house's drums apart (#49) |
| [research/rave-production.md](research/rave-production.md) | how rave records were made, 1988 to 1994: the sub, the break as an instrument, stabs, hoovers, voices and form, with 43 sources, and what mph does with each (#49) |
| [research/pre-daw-learning-platform.md](research/pre-daw-learning-platform.md) | Booth's north star, for later: how mph could become a pre-DAW that takes a person from zero to their own DAW, built from what it already has |
| [research/agent-output-tools.md](research/agent-output-tools.md) | rtk and the tools like it, which shorten what commands print before an agent reads it: what rtk runs and sends, a trial on this repo's commands, and how it is set up here |
| [images/](images/) | the screenshots these pages show |

## Where everything is

| Folder | Holds |
|---|---|
| [spec/](../spec/README.md) | what mph does and why: components, decisions (ADRs), process, tracks |
| [examples/projects/](../examples/projects/) | Dean's projects: scores, `project.toml`, and a README of what Dean thought |
| [parts/](../parts/README.md) | Dean's parts: patterns, sounds, mixes and forms that briefs are assembled from |
| [examples/config/](../examples/config/) | Dean's config, as an example |
| [config/example.toml](../config/example.toml) | a config to start yours from |
| [src/mph/](../src/mph/) | the code |
| [tests/](../tests/) | the tests, each linked to its requirement |
| [scripts/](../scripts/) | checks that run whole: `mac-check`, `renoise-check`, `kit-diff`, `cloud-check`; and small tools, such as `freesound_previews.py`, which gets a track's free recordings where there are no keys, and `heard.py`, which measures how well a background is heard |
| [.claude/skills/](../.claude/skills/) | how agents do recurring work: `cloud-checks`, `mac-work`, `renoise-bridge`, `pick-sounds`, `remix`, and `new-track` (a track of someone's own, from one prompt; [AGENTS.md](../AGENTS.md) points other agents to it) |
| [CLAUDE.md](../CLAUDE.md) | the short rules every agent follows |

Nothing binary is kept in git except the images here (REQ-ENG-10). Sounds,
renders, Renoise songs and the catalogue live in mph's data folder on the
Mac, and can be made again from the sources and the scores; ratings and
ideas live in the catalogue, so back it up.

## If you're not Dean

The repo is Dean's, so the docs and skills say "Dean" for the person whose
ear decides and whose Mac runs mph. On your own Mac that is you: your
ratings, your samples, your go-ahead. Dean's projects stay as examples you
can learn from, render with your own sounds, copy, or turn off.
