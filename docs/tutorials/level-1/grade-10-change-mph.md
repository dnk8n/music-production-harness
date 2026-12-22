# Level 1, grade 10: Change mph itself

mph is built spec first: `spec/` is the product, and the code under `src/`
can be made again from it ([ADR-0001](../../../spec/decisions/ADR-0001-spec-is-source-of-truth.md)).
A change starts as a requirement with its reason and how it's checked,
then code and tests that cite it, then checks that run the same on your
computer and in CI. This grade walks through one change by hand.
[Level 3, grade 6](../level-3/grade-06-change-mph.md) is the same work
with Claude, as Dean does it.

**You need:** [grade 3](grade-03-the-examples.md), git, and a GitHub
account to open a pull request.

## 1. Set up the checkout

```sh
uv sync && uv run pre-commit install
```

Once per checkout. From then on every commit runs the formatter, the
linter, strict type checks and the spec gate, and every push runs the
tests too. CI runs the same hooks, from the same file
([.pre-commit-config.yaml](../../../.pre-commit-config.yaml), REQ-ENG-07).

## 2. Read the rules and the map

- [CLAUDE.md](../../../CLAUDE.md): the short rules for anyone changing
  mph, people and agents alike.
- [spec/README.md](../../../spec/README.md): how a requirement is written,
  the three gates a spec change passes, and what `draft`, `accepted` and
  `built` mean.
- [spec/architecture.md](../../../spec/architecture.md): the stages, which
  component does what, and which spec file each one has.
- [spec/process/engineering.md](../../../spec/process/engineering.md): the
  standards the code meets, from the toolchain to "only text in git".

## 3. Write the spec change first

Find the component's spec file and add or change a requirement:

```markdown
### REQ-XXX-00: Short title
The system shall ...
- **Why:** the reason, so a later reader can judge whether it still holds.
- **Verify:** test | measure | listen | inspect
```

```sh
uv run mph spec check
```

The gate checks that every id is defined once, every item has a Why and a
Verify, every id named anywhere in the repo exists, and every `test`
requirement in a `built` file has a test that links it. Ids are never
reused; a made-up id in a doc or test ends in `-00`. `--strict` also fails
on untested requirements in files not yet built: the to-do list for what
comes next.

More: REQ-PRC-01 and REQ-PRC-02 in
[agent-workflow.md](../../../spec/process/agent-workflow.md#req-prc-01-spec-gate-in-ci),
and [ADR-0006](../../../spec/decisions/ADR-0006-gated-spec-changes.md).

## 4. Write the code and its tests

- Each module's docstring names its spec file, and each test links the
  requirement it covers: `@pytest.mark.req("REQ-XXX-00")`.
- Side effects go through seams: processes only through `mph.proc.Runner`,
  and unit tests use the fakes in [tests/fakes.py](../../../tests/fakes.py),
  never real apps, the Keychain or the network (REQ-ENG-03).
- Tests that need real tools are marked `tools` (SuperCollider, LuaJIT) or
  `macos`; Booth's browser tests are marked `browser`.

## 5. Run the checks

```sh
uv run pre-commit run --all-files     # format, lint, types, the spec gate
uv run pytest --cov=mph               # the tests, with coverage
uv run pytest -m browser              # Booth's pages in a real browser
```

| Where | Script | Runs |
|---|---|---|
| Linux | `scripts/cloud-check` (`--setup` installs the tools first) | every hook and every test but the macOS ones, real SuperCollider included |
| a Mac | `scripts/mac-check origin/BRANCH` | the doctor, every hook and every test, real tools included; any skip fails it |
| a Mac with Renoise | `scripts/renoise-check origin/BRANCH` | the Renoise bridge in real Renoise (close yours first) |
| a Mac with your samples | `scripts/kit-diff origin/BRANCH` | which takes would pick other sounds, and which sounds would change role, tempo, key or form |

Run the Mac checks before merging anything that touches renders, the
Renoise bridge or the Keychain, and `kit-diff` before changing how sounds
are named, searched or chosen: changed picks void ratings.

More: the [`cloud-checks`](../../../.claude/skills/cloud-checks/SKILL.md)
and [`mac-work`](../../../.claude/skills/mac-work/SKILL.md) skills, and
REQ-ENG-08 in
[engineering.md](../../../spec/process/engineering.md#req-eng-08-full-check-on-the-mac-on-demand).

## 6. Open a pull request

- One branch per pull request, cut from the latest `main`; don't stack
  them. Update the branch with `main` and let CI pass again before it
  merges (REQ-PRC-05).
- Fill in [the template](../../../.github/pull_request_template.md): what
  and why, the spec ids it implements, and how to judge it without reading
  code.
- Work is tracked in GitHub issues with one `type:` label, one `area:`
  label and a `step:` where it belongs, from
  [.github/labels.yml](../../../.github/labels.yml).
- Commit only text, plus small images in `docs/images/`: no audio, Renoise
  songs, secrets, local config or catalogue (REQ-ENG-10).

## 7. Leave what you learned in the repo

Rules and facts go in the spec with their Why, ways of working in the
skills, steps that can run in scripts, and context in `docs/`: the
history, the roadmap, the preferences, and these tutorials. The bar is
that someone with only the repo could carry on (REQ-PRC-07). If your
change alters what a user does, change the tutorial step that shows it: a
test checks that every link and every `mph` command in the docs still
works (REQ-ENG-11).

## You can now

- change mph spec first, with tests that trace to the spec
- run every check that applies, on Linux and on a Mac
- open a pull request that Dean can judge without reading code

This is the last grade of level 1. Next: [level 2, local models](../level-2/README.md),
or [level 3, with Claude](../level-3/README.md).
