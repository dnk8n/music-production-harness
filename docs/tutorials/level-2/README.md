# Level 2: local models

Level 1, plus AI models that run on your own computer, in a loop on your
own computer: nothing leaves it. At level 2 a model may analyse, choose,
rank and fit, and write score text as agents do, but no neural model
generates notes or audio, and mph refuses a model endpoint that isn't on
the computer (REQ-BRF-04).

Most of level 2 is still being built, in issue #79. These grades cover
what works today and say what each next step will look like:

| Grade | You'll be able to | Works today |
|---|---|---|
| [1. A local model on your Mac](grade-01-a-local-model.md) | install a local model through mph, check it, and set which one mph uses | yes |
| [2. Let a local agent read mph](grade-02-local-agents-read-mph.md) | give an agent on your computer mph's read-only tools, and see what it would see | yes; Booth's API for the same tools is coming |
| [3. Level-2 briefs](grade-03-level-2-briefs.md) | write a brief a local agent may fill, and see what it would have to make | the brief and its check; the agent loop is coming |

**Before this:** level 1's [grades 1 to 3](../level-1/README.md), and
[grade 7](../level-1/grade-07-briefs-and-parts.md) for grade 3.

Why a level between mph alone and Claude: most of what agents did by hand
can be done by mph's own code, and what still needs a model can often be
done by a small one on the Mac, at no cost and with nothing sent away.
What a model makes at level 2 becomes a part, as at level 3, so the next
brief needs no model for it ([ADR-0017](../../../spec/decisions/ADR-0017-projects-assembled-from-briefs.md)).
