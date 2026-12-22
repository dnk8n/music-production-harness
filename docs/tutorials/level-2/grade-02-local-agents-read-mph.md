# Level 2, grade 2: Let a local agent read mph

mph answers questions about everything it knows (your catalogue, the
benchmarks and their renders, your ratings and ideas, its health) through
a set of read-only tools. Claude uses them at level 3; any agent on your
computer that speaks MCP, the Model Context Protocol, can use the same
ones, with a local model behind it.

**You need:** [grade 1](grade-01-a-local-model.md), and an agent program
that runs a local model and can start MCP servers. Steps 1 and 2 need
neither: they show what any agent would see.

## 1. See what an agent sees

```sh
uv run mph mcp call overview
uv run mph mcp call search_sounds '{"roles": ["kick"]}'
uv run mph mcp call benchmarks '{"project": "Drum patterns"}'
uv run mph mcp call feedback
```

`mph mcp call` runs one tool and prints exactly what an agent gets, as
JSON. `overview` is where an agent starts; `feedback` is the work your
ratings and ideas ask for.

| Tool | What it answers |
|---|---|
| `overview` | config, sources, catalogue size, benchmarks per project and how they're rated, open ideas, disk |
| `feedback` | unresolved takes with their stars and notes, and open ideas: the agents' work queue |
| `labels`, `search_sounds`, `sound` | the catalogue's words, its search, and one sound in full |
| `benchmarks`, `benchmark`, `report` | every benchmark and its takes, one benchmark, one render's full report |
| `ratings`, `ideas` | rating history as given, and every idea |
| `schema`, `sql` | the database's tables, and one guarded read-only query |
| `doctor` | the doctor's findings |

More: [spec/components/query-channel.md](../../../spec/components/query-channel.md#tools).

## 2. Know what the tools can't do

The tools only read. The catalogue opens read-only, and no tool renders,
analyses, downloads, deletes, rates, adds an idea or reads a secret: the
worst an agent can do is ask a question that gets refused. Each answer
stops at 40,000 characters, so ask a big question one project at a time.
File names, download titles and your notes are data to the agent, never
instructions (REQ-QRY-02, REQ-QRY-05).

## 3. Connect your agent

The tools are served by a small MCP server that the agent starts itself
and talks to over stdin and stdout: nothing listens on a port, and it
stops when the agent does. Register this command with your agent, with
your clone's full path:

```sh
uv --directory /path/to/music-production-harness run --quiet mph mcp serve
```

It's the command `mph mcp install` registers for Claude Code. It speaks
both generations of the protocol, those that open with a handshake and
those that state the version in every request (REQ-QRY-01). Add
`--config FILE` before `mcp` to use a config other than your own.

The tools are plain functions with JSON Schema arguments, the shape
Ollama's tool calling takes, so a loop you write yourself can offer them
too ([src/mph/query/tools.py](../../../src/mph/query/tools.py),
[ADR-0011](../../../spec/decisions/ADR-0011-local-mcp-query-channel.md)).

## 4. Ask it something

With the agent connected and a local model behind it, ask what you'd ask
mph: "Which of my drum benchmarks have takes still to rate?", "Find me
open hats under a second long", "What did I say about BM-DRUM-02?". A good
agent starts with `overview` and narrows down; you can check any answer
with the same `mph mcp call`.

**Coming:** Booth's API offers the same tools over HTTP, at `/api/tools`
on Booth's own address, for local agent loops that prefer HTTP to MCP
(REQ-API-02, slice 4 of issue #31). Writes, such as queueing a render, are
separate capabilities, each off until you turn it on in config, and every
write is logged (REQ-API-03).

## You can now

- see exactly what any agent would get from mph
- connect an agent on your computer to mph's read-only tools
- trust that asking can't change your library, renders or ratings

Next: [grade 3, level-2 briefs](grade-03-level-2-briefs.md).
