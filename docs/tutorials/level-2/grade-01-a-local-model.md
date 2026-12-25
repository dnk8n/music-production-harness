# Level 2, grade 1: A local model on your Mac

Install a local language model through mph, check that mph sees it, and
choose which model mph uses. It runs on the Mac's own chips, with no
account, no key and no network once it's downloaded.

**You need:** level 1's [grade 1](../level-1/grade-01-first-track.md), and
a few GB of disk for the model.

## 1. Install Ollama and its default model

```sh
uv run mph install ollama
uv run mph install ollama --yes
```

The first prints the plan, the second runs it: Ollama, the program that
runs local models, through Homebrew, then the default model, `gemma3:4b`,
which fits in a 16 GB Mac.

More: [spec/components/doctor.md](../../../spec/components/doctor.md#req-doc-06-modular-consent-based-installers),
and why a small local model, in
[ADR-0006](../../../spec/decisions/ADR-0006-gated-spec-changes.md).

## 2. Check it

```sh
uv run mph doctor --stage ai
uv run mph doctor --stage ai --json
```

`--stage` limits the doctor to one stage of the pipeline; `ai` covers the
local model, the GitHub CLI and the keys a reviewer would use. `--json`
gives the same findings to a script, or to an agent.

## 3. Choose the model

The `[llm]` table in your config names the local model, and the order in
which mph tries reviewers once the advisory reviewer is built (step 4):

```toml
[llm]
providers = ["ollama"]      # only the local model; the default tries Gemini first
ollama_model = "gemma3:4b"
```

With `providers = ["ollama"]`, only the local model is ever asked. Pull
another model with Ollama itself (`ollama pull NAME`) and name it here.

More: the defaults, with their comments, in
[src/mph/default_config.toml](../../../src/mph/default_config.toml).

## 4. Know what a local model may do here

At level 2 a model may:
- analyse, choose, rank and fit: which part fits a style, which sound fits
  a role, which knob to try next;
- write score text, as agents write scores today.

It may not generate notes or audio: new notes come from statistics,
evolutionary search, parts and forms, or score text an agent writes
([spec/vision.md](../../../spec/vision.md), REQ-BRF-04). And Booth never
calls a model at any level (REQ-APP-03).

**Coming** (issue #79): decision models, such as Jev, choosing what to try
next in Surge XT sound design. Much later: the advisory reviewer that reads
a rating, its report and its spec item and proposes a change, falling back
to the local model (REQ-FBK-04).

## You can now

- install and check a local model with mph's own tools
- keep every model call on your computer
- say what a model may and may not do at level 2

Next: [grade 2, let a local agent read mph](grade-02-local-agents-read-mph.md).
