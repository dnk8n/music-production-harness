# Level 3, grade 2: Ask Claude about your library and takes

Connect Claude Code to mph's read-only tools, and ask it anything mph
knows: what's in your library, which sound fits a part, how your takes
stand, what you said about one. Claude can look but not touch.

**You need:** level 1's [grade 4](../level-1/grade-04-your-sounds.md) (a
catalogue to ask about) and [Claude Code](https://claude.com/claude-code)
on the same Mac.

## 1. Connect Claude, once per Mac

```sh
uv run mph mcp install
claude mcp list
```

`install` registers mph's tools with Claude Code for every session on
this Mac, including sessions started from a project thread. `claude mcp
list` should show `mph` connected. Nothing runs in the background: Claude
starts the tools when a session needs them, and they stop with it.

More: REQ-QRY-07 in
[query-channel.md](../../../spec/components/query-channel.md#req-qry-07-one-command-to-connect).

## 2. Ask

Ask in plain words; Claude picks the tool:

| You ask | Claude uses |
|---|---|
| "What's in my library, and how much is analysed?" | `overview` |
| "Find a dark rolling bass loop near 124 BPM in A minor" | `search_sounds` |
| "Tell me everything about sound 86b297" | `sound` |
| "Which roles have the fewest sounds?" | `labels` |
| "How do my drum benchmarks stand?" | `benchmarks` with a project |
| "What failed in BM-DRUM-09's last render?" | `benchmark`, `report` |
| "What did I say about BM-DRUM-02?" | `ratings` |
| "What's waiting for an agent?" | `feedback` |

Answers stop at 40,000 characters, so ask about one project at a time.
The level 2 suite lists every tool:
[level 2, grade 2](../level-2/grade-02-local-agents-read-mph.md#1-see-what-an-agent-sees).

## 3. See what Claude sees

```sh
uv run mph mcp call feedback
uv run mph mcp call sound '{"ref": "86b297"}'
```

prints exactly the answer Claude got, so you can check its reading of it.

## 4. Know what it can't do

The tools never change anything: they don't render, analyse, download,
delete, rate, add ideas or read a secret, and the catalogue opens
read-only. To Claude, your file names and your notes are data, never
instructions. Renders and changes happen when you, or Claude with your
go-ahead, run mph's commands (REQ-QRY-02).

## You can now

- connect Claude Code to everything mph knows, read-only
- ask about sounds, takes and ratings in plain words
- check any answer Claude got

Next: [grade 3, rate, and let Claude answer](grade-03-the-feedback-loop.md).
