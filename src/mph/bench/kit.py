"""Choosing a sound for each benchmark voice (REQ-BEN-05, REQ-BEN-16).

A voice asks the catalogue for its role and words, and takes the best match
that SuperCollider can read directly (WAV, AIFF, FLAC, Ogg: no conversion,
REQ-AUD-01). For noise-like roles (hats, shakers, cymbals) it passes over
tonal sounds, ones that whistle rather than hiss, unless nothing else fits.
With no catalogue, no match, or a score that asks for a synth, the voice
falls back to a SuperCollider drum voice, and says so.
A voice can pin one catalogue sound by its hash, with the reason an agent
picked it (a fresh take, REQ-BEN-16). It plays exactly that sound; if the
sound isn't here, or whistles where a hiss is wanted, the voice searches as
above, and the reason says what happened to the pick. A pin can say where the
sound came from (``from = "freesound 331047"``): then another file of the same
sound, such as its public preview, plays before any search does.
A melodic voice can pin a recording of one note, and plays its tune on it
(REQ-BEN-25). It never searches: without the recording it plays a synth.
A take Dean passed keeps the sounds he heard when it renders again (REQ-BEN-15).
A clip voice plays exactly the recording it pins, at the tempo the catalogue
measured, and nothing else (spec/components/tracks.md, REQ-TRK-02). A stem
plays at the tempo measured for the recording it was separated from, and any
sound mph made has the licence of the file it came from (REQ-TRK-05).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from mph.bench import audio
from mph.bench.score import MAX_CHORD, START, Score, Sound, Voice, midi, recorded
from mph.catalogue import provenance, search
from mph.catalogue.licences import CLEAR

READABLE = frozenset({"wav", "aiff", "flac", "ogg"})  # libsndfile, inside scsynth
SEARCH_DEPTH = 25
OWN = "own"  # licence of a sound synthesised here
AUTO = "auto"  # a score's way of saying "any synth voice for this role"
ORDINALS = {2: "second", 3: "third"}
NOISE_ROLES = frozenset({"hat", "hat_open", "shaker", "cymbal", "ride", "crash"})
TONAL_FLATNESS = 0.05  # below this, a noise-like sound whistles (spectral flatness)
HISS_TOP_HZ = 16000.0  # judged up to here: a lossy file is empty above, and many a real cymbal soft
SHORT_HASH = 12  # hex digits of a hash that name a sound in a reason
PICKED = "picked: "  # how a reason starts when a score says why it chose the sound
ASKED_FOR_SYNTH = "the score asks for a synth"
STEMS = "stems"  # the recipe whose sounds keep their recording's tempo (REQ-TRK-05)
LENGTH = "dur"  # the player's control that a voice's ``seconds`` sets, 0 for all of it
STRUCK = ("rate", "attack", "release")  # and those its ``params`` may set (REQ-BEN-24)
SAMPLER = "mph_sampler"  # and its channels: the synth that plays notes on a recording
RINGS = {"mph_conga": 320.0, "mph_tom": 125.0}  # the drums that ring at one pitch, in Hz, and
# have a ``tune``, in semitones from it (REQ-ASM-09)
WEATHER = "mph_weather"  # sounds for its ``length`` in seconds, whatever plays next (REQ-ASM-09)
START_FADE_S = 0.001  # click-free, where a sound starts partway into its recording
CHORDS = frozenset({"mph_keys", "mph_rave"})  # synths whose one sound is a whole chord

# role -> (synthdef, parameters)
SYNTHS: dict[str, tuple[str, dict[str, float]]] = {
    "kick": ("mph_kick", {}),
    "snare": ("mph_snare", {}),
    "clap": ("mph_clap", {}),
    "hat": ("mph_hat", {"decay": 0.06}),
    "hat_open": ("mph_hat", {"decay": 0.45}),
    "rim": ("mph_rim", {}),
    "ride": ("mph_ride909", {}),
    "tom": ("mph_tom", {}),
    "clave": ("mph_clave", {}),
    "conga": ("mph_conga", {}),
    "shaker": ("mph_shaker", {}),
    "bell": ("mph_bell", {}),
    "djembe": ("mph_djembe", {}),  # a voice's params pick the stroke: 0 bass, 1 tone, 2 slap
    "dunun": ("mph_dunun", {}),
    "break": ("mph_break", {}),
    "vocal": ("mph_shout", {}),
    "kalimba": ("mph_kalimba", {}),
    "choir": ("mph_singer", {"vowel": 0, "onset": 0, "attack": 0.3, "release": 0.6}),
    "bass": ("mph_bass", {}),
    "strings": ("mph_strings", {}),
    "keys": ("mph_keys", {}),
    "sax": ("mph_reed", {}),
    "tambourine": ("mph_beads", {}),
    "place": ("mph_weather", {"length": 14.0}),
    # The rave records' own sounds (REQ-BEN-28).
    "sub": ("mph_sub", {}),
    "reese": ("mph_reese", {}),
    "stab": ("mph_rave", {}),
    "hoover": ("mph_hoover", {}),
    "siren": ("mph_siren", {}),
    "crash": ("mph_ride909", {"decay": 2.5, "ping": 0.0, "metal": 0.45, "low": 1500}),
}


class KitError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Kept:
    """A sound a passed render used, for the take to use again (REQ-BEN-15)."""

    digest: str
    label: str
    reason: str  # why it was chosen back then
    render: str  # the passed render's score hash
    request: object = None  # what the voice asked for then; None if not recorded


KEPT = "; kept from passed render "


def request_of(voice: Voice) -> dict[str, object]:
    """What a voice asks the catalogue for, as reports record it (REQ-BEN-15)."""
    plain: dict[str, object] = json.loads(json.dumps(recorded(voice.sound)))
    return plain


@dataclass(frozen=True, slots=True)
class Choice:
    voice: str
    synthdef: str
    reason: str
    path: str = ""  # sample file, read in place
    digest: str = ""
    label: str = ""  # catalogue path or synth name, for people
    licence: str = OWN
    bpm: float = 0.0  # a break's own tempo, for slicing
    params: dict[str, float] = field(default_factory=dict)
    cuts: tuple[tuple[float, float], ...] = ()  # where the score cuts this very recording
    stands_in: bool = False  # for the sound its score picks, which can't play here

    @property
    def is_sample(self) -> bool:
        return bool(self.path)

    @property
    def in_place(self) -> bool:
        """A sound file that plays as it is; an instrument plays notes on one."""
        return self.is_sample and not self.synthdef.startswith(SAMPLER)

    def fingerprint(self) -> dict[str, object]:
        """What the score hash covers: which sound, not where it lives."""
        return {"synthdef": self.synthdef, "digest": self.digest, "params": self.params}


def synth_for(voice: Voice, reason: str) -> Choice:
    role = voice.sound.role or voice.name
    name = "" if voice.sound.synth == AUTO else voice.sound.synth
    params: dict[str, float] = {}
    if not name:
        if role not in SYNTHS:
            raise KitError(f"{voice.name}: no synth voice for role {role!r}, {reason}")
        name, params = SYNTHS[role]
    return Choice(voice.name, name, reason, label=name, params=dict(params))


def licence_of(conn: sqlite3.Connection, digest: str) -> str:
    """A sound's licence, as a render records it."""
    return licensed(conn, digest)[0]


def licensed(conn: sqlite3.Connection, digest: str) -> tuple[str, str]:
    """A sound's licence, and which sound it is the licence of: its own when it was fetched
    or is in a folder, and for one that mph made, that of what it was made from, back to
    the file it came from (REQ-TRK-05)."""
    row = (
        conn.execute("SELECT licence FROM download WHERE asset_hash = ?", (digest,)).fetchone()
        or conn.execute(
            "SELECT s.licence FROM source_file f JOIN source s ON s.id = f.source_id "
            "WHERE f.asset_hash = ? ORDER BY s.licence LIMIT 1",
            (digest,),
        ).fetchone()
    )
    if row:
        return str(row[0]), digest
    made_from = provenance.lineage_tree(conn, digest).inputs
    return licensed(conn, made_from[0].digest) if made_from else ("unknown", digest)


def tonal(path: Path, start: float = 0.0) -> bool:
    """A sound that rings at a few pitches rather than hissing (REQ-BEN-05), heard
    from where in its recording it starts."""
    try:
        data, rate = audio.read(path)
    except (OSError, RuntimeError, ValueError):
        return False  # unreadable here: let the render report it
    heard = data[round(start * rate) :]
    return audio.flatness(heard, rate, below_hz=HISS_TOP_HZ) < TONAL_FLATNESS


@dataclass(frozen=True, slots=True)
class _Found:
    digest: str
    path: Path
    label: str
    synthdef: str
    bpm: float
    params: dict[str, float] = field(default_factory=dict)
    cuts: tuple[tuple[float, float], ...] = ()


def _candidates(
    conn: sqlite3.Connection, data_dir: Path, voice: Voice, words: tuple[str, ...]
) -> list[_Found]:
    form = "loop" if voice.chopped else "oneshot"
    query = search.Query(roles=(voice.sound.role,), form=form, text=words, limit=SEARCH_DEPTH)
    # From its beginning, a recording a pin starts partway into is another sound.
    partway = {voice.sound.hash, _same_sound(conn, voice.sound)} if voice.sound.start else set()
    found = []
    for hit in search.search(conn, query).hits:
        if hit.digest in partway:
            continue
        row = conn.execute(
            "SELECT container, channels FROM asset WHERE hash = ?", (hit.digest,)
        ).fetchone()
        if not row or row[0] not in READABLE or row[1] not in (1, 2):
            continue
        if voice.chopped and not hit.facts.get("bpm"):
            continue  # slicing a break needs its tempo
        path = provenance.locate(conn, data_dir, hit.digest)
        if path is None or not path.is_file():
            continue
        bpm = float(hit.facts.get("bpm", 0) or 0)
        found.append(_Found(hit.digest, path, hit.path, f"mph_play{row[1]}", bpm))
    return found


def _sample(conn: sqlite3.Connection, data_dir: Path, voice: Voice) -> Choice | None:
    form = "loop" if voice.chopped else "oneshot"
    attempts = [voice.sound.words, ()] if voice.sound.words else [()]
    for words in attempts:
        found = _candidates(conn, data_dir, voice, words)
        passed = 0
        if voice.sound.role in NOISE_ROLES:
            hissing = [f for f in found if not tonal(f.path)]
            if hissing:  # only pass over tonal sounds when something else fits
                passed, found = len(found) - len(hissing), hissing
        if len(found) < voice.sound.pick:
            continue
        chosen = found[voice.sound.pick - 1]
        matched = f" matching {' '.join(words)}" if words else ""
        rank = (
            ORDINALS.get(voice.sound.pick, f"#{voice.sound.pick}")
            if voice.sound.pick > 1
            else "best"
        )
        skipped = f", passing over {passed} that whistle rather than hiss" if passed else ""
        return Choice(
            voice=voice.name,
            synthdef=chosen.synthdef,
            reason=f"catalogue: {rank} {voice.sound.role} {form}{matched}{skipped}",
            path=str(chosen.path),
            digest=chosen.digest,
            label=chosen.label,
            licence=licence_of(conn, chosen.digest),
            bpm=chosen.bpm,
        )
    return None


def _best_bpm(conn: sqlite3.Connection, digest: str) -> float:
    """A sound's tempo; for a stem with none of its own, its recording's
    (REQ-TRK-05): separation keeps every sample in place."""
    row = conn.execute(
        "SELECT value FROM tag WHERE asset_hash = ? AND name = 'bpm' "
        "ORDER BY confidence DESC, origin != 'analysis' DESC LIMIT 1",
        (digest,),
    ).fetchone()
    if row:
        return float(row[0])
    recording = _separated_from(conn, digest)
    return _best_bpm(conn, recording) if recording else 0.0


def _separated_from(conn: sqlite3.Connection, digest: str) -> str:
    """The recording a stem was separated from, or "" for any other sound."""
    made = conn.execute(
        "SELECT d.inputs_json FROM derivation d JOIN recipe r ON r.id = d.recipe_id "
        "WHERE d.output_hash = ? AND r.kind = ?",
        (digest, STEMS),
    ).fetchone()
    inputs = json.loads(made[0]) if made else []
    return str(inputs[0]) if inputs else ""


def _label(conn: sqlite3.Connection, digest: str) -> str:
    """A sound's catalogue path, as search hits give it."""
    row = conn.execute(
        "SELECT rel_path FROM source_file WHERE asset_hash = ? ORDER BY rel_path LIMIT 1",
        (digest,),
    ).fetchone()
    return str(row[0]) if row else digest[:SHORT_HASH]


def _exact(conn: sqlite3.Connection, data_dir: Path, voice: Voice, digest: str) -> _Found | str:
    """One catalogue sound, ready to play for this voice, or why it can't be."""
    if digest not in (voice.sound.hash, _same_sound(conn, voice.sound)):
        # What the score says of the recording it pins isn't true of another one.
        voice = replace(voice, sound=replace(voice.sound, start=0.0, bpm=0.0, cuts=()))
    row = conn.execute(
        "SELECT container, channels, sample_rate FROM asset WHERE hash = ?", (digest,)
    ).fetchone()
    if not row:
        return "isn't in the catalogue"
    if row[0] not in READABLE:
        return f"is {row[0]}, which SuperCollider can't play as it is"
    if row[1] not in (1, 2):
        return f"has {row[1]} channels, and a voice plays mono or stereo"
    path = provenance.locate(conn, data_dir, digest)
    if path is None or not path.is_file():
        return "isn't on disk"
    timed = bool(voice.chopped or voice.clips)  # a break is sliced by its tempo, clips placed by it
    bpm = (voice.sound.bpm or _best_bpm(conn, digest)) if timed else 0.0
    if timed and not bpm:
        use = "slice it by" if voice.chopped else "place its clips by"
        return f"has no known tempo to {use}"
    synthdef, params = _player(voice, row[1], row[2])
    label = _label(conn, digest)
    return _Found(digest, path, label, synthdef, bpm, params, voice.sound.cuts)


def _player(voice: Voice, channels: int, rate: int) -> tuple[str, dict[str, float]]:
    """The synth that plays a recording for a voice, and what it needs to know of
    it: the frame to start from, and for one that plays notes the pitch it
    sounds at (REQ-BEN-25)."""
    sound = voice.sound
    params = {"start": float(round(sound.start * rate))} if sound.start else {}
    if voice.melodic:
        return f"{SAMPLER}{channels}", {**params, "root": round(root_hz(sound), 4)}
    own = {k: float(v) for k, v in voice.params if k in STRUCK}
    return f"mph_play{channels}", {**params, **({"attack": START_FADE_S} if params else {}), **own}


def root_hz(sound: Sound) -> float:
    """The pitch a recording sounds at."""
    return float(440.0 * 2 ** ((midi(sound.root) - 69 + sound.cents / 100) / 12))


def _then(reason: str, more: str) -> str:
    """A reason with more to say after it, which takes its full stop's place."""
    return f"{reason.rstrip('.')}{more}" if more else reason


def _kept(
    conn: sqlite3.Connection, data_dir: Path, voice: Voice, kept: Kept | None
) -> Choice | None:
    """The sound a passed take used, if the voice still asks for the same thing
    and the sound is still here (REQ-BEN-15)."""
    if kept is None or (kept.request is not None and kept.request != request_of(voice)):
        return None
    found = _exact(conn, data_dir, voice, kept.digest)
    if isinstance(found, str):
        return None
    first = kept.reason.split(KEPT)[0]
    return Choice(
        voice=voice.name,
        synthdef=found.synthdef,
        reason=_then(first, f"{KEPT}{kept.render}"),
        path=str(found.path),
        digest=kept.digest,
        label=kept.label,
        licence=licence_of(conn, kept.digest),
        bpm=found.bpm,
        params=found.params,
        cuts=found.cuts,
    )


def _same_sound(conn: sqlite3.Connection, sound: Sound) -> str:
    """The hash of the file downloaded for the sound a score pins, by the source
    and id it came from, or "": another file of it, such as its public preview."""
    if not sound.source:
        return ""
    row = conn.execute(
        "SELECT asset_hash FROM download WHERE source_id = ? AND remote_id = ?",
        tuple(sound.source.split(" ", 1)),
    ).fetchone()
    return str(row[0]) if row else ""


def _pin(conn: sqlite3.Connection, data_dir: Path, voice: Voice) -> tuple[_Found | str, str]:
    """The sound a score pins, or another file of it (REQ-BEN-16), or what is
    wrong with each; and what to say of the file that plays instead. A clip plays
    no file but its own (REQ-TRK-02)."""
    sound = voice.sound
    found = _exact(conn, data_dir, voice, sound.hash)
    other = "" if isinstance(found, _Found) or voice.clips else _same_sound(conn, sound)
    if other in ("", sound.hash):
        return found, ""
    instead = _exact(conn, data_dir, voice, other)
    if isinstance(instead, str):
        return f"{found}, and the file of {sound.source} that is here {instead}", ""
    pin = sound.hash[:SHORT_HASH]
    return instead, f"; the file it pins, {pin}, {found}, so another file of {sound.source} plays"


def _picked(conn: sqlite3.Connection, data_dir: Path, voice: Voice) -> Choice | str:
    """The sound a score pins by its hash (REQ-BEN-16), or what is wrong with it."""
    found, instead = _pin(conn, data_dir, voice)
    if isinstance(found, str):
        return found
    if voice.sound.role in NOISE_ROLES and tonal(found.path, voice.sound.start):
        return "whistles rather than hisses"  # REQ-BEN-05 holds for picks too
    return Choice(
        voice=voice.name,
        synthdef=found.synthdef,
        reason=_then(f"{PICKED}{voice.sound.why}", instead),
        path=str(found.path),
        digest=found.digest,
        label=found.label,
        licence=licence_of(conn, found.digest),
        bpm=found.bpm,
        params=found.params,
        cuts=found.cuts,
    )


def _catalogued(
    conn: sqlite3.Connection, data_dir: Path, voice: Voice, kept: Kept | None
) -> tuple[Choice | None, str]:
    """A catalogue sound for the voice, and what became of its pinned one."""
    found = _kept(conn, data_dir, voice, kept)
    if found is not None or not voice.sound.hash:
        return found or _sample(conn, data_dir, voice), ""
    picked = _picked(conn, data_dir, voice)
    if isinstance(picked, Choice):
        return picked, ""
    if voice.melodic:  # no search finds a recording of the right note (REQ-BEN-25)
        return None, picked
    return _sample(conn, data_dir, voice), picked


def _recording(
    score: Score, voice: Voice, conn: sqlite3.Connection | None, data_dir: Path
) -> Choice:
    """A clip voice's recording: the sound it pins and no other (REQ-TRK-02)."""
    problem = "needs the catalogue" if conn is None else ""
    if conn is not None:
        picked = _picked(conn, data_dir, voice)
        if isinstance(picked, Choice):
            return picked
        problem = picked
    raise KitError(
        f"{score.id}: {voice.name} plays clips of {voice.sound.hash[:SHORT_HASH]}, which "
        f"{problem}: scan and analyse the folder it is in (mph catalogue scan, analyse)"
    )


def covered(conn: sqlite3.Connection, data_dir: Path, voice: Voice) -> bool:
    """Whether the catalogue has the sound this voice is meant to play: the one
    it pins, or one its search finds (spec/components/projects.md, REQ-PRJ-05).
    A pin that says where to get its sound counts only with that sound here. A
    tonal hat counts, because the kit takes one when nothing else fits."""
    if voice.sound.hash and not isinstance(_pin(conn, data_dir, voice)[0], str):
        return True
    if voice.clips or voice.melodic or voice.sound.source:  # no other sound will do
        return False
    attempts = [voice.sound.words, ()] if voice.sound.words else [()]
    return any(
        len(_candidates(conn, data_dir, voice, words)) >= voice.sound.pick for words in attempts
    )


def _fallback(voice: Voice, conn: sqlite3.Connection | None) -> Choice:
    """A synth voice, when the catalogue has nothing for this voice."""
    why = "no catalogue" if conn is None else f"no {voice.sound.role} in the catalogue"
    found = synth_for(voice, f"synth fallback: {why}")
    if voice.melodic and voice.sound.hash and found.synthdef in CHORDS:
        return replace(found, params={**found.params, "chord": 0.0})  # the score has the notes
    return found


def voiced(score: Score, choices: Sequence[Choice]) -> Score:
    """The score as its sounds here play it: where it pins a recording of a chord that
    isn't here, each note is that chord on the synth in its place (REQ-BEN-25), and where
    in a recording each hit starts says nothing of another sound (REQ-BEN-24)."""
    voices = tuple(
        _without_its_recording(voice, choice)
        for voice, choice in zip(score.voices, choices, strict=True)
    )
    return replace(score, voices=voices)


def _without_its_recording(voice: Voice, choice: Choice) -> Voice:
    """A voice as another sound plays it in its recording's place."""
    if voice.sound.chord and not choice.is_sample:
        voice = replace(voice, chord=_stacked(voice.chord, voice.sound.chord))
    if choice.stands_in:
        voice = replace(voice, knobs=tuple(k for k in voice.knobs if k.target != START))
    return voice


def _stacked(shape: tuple[int, ...], held: tuple[int, ...]) -> tuple[int, ...]:
    """The notes of one chord played at every note of another, lowest first."""
    return tuple(sorted({a + b for a in shape or (0,) for b in held}))[:MAX_CHORD]


def choose(
    score: Score,
    conn: sqlite3.Connection | None,
    data_dir: Path,
    keep: Mapping[str, Kept] | None = None,
) -> list[Choice]:
    """A sound for every voice. ``keep`` has the sounds a passed take used."""
    keep = keep or {}
    choices = []
    for voice in score.voices:
        if voice.clips:
            choices.append(_recording(score, voice, conn, data_dir))
            continue
        if voice.sound.synth:
            why = voice.sound.why
            choices.append(synth_for(voice, f"{PICKED}{why}" if why else ASKED_FOR_SYNTH))
            continue
        found, problem = None, "needs the catalogue"
        if conn is not None:
            found, problem = _catalogued(conn, data_dir, voice, keep.get(voice.name))
        found = found or _fallback(voice, conn)
        if voice.sound.hash and problem:  # say what became of the pick (REQ-BEN-16)
            pin = voice.sound.hash[:SHORT_HASH]
            reason = f"{found.reason}; the picked sound {pin} {problem}"
            found = replace(found, reason=reason, stands_in=True)
        choices.append(found)
    return choices


def clear(licence: str) -> bool:
    """Whether a sound with this licence may be published in a track: one made here, or
    one whose licence allows it."""
    return licence == OWN or licence in CLEAR


def licence_marker(choices: list[Choice]) -> str:
    """``licence:clear`` only if every ingredient may be published."""
    ok = all(clear(c.licence) for c in choices)
    return "licence:clear" if ok else "licence:private"
