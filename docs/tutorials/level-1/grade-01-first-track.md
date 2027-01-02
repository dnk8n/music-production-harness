# Level 1, grade 1: Your first track

From a Mac with nothing installed to an 8-minute Detroit techno track in
your Documents folder: the free remix of Love Train, with every sound
synthesised and a master made for the club. It takes about 15 minutes,
most of it waiting.

**You need:** a Mac with Apple Silicon, [Homebrew](https://brew.sh), and
about 8 GB of free disk while the whole track is delivered (it keeps about
2.6 GB).
**Before this:** nothing. With Claude Code, one prompt can do this grade
and make a track in a genre you name instead: [level 3, grade 1](../level-3/grade-01-one-prompt.md).

## 1. Install the tools

A render needs three tools: uv runs mph and fetches its Python, FFmpeg
reads samples and decodes renders for the browser, and SuperCollider makes
every sound of a SuperCollider take.

```sh
brew install uv ffmpeg git
brew install --cask supercollider
```

There is nothing to build: the first `uv run mph ...` sets up Python and
mph's packages. Renoise, the one paid tool, is optional. Without it every
take renders in SuperCollider ([grade 8](grade-08-renoise.md) adds it).

More: [getting-started.md, step 2](../../getting-started.md#2-install-and-connect).

## 2. Clone the repo and ask the doctor

```sh
git clone https://github.com/dnk8n/music-production-harness.git
cd music-production-harness
uv run mph doctor
```

The doctor lists every tool and setting mph knows, whether it works, and
the fix for each problem. A ✓ is fine, a ✗ is something a render needs, a !
is optional and a - doesn't apply on this computer. It only reads, so run
it whenever something seems off. To install one tool, `uv run mph install
NAME` prints its steps, and `--yes` runs the ones that can run unattended:

```sh
uv run mph install supercollider
```

More: [spec/components/doctor.md](../../../spec/components/doctor.md).

## 3. Render a short pattern first

A 17-second Jersey garage drum pattern checks that everything works, in
under a minute:

```sh
uv run mph bench render BM-DRUM-02 --variant supercollider --stems
```

It prints the sound each voice played (with no samples yet, each drum is a
SuperCollider synth: "synth fallback"), then each measurement with a ✓ or
a ✗: every hit's timing to the millisecond, the swing, the closed hat
cutting the open hat short, and a second render that must match the first
bit for bit. The last lines give the loudness, the licence marker and the
folder it wrote.

What you need to know:
- A **benchmark** (`BM-DRUM-02`) is a short render with a written "what to
  hear" and automated measurements. A **take** is one way of making it,
  such as `supercollider` or `renoise`. `--variant` renders just one take;
  without it, every take that can render here does.
- `--stems` renders the take in full: each voice alone too, which those
  measurements read. Without it a render is a **trial**, the master alone, to
  listen to (REQ-BEN-26). A trial of a whole track takes a fraction of the
  time, so that is how you try things out.
- `licence:clear` means every ingredient may be published, and
  `licence:private` means something in it may not, such as a commercial
  sample (REQ-MST-04).
- Renders repeat: the same score makes the same bytes, which is what lets
  a change be heard as the change ([ADR-0016](../../../spec/decisions/ADR-0016-repeatable-by-default.md)).

More: the [glossary](../../../spec/glossary.md), and what a report holds,
REQ-BEN-03 in [benchmarks.md](../../../spec/components/benchmarks.md#req-ben-03-benchmark-qa-report).

## 4. Render the whole track

```sh
uv run mph bench render BM-LTFS-05
```

BM-LTFS-05 is the whole of
[Love Train remix 1 for everyone](../../../examples/projects/love-train-remix-1-free-synthesised/README.md):
240 bars at 120 BPM, with a synthesised 909 kit, bass, stabs, strings and a
train horn, played rather than programmed. Without Renoise you get its
`supercollider` take, and the Renoise takes are skipped with a line that
says so. It takes a few minutes at most, and the folder it names holds the
track, `BM-LTFS-05.aiff`, ready to play.

What you need to know:
- The take is mastered for a DJ playing it out on club gear: about
  -11 LUFS, true peaks under -0.3 dBTP. mph masters a SuperCollider take
  itself, its own limiter last (REQ-MST-06, REQ-MST-08).
- A line for its **shape** says how its loudest minute is spread, with a word
  for what is out of line, such as thin or narrow (REQ-MST-11).
- Keep the Mac awake and on the charger: sleep pauses a render
  ([reference-mac.md](../../reference-mac.md#how-long-things-take-and-how-much-space)).
- A take that passed isn't rendered again until something it depends on
  changes. `--force-rerender` renders it anyway (REQ-BEN-14).

## 5. Deliver it to your Documents

```sh
uv run mph deliver BM-LTFS-05
```

This is the last step for a finished track. It takes the render you just heard,
stops if one of its checks failed, and writes what the track is into its file (title,
tempo, key), for a DJ's player to show. Then it saves it with all that made it, as a
bundle: a folder in `~/Documents` named "BM-LTFS-05 Remix 1 for everyone, the whole
track (in SuperCollider)", with the finished file in it. `--to FOLDER` saves it
somewhere else, `--stems` adds each voice on its own, which renders them all first,
and `--audio-only` saves just the file:

```sh
uv run mph deliver BM-LTFS-05 --to ~/Music/mph --audio-only
```

Only a mastered track can be delivered. `uv run mph bench export BM-DRUM-02` saves a
copy of anything else, or of a trial, as it stands.

mph keeps only the newest render of each take, and makes it again when
needed ([spec/components/retention.md](../../../spec/components/retention.md)),
so save what you want to keep. Neither command writes over another take: one
with the same name is saved beside it as "name 2".

More: REQ-MST-02 and REQ-MST-12 in
[mastering.md](../../../spec/components/mastering.md#req-mst-02-one-command-hands-over-a-finished-track).

## 6. Look inside the bundle

| In the bundle | What it is |
|---|---|
| `Loco Motion (Club master).aiff` | the finished track, under the title Dean gave it, 48 kHz / 24-bit: the one conversion from the render (ADR-0003) |
| `master.wav` | the master, 32-bit float at the render's own rate |
| `stems/` | one stem per voice, like the master, if you asked for them with `--stems` |
| `sounds/` | each synth's sound on its own, as the take played it |
| `report.json` | every measurement, every sound and why it was chosen, the commit that rendered it |
| `supercollider/` | the take as SuperCollider code: `sclang BM-LTFS-05.scd` there renders it again without mph (REQ-BEN-23) |
| `project/` | the project as it was rendered, to render it again with mph |
| `README.md` | what each file is, and how to open, change and render it again |

A Renoise take's bundle holds its song, `BM-LTFS-05.xrns`, in place of
`supercollider/`.

Every sound of this track is synthesised, so nothing of it is private. A track that plays
recordings is delivered without them until you say that you may pass them on, which
[grade 6](grade-06-a-whole-track.md#8-release-it) shows. More: REQ-FBK-09 in
[feedback.md](../../../spec/components/feedback.md#req-fbk-09-save-a-copy-of-a-take-as-a-bundle),
and REQ-REL-11 in
[release.md](../../../spec/components/release.md#req-rel-11-one-list-says-what-goes-into-a-release).

## 7. See where mph keeps things

```sh
uv run mph status
```

One screen: the config files in use (none yet, so the built-in defaults),
the data folder, sample sources, the projects that are on, the audio
policy, the mastering targets, disk use and a health summary.

Your clone holds only text. Renders, the catalogue (with your ratings) and
downloads live in the data folder, `~/Library/Application Support/mph`.
The [table in getting-started.md](../../getting-started.md#where-things-are)
says what lives where and what to back up.

## You can now

- install mph and check a computer with `mph doctor`
- render a benchmark, or one of its takes, as a trial or in full, and read
  its measurements
- deliver a finished track, and know what each file in its bundle is for

Next: [grade 2, listen, compare and rate](grade-02-listen-and-rate.md).
