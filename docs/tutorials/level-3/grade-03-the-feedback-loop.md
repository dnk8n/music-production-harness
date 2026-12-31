# Level 3, grade 3: Rate, and let Claude answer

Your ratings and ideas are Claude's work queue. You listen and rate in
Booth; Claude reads what you asked for, changes the score or the sounds,
renders, and hands the take back for your ear. This grade runs that loop,
and has Claude pick sounds from your library with you.

**You need:** [grade 2](grade-02-ask-claude.md), and level 1's
[grade 2](../level-1/grade-02-listen-and-rate.md).

## 1. Rate so Claude can act

A rating Claude can act on says what to change, not only how good it is:
**Unresolved**, a few stars, and notes such as "the clap is too roomy;
0:42 the bass masks the kick" (**+ time** adds the moment). A resolved
take is finished: Claude leaves it alone.

## 2. Ask Claude to work through your feedback

> Work through my unresolved takes

Claude reads the `feedback` tool: every unresolved take with its stars and
notes, and every open idea. For each, it changes what shapes the take (its
score, the code that renders it, or its sounds), renders it, and sends you
a link to the take in Booth (`/benchmarks/ID?take=NAME`) to hear again.
The take keeps your rating and notes, and shows as rendered again since you
rated it, until you rate it again, whether Claude changed its score, its
sounds or the code. A pull request for the change lists the ids of the
ratings it answers ([CLAUDE.md](../../../CLAUDE.md), rule 2).

More: REQ-QRY-12 in
[query-channel.md](../../../spec/components/query-channel.md#req-qry-12-work-for-agents),
and what resolved and unresolved mean, REQ-FBK-06 in
[feedback.md](../../../spec/components/feedback.md#req-fbk-06-resolved-and-unresolved).

## 3. Turn an idea into a benchmark

Add an idea in Booth, where it would go
([level 1, grade 2](../level-1/grade-02-listen-and-rate.md#7-add-an-idea)): a
project, benchmark or take you'd like, in your own words. Ask Claude to build
it. It writes the idea as a spec item, with what to hear, a Why and how it's
checked, and a score with the idea's id; mph then shows the idea as built
(REQ-FBK-08), and Booth's **Ideas** links it to what it became.

## 4. Pick sounds with Claude

> Pick a warmer kick and a roomier clap for BM-DRUM-02, from my library

Claude follows the [`pick-sounds` skill](../../../.claude/skills/pick-sounds/SKILL.md):
it searches your catalogue through the tools, trusts what was measured
over what a file is called, checks each candidate's length and whether a
hat hisses or whistles, and pins its picks in a take of their own, each
with a why from what it heard or measured:

```toml
[variants.fresh-take.voices.kick.sound]
hash = "<the kick's 64-character hash>"
why = "A rounded deeper-house kick with a soft click: a warmer thump than a techno punch."
```

You hear the new take beside the old in Booth, and keep it with a pass.

More: REQ-BEN-16 in
[benchmarks.md](../../../spec/components/benchmarks.md#req-ben-16-fresh-takes-sounds-an-agent-picked).

## 5. Protect what you passed

A take you passed keeps the sounds you heard, even after a change to how
sounds are named, searched or chosen (REQ-BEN-15). Before such a change
merges, `scripts/kit-diff` on your Mac lists every take that would pick
other sounds, so the pull request can say whose ratings it voids.

**Coming:** knobs. Most notes ask for more or less of something ("a bit
more swing"). A part will declare the knobs worth turning, Booth will
render a take with one turned, with no agent at all, and a value you keep
goes into the brief (REQ-PRT-04, REQ-UX-17, issue #79).

## You can now

- rate takes in a way Claude can act on
- have Claude work through your unresolved takes and ideas
- pick and pin sounds from your library with Claude, safely

Next: [grade 4, remix a song with Claude](grade-04-remix.md).
