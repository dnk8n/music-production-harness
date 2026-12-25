# Config

**Status:** built

Settings are TOML, layered, validated once and immutable afterwards.
Implementation: `src/mph/config.py`, defaults in `src/mph/default_config.toml`.

### REQ-CFG-01: Layered precedence
Config is resolved as packaged defaults, then the user file
(`~/.config/mph/config.toml`, or the path in `$MPH_CONFIG`), then an
explicit `--config` path. Tables merge recursively and arrays replace whole.
- **Why:** defaults keep the repo runnable out of the box, while private paths
  stay on Dean's machine and out of git.
- **Verify:** test

### REQ-CFG-02: Report every problem at once
Invalid config fails with a single error that lists every problem found,
including unknown keys.
- **Why:** fixing config one error at a time is pointless back and forth.
- **Verify:** test

### REQ-CFG-03: Sources are declared, not hard-coded
Sample sources are `[[sources]]` tables with `id`, `kind` (`local` or
`remote`), `path` or `url`, and `license`. IDs are unique.
- **Why:** the sample folder must be configurable, and more sources (archives,
  new packs) get added over time.
- **Verify:** test

### REQ-CFG-04: Writable data never overlaps a source
Config is rejected if `paths.data_dir` is inside, equal to, or contains any
local source path.
- **Why:** sources are read-only by principle. Making the overlap impossible
  stops caches or DB files from ever landing inside a sample folder.
- **Verify:** test

### REQ-CFG-05: Audio policy is validated
Sample rates must be standard rates, production rate must be at least the
delivery rate, delivery bit depth must be 16 or 24, and the format must be
`aiff` or `wav`.
- **Why:** an impossible audio policy should fail at load, not at minute 12 of
  a render.
- **Verify:** test

### REQ-CFG-07: Retention is validated
`[retention]` holds `keep_renders` and `keep_chance` (whole numbers, 0 or
more), `keep_work` and `prune_after_render` (true or false). See [retention.md](retention.md).
- **Why:** a typo here decides what gets deleted, so it must fail at load.
- **Verify:** test

### REQ-CFG-08: Projects are validated
`[projects]` holds `examples` (true, false, or a list of example project
ids) and `folders` (a list of paths to folders of the user's own projects,
`~` allowed). A wrong type, an unknown key, or a folder inside a local source
fails at load. An example id that isn't in `examples/projects/` is reported
by `mph doctor` rather than refused, so a config still loads after an
example is renamed. See [projects.md](projects.md).
- **Why:** this decides what mph lists and renders, so a typo should fail
  at once, and project folders get written to by `mph projects copy`, which
  must never happen inside a read-only source.
- **Verify:** test

### REQ-CFG-10: Part folders are validated
`[parts]` holds `folders`, a list of paths to folders of the user's own
parts (REQ-PRT-01), `~` allowed. A wrong type, an unknown key, or a folder
inside a local source fails at load.
- **Why:** `mph parts backfill` writes into the first of them (REQ-PRT-03),
  which must never happen inside a read-only source.
- **Verify:** test

### REQ-CFG-09: The app's settings are validated
`[app]` holds `port`, where `mph app` listens on 127.0.0.1 unless `--port`
says otherwise (a whole number from 1024 to 65535, 8765 by default), and
`decode_cache_mb`, how much memory AIFF decodes may keep (a whole number
from 64 to 65536, 512 by default). A wrong value or an unknown key fails at
load. See [companion-app.md](companion-app.md) (REQ-APP-01, REQ-APP-19).
- **Why:** a port below 1024 needs root, and a cache too small or too big
  either decodes on every seek or fills the Mac's memory: both should fail
  at once, not when the app starts.
- **Verify:** test

### REQ-CFG-11: What finished tracks say is validated
`[release]` holds what a delivered file says about itself, for all the user's music
(REQ-MST-12): `artist`, `label` and the other fields there. An unknown field or a value
of the wrong sort fails at load, and so does a relative `artwork` path, `~/...` aside.
- **Why:** an artist's name is the same on every track and private until a track is
  out, so it belongs in the user's config, not in each project.
- **Verify:** test

### REQ-CFG-12: Where covers are drawn is validated
`[artwork]` holds `setart`, the GitHub repository that draws covers and gets them back, as
`owner/name` (`dnk8n/setart` by default; name your fork to use that), and `ref`, a branch,
tag or commit of it (its newest commit when empty). Anything else fails at load. See
[release.md](release.md) (REQ-REL-08, REQ-REL-09).
- **Why:** mph runs code from that repository and sends pull requests to it, so a typo must
  not name somebody else's, and a value must never reach `git` as an option.
- **Verify:** test

### REQ-CFG-06: No secrets in config
Config files never hold secrets. Secret values live only in the Keychain
(see [secrets.md](secrets.md)).
- **Why:** config files get copied, shared and committed. The Keychain is
  encrypted and access-controlled.
- **Verify:** inspect
