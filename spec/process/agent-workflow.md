# Agent workflow

**Status:** accepted

How Dean, Claude and the gates work together. This adapts the architect's
"brain" idea (ADR-0006): the spec is the knowledge graph, and gates filter
what enters it.

## Loop

1. **Converse.** Dean and the lead agent discuss until they share an
   understanding. The outcome is a spec change, not code.
2. **Gate the spec change.** `mph spec check` (deterministic) runs, then the
   advisory AI review (duplication, contradiction, vagueness), then Dean
   approves the spec PR.
3. **Implement.** An implementation agent works in its own branch or worktree,
   with the spec IDs it implements in the PR description and in
   `@pytest.mark.req` markers.
4. **Review.** A review agent runs CI-equivalent checks (lint, types,
   complexity, security, tests, spec check), then reviews against the spec
   items. Dean reviews the PR and judges benchmarks by ear.
5. **Merge.** Squash-merge to `main`. The spec file status moves from
   `accepted` to `built`.

Optional scaffolding: Dean can drop `NOTES.md` files into folders with short
"how it should look" notes. Agents follow them, and delete them in the PR
that implements them.

### REQ-PRC-01: Spec gate in CI
CI runs `mph spec check` on every PR and fails on structural errors. One of
them is an ID named anywhere in the repo's text (the spec, code, tests,
docs, example projects, skills and scripts) that the spec doesn't define;
a made-up ID in an example or a test ends in `-00`. The demo library's
made-up benchmarks (REQ-APP-25) are in areas that start with `DEMO`
(`BM-DEMO-01`, `BM-DEMOT-05`), which need not exist either. The benchmarks
`mph assemble` makes in an example project are defined by the project's
brief (REQ-ASM-01), and need no entry in the spec. An item whose heading is
struck through is retired (spec/README.md): its ID stays defined, so nothing
can reuse it, and it needs a Why, saying why it was retired, but no Verify.
- **Why:** the spec is the product, so it gets the same regression guard as
  code. Docs and examples name IDs too (2026-11-21), and a reader who follows
  one must find it. The demo library needs many made-up benchmarks, which
  its tests and pictures name, and `-00` can mark only one per area. A brief
  already says what its project is for, and REQ-ASM-08 what its block must
  pass, so an entry in the spec would repeat them and need an agent to write
  it for each project, which briefs are there to avoid (#79). The first item
  retired, REQ-FBK-03 (2026-12-25), showed that the gate read a struck-through
  heading as no item at all, so its ID could have been used again.
- **Verify:** test

### REQ-PRC-02: Traceability
Every requirement with `Verify: test` is linked by at least one test
marker. In a spec file whose status is `built`, an unlinked item is an
error. Elsewhere it's a warning (an error with `--strict`), which doubles as
the to-do list for upcoming steps. A retired item needs no test, and a test
that still links one is an error, since what it tested is gone.
- **Why:** proves each built requirement is actually tested.
- **Verify:** test

### REQ-PRC-03: Work is tracked in GitHub
Every outstanding task is a GitHub issue with one `type:` label, one
`area:` label, and one `step:` label where it belongs to a plan step.
PRs reference the issues and spec IDs they address.
- **Why:** context lives in GitHub, so any future agent can retrieve it on demand.
- **Verify:** inspect

### REQ-PRC-04: Labels are code
The label set lives in `.github/labels.yml` and is synced by a workflow
when it changes on `main`. A pull request that changes the label set or
that workflow gets a dry run, which says what the sync would change and
changes nothing.
- **Why:** labels stay consistent and reviewable, with no drift from
  clicking around in the UI. The dry run shows a broken label file, or a
  labeler update that changes how it is set up, before it merges: v7
  renamed the input that names the file, and reads the file through the
  API (2026-12-18).
- **Verify:** inspect

### REQ-PRC-05: PRs merge only when tested against the latest main
`main` is protected: changes arrive by pull request, the CI checks must
pass, and the branch must be up to date with `main` before it can merge.
Force pushes and deletion of `main` are blocked.
- **Why:** two PRs can each pass alone and still break `main` together
  (PRs #24 and #25 did). Requiring an up-to-date branch makes CI test the
  combination before it lands.
- **Verify:** inspect (repository ruleset on GitHub)

### REQ-PRC-06: Where work runs
Code changes are made and checked in cloud copies of the repo, each on its
own branch, so several pieces of work can run side by side without tying
up Dean's Mac. Anything that needs Renoise, demucs, SuperCollider with
Dean's plugins, the Keychain or the real sample folders runs on Dean's Mac
over Remote Control, from the local checkout, after the PR is pushed.
- **Why:** the cloud has no Mac apps or samples, and the Mac shouldn't be
  shared between parallel threads.
- **Verify:** inspect

### REQ-PRC-07: What we learn goes in the repo
What Dean and the agents learn while working goes into the repo, where
anyone who clones it finds it: rules, facts and measurements in the spec,
with their Why; ways of working (how to run things on the Mac, change the
Renoise bridge, make a remix, pick sounds, set up a cloud copy) as skills in
`.claude/skills/`; steps that can run as scripts; the short rules every
session needs in `CLAUDE.md`; Dean's projects, with what he thought of
them, in `examples/projects/` (spec/components/projects.md); and in `docs/`
the story so far, the reference Mac, the plan ahead, research notes, a
guide that takes a new user from a fresh Mac to a rendered demo, and
step-by-step tutorials for each level (REQ-ENG-11). An agent's
memory and the chat are working notes, not the record: anything in them a
new session would need is in the repo, so the memory could be deleted and
nothing would be lost but what is on Dean's Mac (his samples, catalogue,
ratings and renders) or can be made again. Memory keeps only an index of
where things are and what can't be public, and a session reads only what
its task needs: the issue or PR, and the spec, skills and docs they name.
A skill points to the spec items it rests on rather than copying them, and
a PR that learns something new updates the skill, spec or doc it belongs
to.
- **Why:** Dean's rule (2026-11-15): everything learned together must be
  reproducible and available to future users of the repo, who won't have
  this project's memory or chats. On 2026-11-21 he set the bar: a third
  party with a Mac like his can get to a similar state from the repo alone.
  The same day Dean had the project's memory cut to such an index, since
  the repo already held nearly all of it, and asked that each task pull in
  only the context it needs.
- **Verify:** inspect

### REQ-PRC-08: What an agent makes twice becomes reuse
A choice an agent makes a second time (a pattern, a sound, a mix move, a
form, the answer to one of Dean's notes) becomes a part
(spec/components/briefs.md), a rule in the spec, a knob or a level-1
method, in the same pull request. An agent working on a brief at level 2 or
3 makes what is missing as parts, not as edits to one project (REQ-ASM-06).
- **Why:** Dean, 2026-12-04: "We need to design a system where AI in the
  loop is minimal to non-existent." About three quarters of the agents'
  tokens went on reading long conversations again while they did music
  work by hand (#79). A choice turned into data or code costs tokens once,
  and every later brief that reuses it costs none. Dean, 2026-12-05, on
  level 3: "focus is on codifying new knowledge into reuse by 1 and 2."
- **Verify:** inspect

### REQ-PRC-09: Agents read short command output
Where rtk (github.com/rtk-ai/rtk) is installed, Claude Code hands each Bash
command to it before running it (`.claude/settings.json`,
`scripts/rtk_hook.py`), and rtk may rewrite the command so the agent reads
a short form of its output: a test run's failures with their assertions and
none of its passing tests, a one-line git status, a lint run grouped by
rule. The hook leaves alone what rtk saves nothing on or shows too little
of: reading and searching files (`cat`, `head`, `tail`, `grep`, `rg`),
diffs, history and listings (`git diff`, `git show`, `git log`, `diff`,
`ls`). Without rtk, or with `MPH_RTK=0`, it does nothing, and it never stops
a command; Claude Code's own permission rules judge the command rtk writes.
rtk is its Apache-2.0 edition, at a pinned release, which has none of the
parts that send text to other models. The project's settings turn its
telemetry off (`RTK_TELEMETRY_DISABLED=1`), whichever build is installed,
and its daily advice to run `rtk init -g` (`RTK_SUPPRESS_HOOK_WARNING=1`),
which would change Claude Code's settings for every project.
- **Why:** about three quarters of the agents' tokens pay for context read
  again on every call (#79), and a command's output stays in that context
  until it is compacted. On this repo's own commands (2026-12-25,
  docs/research/agent-output-tools.md), rtk cut a failing run of the whole
  Linux suite from 20,274 characters to 2,233 and kept every failure's line
  and assertion, where the 10,000-character excerpt Claude Code keeps of a
  failing command's output had none of them. It cut git status by 77% and a
  module's failing tests by 73%. It saved nothing on reading files, and on
  diffs, history and listings it dropped parts of the changes, most of each
  commit message and the dates without saying where to find them, so those
  stay as they are (#119).
- **Verify:** test

## Labels

| Group | Labels | Meaning |
|---|---|---|
| type | `type:spec`, `type:dev`, `type:qa`, `type:infra`, `type:feedback`, `type:bug`, `type:research` | What kind of work |
| area | `area:config`, `area:doctor`, `area:catalogue`, `area:synthesis`, `area:vocals`, `area:renoise`, `area:mastering`, `area:benchmarks`, `area:ai` | Which component |
| step | `step:1-skeleton`, `step:2-catalogue`, `step:3-benchmarks`, `step:4-renoise` | Plan step |
| priority | `p0`, `p1`, `p2` | Now, next, later |
| status | `needs:decision`, `needs:listening`, `blocked` | Waiting on Dean or something else |
| licence | `licence:clear` (reserved) | Only for tracks whose every ingredient is publishable |
