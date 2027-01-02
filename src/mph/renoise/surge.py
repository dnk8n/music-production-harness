"""Surge XT's patches as Renoise keeps them (spec/components/renoise.md: REQ-REN-13,
REQ-REN-15).

Renoise keeps a plug-in instrument's own state in its preset data, in base64,
in a CDATA section between ``<ParameterChunk>`` tags (``bare`` takes the base64
out of it). Inside, Surge XT's state is its patch: the
tag "sub3", then little-endian 32-bit sizes of the patch's XML and of each
oscillator's wavetable (two scenes of three), then the XML, then the
wavetables. Surge XT's XML names each parameter by its storage name, such as
``a_osc1_type``, and gives its value.

An oscillator's seven settings (``a_osc1_param0`` to ``a_osc1_param6``) mean
what its type says: a Classic's second is its width, a Sine's its feedback.
When Surge XT's type is turned, as a parameter or in its window, Surge XT
sets those settings to the new type's own; a type changed in the XML alone
keeps the old type's, which the new type then reads with its own meanings
(a Classic's width of 0.5 played as a Sine's feedback of 0.5, as rich as a
saw: renoise-check, Dean's Mac, 2026-11-29). ``set_osc_type`` changes it as
Surge XT does.

What wraps the patch depends on the plug-in's format and on the host. Surge
XT is built with JUCE: an Audio Unit's state is a property list holding the
patch under JUCE's key "jucePluginState"; a VST3's is the patch with JUCE's
own data after it, which a host may keep as it is or in a VST3 preset
("VST3", its chunks listed at its end). Renoise 3.5.4 keeps the Audio Unit's
as a binary property list and the VST3's in a VST3 preset, the patch in its
"Comp" chunk (renoise-check, 2026-11-29). ``with_patch`` finds the patch in
any of these, edits it, and frames it again as it was, so Renoise loads it
as its own; ``framing`` says what it found, for scripts/renoise-check to
report how Renoise frames each format.

Outside Renoise, a JUCE host such as pedalboard keeps a VST3's state as
"VC2!", the size of an XML document, the document and a NUL; the document
holds the component's state in JUCE's own base64 (``juce_decode``), and that
is the patch with JUCE's data after it (Dean's Mac, 2026-11-29).
``host_patch`` reads the patch there and ``host_state`` puts one in, for
scripts/surge_lab.py. Surge XT's own patch files (.fxp) are a VST2 program
around the patch (``read_fxp``), in Surge XT's data folder (``DATA``).

Surge XT takes a turned knob on the next block it plays, and turning a knob
that picks a type (``picks_type``) gives that unit the type's own settings
then, so the lab and the Renoise take turn a recipe's knobs in the same
order (``in_turning_order``): the types first, a block, then the rest.
"""

from __future__ import annotations

import base64
import binascii
import html
import plistlib
import re
import struct
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path

TAG = b"sub3"
HEADER = struct.Struct("<4s7i")  # the tag, the XML's size, each oscillator's wavetable's
JUCE_KEY = "jucePluginState"
PRESET = struct.Struct("<4si32sq")  # "VST3", its version, the class id, where its list is
PRESET_MAGIC = b"VST3"
LIST_MAGIC = b"List"
ENTRY = struct.Struct("<4sqq")  # a VST3 preset chunk's id, where it starts, its size
DUMPED = 48  # bytes shown of what comes before and after a patch
CDATA = ("<![CDATA[", "]]>")  # how Renoise 3.5.4 wraps a chunk's base64 (renoise-check, 2026-11-29)
JUCE_DIGITS = ".ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+"  # 6 bits each
VC2 = struct.Struct("<4sI")  # "VC2!", then the XML's size: how a JUCE host keeps a state
VC2_MAGIC = b"VC2!"
COMPONENT = re.compile(rb"(<IComponent>)([^<]*)(</IComponent>)")
FXP = struct.Struct(">4si4si4sii28si")  # a VST2 program: "CcnK", its size, "FPCh", its
# version, the plug-in's id ("cjs3"), its version, its parameters, its name, its chunk's size
FXP_MAGIC = (b"CcnK", b"FPCh", b"cjs3")
# Each oscillator type's seven settings as Surge XT sets them when the type is
# chosen (its oscillators' init_default_values), as its XML writes them: the
# value's type (0 a whole number, 2 a fraction), the value, and "1" for a
# setting that starts switched off. Only the types mph has needed so far.
OSC_TYPES = {
    0: (  # Classic: shape, width 1 and 2, sub mix, sync, unison detune and voices
        ("2", "0.000000", ""), ("2", "0.500000", ""), ("2", "0.500000", ""),
        ("2", "0.000000", ""), ("2", "0.000000", ""), ("2", "0.100000", ""), ("0", "1", ""),
    ),
    1: (  # Sine: shape, feedback, FM behaviour, low cut and high cut (off), unison
        ("0", "0", ""), ("2", "0.000000", ""), ("0", "1", ""), ("2", "-60.000000", "1"),
        ("2", "70.000000", "1"), ("2", "0.100000", ""), ("0", "1", ""),
    ),
}  # fmt: skip


DATA = Path("/Library/Application Support/Surge XT")  # on a Mac: its patches and wavetables


def installed() -> bool:
    """Whether Surge XT is on this computer: its patches come with it."""
    return DATA.is_dir()


def picks_type(name: str) -> bool:
    """A knob that picks a unit's type: an oscillator's, a filter's, a
    waveshaper's or an effect's ("A Osc 1 Type"; a filter's subtype isn't one)."""
    return "type" in re.findall(r"[a-z0-9]+", name.lower())


def in_turning_order(names: Iterable[str]) -> list[str]:
    """The knobs' names, the types first, each lot in the order given."""
    given = list(names)
    return [n for n in given if picks_type(n)] + [n for n in given if not picks_type(n)]


class SurgeError(ValueError):
    """A chunk with no Surge XT patch in it, or a patch that doesn't add up."""


@dataclass(frozen=True, slots=True)
class Patch:
    """A Surge XT patch, as its state holds it."""

    xml: str
    tables: tuple[int, ...] = (0,) * 6  # each oscillator's wavetable's size in bytes
    data: bytes = b""  # the wavetables, after the XML
    encoding: str = "utf-8"  # how its XML was written: a few old patches are Latin-1

    def state(self) -> bytes:
        body = self.xml.encode(self.encoding)
        return HEADER.pack(TAG, len(body), *self.tables) + body + self.data


def read_patch(state: bytes) -> tuple[Patch, int]:
    """The patch at the start of ``state``, and the byte after it."""
    if len(state) < HEADER.size or state[:4] != TAG:
        raise SurgeError("no Surge XT patch (sub3) here")
    _, size, *tables = HEADER.unpack_from(state)
    end = HEADER.size + size + sum(tables)
    if min(size, *tables) < 0 or end > len(state):
        raise SurgeError(f"a Surge XT patch that says it is {end} bytes long, in {len(state)}")
    body, data = state[HEADER.size : HEADER.size + size], state[HEADER.size + size : end]
    try:
        return Patch(body.decode("utf-8"), tuple(tables), data), end
    except UnicodeDecodeError:  # three of Dean's 3,008 patch files, such as "µcomputer"
        return Patch(body.decode("latin-1"), tuple(tables), data, "latin-1"), end


Edit = Callable[[Patch], Patch]


@dataclass(frozen=True, slots=True)
class Found:
    """Where a chunk's patch is: what holds it, and the bytes around it there."""

    container: str  # how the chunk wraps it, for people
    patch: Patch
    before: bytes  # in what holds it, before the patch
    after: bytes  # and after it, such as JUCE's own data


def _splice(blob: bytes, edit: Edit) -> bytes:
    """``blob`` with the patch in it edited, everything around it kept."""
    at = blob.find(TAG)
    if at < 0:
        raise SurgeError("no Surge XT patch (sub3) in it")
    patch, end = read_patch(blob[at:])
    return blob[:at] + edit(patch).state() + blob[at + end :]


def _find(blob: bytes, container: str) -> Found:
    at = blob.find(TAG)
    if at < 0:
        raise SurgeError(f"no Surge XT patch (sub3) in {container}")
    patch, end = read_patch(blob[at:])
    return Found(container, patch, blob[:at], blob[at + end :])


def bare(chunk: str) -> str:
    """The base64 of a chunk as Renoise keeps it, out of its CDATA section."""
    text = chunk.strip()
    if text.startswith(CDATA[0]) and text.endswith(CDATA[1]):
        text = text[len(CDATA[0]) : -len(CDATA[1])]
    return "".join(text.split())


def preset_chunk(preset: str) -> str:
    """A plug-in's own state in a device's preset data, as Renoise keeps it:
    the base64 between ``<ParameterChunk>`` tags, out of its CDATA section."""
    start, end = preset.find("<ParameterChunk>"), preset.find("</ParameterChunk>")
    if start < 0 or end < start:
        raise SurgeError("the plug-in's preset data has no <ParameterChunk>")
    return bare(preset[start + len("<ParameterChunk>") : end])


def _decoded(chunk: str) -> bytes:
    """The chunk's bytes. Anything but base64 is refused rather than skipped:
    skipping the letters of "CDATA" shifted every byte after them."""
    try:
        return base64.b64decode(bare(chunk), validate=True)
    except (binascii.Error, ValueError) as exc:
        raise SurgeError(f"not base64: {exc}") from exc


def _is_plist(raw: bytes) -> bool:
    return raw.startswith(b"bplist") or (raw.lstrip()[:5] == b"<?xml" and b"<plist" in raw[:400])


def _plist(raw: bytes) -> dict[str, object]:
    try:
        found = plistlib.loads(raw)
    except (plistlib.InvalidFileException, ValueError, KeyError) as exc:
        raise SurgeError(f"a property list that won't read: {exc}") from exc
    if not isinstance(found, dict):
        raise SurgeError(f"a property list holding a {type(found).__name__}, not a dictionary")
    return found


def _state_key(found: Mapping[str, object]) -> str:
    """The property list's key that holds the patch: JUCE's, or any that does."""
    if isinstance(found.get(JUCE_KEY), bytes):
        return JUCE_KEY
    for key, value in found.items():
        if isinstance(value, bytes) and TAG in value:
            return key
    raise SurgeError(f"no Surge XT patch in the property list (its keys: {', '.join(found)})")


def _chunks(raw: bytes) -> tuple[bytes, list[tuple[bytes, bytes]]]:
    """A VST3 preset's header and its chunks, as (id, data), in their order."""
    if len(raw) < PRESET.size:
        raise SurgeError("a VST3 preset too short for its header")
    _, _, _, listed = PRESET.unpack_from(raw)
    if raw[listed : listed + 4] != LIST_MAGIC:
        raise SurgeError(f"a VST3 preset whose chunk list isn't at byte {listed}")
    (count,) = struct.unpack_from("<i", raw, listed + 4)
    entries = [ENTRY.unpack_from(raw, listed + 8 + n * ENTRY.size) for n in range(count)]
    found = [(name, raw[start : start + size]) for name, start, size in sorted(entries, key=_at)]
    return raw[: PRESET.size], found


def _at(entry: tuple[bytes, int, int]) -> int:
    return entry[1]


def _preset(header: bytes, chunks: list[tuple[bytes, bytes]]) -> bytes:
    """A VST3 preset of these chunks, laid out one after another, then the list."""
    body, entries, at = b"", b"", PRESET.size
    for name, data in chunks:
        entries += ENTRY.pack(name, at, len(data))
        body, at = body + data, at + len(data)
    magic, version, cid, _ = PRESET.unpack_from(header)
    listing = LIST_MAGIC + struct.pack("<i", len(chunks)) + entries
    return PRESET.pack(magic, version, cid, at) + body + listing


def _component(chunks: list[tuple[bytes, bytes]]) -> int:
    """Which of a VST3 preset's chunks holds the patch: its component state."""
    names = [name for name, _ in chunks]
    if b"Comp" in names:
        return names.index(b"Comp")
    for n, (_, data) in enumerate(chunks):
        if TAG in data:
            return n
    raise SurgeError(f"no Surge XT patch in the VST3 preset (its chunks: {names})")


def with_patch(chunk: str, edit: Edit) -> str:
    """The chunk (base64, as Renoise keeps it) with its Surge XT patch edited
    and everything around it kept as it was."""
    raw = _decoded(chunk)
    if raw[:4] == PRESET_MAGIC:
        header, chunks = _chunks(raw)
        n = _component(chunks)
        chunks[n] = (chunks[n][0], _splice(chunks[n][1], edit))
        made = _preset(header, chunks)
    elif _is_plist(raw):
        found = _plist(raw)
        key = _state_key(found)
        found[key] = _splice(found[key], edit)  # type: ignore[arg-type] # bytes: see _state_key
        fmt = plistlib.FMT_BINARY if raw.startswith(b"bplist") else plistlib.FMT_XML
        made = plistlib.dumps(found, fmt=fmt, sort_keys=False)
    else:
        made = _splice(raw, edit)
    return base64.b64encode(made).decode("ascii")


def find(chunk: str) -> Found:
    """Where a chunk's Surge XT patch is, and the patch."""
    raw = _decoded(chunk)
    if raw[:4] == PRESET_MAGIC:
        _, chunks = _chunks(raw)
        name, data = chunks[_component(chunks)]
        listed = ", ".join(f"{n.decode('latin-1')} ({len(d)} bytes)" for n, d in chunks)
        return _find(data, f"a VST3 preset's {name.decode('latin-1')} chunk (chunks: {listed})")
    if _is_plist(raw):
        found = _plist(raw)
        key = _state_key(found)
        kind = "a binary" if raw.startswith(b"bplist") else "an XML"
        keys = ", ".join(f"{k} ({_kind(v)})" for k, v in found.items())
        return _find(found[key], f"{kind} property list's {key} (keys: {keys})")  # type: ignore[arg-type]
    return _find(raw, "the chunk itself")


def _kind(value: object) -> str:
    if isinstance(value, bytes | str):
        return f"{type(value).__name__} of {len(value)}"
    return f"{type(value).__name__} {value!r}"[:60]


def dump(data: bytes) -> str:
    """Bytes as hex, then as text where they're printable, for a report."""
    text = "".join(chr(b) if chr(b).isascii() and chr(b).isprintable() else "." for b in data)
    return f"{data.hex(' ')} |{text}|"


def framing(chunk: str) -> list[str]:
    """What a chunk holds, line by line, for scripts/renoise-check's report."""
    raw = _decoded(chunk)
    lines = [f"{len(raw)} bytes, starting {dump(raw[:DUMPED])}"]
    try:
        found = find(chunk)
    except SurgeError as exc:
        return [*lines, str(exc)]
    patch = found.patch
    lines.append(
        f"Surge XT's patch is in {found.container}: XML of {len(patch.xml.encode())} bytes, "
        f"wavetables of {sum(patch.tables)}; {len(found.before)} bytes before it there, "
        f"{len(found.after)} after"
    )
    if found.before:
        lines.append(f"before it: {dump(found.before[-DUMPED:])}")
    if found.after:
        lines.append(f"after it: {dump(found.after[:DUMPED])}")
    head = re.search(r"<patch\b[^>]*>", patch.xml)
    lines.append(
        f"its XML: {head.group(0) if head else 'no <patch> element'}, named {name(patch)!r}"
    )
    return lines


def _element(storage: str) -> re.Pattern[str]:
    return re.compile(rf'(<{re.escape(storage)}\b[^>]*?\bvalue=")([^"]*)(")')


def value(patch: Patch, storage: str) -> str | None:
    """A parameter's value as the patch writes it, by its storage name."""
    found = _element(storage).search(patch.xml)
    return found.group(2) if found else None


def set_values(patch: Patch, values: Mapping[str, float]) -> Patch:
    """The patch with each parameter, by its storage name (``a_osc1_type``),
    set to a value: an int for a choice, as Surge XT numbers them, else the
    value in the parameter's own units."""
    xml, missing = patch.xml, []
    for storage, wanted in values.items():
        text = str(wanted) if isinstance(wanted, int) else f"{wanted:.6f}"
        xml, count = _element(storage).subn(rf"\g<1>{text}\g<3>", xml, 1)
        if not count:
            missing.append(storage)
    if missing:
        raise SurgeError(f"the patch has no {', '.join(missing)}")
    return replace(patch, xml=xml)


SOURCES = {  # the modulation sources a built voice routes, as mph names them, and Surge XT numbers
    "Velocity": 1,
    "Keytrack": 2,
    "Amp EG": 15,
    "Filter EG": 16,
    **{f"Voice LFO {n}": 16 + n for n in range(1, 7)},
    **{f"Scene LFO {n}": 22 + n for n in range(1, 7)},
}


def with_routes(patch: Patch, routes: Iterable[tuple[str, str, float, int]]) -> Patch:
    """The patch with each modulation routing, (source, target, depth, output),
    written as Surge XT writes one: inside the target's element, by its storage
    name (``a_vca_level``), after any it has, its depth in the target's own
    units, from the source's output (a Formula modulator's, from 1)."""
    xml, missing = patch.xml, []
    for source, target, depth, output in routes:
        if source not in SOURCES:
            raise SurgeError(f"mph routes no {source!r}: it routes {', '.join(SOURCES)}")
        routing = (
            f'<modrouting source="{SOURCES[source]}" depth="{depth:.6f}" muted="0" '
            f'source_index="{output - 1}" />'
        )
        found = re.search(rf"<{re.escape(target)}\b([^>]*?)\s*(/?)>", xml)
        if found is None:
            missing.append(target)
            continue
        if found.group(2):  # <a_vca_level ... /> holds nothing yet
            held = f"<{target}{found.group(1)}>{routing}</{target}>"
            xml = xml[: found.start()] + held + xml[found.end() :]
            continue
        close = xml.find(f"</{target}>", found.end())
        if close < 0:
            raise SurgeError(f"the patch's {target} isn't closed")
        xml = xml[:close] + routing + xml[close:]
    if missing:
        raise SurgeError(f"the patch has no {', '.join(missing)}")
    return replace(patch, xml=xml)


LFO = re.compile(r"([ab])_lfo([0-9]|1[01])")  # a scene's LFO in a patch: 0-5 voice, 6-11 scene
FORMULA_SHAPE = 9  # the LFO shape that runs its formula (Surge XT 1.3.4)
INTERPRETER = "1001"  # the Lua Surge XT 1.3.4 writes formulas for


def with_formulas(patch: Patch, formulas: Mapping[str, str]) -> Patch:
    """The patch with each LFO, by its name in the patch (``a_lfo6``), turned to
    Formula and running ``formulas[name]``, Lua, stored as Surge XT stores it:
    in base64, under ``<formulae>``, by scene and index, in place of any it had."""
    found = {name: LFO.fullmatch(name) for name in formulas}
    if unknown := [name for name, lfo in found.items() if lfo is None]:
        raise SurgeError(f"the patch has no LFO {', '.join(unknown)}: they're a_lfo0 to b_lfo11")
    xml = set_values(patch, {f"{name}_shape": FORMULA_SHAPE for name in formulas}).xml
    for name, lfo in found.items():
        assert lfo is not None  # noqa: S101 - refused above
        at = f'scene="{"ab".index(lfo.group(1))}" i="{lfo.group(2)}"'
        coded = base64.b64encode(formulas[name].encode("utf-8")).decode("ascii")
        element = f'<formula {at} formula="{coded}" interpreter="{INTERPRETER}" />'
        had = re.search(rf"<formula\s+{at}[^>]*/>", xml)
        if had:
            xml = xml[: had.start()] + element + xml[had.end() :]
            continue
        xml = re.sub(r"<formulae\s*/>", "<formulae></formulae>", xml, count=1)
        if "</formulae>" in xml:
            xml = xml.replace("</formulae>", element + "</formulae>", 1)
        else:
            xml = xml.replace("</patch>", f"<formulae>{element}</formulae></patch>", 1)
    return replace(patch, xml=xml)


def set_osc_type(patch: Patch, osc: str, kind: int) -> Patch:
    """The patch with oscillator ``osc`` (``a_osc1``) turned to type ``kind``
    (Surge XT numbers them from Classic, 0) as Surge XT turns it: its seven
    settings set to the new type's own. Anything modulating a setting stays."""
    if kind not in OSC_TYPES:
        known = ", ".join(str(k) for k in sorted(OSC_TYPES))
        raise SurgeError(
            f"mph doesn't know what Surge XT sets oscillator type {kind}'s settings to (only "
            f"{known}); turn the type as a parameter instead, and Surge XT sets them"
        )
    xml = set_values(patch, {f"{osc}_type": kind}).xml
    for n, (valtype, wanted, off) in enumerate(OSC_TYPES[kind]):
        storage = f"{osc}_param{n}"
        attributes = f'type="{valtype}" value="{wanted}"' + (f' deactivated="{off}"' if off else "")
        xml, count = re.subn(
            rf"<{storage}\b[^>]*?(\s*/)?>", rf"<{storage} {attributes}\g<1>>", xml, count=1
        )
        if not count:
            raise SurgeError(f"the patch has no {storage}")
    return replace(patch, xml=xml)


def set_matching(patch: Patch, storage: str, wanted: float) -> Patch:
    """The patch with every parameter whose storage name matches the regular
    expression ``storage`` (whole names only) set to ``wanted``, written as
    ``set_values`` writes it. A patch with none of them is refused."""
    found = [name for name in values(patch) if re.fullmatch(storage, name)]
    if not found:
        raise SurgeError(f"the patch has no parameter like {storage}")
    return set_values(patch, dict.fromkeys(found, wanted))


ELEMENT = re.compile(r'<(\w+)\b[^>]*?\bvalue="([^"]*)"')


def values(patch: Patch) -> dict[str, str]:
    """Every parameter's value as the patch writes it, by storage name, in order."""
    return dict(ELEMENT.findall(patch.xml.split("<parameters>", 1)[-1].split("</parameters>")[0]))


def changes(base: Patch, patch: Patch) -> dict[str, str]:
    """The parameters ``patch`` writes differently from ``base``, by storage
    name: with ``set_values``, they make ``base`` into ``patch``."""
    before = values(base)
    return {name: now for name, now in values(patch).items() if before.get(name) != now}


META = re.compile(r'(<meta\b[^>]*?\bname=")([^"]*)(")')


def name(patch: Patch) -> str | None:
    """The patch's name, as Surge XT shows it: "808s & More", not as its XML
    writes it ("808s &amp; More")."""
    found = META.search(patch.xml)
    return html.unescape(found.group(2)) if found else None


def renamed(patch: Patch, new: str) -> Patch:
    """The patch with a new name."""
    escaped = new.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")
    xml, count = META.subn(lambda m: m.group(1) + escaped + m.group(3), patch.xml, 1)
    if not count:
        raise SurgeError("the patch has no <meta> name")
    return replace(patch, xml=xml)


def juce_encode(data: bytes) -> str:
    """Bytes in JUCE's own base64 (MemoryBlock::toBase64Encoding): their
    count, a dot, then six bits a digit, least significant first."""
    digits: list[str] = []
    for at in range(0, len(data), 3):
        group = int.from_bytes(data[at : at + 3], "little")
        digits += [JUCE_DIGITS[(group >> (6 * k)) & 63] for k in range(4)]
    return f"{len(data)}." + "".join(digits[: (len(data) * 8 + 5) // 6])


def juce_decode(text: str) -> bytes:
    """The bytes of JUCE's own base64 (``juce_encode``). Anything but its
    digits, apart from white space, is refused."""
    count, dot, digits = text.strip().partition(".")
    if not dot or not count.isdigit():
        raise SurgeError("not JUCE's base64: it starts with no size and a dot")
    index = {digit: n for n, digit in enumerate(JUCE_DIGITS)}
    try:
        sixes = [index[c] for c in digits if not c.isspace()]
    except KeyError as exc:
        raise SurgeError(f"not JUCE's base64: {exc.args[0]!r} isn't one of its digits") from exc
    found = bytearray()
    for at in range(0, len(sixes), 4):
        group = sum(six << (6 * k) for k, six in enumerate(sixes[at : at + 4]))
        found += group.to_bytes(3, "little")
    if len(found) < int(count):
        raise SurgeError(f"JUCE's base64 that says it holds {count} bytes, in {len(found)}")
    return bytes(found[: int(count)])


def _host_xml(raw: bytes) -> bytes:
    if len(raw) < VC2.size or raw[:4] != VC2_MAGIC:
        raise SurgeError("not a JUCE host's VST3 state: it doesn't start with VC2!")
    _, size = VC2.unpack_from(raw)
    if VC2.size + size > len(raw):
        raise SurgeError(f"a JUCE host's state whose XML says it is {size} bytes, in {len(raw)}")
    return raw[VC2.size : VC2.size + size]


def _icomponent(raw: bytes) -> re.Match[bytes]:
    found = COMPONENT.search(_host_xml(raw))
    if found is None:
        raise SurgeError("a JUCE host's VST3 state with no <IComponent>")
    return found


def host_patch(raw: bytes) -> Patch:
    """The patch in a JUCE host's VST3 state (pedalboard's ``raw_state``)."""
    return _find(juce_decode(_icomponent(raw).group(2).decode("ascii")), "IComponent").patch


def host_state(raw: bytes, patch: Patch) -> bytes:
    """A JUCE host's VST3 state with ``patch`` in place of its own, and every
    other byte, JUCE's data after the patch among them, kept."""
    xml, found = _host_xml(raw), _icomponent(raw)
    state = _splice(juce_decode(found.group(2).decode("ascii")), lambda _: patch)
    text = juce_encode(state).encode("ascii")
    made = xml[: found.start(2)] + text + xml[found.end(2) :]
    return VC2.pack(VC2_MAGIC, len(made)) + made + b"\0"


def read_fxp(data: bytes) -> tuple[str, Patch]:
    """A Surge XT patch file's name and patch: a VST2 program ("CcnK", "FPCh",
    the plug-in's id "cjs3") whose chunk is the patch."""
    if len(data) < FXP.size:
        raise SurgeError("too short for a Surge XT patch file")
    magic, _, kind, _, plugin, _, _, raw_name, size = FXP.unpack_from(data)
    if (magic, kind, plugin) != FXP_MAGIC:
        raise SurgeError(f"not a Surge XT patch file: {magic!r} {kind!r} {plugin!r}")
    patch, _ = read_patch(data[FXP.size : FXP.size + size])
    return name(patch) or raw_name.split(b"\0")[0].decode("latin-1"), patch
