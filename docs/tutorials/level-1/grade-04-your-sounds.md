# Level 1, grade 4: Bring your own sounds

Point mph at your sample folders, build its catalogue, search it, and hear
the benchmarks play your sounds. Then fill what your library lacks with
free sounds from the web.

**You need:** [grade 3](grade-03-the-examples.md), and a folder of
samples. Free sounds from Freesound need a free account and keys
(step 8); the Internet Archive needs none.

## 1. Point mph at your samples

In `~/.config/mph/config.toml` ([grade 3, step 7](grade-03-the-examples.md#7-choose-which-examples-are-on)),
add one `[[sources]]` table for each sample folder:

```toml
[[sources]]
id = "dj-samples"
kind = "local"
path = "~/Music/samples"        # read-only: mph never writes inside it
license = "commercial-pack"
```

What you need to know:
- Sources are read-only: mph never writes, moves or converts anything
  under them (REQ-CAT-01). Everything it makes goes in its data folder,
  which may not sit inside a source (REQ-CFG-04).
- `license` says what you may do with the sounds. A render that plays one
  marked `commercial-pack` is `licence:private`.
- Dean's own config is an example: [examples/config/dean.toml](../../../examples/config/dean.toml).

`uv run mph doctor` checks the new config and each source's path.

## 2. Scan

```sh
uv run mph catalogue scan
```

The scan reads every audio file's name, folders and what the file says
about itself (its tags, and the loop and sampler chunks some packs write),
and labels the sound from them. It knows a file by its contents, so a
moved or renamed file isn't scanned again, and a second scan only looks at
what changed. `--source ID` scans one source.

## 3. Analyse

```sh
uv run mph catalogue analyse
```

The analysis measures what the names can only suggest: tempo, key,
loudness, length, and whether a sound is a one-shot, a loop or a longer
phrase. It is cached, so it runs once per sound. A library of about 4,000
sounds takes a while the first time; `--role kick` or `--limit 100`
analyses part of it first.

More: [spec/components/catalogue.md](../../../spec/components/catalogue.md),
and the analysis stack in
[ADR-0008](../../../spec/decisions/ADR-0008-audio-analysis-stack.md).

## 4. See what you have

```sh
uv run mph catalogue stats
```

Counts by pack, format and role. A role is what a sound is for in a
track: `kick`, `hat`, `hat_open`, `clap`, `bass` and so on.

## 5. Search

```sh
uv run mph catalogue search --role hat --bpm 128 open
uv run mph catalogue search --role bass --form loop --key "A minor" --limit 5
```

Hard filters (role, tempo with half and double time, key with its
neighbours, form, loudness, length, licence) narrow the list, and the
words must appear whole in the path or labels. Each hit says its score
and why.

What you need to know: names are hints and measurements are evidence
(REQ-CAT-03). A role from a file name counts 0.6 and from its folders 0.5
and 0.4; what the analysis measured wins. So within a role most hits score
the same, and the order alone doesn't pick a sound: your ear or a
measurement does.

## 6. Look at one sound in full

```sh
uv run mph catalogue sound 86b297
```

Give a hash, the first 6 or more characters of one (search prints them),
or a path. It prints every label with where it came from and how sure it
is, the files, the analysis, the licence and the renders that used it.

## 7. Browse, play and layer

```sh
uv run mph app /sounds
```

Booth's Sounds view searches the catalogue by words and filters (role,
tempo, key, form, length and loudness) and plays each sound; the address
keeps your search (REQ-UX-11). Each sound's + adds it to the selection
beside the list, which plays them in order or together, each at its own
level, and stays there when you reload or move on (REQ-UX-12).

- A sound's page shows everything mph knows about it, the same as
  `mph catalogue sound`, and how mph made it, step by step, each step with
  its own play button (REQ-UX-13).
- "Made by mph" lists every sound mph cut or parted into stems, the newest
  first (REQ-UX-14).
- In a list, ↑ and ↓ move through the sounds, Space plays one, `a` adds it
  to the selection and `l` opens how it was made.
- The header's search finds sounds too, and the first 8 characters of a
  sound's hash open its page.

![Booth's Sounds view, with the demo library](../../images/booth-sounds.png)

The old page, `uv run mph catalogue browse`, works until Booth replaces it
(slice 5 of issue #31).

## 8. Hear the benchmarks play your sounds

```sh
uv run mph bench render BM-DRUM-02 --variant supercollider
```

Each voice now asks your catalogue for its role, and plays the best match
instead of a synth. The report says which sound each voice took and why.

What you need to know:
- Hats, shakers and cymbals must hiss: one that rings at a few sharp
  pitches is passed over (REQ-BEN-05).
- Every sound is matched to its role's level, whatever level its pack
  chose (REQ-BEN-09).
- A take you passed keeps the sounds you heard (REQ-BEN-15). A take you
  haven't passed renders again when it would pick other sounds, and says
  so: "it would choose other sounds now".

## 9. Fill what your library lacks

```sh
uv run mph projects fill
```

lists every voice of the projects that are on that has no sound in your
catalogue, and what it plays meanwhile. Nothing is downloaded until you
add `--yes`. To fetch from Freesound, make an app at
<https://freesound.org/apiv2/apply/>, then:

```sh
uv run mph secrets set freesound        # asks for each field, and says where to find it
uv run mph catalogue auth freesound     # once, in a browser: original files, not previews
uv run mph projects fill --yes
uv run mph projects fill drum-patterns --yes --from archive --limit 3
```

It makes one search per missing kind of sound, takes only CC0, public
domain and CC-BY sounds of the right length, labels each with the role it
was found for, and analyses it. The Internet Archive (`--from archive`)
needs no keys. Recordings, such as a song's stems, can't be replaced by a
placeholder.

A score can also name the very sound it wants
([grade 5, step 7](grade-05-your-first-score.md#7-pin-a-sound-you-like)).
Those need no search: `mph projects fill acid-clave --yes` fetches the
spoken words, the strings, the upright bass, the saxophone and the rest of
[Acid clave](../../../examples/projects/acid-clave/README.md)'s recordings by
their numbers on Freesound, so you hear the ones it was made with. Until then
mph's own synths play their parts.

More: REQ-PRJ-05 in
[projects.md](../../../spec/components/projects.md#req-prj-05-placeholder-sounds-from-free-sources).

## 10. Fetch sounds by words, and credit them

```sh
uv run mph catalogue fetch freesound djembe solo --clear-only --limit 5
uv run mph catalogue fetch librivox sermon --limit 2
uv run mph catalogue credits
```

`fetch` downloads from Freesound, the Internet Archive (`archive`) or
LibriVox (spoken word), with each sound's licence. `--clear-only` keeps
to CC0, public domain and CC-BY. `credits` lists who made each downloaded
sound and its licence: a CC-BY sound needs its credit wherever you publish
a render that plays it.

## 11. Keep keys in the Keychain

```sh
uv run mph secrets list
```

shows which credentials are set, never their values. Passwords and API
keys live only in the macOS Keychain, never in a config file, the repo or
a log (ADR-0005). `uv run mph secrets delete freesound` removes them.

More: [spec/components/secrets.md](../../../spec/components/secrets.md).

## You can now

- catalogue your sample folders without changing them
- search them by role, tempo, key and words, and read what mph knows of a
  sound
- hear benchmarks play your sounds, and fill gaps with free ones, credited

Next: [grade 5, write your own groove](grade-05-your-first-score.md).
