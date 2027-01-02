# Music Production Harness

A spec-driven music production system whose renders repeat by default. You
describe the music and the system in `spec/`. The code synthesises parts in
SuperCollider, or in Renoise if you have it, measures every render, and
delivers a mastered 48 kHz / 24-bit AIFF. There are no neural music
generators: every sound traces back to a synth patch, a sample or a pattern.

## Render a track (macOS)

With [Homebrew](https://brew.sh) installed:

```sh
brew install uv ffmpeg
brew install --cask supercollider
git clone https://github.com/dnk8n/music-production-harness.git
cd music-production-harness
uv run mph deliver BM-LTFS-05
```

Your Documents folder now holds `BM-LTFS-05 Remix 1 for everyone, the whole
track (in SuperCollider)`: an 8-minute Detroit techno remix of Love Train as
a 48 kHz / 24-bit AIFF, every sound synthesised, mastered for the club, checked,
and tagged for a DJ's player, with the SuperCollider code that renders it, its
project and a README. It takes a few minutes; `--stems` adds each voice on its own,
which takes longer. The sounds are free to share; the song belongs to its writers
and publisher, so ask them before you post it.

While you work on a track, `uv run mph bench render BM-LTFS-05` renders it and saves
no copy. To listen, rate takes and save copies in your browser:

```sh
uv run mph bench serve
```

## Or ask your agent

With an AI agent that works in a terminal, such as Claude Code, one prompt
does it all, from installing to a track of your own, skipping the examples:

> Install https://github.com/dnk8n/music-production-harness and use default
> settings to create a forest psytrance track

Use your fork's URL if you have one. The agent follows
[.claude/skills/new-track/SKILL.md](.claude/skills/new-track/SKILL.md)
([AGENTS.md](AGENTS.md) points other agents there): it researches the genre,
writes the track as a project of yours from what mph has learned about
syncopation, mixing and mastering, renders it until every check passes,
and saves it in Documents.

## Next

- [docs/getting-started.md](docs/getting-started.md): the whole guide.
  Install and connect the rest (Renoise, your samples, Freesound, Claude),
  render the other example projects, and start projects of your own.
- [docs/tutorials/](docs/tutorials/README.md): step-by-step tutorials,
  one suite per level (you and mph; local models; Claude), in grades from a
  first track to changing mph.
- [spec/README.md](spec/README.md): the spec is the product, and the code is
  regenerable from it.
- [docs/README.md](docs/README.md): a map of the rest, from the roadmap to
  what this project has learned.

## Development

```sh
uv sync && uv run pre-commit install   # once per checkout
uv run pre-commit run --all-files      # format, lint, types, spec gate
uv run pytest --cov=mph                # also runs before each push
scripts/cloud-check                    # on Linux: every hook and test but the macOS ones
scripts/mac-check [origin/main]        # on the Mac: doctor + every test, real tools
scripts/renoise-check [origin/main]    # on the Mac: the bridge in the real Renoise
```

Only text goes in git, plus small images for the docs (REQ-ENG-10): sounds,
renders and Renoise songs stay in mph's data folder. Agents follow
[CLAUDE.md](CLAUDE.md) and the skills in [.claude/skills/](.claude/skills/).
Work is tracked in GitHub issues with `type:`, `area:` and `step:` labels
([spec/process/agent-workflow.md](spec/process/agent-workflow.md)), and its
order is in [docs/roadmap.md](docs/roadmap.md).
