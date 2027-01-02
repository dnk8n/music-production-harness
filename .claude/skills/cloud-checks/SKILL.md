---
name: cloud-checks
description: Change and check this repo in a cloud (Linux) copy, before anything runs on Dean's Mac. Covers setting up the sandbox, real SuperCollider without a display, which tests run where, the spec gate's traps, dependency bumps, and making pictures for the docs.
---

# Check changes in a cloud copy

Code is changed and checked in a cloud copy of the repo, on its own branch
cut from the latest `main` (REQ-PRC-06, CLAUDE.md rule 4). Only what needs
Renoise, Demucs, the Keychain or Dean's samples waits for Dean's Mac (the
`mac-work` skill).

## Set up once per sandbox

```sh
scripts/cloud-check --setup        # as root (sudo if you aren't): apt installs
                                   # SuperCollider, LuaJIT, SoX, FFmpeg; then every check
uv run pre-commit install          # the git hooks
```

On the cloud environment music-production-harness (Dean, 2026-12-26), its
setup script has already run the apt step of `--setup` and built rtk (below),
and keeps the result between sessions, so only `uv run pre-commit install`
is left to do. A thread on another environment does both.

`scripts/cloud-check` runs every pre-commit hook, then every test but the
macOS ones, real SuperCollider included, one test at a time: nobody has
tried its real SuperCollider tests side by side yet. That way the Linux
tests alone took 13:29 on 2026-12-25. CI runs the same hooks but leaves out
the tests marked `tools`, and runs the rest side by side, as the push hook
does (REQ-ENG-12): about 4.5 minutes in a cloud copy with four cores.

sclang is a Qt app. With no display, and as root, it needs these, which the
script sets; export them yourself before running `tools` tests by hand or
`git push` (the pre-push hook runs the tests):

```sh
export QT_QPA_PLATFORM=offscreen QTWEBENGINE_CHROMIUM_FLAGS=--no-sandbox \
  QTWEBENGINE_DISABLE_SANDBOX=1 XDG_RUNTIME_DIR=/tmp/runtime-$(id -un)
mkdir -p "$XDG_RUNTIME_DIR"
```

The same settings run a take's own code (REQ-BEN-23): `sclang <id>.scd` in
a SuperCollider render's `supercollider/` folder renders it without mph,
which the `tools` tests check against the take's master. For a take mph's
limiter mastered, compare `limiter.to_loudness(mix, ...)` with `master.wav`
after rounding it to 32-bit floats, as `audio.write_float` does: the limiter
works in 64, and unrounded it misses by up to half a 32-bit step (3e-8),
which once looked like a difference between the code and mph (2026-12-13).
It prints harmless `FAILURE IN SERVER /n_set ... not found` lines, as the
bundle's README says.

### rtk, for shorter output (REQ-PRC-09)

Where `rtk` is on the PATH, `.claude/settings.json` hands each Bash command
to it through `scripts/rtk_hook.py`, so test runs, lint, pre-commit and `git
status` come back short; file reads, searches, diffs, `git log` and `ls`
don't go to it. Threads on the cloud environment music-production-harness
have rtk from its setup script; elsewhere a sandbox has none. The sandbox's
network refuses rtk's release downloads, so build the Apache-2.0 edition
from its source, at a release (4 to 6 minutes on four cores; `cargo install
rtk` would fetch another project of that name):

```sh
cargo install --locked --git https://github.com/rtk-ai/rtk --tag v1.4.0 \
  --no-default-features rtk
rtk telemetry status    # "this build has no telemetry endpoint"
```

A cut output ends with `[full output: rtk recall ID]`: `rtk recall ID`
prints the rest. `rtk bypass COMMAND` runs one command without rtk, and
`MPH_RTK=0` turns the hook off. `rtk gain` shows what it saved, for the
trial's numbers (docs/research/agent-output-tools.md).

## While you work

- Run what you changed first, then the whole suite once:
  `uv run pytest -q tests/bench/test_projects.py`, then `scripts/cloud-check`.
  After a failure, re-run only the failing tests until they pass. The Linux
  suite as the push hook runs it:
  `uv run pytest -n auto --dist worksteal -m "not macos and not tools and not browser"`.
- Tests run side by side (REQ-ENG-12), so a test shares nothing outside its
  own `tmp_path` with another: no file in the repo or in a fixed place, no
  fixed port (Booth's tests serve on port 0), and nothing a test before it
  left. A session fixture runs once in each worker. Each worker's numpy keeps
  to one thread (`tests/conftest.py`): with a thread per core in every
  worker, OpenBLAS's spinning threads made the suite twice as slow (#109).
- When a test is slow, look at what it repeats before what it renders: the
  ten slowest of 2026-12-25 rendered no more audio than they needed, but one
  worked out an 8-minute track's notes again for each voice, the demo library
  made every drum hit again for each take, and the fake Surge XT played all
  three of its oscillators for every note (#109).
- `uv run mph spec check` before every commit. Two traps:
  - every ID it sees must exist in the spec, in code, tests, docs, example
    projects, skills and scripts alike. A made-up benchmark id in a test or
    a doc must end in `-00` (`BM-OWN-00`), which marks it as a placeholder,
    or be in an area that starts with `DEMO`, as the demo library's are
    (`BM-DEMO-01`, `BM-DEMOT-05`);
  - a requirement in a `built` spec file with `Verify: test` needs a test
    marked `@pytest.mark.req("REQ-...")`.
- Unit tests use the fakes in `tests/fakes.py`: no real apps, Keychain or
  network. The sandbox can't reach Freesound or the Internet Archive anyway.
- A test that changes which projects are on gets them put back by the
  autouse fixture in `tests/conftest.py`.
- Lua tests prefer LuaJIT, Renoise's own Lua, and skip without it.
- Booth's tests are in `tests/app/` (spec/components/companion-app.md,
  REQ-APP-23). The ones marked `browser` drive Google Chrome through
  Playwright, or Playwright's Chromium where there is no Chrome
  (`uv run playwright install chromium`), and skip with neither; CI sets
  `MPH_BROWSER_REQUIRED=1` so that they fail instead. The push hook and CI's
  main job leave them out, so run them before pushing a change to Booth:
  `uv run pytest -m browser` (under a minute). They use the demo library
  (`mph app --demo`), fail on anything the page logs to the console
  (REQ-APP-24), and the journeys among them (`e2e`) follow the spec's steps.
  Booth's pages allow no `eval`, so a test's `wait_for_function` takes a
  function (`"() => ..."`), never a bare expression, which Playwright would
  evaluate in the page and the CSP refuse. Playwright won't click a button
  marked `aria-disabled`: click it with `force=True` to check what it says.
  Long work in the demo (Finalize, drawing covers, a take's render) waits at
  each step for `library.runner.tools.pace`, so a test can look at the page
  half way; `tools.breaks = "Renoise isn't open"` makes a render fail, and say
  so. The header asks about long work by itself while it goes on, so a test
  that makes Booth stop answering refuses `/work` too, not only the view's own
  progress. To see Health checking, a test gives the Booth a doctor that
  waits (`tests/app/test_journeys_inbox.py`).
- When mypy says a module has no attribute that it plainly has (`Module
  "mph.app" has no attribute "demo"`), its cache is stale: `rm -rf
  .mypy_cache` and run it again. CI starts with no cache.
- Dean's own browser is Firefox, and a Mac comes with Safari, so CI runs those
  tests in Firefox and in WebKit, Safari's engine, too. `MPH_BROWSER=firefox`
  or `webkit` does so here, once `uv run playwright install firefox webkit` has
  fetched them. Where the network refuses that, Playwright's own image has
  them: unpack `ms-playwright/` from the largest layer of
  `mcr.microsoft.com/playwright/python:v<Playwright's version>-noble` into a
  folder, and name it in `PLAYWRIGHT_BROWSERS_PATH`. The registry answers
  without a login: `/v2/playwright/python/manifests/v<version>-noble-amd64`
  (with `Accept: application/vnd.oci.image.manifest.v1+json`) lists the
  layers, and piping the largest blob, `/v2/playwright/python/blobs/<digest>`,
  through `tar -xz --wildcards 'ms-playwright/firefox*'` takes Firefox alone
  (322 MB, 2026-12-25), and adding `'ms-playwright/webkit*'` WebKit too (301 MB
  more; both in under 20 seconds). `uv run playwright install-deps webkit` installs
  WebKit's libraries, and Firefox's player needs a sound card, or one that
  plays to nobody: `apt-get install pulseaudio`, then
  `pulseaudio -D --exit-idle-time=-1`, again after each restart of the
  machine. When Firefox says that a sound "could not be decoded", it found no
  such server: name its socket (`ls /tmp/pulse-*/native`) in `PULSE_SERVER`.
- Firefox gives a page a `focus` event of its own as it opens, while the page
  is still loading, and Booth looks again on focus (REQ-UX-03). So a test that
  holds a request Booth makes by itself routes it before `page.goto`: routed
  after, a look the page started on its own went first, and the test's was
  ignored while it was on its way (CI, 2026-12-25).
- Firefox and WebKit break off a request still on its way as soon as the page
  asks for another (`page.goto`, `page.reload`) or closes, and htmx logs that as
  an error, which fails the console check; Chrome waits for the next page, so
  it passes there. So Booth calls off htmx's reads when a page is left
  (`beforeunload` and `pagehide` in `app.js`), and a form's answer carries the
  header's line of long work in the same answer, as a partial, rather than
  asking for it after (CI, 2026-12-25). Once a read ends, called off or not,
  htmx sends the one that waits behind it, so Booth calls off what starts in the
  next quarter of a second too. In Firefox that failed about one leave in 60, and
  one CI run (2026-12-30). `test_leaving_a_page_calls_off_what_it_still_asks`
  holds such a request with `page.route`, with another behind it, and leaves.
- A score made only of synths (the free remix, BM-LTFS-01 to 05) renders
  here for real: `uv run mph bench render BM-ID --engine supercollider`.
  With no config it uses built-in defaults and a data folder under
  `$HOME/Library/Application Support/mph`; point `HOME` at your scratchpad to
  keep it there. That is a trial, the master alone (REQ-BEN-26), and `mph deliver`
  hands it over as it is: a block takes under a minute and a whole track of 5 to 8
  minutes 2 to 3. With `--stems`, which renders each voice and runs every check, a
  block takes 1 to 2 minutes and a whole track 5 or more. If
  one takes far longer, `uv run --with py-spy py-spy dump --pid
  PID` shows where: per-hit work on a whole stem is the usual cause (the
  choke check took 17 minutes of a whole track until it cut before mixing
  to mono).
- Renders that don't wait for each other run side by side, each with
  `OPENBLAS_NUM_THREADS=1`, as the tests have it: two blocks with stems took 10 seconds
  so, and over 110 without, each render's maths threads in the other's way (2027-01-02).

- Recordings from Freesound can be played here without keys: a sound's preview is
  at `cdn.freesound.org` once the environment allows that host. The address on the
  sound's page has two numbers, the sound's and its uploader's, and that is all it takes:

  ```sh
  uv run python scripts/freesound_previews.py SCRATCH/data 50722_179538 86660_14771:cc-by
  printf '[paths]\ndata_dir = "SCRATCH/data"\n' > SCRATCH/config.toml
  uv run mph --config SCRATCH/config.toml bench render BM-RAVE-01 --variant supercollider
  ```

  A score that says a sound came `from = "freesound 50722"` then plays it, whichever file
  of it the score pins. Give the licence its page says. Once the Mac has fetched the
  originals, pin those, but for an MP3's: previews are lossy. Then render the track from
  them on the Mac, and read what played: three faults that no test and no cloud render
  showed came out that way (2026-12-30). A `start`, a `cuts` and a level found on a
  preview hold on its original (18 of 18 measured on 2026-12-30 started together to
  0.02 ms and were as loud to 0.2 dB, REQ-BEN-16).
- To let Dean hear work while the Mac is out of reach, render it here and share it in the
  thread. What Dean wants is a finished track for a club, with its sub bass and everything
  that goes with it, mastered: two patterns alone, as MP3s balanced for a phone, got "These
  don't cut it" (2026-12-26). Before sharing a render:
  - Read what it played, not only its checks. Each voice is listed with its sound: one the
    score pins says `picked`, and anything else says what plays instead and why. Two tracks
    went to Dean without their crash because nobody read that line.
  - Read its `shape` (REQ-MST-11). It had called both patterns empty, one thin and the other
    narrow, before Dean did.
  - Where a brief made it, hold it against the take most of its parts are from, role by
    role, both rendered with `--stems`: `uv run python scripts/take_compare.py BM-ID
    BM-RAVE-01 --take supercollider --target-take supercollider` (REQ-MIX-05). A role more
    than 3 LU from there is a part with a wrong level, or an accent on every note.
  - Put it beside a master Dean loves, in numbers. A sound tagger is a second ear: YAMNet
    heard "Video game music" in strings stretched too far, and leaving out one stem at a
    time showed which it meant. It runs outside the repo's own environment, with
    `uv run --no-project --with ai-edge-litert`, on 0.98 s of mono at 16 kHz at a time;
    `storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/latest/yamnet.tflite`
    is 4 MB, with the 521 names zipped inside it.
  - Share the master as a FLAC, checked bit for bit, and as a 320 kbps MP3 whose own true
    peak has been measured, since encoding raises it. Put the credits in both files' tags.
    The project's shared folder adds a tag of its own to a media file, so compare the
    decoded sound (`ffmpeg -i FILE -map 0:a -c:a pcm_s24le -f md5 -`), not the bytes.
  - Say what was judged by measurement and not by ear, and what stands in for what.
- A real recording is a check of its own: the first live kit chopped here showed where mph cut
  a chop's slices (REQ-BEN-27). To stand one in for a sample of Dean's, catalogue it under that
  hash in a scratch data folder, as what the file really is: a stereo break catalogued as mono
  plays its left side alone.
- Setart runs here for real: `uv run mph cover BM-ID` fetches it from GitHub into the
  data folder and draws six covers in about ten seconds, and `[artwork] ref = "BRANCH"` in a
  scratch config tries a branch of it. Don't use `--offer` here: it opens a pull request on
  a public repository from whoever `gh` is signed in as. `tests/fake_setart.py` stands in for
  GitHub in tests.
- To hear what a mix lacks, look at the report's `shape` before turning anything
  (REQ-MST-11), and measure it beside every master Dean loves, not one or two: against
  two of them the low end looked like Acid clave's fault, against all of them it was the
  gaps between its hits (docs/research/warmth-and-depth.md has the bands and the
  numbers). A master can't fill a hole that nobody plays in.
- Read a finished master with a second true-peak meter, such as ffmpeg's: `ffmpeg -i
  FILE -map 0:a -af ebur128=peak=true:framelog=quiet -f null -`. Where it reads over
  0.2 dB more than mph's, something loud sits just under half the rate (REQ-MST-08).

## Dependency bumps

- Dependabot's PRs each change the same lines of `uv.lock`, so the second
  one conflicts. Take its line in `pyproject.toml` and run
  `uv lock --upgrade-package NAME==VERSION` rather than mending the lock by
  hand, then check that each package's entry matches Dependabot's.
- Lock with a uv at least as new as Dependabot's, or the lock's `revision`
  goes back (a sandbox's uv 0.11 wrote 3 where Dependabot writes 5,
  2026-12-18). If `uv self update` refuses, `pip download uv` fetches the
  newest wheel, and the `uv` inside it runs once unzipped.
- Read the release notes for what a bump asks of us: the labeler's v7
  renamed an input, which no check showed until the labels workflow got a
  dry run on pull requests (REQ-PRC-04).
- To show that a library bump changes no sound, render a block from a
  worktree of `main` and from the branch, each with its own `HOME`, and
  compare every file: `mph bench render BM-LTFS-01 --engine supercollider --stems`
  takes under a minute, both land in a folder named by the same digest,
  and only `report.json`'s commit and time should differ.

## Before pushing

- Nothing binary but small images in `docs/images/` (REQ-ENG-10), no audio,
  no Renoise songs, no secrets, local config or catalogue (CLAUDE.md rule 13).
  The `no-audio` and `no-binaries` hooks refuse them; when they print
  "(no files to check) Skipped", nothing matched, which is the pass.
- Changing a file the render gate hashes (`rerender.CODE`, such as
  `bench/score.py`) makes every unresolved or unrated take render once more
  on the next `render --all`. Say so in the PR, with how long the big ones
  take (docs/reference-mac.md).
- Then the Mac: `scripts/mac-check origin/<branch>` for anything that touches
  renders, the Renoise bridge or the Keychain, and `scripts/renoise-check`
  for the bridge (the `mac-work` skill).
- Don't change the checkout while a push runs: the pre-push hook's tests
  take about 4.5 minutes, pre-commit fails a hook when files change under it
  ("files were modified by this hook"), and a retry stashes the changes
  away until it ends. To keep working, push from a clean worktree of the
  commit instead: `git worktree add --detach <scratch>/push-wt HEAD`, then
  `git push origin HEAD:<branch>` from there (2026-11-30). Never skip the
  hook with `--no-verify`.

## Pictures for the docs

Only for the docs, only in `docs/images/`, under 500 KB, and never with
private details (paths, names of Dean's files, ratings text). Make them from
demo data in the sandbox:

1. For Booth, `uv run mph app --demo --no-open` serves a made-up library
   with every kind of take, rating and idea (REQ-APP-25). Its covers are
   made up too: for Setart's own, run `covers.choices` on the demo's track
   with a real `SubprocessRunner` first. For the old page,
   point `MPH_CONFIG` at a throwaway config whose `data_dir` is in a scratch
   folder, render or fake what the page should show, and run
   `uv run mph bench serve --no-open --port 8765`.
2. Screenshot with Playwright at `device_scale_factor=2`.
3. Shrink: `convert in.png -resize 50% +dither -colors 128 PNG8:out.png`
   (ImageMagick; `+dither` keeps flat colours flat).
