# Glossary

**Status:** accepted

| Term | Meaning |
|---|---|
| **Source** | A read-only origin of audio: a local folder (`kind = "local"`) or an online archive (`kind = "remote"`). Never written to. |
| **Asset** | One audio file known to the catalogue, identified by content hash, with provenance back to a source. |
| **Derivative** | An asset produced from other assets by a recorded, repeatable transformation (trim, separate, render). Lives in the cache. |
| **Cache** | Derivatives that can be regenerated at any time. Safe to delete. |
| **Stash** | Derivatives Dean chose to keep (e.g. a favourite vocal chop). Not auto-deleted, but still regenerable from its recipe. |
| **Recipe** | The exact tool, version and parameters that turned inputs into a derivative. Hash of the recipe plus input hashes = derivative identity. |
| **Stem** | One musical part (drums, bass, vocals) as audio of its own, 32-bit float: rendered by mph at the production rate, or separated from a full track at the track's own rate (REQ-CAT-11). |
| **Full track** | A finished piece of music, kept to remix or play rather than as a sample (REQ-CAT-10). |
| **Label** | Something the catalogue knows about a sound (role, tempo, key, form, pack, title...), with where it came from (its origin: folder, filename, embedded, analysis or human) and how sure it is. Stored as a `tag`. |
| **Embedded metadata** | What an audio file says about itself: its tags (title, artist, album...) and its loop and sampler chunks (ACID tempo, root note, loop points). Labels from it have `origin=embedded` (REQ-CAT-12). |
| **Production rate** | Sample rate for synthesis and rendered stems (default 96 kHz). |
| **Delivery** | The final 48 kHz / 24-bit AIFF. The only point where sample rate conversion (SRC) and dither happen. |
| **Project** | A folder of scores judged together, with a `project.toml` that names it: the benchmarks of one kind, or the blocks of one track (spec/components/projects.md). |
| **Example project** | One of Dean's projects, shipped in `examples/projects/`. On by default, and turned off in `[projects]` for a clean slate (REQ-PRJ-03). |
| **Placeholder** | A free sound (CC0, public domain or CC-BY) `mph projects fill` downloads for a voice the catalogue has nothing for (REQ-PRJ-05). |
| **Benchmark** | A short render with a written description of what Dean should hear, automated measurements, and Dean's rating. ID `BM-...`. |
| **Rating** | Dean's 0 to 5 stars on a take (3 or more is a pass), whether it is resolved, and his feedback, given on the feedback page (REQ-FBK-02). |
| **Resolved** | A take needs nothing more: it renders again only when forced. **Unresolved**: it needs work, and agents find it through `feedback` (REQ-FBK-06). Set by Dean, or by the stars when he doesn't. |
| **Idea** | A project, benchmark or variant Dean asked for on the page, until agents build it as spec and score (REQ-FBK-08). |
| **Verdict** | Retired 2026-11-13: pass, close or fail on a render, before ratings. Carried over into ratings (REQ-FBK-07). |
| **Take** | One way of making a benchmark (engine, sounds, levels): a variant. All takes are equal. |
| **Track** | A long score in a project of its own, such as a remix, arranged in sections (spec/components/tracks.md). |
| **Section** | Bars of a track and the voices that play in them, named in the Renoise song's sequence (REQ-TRK-01). |
| **Clip** | Whole bars of a recording, such as a full track or a stem, that a section cues as it is: never stretched (REQ-TRK-02). |
| **Excerpt** | A block of a track's bars that renders and is rated on its own, before the track is finished (REQ-TRK-03). |
| **Cue** | Where a clip starts playing: the first bar of a section that names it, or any bar a clip voice lists in its `cues` (REQ-TRK-02, REQ-TRK-07). |
| **Strip** | A voice's channel strip in a mix: filters, level, pan and sends (REQ-MIX-01). |
| **Send** | A shared effect, a delay or a reverb, that strips feed and that returns into the master (REQ-MIX-02). |
| **Automation** | A control of a strip moving over the bars of a track, written as points (REQ-MIX-03). |
| **Echo throw** | A send opened for one word or hit and closed again, so only that part echoes (REQ-MIX-03). |
| **Chord memory** | One chord shape moved in parallel with a line, as Detroit stabs are (REQ-BEN-18, BM-KEYS-01). |
| **Triplet grid** | A 12-step grid: eighth-note triplets, three to a beat, playing alongside 16-step grids (REQ-BEN-13). |
| **Feel** | Where a beat's three triplet pulses fall, as shares of the beat: even, or uneven like the long-short-short of jembe drumming (REQ-BEN-13). |
| **Ghost note** | A note played very softly, felt more than heard: `g` in a grid, at 45% (REQ-BEN-20). |
| **Maybe note** | A note that plays in only a share of its bars, by chance: `?` in a grid (REQ-BEN-20). |
| **Double tap** | A note struck twice in quick succession, the second strike softer, half a step later: `d` in a grid (REQ-BEN-20). |
| **Fumble** | A note played late and soft, as if the player nearly missed it: `f` in a grid (REQ-BEN-20). |
| **Nudge** | A note moved a few milliseconds early or late by chance, so the part doesn't sit exactly on the grid (REQ-BEN-20). |
| **Plays by chance** | A voice whose notes come out differently from one render to the next: a plug-in that seeds its randomness from the clock, say. A score's own chance is seeded and repeats, so it doesn't count (REQ-AUD-05, ADR-0016). |
| **Syncopation** | Notes that land on weak steps with the stronger step after them left silent, measured per bar as Longuet-Higgins and Lee did (REQ-BEN-21). |
| **Timeline** | The repeating bell pattern that organises an African drum ensemble, such as the standard bell pattern in BM-AFRO-01. |
| **Gate** | A check a change must pass: deterministic, advisory AI, human. |
| **Licence marker** | `licence:clear` when every ingredient of a render has a publishable licence, otherwise `licence:private`. |
| **Doctor** | `mph doctor`: read-only diagnosis of installation and config, with a fix for each problem. |
| **Query channel** | `mph mcp`: a read-only MCP server through which Claude asks about the catalogue, benchmarks, renders and health. |
| **Booth** | The companion app, `mph app`: mph's local web app, where Dean hears and rates takes, finds sounds, adds ideas and checks health, and later writes briefs and turns knobs (spec/components/companion-app.md, ADR-0015). |
| **Pre-DAW** | Booth's north star, for later: an app with music's structure and theory built in, which takes a person from zero to their own DAW and hands them a DAW project to carry on with (spec/vision.md). |
| **Journey** | A task Dean does in Booth, written as numbered steps, with an end-to-end test that follows them (REQ-APP-22). |
| **Capability** | A write Booth's API offers to scripts and agent loops, such as queueing a render. Off until Dean turns it on in config (REQ-API-03). |
| **Brief** | What to make, in a few lines: `brief.toml` in a project's folder, with its styles, tempo, form, sounds, seed and level (REQ-BRF-01). |
| **Level** | What may run for a brief: 1, mph's own code with no LLM; 2, local LLMs too; 3, Claude (REQ-BRF-04). |
| **Part** | Music mph already knows, as a file under `parts/`: a pattern, a sound, a mix or a form, with its styles, tags, the take it came from and that take's stars (REQ-PRT-01). |
| **Assemble** | `mph assemble`: write a project from its brief and the parts, with no model call (REQ-ASM-01). |
| **Gap** | A slot in a brief that no part fits. A stand-in plays until a part is made for it (REQ-ASM-05). |
| **Knob** | A parameter a part declares, which Dean turns in Booth with no agent (REQ-PRT-04). |
| **Stage** | A pipeline phase: core, catalogue, synthesis, vocals, renoise, mastering, ai. |
