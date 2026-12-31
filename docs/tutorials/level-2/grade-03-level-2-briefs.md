# Level 2, grade 3: Level-2 briefs

A brief at level 2 lets a local agent make what mph's parts can't supply,
with a model on your computer and nothing sent away. Today you can write
one and see exactly what it would ask of the agent; the agent loop itself
is being built in issue #79.

**You need:** level 1's [grade 7](../level-1/grade-07-briefs-and-parts.md),
and this level's [grade 1](grade-01-a-local-model.md).

## 1. Write a level-2 brief

```sh
uv run mph brief new local-blend --level 2 --style amapiano=0.6 --style afro-house=0.4
```

The brief is the same as at level 1 but for its `level`. Everything else
about it, the fields, the defaults, the parts it's assembled from, is the
same. mph has all it needs for afro house, and no parts for amapiano yet
([parts/README.md](../../../parts/README.md) lists the styles it knows).

## 2. Check what the agent would have to make

```sh
uv run mph brief check local-blend
```

Each gap now ends "at level 2 a local agent loop may make it", where a
level-1 brief's says what plays instead. The gaps are the agent's whole
job: what mph already knows comes from the parts, at every level. Until the
loop is built, `uv run mph assemble local-blend` makes what it would at
level 1, stand-ins and all.

## 3. Know what the loop will do

When it's built, a local agent works from the gap report with mph's own
tools: `mph brief check`, `mph assemble`, `mph bench render` and
`report`, and the read-only tools of [grade 2](grade-02-local-agents-read-mph.md).
For each gap it:
1. makes the missing part as a part file, a pattern, sound, mix or form,
   as a person would write it;
2. renders it to check that it passes;
3. assembles the project again, so the new part is used.

It never edits the scores `mph assemble` writes, and a part it makes has
no stars until you rate a take that plays it. Each step goes in the run
log with the model that took it and the tokens it used (REQ-BRF-05).

More: REQ-ASM-05 and REQ-ASM-06 in
[briefs.md](../../../spec/components/briefs.md#req-asm-06-what-an-agent-does-for-a-brief).

## 4. Keep it local

The loop will call no model outside your computer: at level 2 mph
refuses an endpoint that isn't on it, so only 127.0.0.1, ::1 or a local
socket (REQ-BRF-04). The loop's parts and renders stay on your Mac like
everything else mph makes.

**Coming** in issue #79: parts from the remixes, the runner on
Dean's Mac, knobs in Booth, and gap
reports with Booth's brief form. The local agent loop, and decision models
such as Jev choosing what to try next, come later in #79, each with spec
items of its own ([briefs.md, "Later in #79"](../../../spec/components/briefs.md#later-in-79)).
[docs/roadmap.md](../../roadmap.md) keeps the order.

## You can now

- write a brief for a local agent, and see what it would have to make
- say what the loop will and won't touch, and how it stays on your
  computer

This is the last grade of level 2. Next: [level 3, with Claude](../level-3/README.md).
