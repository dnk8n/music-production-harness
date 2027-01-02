# Engineering standards

**Status:** accepted

### REQ-ENG-01: Toolchain
Python 3.12+, managed with `uv`. Linting and formatting with `ruff`
(including bandit-style security rules and a complexity cap of 8),
`mypy --strict`, `pytest` with coverage of at least 90%.
- **Why:** fast, mainstream and strict tools, which a senior engineer can
  pick up without ceremony.
- **Verify:** inspect (enforced by CI)

### REQ-ENG-02: Small, cohesive modules
One responsibility per module, no import cycles, functions under the
complexity cap. CI enforces complexity, and an import-cycle check is added
when the package outgrows a handful of modules.
- **Why:** throwaway code still has to be easy to read and review.
- **Verify:** inspect

### REQ-ENG-03: Side effects behind seams
Processes, the filesystem outside `data_dir`, network and clocks are
reached through injected interfaces (`Runner`, `Host`, ...). Unit tests never
touch the real system, the home folder and the library in it included, and run
in a time zone of their own that isn't UTC. Each test has settings and a data
folder of its own, which an mph that it starts reads too. A program that `Runner` starts isn't told of the git
repository that mph itself was started from (`GIT_DIR` and the rest that a hook
is given), so a git of mph's works where mph says.
- **Why:** tests are fast and deterministic, and they run on Linux CI without
  macOS apps. On Dean's Mac the Renoise bridge is installed in his home
  folder, so two tests whose renders picked their engine from it waited
  12 minutes each for Renoise (2026-11-14). Tests get a home of their own,
  and system folders of their own: renoise-check's test of a Mac with
  Surge XT only as an Audio Unit failed on Dean's, where its VST3 is
  installed for everyone, in the system's plug-in folder (mac-check,
  2026-12-04). A push from a worktree runs the tests under a hook, and the
  `GIT_DIR` it sets outweighs `git -C`: tests of mph's copy of Setart worked
  in this repo in its place (2026-12-23), as `mph cover` would have. Booth
  showed when a download was made in the machine's zone instead of its
  library's, and the cloud's machines are on UTC, so only the check on Dean's
  Mac could tell (2026-12-30). A test of a script that looks a sound up opened
  Dean's own library in a mac-check, and so upgraded it past what the mph in
  Dean's checkout can read (2027-01-02).
- **Verify:** test

### REQ-ENG-04: Security baseline
No secrets in the repo (secret scanning in CI). No shell strings in
subprocesses. Dependencies are audited (`pip-audit`), GitHub Actions are
pinned to commit SHAs with least-privilege `permissions`, and Dependabot is enabled.
- **Why:** standard practice, and this repo will hold API integrations.
- **Verify:** inspect

### REQ-ENG-05: Zero runtime dependencies until earned
The core uses the standard library only. A third-party runtime dependency
needs a line in the relevant spec or ADR saying why.
- **Why:** smaller attack surface and easier regeneration. Audio analysis
  libraries will earn their place in step 2.
- **Verify:** inspect

### REQ-ENG-06: CI on Linux, real tools on macOS
CI runs everything that doesn't need macOS apps, on a pinned runner image
(never a moving `-latest` label). Tests that need real tools are marked
`tools` (real SuperCollider) or `macos` (Keychain, app bundles) and run on
macOS (REQ-ENG-08). Tests that drive Booth in a browser are marked
`browser`, and the journeys among them also `e2e` (REQ-APP-22); CI runs
them in jobs of their own, one for each browser (REQ-APP-23), and the push
hook leaves them out.
- **Why:** free CI minutes, and the hardware-specific checks run where the
  hardware is. A pinned image changes only when we choose to move it, so a
  runner migration can't break or warn on an unrelated PR.
- **Verify:** inspect

### REQ-ENG-07: Same checks locally and in CI
`.pre-commit-config.yaml` is the one list of fast checks: file hygiene, no
audio files or other binaries (REQ-ENG-10), no private keys, `ruff format`, `ruff check`, `mypy` and
`mph spec check` before each commit, and the Linux test suite before each
push, side by side as CI runs it (REQ-ENG-12). Tool versions come from `uv.lock`. CI runs the same file with
`pre-commit run --all-files`, so a check can't pass locally and fail in CI.
Set up once per checkout with `uv run pre-commit install`.
- **Why:** problems show up seconds after they are made instead of minutes
  later in CI, and the two lists can't drift apart.
- **Verify:** inspect

### REQ-ENG-08: Full check on the Mac, on demand
`scripts/mac-check [REF]` runs on Dean's Mac when Dean (or an agent over
Remote Control) starts it: `mph doctor`, the pre-commit hooks, and every
test with no marker deselected, against the apps installed on that Mac.
A skipped test fails the check, because it means something a real run
needs is missing (`--allow-skips` to accept that knowingly). With a REF it
checks that branch or commit in a temporary worktree and leaves the
checkout alone. The log goes to `~/Library/Logs/mph/`. No schedule, no
self-hosted runner, no secrets in the repo or the log.

`scripts/renoise-check [REF]` checks the Renoise bridge tool in the real
Renoise, with Renoise closed first: three small jobs in one Renoise that mph
starts, songs opened the way "Open in Renoise" opens them, then a request to
quit, which Renoise must obey without asking to save (REQ-REN-08). The third
job builds a song with a mix and sampled synths: every planned setting must
show what was asked, the duck must pass REQ-BEN-12's own checks at every
kick, rendered in a take's order and measured as a render's report measures
it, a part must still sound on its own
track while it sends, and its echo must come back on time (REQ-REN-09 to
REQ-REN-11). The duck is the remix's own (24 dB in 2 ms, back over 430 ms),
on the bass and on a steady tone. It prints how Renoise names and shows each
kind of device, the optional settings Renoise doesn't have or didn't take,
the other settings in those devices' preset data, how many samples apart
each ducked render and its dry render are, the duck's shape around a kick
on the tone, where each part's deepest moment and biggest step fall, each
part's first two milliseconds (where a part that starts with the song starts
from silence), and REQ-BEN-12's checks on both, so a name the plan got
wrong, or how Renoise applies automation, is learnt from one run. The song of
Booth's demo, which mph writes itself (REQ-APP-25), must open with the notes
and sounds that mph gave it. If a step
fails, it still asks the Renoise it started to quit. It puts back the bridge
tool that was installed before. Run it before merging a change to the bridge
tool or to the demo's song (`src/mph/app/demo_song.py`).

`scripts/kit-diff REF [BASE]` checks a change against Dean's own library:
the sounds every benchmark take would pick, and the sounds whose roles
would change, grouped by their top two folders, on REF compared with BASE
(`origin/main` by default). Each
side scans its own copy of the catalogue in a temporary worktree, so Dean's
catalogue isn't touched. Sounds are named by their path in a sample folder,
or as downloads/SOURCE/TITLE. Run it before merging a change to naming
rules, search or kit choice.
- **Why:** Linux CI can't see macOS-only breakage or the real tools. Tests
  run the bridge tool against a fake Renoise, which can't show what the real
  one asks or when (2026-11-13). A
  self-hosted runner on a public repo would let anyone's PR run code on the
  Mac, and a schedule would run when nobody is looking; on demand fits how
  Dean works. Tests use made-up libraries, so only Dean's library shows
  whether a change would swap a sound his verdicts were given on
  (2026-11-12). A download's own path is a remote id, so kit-diff printed
  bare hashes for them, and a sound right inside a pack folder made a group
  of its own (2026-11-12).
- **Verify:** inspect (run it on the Mac); test for what it prints

### REQ-ENG-09: Passing tests leave no temporary files
pytest deletes a test's `tmp_path` folder as soon as the test passes
(`tmp_path_retention_policy = "failed"`). A failing test's folder stays so
it can be looked at, and pytest keeps the folders of at most three runs.
- **Why:** render tests write 96 kHz float stems and masters, about 2.5 GB
  a run on the Mac, and pytest's default kept every test's folder from the
  last three runs. On 2026-11-14 that helped fill Dean's disk and broke a
  Mac check (issue #61).
- **Verify:** test

### REQ-ENG-10: Only text in git, and images for the docs
The repo holds text: code, spec, scores, project files, docs, skills and
config examples. The only binary files it may hold are images that
document something, in `docs/images/`, each under 500 KB. A pre-commit hook
refuses any other binary file, and refuses audio files, Renoise songs and
Renoise instruments by name, whatever is in them. Renders, songs, stems and
the catalogue stay in `data_dir`, where mph can make them again
(ADR-0010), and the snapshots and screenshots shared in a chat are not
the record: what they taught goes into the repo as text.
- **Why:** Dean, 2026-11-21: no binary artifacts or renderings in the
  repo, only text and the odd image for documentation. Git keeps every byte
  of every version, renders are made again from their scores, and many
  hold sounds from packs that may not be published.
- **Verify:** inspect (the hook in `.pre-commit-config.yaml`)

### REQ-ENG-11: The docs stay true
The tutorials in `docs/tutorials/` take a person through what mph does, one
suite per level, step by step, and link to the rest of the repo for depth.
A change to what a person does updates the step that shows it, in the same
pull request. A test reads every Markdown file in the repo: each relative
link must lead to a file or folder in the repo, each link to a heading must
name a heading that page has (spelt as GitHub spells its anchors), and each
`mph` command in a shell block must parse with mph's own command line.
- **Why:** Dean asked for step-by-step tutorials for each level, in grades,
  that link to the repo instead of repeating it (2026-12-21). Their shell
  blocks run about ninety commands and they link to most of the spec, so a
  renamed file, heading or option would quietly leave a step that sends
  someone nowhere. The test fails the change that does it.
- **Verify:** test

### REQ-ENG-12: Tests run side by side
The push hook and CI's main check run the Linux tests side by side, one
worker for each of the machine's cores (pytest-xdist, `-n auto --dist
worksteal`), with the same coverage gate. Each worker's maths libraries
keep to one thread (`tests/conftest.py`). So a test shares nothing outside
its own temporary folder with another test: no file in the repo or in a
fixed place, no port, and nothing that a test before it left behind. CI
stops the check only after about twice its usual time, so that only a run
that hangs is cut off.
- **Why:** one after the other, the 2,449 tests took CI's main check close
  to its limit of 10 minutes, and on 2026-12-23 into it, after every step
  had passed; GitHub's machines differ by more than half between runs of
  nearly the same code (issue #109). In a cloud copy with four cores, on
  2026-12-25, the suite took 13:29 one test at a time and 6:30 side by side,
  until each worker's numpy was kept to one thread: OpenBLAS had started a
  thread for every core in every worker, and its threads wait for work by
  spinning. Then it took 4:25. CI's check, 8:24 on main that day, took 2:40
  to 4:19 in three runs, so its limit is 8 minutes.
- **Verify:** test
