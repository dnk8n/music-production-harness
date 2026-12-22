# Level 3, grade 6: Change mph with Claude

This is how mph itself is built: Dean and Claude agree what to change, the
change goes into the spec first, Claude implements it in a cloud copy of
the repo, anything that needs the Mac runs there over Remote Control, and
Dean merges. Level 1's [grade 10](../level-1/grade-10-change-mph.md) has
the same steps by hand; this grade is what changes when agents do them.

**You need:** level 1's [grade 10](../level-1/grade-10-change-mph.md),
Claude Code with access to your fork on GitHub, and for step 4 a Mac with
Claude Code that a project thread can reach.

## 1. Agree on the change before any code

Talk the change through until you and Claude understand it the same way.
The outcome is a spec change, not code: a requirement with its Why and how
it's checked, or a new decision record. Claude proposes it; the spec gate
checks it, and you approve it.

More: the loop in
[agent-workflow.md](../../../spec/process/agent-workflow.md#loop).

## 2. Let the work run in a cloud copy

In a project thread, each piece of work runs in its own cloud copy of the
repo, on its own branch cut from the latest `main`, so several can run at
once without tying up your Mac (REQ-PRC-06). Claude follows the
[`cloud-checks` skill](../../../.claude/skills/cloud-checks/SKILL.md)
there: it installs SuperCollider and the other tools on Linux, renders
SuperCollider takes for real, and runs every check Linux can:

```sh
scripts/cloud-check --setup
```

## 3. Track it on GitHub

Claude opens an issue or works from one, with one `type:` label, one
`area:` label and a `step:` where it belongs (REQ-PRC-03), and opens a
pull request that follows the template: the spec ids it implements, the
ids of your ratings it answers, and how to judge it without reading code.
One branch per pull request, never stacked. **You merge**, once CI has
passed on a branch up to date with `main` (REQ-PRC-05). With nothing else
said, Claude takes the next item in [docs/roadmap.md](../../roadmap.md).

## 4. Run on your Mac what needs your Mac

Renoise, Demucs, the Keychain and your samples are only on your Mac. After
the pull request is pushed, Claude starts a Claude Code session there over
Remote Control and follows the [`mac-work` skill](../../../.claude/skills/mac-work/SKILL.md):

```sh
scripts/mac-check origin/BRANCH
scripts/renoise-check origin/BRANCH
scripts/kit-diff origin/BRANCH
```

Each makes its own temporary worktree, so your checkout isn't touched.
What you need to know:
- Claude changes your checkout (its branch, a pull, `mph renoise install`)
  only with your go-ahead, typed in the thread and naming the action.
- mph's data folder is Claude's to manage with judgement, but it keeps the
  catalogue, every finished render and the cached stems, and never runs
  `mph prune --yes` there.
- Before a long render it checks the disk, the charger and the lid, and
  asks you to keep the Mac awake.

A change to the Renoise bridge also follows the
[`renoise-bridge` skill](../../../.claude/skills/renoise-bridge/SKILL.md).

## 5. Keep what was learned in the repo

Everything Claude and you learn goes in the repo, not in a chat or an
agent's memory: rules and facts in the spec with their Why, ways of
working as skills, steps as scripts, context in `docs/`, what you thought
of a project in its README (REQ-PRC-07). A project's memory keeps only an
index, and each task reads just the issue, pull request and files it
needs. The bar: an agent with no memory and only the repo could carry on.

## You can now

- turn a conversation into a spec change, then a pull request you can
  judge without reading code
- have the work run in cloud copies, and the Mac's part over Remote
  Control, safely
- keep everything learned where the next person, or agent, will find it

This is the last grade of level 3, and of the tutorials. The
[spec](../../../spec/README.md) is where everything here is written in
full.
