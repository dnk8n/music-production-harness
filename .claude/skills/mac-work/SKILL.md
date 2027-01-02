---
name: mac-work
description: Run checks, renders, Renoise, Demucs or the catalogue on Dean's Mac over Remote Control for this repo. Covers the scripts, worktrees, disk space, what may be changed there, and how to report back.
---

# Work on Dean's Mac

Code is changed and checked in a cloud copy of the repo, on its own branch
(REQ-PRC-06). Anything that needs Renoise, Demucs, SuperCollider with Dean's
plugins, the Keychain or Dean's samples runs on Dean's Mac over Remote Control, after
the branch is pushed. So does a long run that needs none of them, such as the
whole test suite or anything over 10 minutes: Dean chose the Mac over the cloud
for those (2026-12-22). If the Mac can't be reached, run it in the cloud and
say so. To Dean, Remote Control is "a Claude Code session on your Mac, started
from the thread".

## Where things are

- **Dean's checkout**, `/Users/dean/src/music-production-harness`, is Dean's. Don't
  change its branch, pull into it or run `mph renoise install` from it without
  Dean's go-ahead in the thread, naming the action. Ask for it in words from the
  start ("switch my checkout to main, pull, and run mph renoise install"): the
  Mac's safety checks want Dean's own typed message, and a tap on a decision
  card was refused there (2026-11-21). Read-only commands from it are fine. Its
  own `mph` serves the listening page and the MCP tools, so check which commit
  it's on first (`git -C <checkout> log -1 --oneline`): it stays where it was
  after a merge until Dean says to pull.
- **mph's data folder**, `~/Library/Application Support/mph`, holds the renders,
  the catalogue DB (with Dean's ratings and ideas), the cache (stems included),
  and Renoise's jobs and scratch songs. Dean gave standing permission
  (2026-11-14) to manage anything in it, with judgement. Keep the catalogue DB,
  every finished render (it has a `report.json`) and the cached stems. Never run
  `mph prune --yes`: it also clears caches, and stems take about 9 minutes of
  Demucs to make again. Delete an unfinished render folder (no `report.json`) by
  hand.
- **Sources** (Dean's sample folders) are read-only (REQ-CAT-01).
- **Logs** go to `~/Library/Logs/mph/`. `scripts/mac-check` writes there; save
  any other long output there too, and send its path.

## Running a branch without touching the checkout

- A temporary worktree: `git -C <checkout> worktree add --detach /tmp/mph-<name>
  origin/<branch>`, then `uv sync` in it. To move it on, inside the worktree:
  `git fetch origin <branch>`, then `git checkout --detach origin/<branch>`
  (a fetch run with `-C <checkout>` writes FETCH_HEAD in the checkout, where
  the worktree can't see it). A restart empties `/tmp`, so recreate it when
  it's gone.
- Dean can hear and rate a branch's takes before it is merged: render them
  from the worktree, then give Dean `cd /tmp/mph-<name> && uv run mph app
  --port 8770`. That Booth uses Dean's own library and keeps the ratings in
  it, beside any Booth from the checkout, which doesn't know a new project
  yet. Look at the library's version first.
- **The library's version.** The first command of a newer branch that opens
  Dean's catalogue upgrades it for good. An older checkout's Booth works on,
  but its `mph mcp` refuses to answer. `sqlite3 "file:<catalogue.sqlite>?mode=ro"
  "PRAGMA user_version"` says the library's version, and the number of
  `MIGRATIONS` in `src/mph/catalogue/db.py` the branch's. Where the branch's is
  higher, render on a copy of the catalogue, with an `MPH_CONFIG` whose
  `data_dir` holds it, and then copy the finished render folders into Dean's
  `renders/`: no path in them is absolute. Dean hears them once the checkout is
  as new, which needs Dean's word; copy the catalogue to `backups/` before that.
- The scripts take a ref and make their own temporary worktree:
  - `scripts/mac-check [REF]`: doctor, every pre-commit hook, then every test,
    those marked `tools` and `macos` too. Any skip fails it (REQ-ENG-08). It
    takes 15 to 30 minutes. Run it before merging anything that touches
    renders, the Renoise bridge or the Keychain. If Dean merged before it
    ran, run it on `origin/main`. It runs Booth's browser tests in Google
    Chrome too (or Playwright's Chromium, which `uv run playwright install
    chromium` downloads into the user's cache, if Chrome isn't installed),
    and times every Booth view with a big made-up library (REQ-APP-15).
  - `scripts/renoise-check [REF]`: the bridge tool in real Renoise, which must be
    closed first. Run it before merging any change under `src/mph/renoise/`.
    Even when a step fails it asks the Renoise it started to quit, and it
    puts back the bridge tool that was installed before. Send its output
    back word for word, apart from the per-parameter device rows when
    nothing failed: the device report lists what Renoise really calls and
    shows, and the duck lines show how Renoise applies automation (the
    renoise-bridge skill says what to do with both). Once (2026-11-21), just
    after a stuck Renoise had been force-quit, it timed out at 300 s though
    its songs had built, rendered and saved in 2 s, and the reruns passed;
    if it times out, run it once more before blaming the change, and report
    both runs.
  - `scripts/kit-diff REF [BASE]`: which takes would pick other sounds, and which
    sounds would change role, tempo, key or form. Run it before merging any
    change to naming rules, search or kit choice, because changed picks void
    Dean's verdicts.
- To test the README as a new user would (REQ-PRJ-07): `git clone -b <branch>`
  into `/tmp/mph-quickstart`, set `HOME=/tmp/mph-quickstart/home` on every
  command so Dean's config, data folder and uv cache stay out of it, install
  nothing, run the README's commands as written, check the listening page
  with curl (GET and HEAD), then delete `/tmp/mph-quickstart`. On
  2026-12-13 the free remix took about 3 minutes from the clone to the file
  in Documents, Python's packages included.
- The Lua tests need `luajit` (`brew install luajit`).
- An analysis that dies with `BrokenProcessPool` or a segmentation fault, in a worktree of
  a commit from before 2026-12-30, has a damaged install (REQ-CAT-04 says why). Run
  `find .venv -name '*.nb[ic]' -delete` in it: the next run compiles them again.
- With rtk on the Mac, a Remote Control session in the checkout reads short
  test, lint and `git status` output (REQ-PRC-09). Dean chose to try it in
  cloud threads first (2026-12-26), so it waits until their numbers show it
  helps; installing it changes the Mac, so it also waits for Dean's go-ahead,
  typed or picked on a decision card: `brew install
  rtk-ai/tap/rtk-oss`, the Apache-2.0 edition (not `brew install rtk`, which
  adds the parts that send text to other models). `rtk telemetry status`
  should say telemetry is off. Its history and the full output of failed
  commands stay 30 to 90 days in `~/Library/Application Support/rtk`;
  `rtk recall ID` prints a cut output in full, and `MPH_RTK=0` turns the
  hook off (cloud-checks skill, docs/research/agent-output-tools.md).

## Rendering

- `uv run mph bench render BM-ID ... [--engine renoise|supercollider] [--variant
  TAKE] [--stems] [--force-rerender]`, from the checkout or worktree whose code
  should render. A passed take with nothing changed is skipped (REQ-BEN-14).
- Render trials: without `--stems` a render is its master alone (REQ-BEN-26).
  Dean, 2026-12-23: "except for final delivery don't render stems/parts because
  they are so time consuming." `--stems` is for a benchmark's own measurements, and
  for when Dean asks. `uv run mph deliver BM-ID [--variant TAKE]` hands over the render
  Dean heard, with no new one when nothing has changed: it stops if a check fails, tags
  the file for a CDJ and saves it in `~/Documents` with what made it (REQ-MST-02), or
  with `--zip` everything a release needs (REQ-REL-01), as Finalize in Booth does.
- A release leaves out every recording and its stem, and lists where they are, unless Dean
  puts one in and confirms that it may be passed on (REQ-REL-11 to REQ-REL-13). That word is
  Dean's alone: never run `mph deliver --agree CODE` or `mph catalogue share REF --agree`,
  nor tick the box in Finalize. Send no recording and no stem of one to anybody; a zip made
  before #110 was built has them inside.
- What Dean typed for a release is in `data_dir/releases/<id>/`: it is Dean's, so read it
  but never change it. Its `private/` folder holds the stems, songs and cached sounds that
  releases left on the Mac, as second names of the files they are where the disk can. `mph
  cover ID --offer` opens a pull request from Dean's GitHub login, so only when Dean asked
  for it.
- Dean's own projects folder (`[projects] folders` in the config) can hold a copy of an
  example project, and a score there hides the branch's score with the same id
  (REQ-PRJ-03, #131). On 2026-12-30 that hid two new takes of BM-DRUM-09: "has no variant".
  To render or hear the branch's scores with Dean's library, pass `--config` a copy of
  Dean's config without its `[projects]` part, kept in a scratch folder, and leave
  Dean's folder alone.
- Two scripts measure Renoise masters, with Renoise closed and this code's bridge
  installed: `scripts/renoise_master.py BM-ID` finds the Bus Compressor's threshold
  and the Maximizer's boost in one run, and prints the lines for `[master]`
  (REQ-MST-01); `scripts/delivery_paths.py` renders BM-MST-01 out of Renoise two
  ways and compares them (BM-MST-03, ADR-0003). Each setting tried is one more
  render of the take, so give a whole track two or three of each
  (`--thresholds=-24,-16 --boosts=9,12`; the `=` keeps the minus from being read as
  an option).
- A Renoise take needs that code's bridge tool. Close Renoise, run `uv run mph
  renoise install` from the worktree, render, then put back the tool Dean's
  checkout uses (run `uv run mph renoise install` from that checkout), as
  `scripts/renoise-check` does. mph refuses to render while a Renoise it didn't
  start is open, and quits the one it started once a command's renders are
  done (REQ-REN-03, Dean 2026-11-29). Render several takes in one command,
  so Renoise starts once for them all:
  `uv run mph bench render BM-A BM-B ... --engine renoise --variant renoise`.
  If a Renoise is open before you start, ask Dean before quitting it: the
  check and renders can't tell it from Dean's own.
- A Renoise that had to be killed (a take stopped mid-render doesn't answer
  the quit) opens next time on its crash-recovery prompt, which blocks every
  later take: the job times out after 600 s and the quit reports "User
  cancelled (-128)". Before the next take, move
  `~/Library/Preferences/Renoise/V3.5.4/CrashBackup.log` into mph's scratch
  folder (2026-12-12). A whole-track take that crawls (each full-length
  render over 10 minutes) means Renoise is napping: `ps -o pri` shows 4, not
  97; mph's launch flag prevents it since 9577ef3.
- Before a long render (a whole track, a mac-check), check that the Mac will
  stay awake:
  - the power source, with `pmset -g batt`;
  - the lid, with `ioreg -r -k AppleClamshellState -d 4 | grep AppleClamshellState`.
  A closed lid puts the MacBook to sleep whatever `caffeinate` holds, unless
  it's on the charger with an external display, and sleep pauses the render.
  `caffeinate` stops only idle sleep. So ask Dean to leave the lid open, on
  the charger for a long run, and run the render under `caffeinate -dims`.
  Booth's browser tests need the lid open too: with it closed, Chrome plays
  nothing and pages time out, which says nothing of the code (2026-12-30).
  When a take runs long, check `pmset -g log | grep -E ' (Sleep|Wake) '` to
  see whether the Mac slept (2026-12-12).
- `uv run mph match analyse|check|run FILE` fits a synth to a recording
  (the `remix` skill says how). Run it from a worktree, like a render. A run
  keeps its sounds in `data_dir/matches/PROJECT/MATCH/TIME/` (two to five
  short WAVs) and, once a newer run finishes, only its `report.json`. A
  reference may be private: never copy `reference.wav` anywhere.
- **Disk.** The Mac's disk was nearly full through November 2026 (3.8 GiB free
  on 2026-11-22) and had 49 GiB free on 2026-12-22. Check `df -h ~` before any
  long render or mac-check, and stop and tell Dean the numbers if a job won't
  fit. Sizes at 96 kHz float:
  - a block of about a minute peaks under 1.1 GB;
  - a whole 8-minute track keeps about 0.37 GB per stem plus the master, and
    a SuperCollider take peaks near twice that, with three 10-channel work
    files;
  - Acid clave, 38 voices over 5:30 at 48 kHz, peaks near 11.4 GB in full and
    keeps 5. A release with its stems adds those of its 14 synths (1.8 GB unpacked).
    A render in SuperCollider that the disk has no room for says so before it starts
    (REQ-TRK-06);
  - estimate from the newest render folder of the same benchmark.
- A mac-check of a branch older than PR #62 leaves about 2.5 GB in
  `$TMPDIR/pytest-of-dean`; clear it afterwards.
- Space outside mph's data folder (uv's and Homebrew's caches, other apps) is
  Dean's: Dean chose to keep those caches (2026-11-10), so don't offer to
  clear them again.

## Remote Control habits

- A session spends Claude usage while it waits, and a long tool can stall when
  the account hits its limit. Keep each step short, run long tools in the
  background, and report after each step.
- Send results word for word where the details matter (failure messages,
  device reports, measurement names), with log paths. Don't summarise the
  evidence away.
- Messages to a running session go through the thread's Remote Control
  instructions, which also wake a session that is waiting; its notes come
  back as messages. Start only one session per thread.
- A thread starts a session from a message Dean wrote in it (the one it is
  answering, or an earlier one it names), and the session takes any
  go-ahead from that message's words. So start a step that needs Dean's
  approval from the message where Dean typed it.
- Give each request its own gate: what to run, what to send back word for
  word, and what to do on a pass and on a fail (for example: render only if
  the check passes, otherwise stop with nothing rendered).
