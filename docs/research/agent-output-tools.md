# Shorter command output for agents: rtk and the alternatives

Researched on 2026-12-25 (#119), for the agents that work on this repo, in
cloud copies and on Dean's Mac. Dean asked, before #49: "I would like to
explore the suitability of https://github.com/rtk-ai/rtk for our working
workflows? Can you explore this project. Is there anything better or similar?
Trial integrating it."

**The short answer.** rtk is worth a trial here, in a narrow form. It shortens
what shell commands print before an agent reads it, and on this repo's own
commands it did that well where it counts most: a failing run of the whole
Linux suite came back in a ninth of the characters, with every failure's line
and assertion, where the excerpt Claude Code keeps of the raw output had the
failing tests' names but none of their reasons. On test runs, lint, pre-commit
and `git status`, its output was 67% shorter. It saved nothing on reading or
searching files, and on diffs, history and listings it dropped parts of the
changes, most of each commit message and the dates, without saying where to
find them. So a hook hands rtk only the commands it shortens well
(REQ-PRC-09), and does nothing on a machine without rtk. Expect a few percent
off a test-heavy thread, not the "60-90%" on rtk's front page: that figure
counts command output alone, and most of what our threads pay for is reading
their own context again. Its paid tier, its proxy and its pipelines, which
send text to other models, are left out.

## What rtk is

rtk ("Rust Token Killer", RTK AI Labs) is one Rust program that runs a command
and prints a shorter form of its output [1]. A hook in the agent's settings
rewrites each Bash command before it runs, so `git status` runs as
`rtk git status` and `uv run pytest` as `uv run rtk pytest`. It knows about 100
commands; for the rest it changes nothing. Its latest release on 2026-12-25 was
1.4.0, from 2026-12-16. In December it had about 90,000 stars on GitHub, about
970 open issues and 800 open pull requests: very popular and moving fast.

It comes in two editions with the same name. `rtk` (Apache-2.0 plus BUSL-1.1)
adds an "engine" for pipelines, which can hand file reads to a cheaper model
or route traffic through its `rtk-proxy` daemon. `rtk-oss` (Apache-2.0 only)
is the hook and the filters alone. A company behind it sells RTK Pro, a
gateway for teams. Another, unrelated project is called `rtk` on crates.io,
so `cargo install rtk` installs the wrong thing.

## What it runs, hooks into and sends out

Read in its source before anything ran: the development branch at `bfdbcec`
(2026-12-25), which differs from release 1.4.0 in these files only in code for
Windows.

- **The hook.** `rtk hook claude` reads Claude Code's PreToolUse call and
  answers with the rewritten command. It says "allow" only when the user's
  own permission rules already allow the original command; otherwise it
  leaves the decision to Claude Code, whose rules (or auto mode) then judge
  the command rtk wrote. It took about 30 ms a call here. `rtk init` would also
  edit `~/.claude/settings.json` and add a page of instructions to the global
  `CLAUDE.md`, which costs tokens in every session; this repo doesn't use it.
  Without that, rtk ends the first command it runs each day with advice to run
  `rtk init -g`, which an agent might follow; this repo's settings turn the
  advice off (`RTK_SUPPRESS_HOOK_WARNING=1`).
- **What it keeps.** A history of the commands it ran, with their sizes, for
  90 days (`history.db`), and the full output of a failing command over 500
  bytes for 30 days, compressed (`recall.db`), so that `rtk recall ID` can
  show what was cut. Both are on the machine only, under rtk's data folder
  (`~/.local/share/rtk` on Linux, `~/Library/Application Support/rtk` on a
  Mac). A failing command that printed a secret would leave it in `recall.db`
  for 30 days; `RTK_RECALL=0` turns that store off.
- **What it sends.** Telemetry is off until the user agrees, and a build from
  source has no address to send it to at all: `rtk telemetry status` said "this
  build has no telemetry endpoint". Release downloads, Homebrew's included,
  have the address built in, still unused until the user agrees; this repo's
  settings turn it off in every session too (`RTK_TELEMETRY_DISABLED=1`).
  Every other network call (pipelines, model calls, downloading the proxy) is
  part of the engine, which `rtk-oss` leaves out. What is left stays on the
  machine: `rtk gain` asks whether rtk's own model proxy is answering on this
  computer (port 8080), and `rtk llm-proxy` starts that proxy only if its
  separately licensed program is already installed.
- **What it changes.** Its "never worse" promise held: no output grew by more
  than three characters, and every exit code came through unchanged. Project
  filter files (`.rtk/filters.toml`) run only after `rtk trust`, so a cloned
  repo can't add its own.

## The trial

In a cloud copy of this repo on 2026-12-25, each command ran once as written
and once as rtk rewrote it, with a planted bug, a lint error and a type error
in a second worktree for the failing cases. rtk was the Apache-2.0 edition,
built from source: first the development branch, then release 1.4.0, which
gave the same sizes on every command whose input hadn't changed (each build
took 4 to 6 minutes on four cores).
*Context* is what Claude Code passes to the agent: up to 30,000 characters of a
command that succeeds, or a 2,000-character preview and a file's path past
that, and up to 10,000 characters of one that fails, past that an excerpt of
its start and end [3]. The excerpt here is the first and last 5,000.

| command | as written | through rtk | context saved |
|---|---|---|---|
| whole Linux suite, 6 failing (`pytest -n auto`) | 20,274 | 2,233 | 78% |
| whole Linux suite, 3 failing (no LuaJIT here) | 15,394 | 1,078 | 89% |
| one module, 3 failing (`pytest -q tests/test_retention.py`) | 5,089 | 1,381 | 73% |
| two folders passing (`pytest -q tests/brief tests/parts`) | 476 | 164 | 66% |
| `pre-commit run --all-files`, all passing | 2,054 | 1,536 | 25% |
| `pre-commit run --all-files`, ruff and mypy failing | 2,555 | 2,555 | 0% |
| `ruff check .` failing / `mypy` failing | 491 / 288 | 372 / 269 | 24% / 7% |
| `git status`, three files changed | 351 | 80 | 77% |
| `find src tests -name '*.py' -path '*bench*'` | 2,251 | 682 | 70% |
| `mph spec check`, `mph --help`, `gh api` (JSON), `curl` (JSON) | | | 0% |
| `cat`, `head`, `grep`, `rg` on this repo's files | | | 0% |
| `git log -10` | 9,269 | 2,779 | 70%, bodies cut to 3 lines |
| `ls -la` | 1,216 | 362 | 70%, no dates, sizes rounded |
| `git diff` of a docs PR (#116) | 45,659 | 20,130 | -836%: see below |
| `git diff` of a code PR (#113) | 174,903 | 36,292 | 0%: both over 30,000 |

Every command rtk rewrote came to 121,879 characters of context as written and
108,044 through rtk, 11% less. The commands the hook gives it came to 34,894
and 11,617, 67% less.

**Where rtk helps most.** Claude Code's excerpt of the failing whole-suite run
kept the progress dots, the start of the first traceback, the 60 lines `-ra`
prints for skipped tests and the names of the failing tests. It kept none of
the assertions or the lines they failed on, so an agent would have had to run
the tests again to learn why. rtk's 2,233 characters had all six, each with its
file, line and assertion, and a `rtk recall` ID for the rest. A tool that cuts
too far causes exactly that second run: context-mode cut a failing `npm test`
so far that the agent ran all 1,290 tests again [8].

**Where it hides too much.** `git diff` keeps the start of each file's changes
and cuts the rest ("378 additions truncated", "more changes truncated"), with
no way back but running it again with `rtk bypass`; an agent checking its own
change before a commit could miss a mistake in the part it didn't see.
`git show` and `diff` print changes too, so they stay with it. `git log` keeps
three lines of each commit message, and this repo's messages hold the why.
`ls -la` drops dates and owners and rounds sizes, which the work on renders
and disk space on the Mac reads. And for an output Claude Code would have
saved to a file, rtk can make things worse: the 45,659-character diff became
20,130 characters inline instead of a 2,000-character preview.

**Where it does nothing.** Reading and searching files came back byte for byte
the same, and Claude Code may count `cat`, `head`, `grep` and `rg` on one file
as reading it, which a command renamed to `rtk read` could lose. JSON from
`gh api` and `curl` and the output of `mph` itself pass through unchanged.

So the hook hands rtk test runs, lint, type checks, pre-commit, `git status`,
`find` and the rest, and leaves `cat`, `head`, `tail`, `grep`, `rg`, `ls`,
`diff`, `git diff`, `git show` and `git log` as they are.

## What it is likely worth here

The analysis of 4 December (#79) found that about three quarters of the
agents' tokens paid for context: the whole conversation is sent again with
every call, and a command's output stays in it until the conversation is
compacted. A long code thread makes several hundred calls, so a token kept out
of the context early is saved many times over.

A rough estimate for a test-heavy code thread, with made-up but plausible
counts: 8 failing whole-suite runs, 30 module runs (half failing), 10
pre-commit runs, 30 `git status` and 20 `find`, with the savings measured
above, keep about 165,000 characters (about 41,000 tokens) out of the context.
If each stays out of about 100 later calls before a compaction, that is about
4% of what such a thread reads from the cache, plus the test runs it no longer
needs to repeat. Threads that mostly read the spec and docs, search the web or
render on the Mac would save much less. The last section says how to measure
it on real threads.

Bigger levers for this project's spend are outside rtk's reach: how full the
context gets before it is compacted (cloud sessions here compact near 384,000
tokens, which the environment sets [10]), how much each task reads (CLAUDE.md
rule 15), and noisy output at its source, such as the 60 lines of skipped tests
that `-ra` prints at the end of every run where a tool is missing.

## Similar and better

| tool | what it shortens | how | licence | fit here |
|---|---|---|---|---|
| rtk [1] | shell output | hook that rewrites Bash | Apache-2.0 (`rtk-oss`) | good for tests, lint and git status; narrow it |
| Claude Code itself [2][3] | any Bash output | caps it at 30,000 characters (10,000 failing); the docs suggest a PreToolUse hook like rtk's | | already on; its excerpt hid the failures above |
| context-mode [7] | large tool output | hooks that keep output in a local index and return what is asked | Elastic License 2.0, not open source | cut a failing test run so far that the agent re-ran it [8] |
| headroom [6] | everything sent to the model | local proxy (`headroom wrap claude`) | Apache-2.0; telemetry on by default | can't route cloud sessions through a proxy; "20%" for coding agents, from replayed scenarios |
| token-optimizer-mcp [9] | tool output | MCP server the agent calls | MIT | the agent has to choose to use it; overlaps rtk |
| caveman, Ponytail [4][5] | the agent's own writing, or the code it writes | skill or plugin | Apache-2.0 / MIT | output is a small share here, and Dean wants plain, full sentences |
| pxpipe [4] | long context, as pictures | proxy | MIT | loses exact text: 0 of 15 hex strings recalled [4] |

No tool does rtk's job better for this repo: the others either route all
traffic through a proxy, which cloud sessions can't use and which would see
everything, or come with a licence or a failure mode that rules them out.
Claude Code's own caps and its suggested hook are what rtk builds on.

## How it is set up here

- **The hook** (REQ-PRC-09): `.claude/settings.json` runs
  `scripts/rtk_hook.py` before every Bash call, only where `rtk` is on the
  PATH. It passes rtk's answer back, leaves the commands above alone, never
  stops a command, and `MPH_RTK=0` turns it off. The same settings turn rtk's
  telemetry off, and its advice to run its own installer.
- **In a cloud copy**: GitHub's release downloads for rtk are refused by the
  sandbox's network, so it is built from the source, in about 5 minutes. Dean
  chose on 2026-12-26 to try it in cloud threads first: the cloud environment
  named music-production-harness builds it in its setup script, whose result
  is kept between sessions, with the tools `scripts/cloud-check --setup`
  installs (cloud-checks skill). A thread on another environment has no rtk
  unless it builds it.
- **On Dean's Mac**: once the cloud threads show that rtk helps (Dean,
  2026-12-26), and with Dean's go-ahead, `brew install rtk-ai/tap/rtk-oss`
  (the Apache-2.0 edition, mac-work skill). Remote Control sessions in the
  checkout then pick up the hook.
- **When output was cut**: the cut output names `rtk recall ID`, which prints
  the rest, and `rtk bypass COMMAND` runs a command without rtk.

## Measuring the trial

`rtk gain` lists what it saved on the machine, command by command, and
`rtk gain --history` the recent commands. Compare two threads of a similar
kind, one with rtk and one without, by their usage (the project's memory notes
how a thread's usage is read). Keep rtk if a thread with it reads clearly less
for the same work, and no agent was caught out by a cut output.

## Sources

1. rtk, github.com/rtk-ai/rtk: README, INSTALL.md, docs and source on the
   development branch at `bfdbcec` (2026-12-25), and release 1.4.0
   (2026-12-16).
2. Claude Code docs, "Manage costs effectively": hooks that preprocess output,
   with a PreToolUse example that trims test output.
   https://code.claude.com/docs/en/costs
3. Claude Code docs, tools reference, "Output limits".
   https://code.claude.com/docs/en/tools-reference#output-limits
4. P. Pillitteri, "Caveman vs Ponytail vs rtk vs pxpipe vs headroom: Cut Claude
   Code Tokens" (2026-07-11, updated 2026-10-10).
   https://pasqualepillitteri.it/en/news/7881/caveman-rtk-pxpipe-headroom-claude-code-tokens
5. "The best Claude Code token-saving tools (November 2026)", published by
   headroom's makers, who say so.
   https://extraheadroom.com/best-claude-code-token-saving-tools
6. headroom, github.com/chopratejas/headroom.
7. context-mode, github.com/mksglu/context-mode.
8. "The context-mode cut that made Claude re-run 1,290 tests", Level Up Coding
   (2026-12-18).
   https://levelup.gitconnected.com/the-context-mode-cut-that-made-claude-re-run-1-290-tests-9113094327a5
9. token-optimizer-mcp, github.com/ooples/token-optimizer-mcp.
10. Claude Code docs, "Set the auto-compact window".
    https://code.claude.com/docs/en/model-config#set-the-auto-compact-window
