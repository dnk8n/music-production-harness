# Releasing a finished track

**Status:** built

A track that Dean likes becomes a release: the file a DJ's player reads, the text its
Bandcamp page needs, a cover that belongs to it, and what made it, in one zip that can be
passed on. One list says what goes into it. What doesn't, such as the recordings that the
track plays, stays where it is, and mph says where that is.
Booth's Finalize form asks for what only a person can say (REQ-UX-18), and `mph deliver`
and `mph cover` do the work, so the command line and Booth give the same files. What the
file itself says and what a master is checked for are in [mastering.md](mastering.md).

Implementation, in `src/mph/bench/`: `handover.py` (`mph deliver`), `delivery.py` and
`packing.py` (what it saves), `played.py` (the sound files a take played), `sharing.py`
(what is private), `contents.py` (the list of what goes in), `excluded.py` (what didn't, and
its playlist), `releases.py` (what was typed), `credits.py` and `bandcamp.py` (the text),
`own.py` (a version finished by hand), and `arrangement.py` and `covers.py` (`mph cover`);
`src/mph/catalogue/shares.py` (the user's word); `src/mph/m3u.py`; `src/mph/setart.py`; and
Booth's form in `src/mph/app/finalize.py`, `finalize_contents.py` and `finalize_form.py`.

## The export

### REQ-REL-01: A finished track leaves in one file
`mph deliver ID --zip` saves what it hands over (REQ-MST-02) as one compressed file in the
folder asked for, named for the title and mix: `Acid clave (Club master).zip`. Unpacked it
is one folder of the same name:
- the finished file, tagged for a DJ's player (REQ-MST-12);
- `Bandcamp.md`, the text for its page (REQ-REL-02);
- `Cover.jpg`, its artwork at full size, when it has one (REQ-REL-06);
- of the take's bundle (REQ-FBK-09), what its list says (REQ-REL-11): its README, project,
  code or song, sounds and master, and its stems when they are asked for (`--stems`,
  REQ-MST-02).

The zip is written under a temporary name and renamed when it is whole. It never replaces
a file: a second one is "name 2". When the folder can't take it (no room, no access, a drive
that was taken out) mph says why in a line and leaves nothing half made. Without `--zip` the
same files are saved as a folder.
- **Why:** Dean, 2026-12-23: "export a copy of the full project 'finalized'", which "goes
  as a compressed file to a destination of their choice". Stems are most of a zip, and not
  everyone wants to pass them on. With all of its 38 stems and its recordings, Acid clave's
  was 1.2 GB (5.3 GB unpacked) and took 41 seconds; without the stems 0.4 GB and 14 seconds.
  Both opened with a double-click, and fit on a stick for a CDJ, where FAT32 holds no file
  of 4 GB (Dean's Mac, 2026-12-23). With what may be passed on it is 0.2 GB, or 0.5 GB with
  the stems of its 14 synths (a cloud copy, 2026-12-25).
- **Verify:** test

### REQ-REL-11: One list says what goes into a release
Everything that a release can hold is a row of one list, and every row is either in the
bundle or excluded from it:
- **the track**: the finished file and a README, the text for its Bandcamp page, and its
  cover;
- **what made it**: the master before delivery, the Renoise song or the SuperCollider code,
  each synth's sound alone, the report, and its project;
- **stems**: a row for each voice;
- **recordings**: a row for each sound file that a voice plays, and for each that mph made
  one of those from, however many voices play it.

A row is **private** when mph can't say that its user may pass it on:
- a recording, whether from the user's own library, from Freesound or from anywhere else,
  and whatever its licence. One that the user edited in mph and marked as theirs to share
  (REQ-CAT-13) isn't private, and what it was made from is;
- what has one inside: the stem of a voice that plays it, and a Renoise song, which has its
  samples in it. The master has every sound in it, mixed, as any record does, and isn't
  private;
- a voice whose sound mph can't place, and a file in the project's folder that isn't code,
  text, a picture or a Renoise song without samples.

mph excludes what is private, and every stem, since those take minutes to render
(REQ-MST-02). All else starts in the bundle. The user can change every row but the finished
file and the README: `mph deliver` takes `--stems` for every stem that isn't private,
`--include NAME` and `--exclude NAME` for a row by its name, and `--contents` shows the list
and saves nothing. Booth's form shows it as a table (REQ-UX-18). Something private goes in
on the user's word alone (REQ-REL-13), and a recording that isn't on this computer any more
can't be put in. A take that was never rendered has one row for all of its stems, and what
made it and its recordings are listed once it is.

The README says what is there. It names each recording that the code plays and that isn't
there, with its maker, licence and page, so that whoever has the release can get it for
themselves, and those that are there, as passed on by the maker of the track.

Nothing in a release says where anything is on the user's computer. Renoise writes into a
song which folder each of its samples came from, so a song that goes into a release, the
take's or one that the user finished by hand, keeps the names of those files and loses their
folders. Its samples, and all else it says, are as they were.

A copy of a take is for the user, and stays whole: "Save a copy" and `mph bench export`
(REQ-FBK-09). Its README says what in it isn't to be passed on.
- **Why:** Dean, 2026-12-23: "External sounds and stems from external sounds (freesound and
  private samples) are always private and never for sending to anyone (only package
  synthesised sounds, or sounds originated completely from mph and their stems are to be
  included)". And on 2026-12-30, once a form had three places that said what stays out: "a
  single tabular format for what is included / excluded in the zip is a less confusing to
  the user. They can override and include anything". A sample pack lets its sounds be used
  in a track, and rarely lets them be passed on by themselves, and a stem with one recording
  in it is that recording. A sound that anyone may pass on (CC0) starts excluded too, since
  a rule without exceptions is one a person can trust. Of Acid clave's 38 voices, 14 play
  mph's synths and 24 a recording. A folder has its user's name in it, and Renoise shows
  nobody that it is there: all 84 songs on Dean's Mac had them, 525 in all, while mph's own
  report and code had none (2026-12-30).
- **Verify:** test (every file of a take's bundle belongs to one row; from a take with synths
  and recordings, nothing of a recording is in the zip, by name or by content, until its row
  is put in; a song in it has its samples and names no folder), inspect (a real release's
  zip; a song out of one opens in Renoise as it was)

### REQ-REL-13: Something private goes in on its user's word
Each time a release is to hold something private (REQ-REL-11), the user is asked to confirm
these words, for the things that are listed with them:

> I am allowed to pass on what I put in here: that breaks no copyright and no licence. That
> judgement is mine, and mph and the people who make it are not responsible for what I do
> with it.

- The word is given for one release. The next one asks again, also when nothing has changed.
  The box that says it is empty whenever the form is opened, and after a change to what is
  private in the bundle. It stays ticked only while something else, such as a cover that
  isn't chosen yet, keeps this release from starting.
- It is given for what was shown: each thing's name, and the recordings inside it by their
  hashes. When the take has other recordings by the time it is saved, since it was rendered
  again, nothing is saved and mph says so.
- Every word given is kept in the catalogue's database, a row for each thing: which release
  of which take it went into, its name there, what it is, the hashes of the recordings
  inside, the wording and the time. The row stays when the sound leaves the catalogue. The
  page of the release shows it, and `mph catalogue share` lists it.
- In a terminal, `mph deliver` without the word lists what it would be given for and saves
  nothing, with a code to run it again with: `--agree CODE`. An agent never gives the word
  for a user.
- **Why:** Dean, 2026-12-30: "They can override and include anything but each time need to
  confirm that they are allowed to. Track this event in the DB." Only a person can know what
  they were allowed, and a record of what they said, and when, is there when somebody asks.
- **Verify:** test (nothing is saved without the word; the word for one recording isn't taken
  for another; each release leaves its rows, and the rows outlive the sound)

### REQ-REL-12: What was excluded is listed with where it is
Once a release is made, mph lists everything that it can hold and doesn't: its name, what it
is, its licence, and where it is on this computer. `mph deliver` prints the list, and Booth
shows it as a table (REQ-UX-18), where each cell can be copied and each place shown in the
Finder. A recording that isn't on this computer any more is on the list, and says so. What
has no place of its own isn't on it: a stem that was never rendered, and the text and the
README, which mph writes for each release.

The audio in the list can be had as a playlist: a button in Booth downloads it, and `mph
deliver --playlist` saves it beside the release. A player opens it and plays them. It is an
extended M3U file in UTF-8, `Acid clave (Club master), excluded.m3u8`, with the track's title
and cover, the recordings as one group and the stems as another. Each file has its length,
its maker and its name, and in comments what it plays in the track, what mph did to it, its
licence and its page. It is never in the bundle, since it says where things are on the
user's computer.

The files have to stay where the list says. Those of the private ones that mph itself may
delete one day, a render's stems and song (REQ-RET-01) and a sound in the cache (REQ-RET-04),
are kept for the release in `data_dir/releases/<benchmark id>/private/<take>/<score hash>/`,
where they take no more room than they do already (REQ-RET-09). Stems are kept when the
release has any.
- **Why:** Dean, 2026-12-23: "don't even zip the external ones, just create a manifest (maybe
  M3U8 playlist format using all useful features) of their final location (alongside, not
  inside, the zip)". And on 2026-12-30: "print out a table of all artefacts that were not
  included, with their location, and offer to copy cell contents or on cells with paths,
  'show in finder'", with "a separately optional download of the playlist". A stem's render
  is deleted as soon as a newer one is done, and a list is only as good as the files it
  names.
- **Verify:** test (each excluded file is on it, and is there, also after a newer render of
  the take and a prune), inspect (the playlist opened in a player)

### REQ-REL-02: The text for its Bandcamp page
`Bandcamp.md` is what goes into Bandcamp's description field, whole: the final state of the
track, not how it was made. In this order, each part only when there is something to say:
1. what the track is about: `about` in a `[release]` table (REQ-MST-12), or else its
   project's own `about`, unless mph wrote that one itself, which says how the project was
   made;
2. its genre, tempo, key and length, in a line;
3. every recording in it (REQ-REL-03), one line each;
4. its synths: what they play, and where their code is (REQ-REL-04); for a Renoise take,
   Renoise's version, and each plug-in with the names of its patches;
5. where the track itself can be read: its brief and its score (REQ-REL-04);
6. its cover, when Setart drew it (REQ-REL-07).

It is plain text that is also Markdown: headings are lines of their own, lists start with
`- `, and links are bare addresses. Nothing in it is a placeholder: a field that nobody
filled in, a kind of sound the track hasn't got, or a link that wouldn't open is left out
with its line.
- **Why:** Dean, 2026-12-23: "not too verbose but ensure all the facts are presented in
  full. No need for the 'How', just the 'What'", and "Less is more, I don't want
  placeholders when the info is not applicable." Bandcamp shows a description as it is
  typed and makes links of the addresses in it (read 2026-12-23), so `**` and `[text](url)`
  would show as they are.
- **Verify:** test

### REQ-REL-03: Every sound is credited
Each sound file a take played is named once, by what it plays, and a sound mph made from
another file (a stem, a trim) by the file it comes from (REQ-CAT-06):
- one from a free source: its title, who made it, its licence and a short link to its page
  (`https://freesound.org/s/610528/`). When all have one licence it is said once, for all.
  A licence that asks for it (CC BY) gets its own address too;
- one from the user's own library: its name, the pack it is in, and what it is (its kind,
  tempo and key, as the catalogue has them). It has no link, and no path on the user's
  computer is given.

A sound whose licence doesn't allow a release (REQ-CAT-07) is named to the user, in Booth
and by `mph deliver`, before anything else is said.
- **Why:** Dean, 2026-12-23: "all the samples used link back to their sources properly
  attributed, local samples can't have a link but their attributes can be represented
  suitably." CC BY needs the maker, the title, the licence and a link.
- **Verify:** test

### REQ-REL-04: A link opens for anyone
The text links into mph's code and the track's project on GitHub, at the commit the take was
rendered from, so that it shows the track as it was. A link is given only when the
checkout knows that GitHub has that commit (a branch it has fetched holds it) and that the
file is in it, and it names the user's own fork when the checkout is of one. A take that was
rendered with changes that weren't committed gets none, as the files there may not be the
ones it played. Without its link a synth is still named, and a line that would only have
been a link is left out.
- **Why:** Dean, 2026-12-23: "you can link back to relevant part in mph codebase, including
  Supercollider code, and briefs, etc." A link to a branch changes under the reader, and
  one to a commit that was never pushed is a 404.
- **Verify:** test

### REQ-REL-05: What was typed is kept, and is the user's to change
What a person types in the form is saved in `data_dir/releases/<benchmark id>/release.json`
and is the nearest `[release]` table of all (REQ-MST-12): only the fields that differ from
what mph would have said, so a field left alone follows its project. A field that was
emptied stays empty.
- An `artist`, `label` or folder that no table gives starts as it was in the user's last
  release.
- The Bandcamp text can be changed in the form. When only its first words are another, what
  the track is about, they are kept as `about` and the rest goes on following the track. Any
  other change keeps the whole text as it was typed, whatever changes in the track, until
  the user goes back to mph's own.
- Of the list of what goes into the bundle (REQ-REL-11), the rows that the user changed are
  kept, by their names, and all others stay as mph would have them. That the user may pass
  something private on is never kept here: each release asks for it (REQ-REL-13).
- A choice that isn't complete yet, such as "Use my own picture" before there is one, is
  kept too.
- **Why:** Dean, 2026-12-23: what mph renders "becomes the first step in the process (the
  whole point of mph is that I can continue to configure without AI in the loop)", so the
  text has to stay true of what gets released. The file is in the user's data folder, not
  in the project, which `mph assemble` writes (REQ-ASM-01).
- **Verify:** test

## The cover

### REQ-REL-06: A cover of one's own, a drawn one, or none
A track's artwork is a picture the user gives, or one that Setart draws from the track
(REQ-REL-07), or nothing. The one in use is `artwork` in the nearest `[release]` table; a
picture given in Booth is kept with what was typed (REQ-REL-05). It goes into the file as a
small square (REQ-MST-12) and beside it as `Cover.jpg`: a square JPEG, its middle when it
isn't square, no larger than it was, at most 3000 x 3000 pixels. Under 1400 x 1400 pixels,
which is the least Bandcamp takes, mph says so and goes on. Neither copy tells where or when
a photo was taken, or with what: its Exif, XMP and IPTC data stay out.
- **Why:** Dean, 2026-12-23: "It must ask for album artwork upload, or 'generated now'
  setart integration." The CDJ's limits and Bandcamp's differ, so each gets its own copy.
  Both are made to be passed on, and until 2026-12-25 a photo that was square already went
  out as it was, with the place it was taken at.
- **Verify:** test

### REQ-REL-07: Setart draws the cover from the track itself
`mph cover ID` draws covers with [Setart](https://github.com/dnk8n/setart), Dean's
framework for covers made of code, from nothing but the track: its title, tempo, key and
sections, and which voices play in which bars. No model runs. mph writes that down as the
JSON that Setart's `new --track` reads (`track.json`): each voice's family (kick, bass,
hands, strings and so on, from its role), each different bar of it once, as a text of
steps, and the order they play in. The same track and seed give the same picture.
- `mph cover ID` draws six small ones to choose from, seeds 0 to 5, and `--from 6` the next
  six. They are kept in `data_dir/releases/<benchmark id>/covers/`.
- `mph cover ID --pick 2` draws that one at full size and makes it the track's artwork
  (REQ-REL-05). One that was picked in Booth's form is drawn at full size by `mph deliver`,
  which also draws a picked cover again when the track has changed since.
- **Why:** Dean, 2026-12-23: "can you integrate with it and render matching album art?"
  Drawn from the arrangement, a cover belongs to its track and to no other, and costs
  nothing to draw again. How a cover looks is Setart's to say, so mph sends it facts and
  no colours (ADR-0018).
- **Verify:** test

### REQ-REL-08: mph keeps its own copy of Setart
`[artwork] setart` in the config names the repository that draws the covers and gets them
back: `dnk8n/setart` unless the user names their fork, with `ref` for a branch, tag or
commit other than its newest. mph clones it into `data_dir/setart/` the first time a cover is
asked for, brings that copy up to date each time after, and runs it there with uv, in its
own environment. Without a network the copy it has is used as it is. Nothing is fetched
before the user asks for a cover, and the form says what will be. When it can't be fetched
or run, mph says why in a line, and the release goes on without a drawn cover.
- **Why:** Setart changes on its own, under its own tests, and needs Pillow, which mph
  doesn't. A copy mph owns can be reset without touching the user's work.
- **Verify:** test

### REQ-REL-09: A cover goes back to Setart
`mph cover ID --offer` offers the picked cover to the repository in the config, as a pull
request from the user's own GitHub login: the album Setart made of the track (code and a
brief, never the picture), on a branch of its own, `mph/<album>`. A user who can't push there
pushes to their own fork, which `gh` makes, and lets Setart's maintainers change that branch,
so that its checks can put something small right by themselves. Offered again, the same track
adds to its open pull request. `git` and the GitHub CLI do the work, and mph holds no GitHub
token.

Booth offers it when a release with a drawn cover is finished, unless the user turns that
off, and says beside the switch what becomes public: the track's title, tempo and key, and
who plays in which bars. When it can't be offered (no `gh`, not signed in, no network) the
release is finished all the same, and mph says what to do and which command tries again.
- **Why:** Dean, 2026-12-23: "Anything created with it should be submitted as a PR to the
  original or fork that is configured". An unreleased track's arrangement is the user's to
  show or not. A login that `gh` keeps in the Keychain is one mph never sees (ADR-0005).
- **Verify:** test, inspect (a real pull request)

## A version finished by hand

### REQ-REL-10: The user's own version can be the release
`mph deliver ID --own FILE` releases a file that the user finished from the take, in
Renoise, SuperCollider or anything else, in place of mph's own render, and `--project-file
FILE` puts the song or code it came from in the zip. A WAV, AIFF or FLAC file will do. Its
sound is kept as it is when it is stereo, 16 or 24 bits, at 44.1 or 48 kHz; anything else
is converted once (REQ-AUD-03), and refused when that would clip it. It is tagged like any
other, and mph says what it measures and what a club player or a listener would trip over
(clipping, true peaks over full scale, an offset, a low end that isn't mono), but fails
nothing: the ear that made it decides. The take it started from goes into the zip's
`started-from/`, as a bundle without its audio, and the Bandcamp text starts from that
take's sounds. In its list (REQ-REL-11) two rows take the place of what made the take and of its
stems: the song or code, which is private when it is a song with samples inside, and
`started-from/`, which isn't. A recording that the user puts in goes in there too.
- **Why:** Dean, 2026-12-23: "I don't plan to release exactly what you output... it becomes
  the first step in the process".
- **Verify:** test
