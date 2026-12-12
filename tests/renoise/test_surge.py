"""Surge XT's patches as Renoise keeps them (src/mph/renoise/surge.py, REQ-REN-13)."""

from __future__ import annotations

import base64
import plistlib
import struct

import pytest

from mph.renoise import surge

XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>
<patch revision="21">
    <meta name="Init Saw" category="Templates" comment="" author="Surge Synth Team" />
    <parameters>
        <volume type="2" value="-2.000000" />
        <a_osc1_type type="0" value="0" />
        <a_osc1_retrigger type="1" value="0" />
        <a_filter1_cutoff type="2" value="3.000000" extend_range="0" />
    </parameters>
</patch>
"""
TRAILER = b"\x00" * 8 + b"private" + struct.pack("<q", 7) + b"JUCEPrivateData"


def chunk(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def to_sine(patch: surge.Patch) -> surge.Patch:
    return surge.renamed(surge.set_values(patch, {"a_osc1_type": 1}), "mph check")


def preset(chunks: list[tuple[bytes, bytes]]) -> bytes:
    """A VST3 preset, as Steinberg's SDK writes one: its header, its chunks,
    then their list."""
    body, entries, at = b"", b"", surge.PRESET.size
    for name, data in chunks:
        entries += struct.pack("<4sqq", name, at, len(data))
        body, at = body + data, at + len(data)
    cid = b"ABCDEF019182FAEB566D624153675854"
    listing = b"List" + struct.pack("<i", len(chunks)) + entries
    return struct.pack("<4si32sq", b"VST3", 1, cid, at) + body + listing


@pytest.mark.req("REQ-REN-13")
def test_a_patch_is_its_xml_between_a_header_and_its_wavetables() -> None:
    tables = (12, 0, 0, 0, 0, 0)
    patch = surge.Patch(XML, tables, b"w" * 12)
    state = patch.state()
    assert state[:4] == b"sub3"
    assert struct.unpack_from("<i", state, 4) == (len(XML.encode()),)
    assert surge.read_patch(state + b"after") == (patch, len(state))
    with pytest.raises(surge.SurgeError, match="no Surge XT patch"):
        surge.read_patch(b"VC2!" + state)
    with pytest.raises(surge.SurgeError, match="says it is 463 bytes long, in 457"):
        surge.read_patch(state[:-6])


@pytest.mark.req("REQ-REN-13")
def test_a_patch_is_edited_by_its_parameters_storage_names() -> None:
    patch = surge.Patch(XML)
    edited = surge.set_values(patch, {"a_osc1_type": 1, "a_filter1_cutoff": -7.5})
    assert surge.value(edited, "a_osc1_type") == "1"
    assert surge.value(edited, "a_filter1_cutoff") == "-7.500000"
    assert 'extend_range="0"' in edited.xml  # the rest of the element is kept
    assert surge.value(edited, "volume") == "-2.000000"
    with pytest.raises(surge.SurgeError, match="the patch has no a_osc9_type, b_volume"):
        surge.set_values(patch, {"a_osc9_type": 1, "b_volume": 0.0})
    assert (surge.name(patch), surge.name(surge.renamed(patch, 'A "B" & C'))) == (
        "Init Saw",
        'A "B" & C',  # as Surge XT shows it, though its XML escapes it
    )
    assert 'name="A &quot;B&quot; &amp; C"' in surge.renamed(patch, 'A "B" & C').xml


@pytest.mark.req("REQ-REN-13")
def test_an_audio_units_patch_is_juces_state_in_a_property_list() -> None:
    state = surge.Patch(XML).state()
    for fmt in (plistlib.FMT_BINARY, plistlib.FMT_XML):
        held = {
            "data": b"",
            "manufacturer": 1449946689,
            "name": "Untitled",
            "jucePluginState": state,
        }
        raw = plistlib.dumps(held, fmt=fmt)
        edited = base64.b64decode(surge.with_patch(chunk(raw), to_sine))
        assert edited.startswith(b"bplist") == (fmt == plistlib.FMT_BINARY)  # framed as it was
        found = plistlib.loads(edited)
        assert {k: v for k, v in found.items() if k != "jucePluginState"} == {
            "data": b"",
            "manufacturer": 1449946689,
            "name": "Untitled",
        }
        patch, _ = surge.read_patch(found["jucePluginState"])
        assert (surge.value(patch, "a_osc1_type"), surge.name(patch)) == ("1", "mph check")
    held = {"jucePluginState": state, "version": 0}
    lines = surge.framing(chunk(plistlib.dumps(held, fmt=plistlib.FMT_BINARY)))
    assert lines[1].startswith(
        "Surge XT's patch is in a binary property list's jucePluginState (keys: "
        "jucePluginState (bytes of 451), version (int 0)): XML of 419 bytes, wavetables of 0"
    )
    assert lines[-1] == """its XML: <patch revision="21">, named 'Init Saw'"""


@pytest.mark.req("REQ-REN-13")
def test_a_vst3s_patch_is_found_with_juces_data_after_it_kept() -> None:
    state = surge.Patch(XML).state()
    raw = b"\x01\x00\x00\x00" + state + TRAILER  # whatever a host puts first, kept as it is
    found = base64.b64decode(surge.with_patch(chunk(raw), to_sine))
    assert found.startswith(b"\x01\x00\x00\x00") and found.endswith(TRAILER)
    patch, end = surge.read_patch(found[4:])
    assert surge.value(patch, "a_osc1_type") == "1"
    assert found[4 + end :] == TRAILER
    lines = surge.framing(chunk(raw))
    assert "Surge XT's patch is in the chunk itself" in lines[1]
    assert "4 bytes before it there, 38 after" in lines[1]
    assert lines[2] == "before it: 01 00 00 00 |....|"
    assert lines[3].startswith("after it: 00 00 00 00 00 00 00 00 70 72")


@pytest.mark.req("REQ-REN-13")
def test_a_vst3_presets_component_chunk_is_edited_and_its_list_kept_true() -> None:
    state = surge.Patch(XML).state()
    raw = preset([(b"Comp", state + TRAILER), (b"Cont", b"controller")])
    edited = base64.b64decode(surge.with_patch(chunk(raw), to_sine))
    header, chunks = surge._chunks(edited)
    assert header[:4] == b"VST3" and [name for name, _ in chunks] == [b"Comp", b"Cont"]
    patch, end = surge.read_patch(chunks[0][1])
    assert surge.name(patch) == "mph check" and chunks[0][1][end:] == TRAILER
    assert chunks[1][1] == b"controller"
    assert edited == preset([(b"Comp", patch.state() + TRAILER), (b"Cont", b"controller")])
    lines = surge.framing(chunk(raw))
    assert "a VST3 preset's Comp chunk (chunks: Comp (489 bytes), Cont (10 bytes))" in lines[1]


@pytest.mark.req("REQ-REN-13")
def test_a_chunk_with_no_patch_says_what_it_holds() -> None:
    lines = surge.framing(chunk(b"name=value"))
    assert lines == [
        "10 bytes, starting 6e 61 6d 65 3d 76 61 6c 75 65 |name=value|",
        "no Surge XT patch (sub3) in the chunk itself",
    ]
    with pytest.raises(surge.SurgeError, match="no Surge XT patch in the property list"):
        surge.with_patch(chunk(plistlib.dumps({"name": "Untitled"})), to_sine)
    with pytest.raises(surge.SurgeError, match="holding a list, not a dictionary"):
        surge.find(chunk(plistlib.dumps(["sub3"])))
    with pytest.raises(surge.SurgeError, match="chunk list isn't at byte"):
        surge.find(chunk(b"VST3" + bytes(60)))
    with pytest.raises(surge.SurgeError, match="no Surge XT patch in the VST3 preset"):
        surge.find(chunk(preset([(b"Cont", b"controller")])))


@pytest.mark.req("REQ-REN-13")
def test_a_patch_is_found_under_any_key_or_chunk_that_holds_one() -> None:
    state = surge.Patch(XML).state()
    raw = plistlib.dumps({"state": b"juce" + state}, fmt=plistlib.FMT_BINARY)
    assert surge.find(chunk(raw)).before == b"juce"  # not JUCE's key, but it holds the patch
    vst3 = preset([(b"Data", state)])  # not called Comp, but it holds the patch
    assert surge.name(surge.find(chunk(vst3)).patch) == "Init Saw"
    for broken, problem in (
        ("abc", "not base64"),
        (chunk(b"bplist00 and nothing more"), "a property list that won't read"),
        (chunk(b"VST3"), "a VST3 preset too short for its header"),
        (chunk(b"nothing here"), "no Surge XT patch .sub3. in it"),
    ):
        with pytest.raises(surge.SurgeError, match=problem):
            surge.with_patch(broken, to_sine)
    with pytest.raises(surge.SurgeError, match="the patch has no <meta> name"):
        surge.renamed(surge.Patch("<patch/>"), "x")


@pytest.mark.req("REQ-REN-13")
def test_a_chunk_comes_in_a_cdata_section_and_nothing_else_is_skipped() -> None:
    """Renoise 3.5.4 keeps a chunk's base64 in a CDATA section (renoise-check,
    2026-11-29). Decoding that leniently read the letters of "CDATA" as data
    and shifted every byte after them, so a VST3 chunk wouldn't decode."""
    raw = b"\x01\x00\x00\x00" + surge.Patch(XML).state() + TRAILER
    held = f"<![CDATA[{chunk(raw)}]]>"
    assert surge.bare(f"  {held}\n") == chunk(raw)
    assert surge.find(held).patch == surge.Patch(XML)
    assert base64.b64decode(surge.with_patch(held, to_sine)).endswith(TRAILER)
    assert "Surge XT's patch is in the chunk itself" in surge.framing(held)[1]
    with pytest.raises(surge.SurgeError, match="not base64"):
        surge.find(f"CDATA{chunk(raw)}")  # stray letters, refused rather than skipped


@pytest.mark.req("REQ-REN-14")
def test_juces_own_base64_counts_its_bytes_and_packs_six_bits_least_first() -> None:
    # JUCE's MemoryBlock::toBase64Encoding: the byte count, a dot, then each
    # six bits as one of ".A-Za-z0-9+", the least significant bits first.
    assert surge.juce_encode(b"") == "0."
    assert surge.juce_encode(b"\x00") == "1..."
    assert surge.juce_encode(b"\xff") == "1.+C"  # 63, then the top two bits: 3
    for data in (b"sub3", bytes(range(256)), b"x" * 1001):
        assert surge.juce_decode(surge.juce_encode(data)) == data
    assert surge.juce_decode("4.yUmX\ny.") == b"sub3"  # white space is skipped
    with pytest.raises(surge.SurgeError, match="no size"):
        surge.juce_decode("yUmXy.")
    with pytest.raises(surge.SurgeError, match="isn't one of its digits"):
        surge.juce_decode("4.yU=Xy.")
    with pytest.raises(surge.SurgeError, match="says it holds 9 bytes"):
        surge.juce_decode("9.yUmXy.")


def host(state: bytes) -> bytes:
    """A JUCE host's VST3 state, as pedalboard gives it on Dean's Mac."""
    xml = (
        b'<?xml version="1.0" encoding="UTF-8"?> <VST3PluginState><IComponent>'
        + surge.juce_encode(state).encode()
        + b"</IComponent></VST3PluginState>"
    )
    return b"VC2!" + struct.pack("<I", len(xml)) + xml + b"\0"


@pytest.mark.req("REQ-REN-14")
def test_a_juce_hosts_state_takes_a_new_patch_and_keeps_the_rest() -> None:
    patch = surge.Patch(XML)
    raw = host(patch.state() + TRAILER)
    assert surge.name(surge.host_patch(raw)) == "Init Saw"
    made = surge.host_state(raw, to_sine(patch))
    assert made == host(to_sine(patch).state() + TRAILER)  # JUCE's data after it kept
    assert surge.value(surge.host_patch(made), "a_osc1_type") == "1"
    with pytest.raises(surge.SurgeError, match="VC2!"):
        surge.host_patch(raw[4:])
    with pytest.raises(surge.SurgeError, match="no <IComponent>"):
        surge.host_patch(b"VC2!" + struct.pack("<I", 5) + b"<a/> \0")


def fxp(patch: surge.Patch, name: bytes = b"Init Saw") -> bytes:
    """A Surge XT patch file: a VST2 program whose chunk is the patch."""
    state = patch.state()
    size = surge.FXP.size - 8 + len(state)
    head = surge.FXP.pack(
        b"CcnK", size, b"FPCh", 1, b"cjs3", 1, 1, name.ljust(28, b"\0"), len(state)
    )
    return head + state


@pytest.mark.req("REQ-REN-14")
def test_a_surge_xt_patch_file_is_a_vst2_program_around_the_patch() -> None:
    name, patch = surge.read_fxp(fxp(surge.Patch(XML)))
    assert (name, patch) == ("Init Saw", surge.Patch(XML))  # the name its XML gives
    nameless = surge.Patch(XML.replace(' name="Init Saw"', ""))
    assert surge.read_fxp(fxp(nameless, b"Old Name"))[0] == "Old Name"
    with pytest.raises(surge.SurgeError, match="not a Surge XT patch file"):
        surge.read_fxp(fxp(surge.Patch(XML)).replace(b"cjs3", b"xxxx"))
    with pytest.raises(surge.SurgeError, match="too short"):
        surge.read_fxp(b"CcnK")


@pytest.mark.req("REQ-REN-14")
def test_a_patchs_values_and_what_another_changes_by_storage_name() -> None:
    patch = surge.Patch(XML)
    assert surge.values(patch) == {
        "volume": "-2.000000",
        "a_osc1_type": "0",
        "a_osc1_retrigger": "0",
        "a_filter1_cutoff": "3.000000",
    }
    turned = surge.set_values(patch, {"a_osc1_type": 9, "a_filter1_cutoff": 1.5})
    assert surge.changes(patch, turned) == {"a_osc1_type": "9", "a_filter1_cutoff": "1.500000"}
    assert surge.changes(patch, patch) == {}
    steady = surge.set_matching(patch, r"a_osc\d_retrigger", 1)
    assert surge.changes(patch, steady) == {"a_osc1_retrigger": "1"}
    with pytest.raises(surge.SurgeError, match="no parameter like b_drift"):
        surge.set_matching(patch, "b_drift", 0.0)


@pytest.mark.req("REQ-REN-14")
def test_a_patch_written_in_latin_1_reads_and_writes_back_the_same() -> None:
    old = surge.Patch(XML.replace("Init Saw", "\u00b5computer"), encoding="latin-1").state()
    assert b"\xb5computer" in old  # not UTF-8, as three of Dean's patch files are
    patch, end = surge.read_patch(old)
    assert (surge.name(patch), patch.encoding, end) == ("\u00b5computer", "latin-1", len(old))
    assert patch.state() == old  # unchanged, it gives back the same bytes
    assert surge.set_values(patch, {"a_osc1_type": 1}).state().count(b"\xb5") == 1


CLASSIC = """<patch revision="24">
    <meta name="Init Saw" category="Templates" comment="" />
    <parameters>
        <a_osc1_type type="0" value="0" />
        <a_osc1_param0 type="2" value="0.000000" />
        <a_osc1_param1 type="2" value="0.500000">
            <modrouting source="6" depth="0.250000" muted="0" source_index="0" />
        </a_osc1_param1>
        <a_osc1_param2 type="2" value="0.500000" />
        <a_osc1_param3 type="2" value="0.000000" />
        <a_osc1_param4 type="2" value="0.000000" />
        <a_osc1_param5 type="2" value="0.100000" extend_range="0" />
        <a_osc1_param6 type="0" value="1" />
        <a_osc2_param1 type="2" value="0.500000" />
    </parameters>
</patch>
"""


@pytest.mark.req("REQ-REN-13")
def test_an_oscillators_type_is_changed_with_the_new_types_own_settings() -> None:
    sine = surge.set_osc_type(surge.Patch(CLASSIC), "a_osc1", 1)
    assert surge.value(sine, "a_osc1_type") == "1"
    # A Classic's width of 0.5 would be the sine's feedback: the sine's own is 0.
    assert '<a_osc1_param1 type="2" value="0.000000">' in sine.xml
    assert '<a_osc1_param0 type="0" value="0" />' in sine.xml  # a whole number, its shape
    assert '<a_osc1_param2 type="0" value="1" />' in sine.xml
    assert '<a_osc1_param3 type="2" value="-60.000000" deactivated="1" />' in sine.xml
    assert '<a_osc1_param4 type="2" value="70.000000" deactivated="1" />' in sine.xml
    assert 'source="6" depth="0.250000"' in sine.xml  # what modulates a setting stays
    assert surge.value(sine, "a_osc2_param1") == "0.500000"  # another oscillator's are kept
    back = surge.set_osc_type(sine, "a_osc1", 0)
    assert surge.values(back) == surge.values(surge.Patch(CLASSIC))
    with pytest.raises(surge.SurgeError, match="oscillator type 2's settings"):
        surge.set_osc_type(surge.Patch(CLASSIC), "a_osc1", 2)
    short = CLASSIC.replace('        <a_osc1_param6 type="0" value="1" />\n', "")
    with pytest.raises(surge.SurgeError, match="no a_osc1_param6"):
        surge.set_osc_type(surge.Patch(short), "a_osc1", 1)


@pytest.mark.req("REQ-REN-15")
def test_a_routing_needs_a_source_mph_knows_and_a_whole_element() -> None:
    with pytest.raises(surge.SurgeError, match="mph routes no 'LFO 9': it routes Velocity"):
        surge.with_routes(surge.Patch(XML), [("LFO 9", "volume", 1.0, 1)])
    unclosed = surge.Patch(
        XML.replace('<volume type="2" value="-2.000000" />', '<volume type="2">')
    )
    with pytest.raises(surge.SurgeError, match="the patch's volume isn't closed"):
        surge.with_routes(unclosed, [("Velocity", "volume", 1.0, 1)])


@pytest.mark.req("REQ-REN-15")
def test_a_formula_is_stored_in_base64_by_scene_and_lfo_in_place_of_any_it_had() -> None:
    lfos = '<a_lfo0_shape type="0" value="0" /><b_lfo6_shape type="0" value="3" />'
    xml = XML.replace("</parameters>", lfos + "</parameters>")
    old = '<formula scene="1" i="6" formula="b2xk" interpreter="1001" />'
    had = xml.replace("</patch>", f"<formulae>{old}</formulae>\n</patch>")

    patch = surge.with_formulas(surge.Patch(had), {"b_lfo6": "new", "a_lfo0": "first"})

    assert (surge.value(patch, "a_lfo0_shape"), surge.value(patch, "b_lfo6_shape")) == ("9", "9")
    new, first = (base64.b64encode(text.encode()).decode() for text in ("new", "first"))
    stored = '<formula scene="{}" i="{}" formula="{}" interpreter="1001" />'
    both = stored.format(1, 6, new) + stored.format(0, 0, first)
    assert f"<formulae>{both}</formulae>" in patch.xml and "b2xk" not in patch.xml
    empty = surge.Patch(xml.replace("</patch>", "<formulae />\n</patch>"))
    once = surge.with_formulas(empty, {"a_lfo0": "first"}).xml
    assert f"<formulae>{stored.format(0, 0, first)}</formulae>" in once
    with pytest.raises(surge.SurgeError, match="the patch has no LFO c_lfo1, a_lfo12"):
        surge.with_formulas(surge.Patch(xml), {"c_lfo1": "x", "a_lfo12": "x"})
