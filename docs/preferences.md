# Dean's preferences

The standing choices Dean made while building mph, each with where it is
written down in full. Most are rules in the spec, with their Why; this page
is the index, so nobody has to ask Dean again. When a new preference comes
up, add it to the spec, skill or doc it belongs to, and list it here.

## What mph is

| Preference | Where |
|---|---|
| The spec is the product; code can be made again from it | ADR-0001, spec/README.md |
| The spec codifies the user experience too, and end-to-end tests match it; backend and frontend also get unit and functional tests (2026-12-05) | REQ-APP-22 in spec/components/companion-app.md |
| No neural model makes music; neural tools only analyse or separate | spec/vision.md |
| Free tools first; paid services plug in through config, with local fallbacks | spec/vision.md |
| A fresh clone renders a finished track out of the box, in SuperCollider; Renoise is optional, since not everyone has its licence, and other free engines are set up beyond the box later (2026-12-13) | REQ-PRJ-07, REQ-MST-08, issue #92 |
| The README is the shortest path to a freshly rendered track in your own folder; the rest goes in docs/getting-started.md (2026-12-13) | REQ-PRJ-07, README.md |
| A take is exported as a bundle by default, from the page or the command line: its files as made, its stems, its Renoise song or SuperCollider code, the sound files it played and what they were made from, and its project, so it can be opened, changed and rendered again in the software that made it; the audio alone is an option (2026-12-13) | REQ-FBK-09, REQ-BEN-23 |
| Someone can go from one prompt to their agent ("install this and create a forest psytrance track") to a track of their own, using what mph has learned and what the agent learns of the genre, with Dean's example projects off until they want them (2026-12-13) | REQ-PRJ-08, the `new-track` skill |
| Private use; a track whose every ingredient is publishable is marked `licence:clear` | spec/vision.md, REQ-MST-04 |
| A finished track leaves as a release, at any point, from a form in Booth: what a CDJ shows, its artwork (given, or drawn there and then by Setart), and all of the project in one zip where the user says (2026-12-23) | REQ-REL-01, REQ-REL-06, REQ-UX-18 |
| Recordings, from Freesound or anybody's library, and their stems are private, so a release leaves them out unless its user says otherwise. "A single tabular format for what is included / excluded in the zip is a less confusing to the user. They can override and include anything but each time need to confirm that they are allowed to", and that is kept in the database (2026-12-23, 2026-12-30) | REQ-REL-11, REQ-REL-13 |
| What a release left out is a table with where each thing is, whose cells can be copied and whose places can be shown in the Finder; its playlist is a download of its own (2026-12-30) | REQ-REL-12 |
| An edited sound can be marked as the user's own to share, once they agree that the judgement is theirs (2026-12-23) | REQ-CAT-13 |
| Its Bandcamp text has all the facts and is not too verbose: "just the 'What'", every sample credited with a link to its source, a local one by its attributes, and links to the code and the brief. "Less is more": no placeholders for what doesn't apply (2026-12-23) | REQ-REL-02 to REQ-REL-04 |
| What mph renders is "the first step in the process": Dean goes on changing it with no AI in the loop, and releases that. AI helps with code and text, never with the audio, which Renoise and SuperCollider render (2026-12-23) | REQ-REL-05, REQ-REL-10 |
| A cover made with Setart goes back to it, or to the user's fork, as a pull request (2026-12-23) | REQ-REL-09, ADR-0018 |
| Benchmarks pass Dean's ear before any track gets a spec | spec/vision.md, spec/components/benchmarks.md |
| Renoise holds the patterns, as songs a person can open and change; SuperCollider makes sounds and coded parts | ADR-0009 |
| Laptop keyboard first, MIDI controllers later, and live performance only after full tracks render | ADR-0007, docs/roadmap.md |
| Booth's north star, for later: a "pre-DAW" that hosts every workflow, has music's structure and theory built in, and takes a person from zero to their own DAW, with a starter kit out of the box or a longer guided journey that ends in a DAW project. Nothing built is thrown away, only repurposed; success is when mph is no longer needed; an assistant during snippet review is one feature of it, much later (2026-12-25) | spec/vision.md (North star), docs/research/pre-daw-learning-platform.md, issue #114 |
| The pre-DAW is for people like Dean first: little music background, a passion for music, learning by seeing or in more than one way at once. Ways in by tapping, humming and a Groove Pizza-like circle, matched to well-established structure and theory for context; drum machines and MIDI controllers later, a small piece at a time. Renoise and SuperCollider first, then SunVox; macOS on Apple silicon only, and the architecture is discussed if a web app limits it (2026-12-25) | spec/vision.md (North star), docs/research/pre-daw-learning-platform.md (Dean's answers), #68, #92 |
| AI in the loop is minimal (2026-12-04). Briefs run at three levels: 1, no LLM (established patterns and templates, plus local statistics, machine learning and evolutionary or other optimisation); 2, local LLMs in a local agent loop, alone or with level 1; 3, Claude, to explore and to turn what it learns into reuse for levels 1 and 2 (2026-12-05) | ADR-0017, REQ-BRF-04 |
| A brief's parts (patterns, palettes, patches, mix presets, arrangements) are data files in the repo (2026-12-05) | ADR-0017, REQ-PRT-01 |
| At levels 1 and 2, neural models only match, rank and tune: new notes come from statistics, evolutionary search, parts, or scores an LLM agent writes, and the vision's rule on neural models stands (2026-12-05) | REQ-BRF-04 |

## Sounds and audio

| Preference | Where |
|---|---|
| Sample folders are read-only; everything derived can be made again | REQ-CAT-01, spec/architecture.md |
| Convert once: samples at their own rate, one conversion to 48 kHz / 24-bit AIFF at delivery | ADR-0003, spec/components/audio-policy.md |
| Keep only fresh renders; make old ones again when needed, but keep the delivered file of a render that played by chance | ADR-0010, REQ-RET-08, spec/components/retention.md |
| Repeatability is welcome, never at the cost of options: renders repeat by default, and a sound that plays by chance is still used when it is the better sound (2026-12-12) | ADR-0016, REQ-AUD-05 |
| A track's main master is its club master, true to its dynamic range and quality when a competent DJ plays it out on gear such as a CDJ-2000 and a Xone:92 MK2: -8 LUFS and no louder (-9 rather than squashed, and less where the limiter saturates first: the free remix's settled at about -11), true peaks at or under -0.3 dBTP, 48 kHz / 24-bit AIFF. Streaming comes second: a streaming master (-14 LUFS, -1 dBTP) only for a track that goes to streaming services. The free remix of Love Train keeps both (2026-12-12), and once Dean had heard both, the club master "sounds far superior": it is the default going forward (2026-12-13) | REQ-MST-06, docs/research/club-mastering.md |
| A track is warm and full, not "cold, one dimensional and empty": low frequencies summed to mono, a bass under the kick, something held between the hits, width in the mids, and a master that shares its work out (2026-12-23) | REQ-ASM-11, REQ-ASM-14, REQ-MST-09 to REQ-MST-11, docs/research/warmth-and-depth.md |
| "except for final delivery don't render stems/parts because they are so time consuming": a render is the master alone, and a delivery too. Stems are made when somebody asks for them, with a button where they are listed or a box in the release's form (2026-12-23) | REQ-BEN-26, REQ-MST-02, REQ-UX-03 |
| Hats and cymbals hiss: tonal ones are passed over | REQ-BEN-05 |
| Passwords and keys live in the Keychain, and setup asks for every field and says where it is | ADR-0005, REQ-SEC-05 |

## Listening and rating

| Preference | Where |
|---|---|
| Takes play from the top, at matched loudness | REQ-FBK-01 |
| "Keep the playhead" keeps the moment, playing or paused, between takes and their parts (2026-12-19) | REQ-FBK-01, REQ-UX-03 |
| A button whose sound isn't on disk is off, says why and gives the command that makes it again, and comes back on once the sound is there (2026-12-19) | REQ-UX-03 |
| Every take is equal; there is no main take | REQ-FBK-01, REQ-FBK-02 |
| Folds open and close only when clicked, and survive saves and reloads | REQ-FBK-01 |
| 0 to 5 stars, 3 or more a pass; resolved or unresolved, clicked on purpose | ADR-0012, REQ-FBK-02, REQ-FBK-06 |
| A pass is a pass: a passed take renders again only when something it depends on changed, and keeps its sounds | REQ-BEN-14, REQ-BEN-15 |
| Unresolved takes are the agents' work queue | REQ-QRY-12, CLAUDE.md rule 2 |
| Every benchmark gets a take per piece of software, built the way that software's users would | spec/components/benchmarks.md (North star), issue #30 |
| The site is mph's local companion app: easy to navigate, with a robust architecture and standard UI practice; briefs come in through a form on it (2026-12-05) | ADR-0015, spec/components/companion-app.md (REQ-UX-16 for briefs) |

## Music

| Preference | Where |
|---|---|
| Sidechain: `exaggerated` (24 dB, 430 ms) is the production duck; over-the-top for short moments around build-ups and drops | BM-SC-01 in spec/components/benchmarks.md, examples/projects/sidechain/README.md; the default mix of an assembled track (REQ-ASM-11) |
| Drum patterns: the synth-kit BM-DRUM-03 was "too mechanical"; patterns like it want breakbeats or chopped samples | examples/projects/drum-patterns/README.md |
| A remix keeps only the vocals and a signature sound, and builds the rest new, with real sound design | spec/tracks/love-train.md, the `remix` skill |
| A remix runs at the source's tempo, so the vocals are never stretched; nobody quotes the lyrics | the `remix` skill |
| The first track's palette: spoken word, Detroit techno, a Jersey garage twist, West African drums | spec/components/benchmarks.md (North star) |
| Synth vocals own being machines, with soul and high energy (talk box, vocoder, gospel shouts), rather than imitate a singer | spec/tracks/love-train.md, examples/projects/love-train-remix-1-free-synthesised/README.md |
| No synthesised voices until they convince Dean: the free remix is instrumental, and a session on making convincing ones comes later (2026-11-29). Acid clave's robot and choir didn't either: "rather focus on real samples" (2026-12-23) | spec/tracks/love-train.md, issue #78, examples/projects/acid-clave/README.md |
| "less EDM vibes and more timeless rave classic": no voice that loops and climbs into a drop ("cheesey"), and no duck you can hear unless the style wants it. A track tells a story, over at least 5 minutes (2026-12-23) | examples/projects/acid-clave/README.md, REQ-BEN-12, docs/research/warmth-and-depth.md |
| "Don't optimize for a phone, keep to the club." A beat on its own is no result: it comes with its sub bass and the sounds that go with it, arranged and mastered, "so I can hear it in its fullness" (2026-12-26) | spec/tracks/rave-roots.md, examples/projects/rave-roots/README.md, the `cloud-checks` skill |
| "Foley" such as rain in the background starts "at an (only just) inaudible level" and grows slowly, "increasing in domination": "only just discernable" halfway and heavy at the end, with filters or other effects as gradual, and never "in a constant pattern" (2027-01-01) | REQ-ASM-22, REQ-BEN-30, docs/research/rain-and-backgrounds.md, examples/projects/hands-in-the-fog/README.md |
| Before making something in a style, look into its history for its makers' own techniques (2026-12-26) | docs/research/rave-production.md, the `new-track` skill |
| Get one block right in every engine before the rest of a track; the whole track renders only once Dean approves the block (2026-12-12) | examples/projects/love-train-remix-1-free-synthesised/README.md, the `remix` skill |
| A Renoise take is built as a Renoise programmer would (chosen plug-ins, Renoise's own devices) and doesn't rely on SuperCollider | examples/projects/love-train-remix-1-free-synthesised/README.md, issue #30 |
| Each engine is approached on its own terms: don't hold one back to match another's take; explore Surge XT freely (2026-11-29) | REQ-REN-14, examples/projects/love-train-remix-1-free-synthesised/README.md |
| Surge XT's chance stays as picked (random start phases, drift, noise): a take leaves such a voice out of its renders-match check rather than steady it (2026-11-30) | REQ-REN-15, REQ-AUD-05, examples/projects/love-train-remix-1-free-synthesised/README.md |
| No harsh or jarring sounds, even where they came closest to a reference; a part may play a sound that isn't its drum when it sits well (Surge XT lab picks, 2026-12-04) | examples/projects/love-train-remix-1-free-synthesised/README.md, the `remix` skill |
| Fitting a synth to a given sound runs on Dean's Mac, with no cloud credits | examples/projects/love-train-remix-1-free-synthesised/README.md (its own spec to come) |
| Lean into syncopation, and into missed, double-tapped and fumbled notes, across the board (2026-12-12); medium syncopation, not the most | REQ-BEN-20, REQ-BEN-21, BM-DRUM-12, the `remix` skill |
| Syncopation in every instrument, each class in its own way, from research (2026-12-12) | REQ-BEN-22, docs/research/syncopation-by-instrument.md, the `remix` skill |
| Played and syncopated by default: a track's masters are rendered from its played parts, and a take as written is kept only as a reference (2026-12-12) | REQ-BEN-22, REQ-ASM-10 for tracks made from a brief, the `remix` skill |
| A beat is a phrase, not a bar: "Don't repeat the same bar over and over for a phrase, make some variation". What makes the Jersey shuffle interesting is its "swing or groove or syncopation" (2027-01-01) | REQ-BEN-22, REQ-BEN-29, REQ-ASM-21, the `remix` and `new-track` skills |
| A new track doesn't sound like one Dean already has: it uses mph's parts "completely differently" (2026-12-22) | REQ-ASM-12, examples/projects/acid-clave/README.md |
| An example shows what mph can do: vocals, a voice or an instrument from Freesound, and effects and acid knobs that get "twisty" (2026-12-22) | examples/projects/acid-clave/README.md, REQ-BEN-24, REQ-MIX-06, REQ-ASM-13 |

## Working with agents

| Preference | Where |
|---|---|
| Agents may take the next best step without asking; stability and quality over speed | CLAUDE.md, docs/roadmap.md |
| What we learn goes in the repo, not only in an agent's memory | REQ-PRC-07, CLAUDE.md rule 15 |
| Project memory is only an index; each task reads the context it needs from its issue, PRs and the repo | REQ-PRC-07, CLAUDE.md rule 15 |
| Plain words, and no gendered pronouns for people whose pronouns aren't stated | CLAUDE.md rule 14 |
| One branch per PR from the latest main, no stacking; Dean merges | CLAUDE.md rule 4, REQ-PRC-05 |
| A thread stays open until Dean has approved its results, its PR is merged and nothing is left outstanding | here (Dean, 2026-12-12) |
| Changes to Dean's checkout need Dean's own go-ahead, typed in the thread and naming the action; mph's data folder may be managed with judgement | the `mac-work` skill |
| Long runs (the whole test suite, a build, anything over 10 minutes) go on Dean's Mac, not in the cloud (2026-12-22) | the `mac-work` skill |
| rtk shortens what commands print for agents. It is tried in cloud threads first, on the cloud environment music-production-harness; Dean's Mac gets it once the numbers show it helps (2026-12-26) | REQ-PRC-09, docs/research/agent-output-tools.md |
| Don't offer to clear caches outside mph's data folder | the `mac-work` skill |
| mph quits the Renoise it started once its renders are done | REQ-REN-03, the `mac-work` skill |
