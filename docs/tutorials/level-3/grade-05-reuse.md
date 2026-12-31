# Level 3, grade 5: Turn what Claude learns into reuse

Claude is for what mph doesn't know yet. Each time it works something out
(a pattern that fits a genre, a sound for a role, the answer to one of
your notes), that should become something mph knows, so the next time
costs no model at all. This grade makes that happen on purpose.

**You need:** [grade 3](grade-03-the-feedback-loop.md), and level 1's
[grade 7](../level-1/grade-07-briefs-and-parts.md).

## 1. Know the rule

What an agent makes a second time becomes reuse, in the same pull request:
a part, a rule in the spec, a knob, or a level-1 method, a piece of mph's
own code (REQ-PRC-08). About three quarters of the agents' tokens once
went on reading long conversations again while they did music work by
hand (issue #79). A choice turned into data or code costs tokens once.

So when you ask Claude for something you'll want again, ask for the reuse
too: "make that bass a part", "write that rule into the spec".

More: [ADR-0017](../../../spec/decisions/ADR-0017-projects-assembled-from-briefs.md).

## 2. Turn passed takes into parts

The takes you passed are music mph already knows. On the Mac where your
ratings are:

```sh
uv run mph parts backfill
```

writes each passed take's patterns, sounds, mix and form into the repo's
[parts/](../../../parts/README.md) (or `--own` for your own folder,
level 1, [grade 7](../level-1/grade-07-briefs-and-parts.md#9-make-parts-from-your-passed-takes)),
and Claude takes them to the repo in a pull request, like any change
(REQ-PRT-03).

## 3. Give Claude a level-3 brief

Take a genre that mph has no parts for, such as amapiano:

```sh
uv run mph brief new log-drums --level 3 --style amapiano=1
uv run mph brief check log-drums
```

At level 3, each gap ends "at level 3 Claude makes it, as a part". Ask
Claude to fill the brief's gaps: it writes a form first, and then the check
lists each role in it that nothing can play. It makes each missing part as a
part file, in the repo's `parts/` or your own parts folder, with its styles,
tags and why, renders it to check it, and leaves the project's scores to `mph
assemble`. A part Claude made has no
stars until you rate a take that plays it, and then it competes with
Dean's parts on its stars.

More: REQ-ASM-06 in
[briefs.md](../../../spec/components/briefs.md#req-asm-06-what-an-agent-does-for-a-brief).

## 4. Check that it worked

The test of reuse is the next brief. Write a second brief in the same
style at level 1, and check it:

```sh
uv run mph brief new log-drums-2 --level 1 --style amapiano=1
uv run mph brief check log-drums-2
uv run mph assemble log-drums-2
```

Every gap Claude filled for the first brief is gone from the second's
list, and mph makes the track with no model. `uv run mph brief log` lists
each run, with the gaps it had.

**Coming** (issue #79): the steps an agent takes in the same log, each with
its model and tokens (REQ-BRF-05), and gap reports written as GitHub
issues, so a gap becomes work any agent can pick up.

## You can now

- ask for reuse, not just results
- turn your passed takes into parts
- have Claude fill a brief's gaps as parts, and see a later brief need no
  model

Next: [grade 6, change mph with Claude](grade-06-change-mph.md).
