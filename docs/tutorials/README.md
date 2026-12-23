# Tutorials

Step-by-step tutorials for everything mph does, in three suites: one for
each level. A level says how much AI is in the loop, as a brief's level
does ([glossary](../../spec/glossary.md), REQ-BRF-04):

| Level | Who is in the loop | Suite |
|---|---|---|
| 1 | You and mph, with no AI model at all | [Level 1: you and mph](level-1/README.md), 10 grades, from a first track to changing mph |
| 2 | Level 1, plus AI models that run on your own computer: nothing leaves it | [Level 2: local models](level-2/README.md), 3 grades, mostly still being built (issue #79) |
| 3 | Level 1, plus Claude | [Level 3: with Claude](level-3/README.md), 6 grades, from one prompt to changing mph with agents |

Each suite is split into grades, and each grade into numbered steps. A
grade is one sitting with one outcome, and builds on the grades before it.
Each step says what you need to know to do it, gives the commands, says
what you should see, and links to where the repo says more. The links are
the depth: the tutorials don't repeat the spec, the skills or
[getting-started.md](../getting-started.md), they walk you through them.

Everyone starts at [level 1, grade 1](level-1/grade-01-first-track.md).
Levels 2 and 3 build on level 1's first grades, and each of their grades
says at its top which ones.

## How the steps are written

- Commands run in your clone of the repo (`cd music-production-harness`),
  on a Mac. mph's code checks, and every SuperCollider render, also run on
  Linux ([the `cloud-checks` skill](../../.claude/skills/cloud-checks/SKILL.md)).
- Every command is `uv run mph ...`, and `--help` on any of them lists its
  options. They exit 0 on success, 1 when a check fails and 2 for a usage
  or config error (REQ-CLI-03).
- The rest of the docs say "Dean", because it is Dean's repo. On your own
  Mac, read it as you: your ratings, your samples, your go-ahead
  ([docs/README.md](../README.md#if-youre-not-dean)).
- A step that needs something optional (Renoise, your samples, Freesound
  keys, Claude Code) says so at the top of its grade.
- **Coming** marks what the spec describes but isn't built yet, with the
  issue that builds it. [docs/roadmap.md](../roadmap.md) has the order.

## Every grade

| Level | Grade | You'll be able to |
|---|---|---|
| 1 | [1. Your first track](level-1/grade-01-first-track.md) | install mph, render a track and deliver it as a finished file |
| 1 | [2. Listen, compare and rate](level-1/grade-02-listen-and-rate.md) | judge takes by ear in Booth, rate them and save copies |
| 1 | [3. Tour the example projects](level-1/grade-03-the-examples.md) | render any benchmark or take, read its report, and choose which examples are on |
| 1 | [4. Bring your own sounds](level-1/grade-04-your-sounds.md) | catalogue your samples, search them, and fill gaps with free sounds |
| 1 | [5. Write your own groove](level-1/grade-05-your-first-score.md) | write a score, add takes, play it like a person and pin sounds |
| 1 | [6. Arrange, mix and master a track](level-1/grade-06-a-whole-track.md) | change a whole track's sections, mix, ducking and master, a block at a time, and release it |
| 1 | [7. Briefs and parts](level-1/grade-07-briefs-and-parts.md) | write a brief, have mph make a track from it, and make parts of your own |
| 1 | [8. Renoise and Surge XT](level-1/grade-08-renoise.md) | render Renoise takes, open them in Renoise and play Surge XT voices |
| 1 | [9. Stems, fitted synths and disk](level-1/grade-09-stems-and-fitting.md) | separate songs into stems, fit a synth to a recording and manage disk |
| 1 | [10. Change mph itself](level-1/grade-10-change-mph.md) | change the spec and the code, run every check and open a pull request |
| 2 | [1. A local model on your Mac](level-2/grade-01-a-local-model.md) | install a local model through mph and check it |
| 2 | [2. Let a local agent read mph](level-2/grade-02-local-agents-read-mph.md) | give an agent on your computer mph's read-only tools |
| 2 | [3. Level-2 briefs](level-2/grade-03-level-2-briefs.md) | write a brief a local agent may fill, and see what it would make |
| 3 | [1. One prompt to a track of your own](level-3/grade-01-one-prompt.md) | have Claude install mph and make a track in a genre you name |
| 3 | [2. Ask Claude about your library and takes](level-3/grade-02-ask-claude.md) | connect Claude to mph's read-only tools and ask it anything mph knows |
| 3 | [3. Rate, and let Claude answer](level-3/grade-03-the-feedback-loop.md) | turn your ratings and ideas into Claude's work, and pick sounds with it |
| 3 | [4. Remix a song with Claude](level-3/grade-04-remix.md) | make a remix from your own copy of a song, the way Dean's were made |
| 3 | [5. Turn what Claude learns into reuse](level-3/grade-05-reuse.md) | make sure a choice Claude makes once is never paid for twice |
| 3 | [6. Change mph with Claude](level-3/grade-06-change-mph.md) | work on mph the way Dean does: spec first, cloud copies, checks on the Mac |

## Keeping them true

A test reads every Markdown file in the repo, these included: each relative
link must lead to a file that exists, each link to a heading must name one,
and each `mph` command in a shell block must parse with mph's own parser
(REQ-ENG-11). A pull request that changes what a user does updates the step
that shows it ([CLAUDE.md](../../CLAUDE.md), rule 15).
