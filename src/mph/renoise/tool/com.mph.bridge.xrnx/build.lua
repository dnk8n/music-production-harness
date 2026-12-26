-- Builds one song from a plan table (spec/components/renoise.md: REQ-REN-01, REQ-REN-06,
-- REQ-REN-09 to REQ-REN-13, REQ-REN-15, REQ-REN-16; spec/components/tracks.md: REQ-TRK-02,
-- REQ-TRK-04).
-- Pure use of the Renoise API, so tests can run it against a fake `renoise`.
--
-- A song plan:
--   bpm, lpb, lines, tpl, headroom_db, instruments (how many)
--   patterns = { { lines, section = name or nil }, ... }: a section starts a pattern
--   tracks = { { name, sample, volume, transpose, fine_tune, slices = {frame, ...},
--                instrument, clips = { { file, name }, ... } or nil,
--                zones = { { file, note, low, high }, ... } or nil (a sampled synth),
--                label (its instrument's name), release (seconds),
--                more = { { name, zones, instrument }, ... } or nil: its other
--                       instruments, accented or for a syllable (REQ-BEN-19),
--                       or a chopped break's copies, each { name, sample, volume,
--                       transpose, fine_tune, slices, instrument } (REQ-REN-16),
--                plugin = { name, kind, chunk, settings = { { name, value, unit, shows }, ... },
--                           types, describe } or nil: a plug-in instrument (REQ-REN-13,
--                           REQ-REN-15),
--                columns: note columns (a plug-in's chords and legato notes),
--                notes = { { line, delay, volume, note | slice | clip | off,
--                            sound (into more), glide, column }, ... } }, ... }
--   mix, modes: the mixer (mixer.lua), if the score has one
--   lead = { lines, name } or nil: the lead-in of a song with a plug-in (REQ-REN-13)
-- Lines are 0-based across the whole song; Renoise's own indices are 1-based.
-- A lead-in is an empty pattern before the music's patterns: lines and
-- patterns count from after it.

local mixer = require("mixer")
local slice = require("slice")

local M = {}

M.FILTER = "Audio/Effects/Native/Digital Filter"
M.AHDSR = "Modulation/AHDSR"
M.NOTE_OFF = 120
M.C4 = 48
M.GLIDE = "0G"
M.BLOCK_STEPS = 3 -- idle steps a plug-in gets to play a block: about a quarter of a second
M.NAMES = { "C-", "C#", "D-", "D#", "E-", "F-", "F#", "G-", "G#", "A-", "A#", "B-" }

-- A Renoise note as it shows in a pattern: 48 is C-4.
function M.note_name(note)
  return M.NAMES[note % 12 + 1] .. math.floor(note / 12)
end

-- A track inserted at or behind the master is a send track, so new sequencer
-- tracks go in at the front; every track is set up afresh anyway.
local function ensure_tracks(song, count)
  while song.sequencer_track_count < count do
    song:insert_track_at(1)
  end
  while song.sequencer_track_count > count do
    song:delete_track_at(song.sequencer_track_count)
  end
end

local function ensure_instruments(song, count)
  while #song.instruments < count do
    song:insert_instrument_at(#song.instruments + 1)
  end
  while #song.instruments > count do
    song:delete_instrument_at(#song.instruments)
  end
end

-- Makes the song's patterns, names its sections, and returns the line each
-- place in the sequence starts on. A song with a plug-in starts with its
-- lead-in (REQ-REN-13), an empty pattern named for it: Surge XT loses the
-- notes that start in a render's first moments (Dean's Mac, 2026-12-05), and
-- the renders are cut after it. No note's line falls in it.
local function ensure_patterns(song, plan)
  local first = mixer.music_position(plan, 1)
  local count = #plan.patterns + first - 1
  local sequencer = song.sequencer
  while #sequencer.pattern_sequence < count do
    sequencer:insert_new_pattern_at(#sequencer.pattern_sequence + 1)
  end
  while #sequencer.pattern_sequence > count do
    sequencer:delete_sequence_at(#sequencer.pattern_sequence)
  end
  local starts, line = {}, 0
  if plan.lead then
    local lead = song:pattern(sequencer.pattern_sequence[1])
    lead:clear()
    lead.number_of_lines = plan.lead.lines
    lead.name = plan.lead.name
    starts[1] = -math.huge
  end
  for n, wanted in ipairs(plan.patterns) do
    slice.pause()
    local position = mixer.music_position(plan, n)
    local pattern = song:pattern(sequencer.pattern_sequence[position])
    pattern:clear()
    pattern.number_of_lines = wanted.lines
    if wanted.section then
      sequencer:set_sequence_is_start_of_section(position, true)
      sequencer:set_sequence_section_name(position, wanted.section)
    end
    starts[position] = line
    line = line + wanted.lines
  end
  return starts
end

-- A track's columns, and with no mix, the bypassed filter of REQ-REN-06 (a
-- mix plans its own devices, that filter among them where it's wanted).
local function setup_track(track, plan, spare_filter)
  track.name = plan.name
  track.visible_note_columns = plan.columns or 1 -- a plug-in's chords play side by side
  track.volume_column_visible = true
  track.delay_column_visible = true
  if plan.zones then
    track.visible_effect_columns = 1 -- where glides go
  end
  if not spare_filter then
    return
  end
  local ok, device = pcall(track.insert_device_at, track, M.FILTER, #track.devices + 1)
  if ok and device then
    device.is_active = false -- ready to use, but bypassed so the render is unchanged
  end
end

local function tune(sample, plan)
  sample.volume = plan.volume
  sample.transpose = plan.transpose or 0
  sample.fine_tune = plan.fine_tune or 0
  sample.interpolation_mode = renoise.Sample.INTERPOLATE_SINC
end

-- Loads the sound and returns a function mapping a note plan to a Renoise note.
local function setup_instrument(instrument, plan)
  instrument.name = plan.name
  if #instrument.samples == 0 then
    instrument:insert_sample_at(1)
  end
  local sample = instrument.samples[1]
  if not sample.sample_buffer:load_from(plan.sample) then
    error("Renoise could not load " .. plan.sample)
  end
  sample.name = plan.name
  tune(sample, plan)
  for _, frame in ipairs(plan.slices or {}) do
    sample:insert_slice_marker(frame + 1)
  end
  local notes = {}
  for k = 1, #(plan.slices or {}) do
    local alias = instrument.samples[k + 1]
    notes[k] = alias.sample_mapping.base_note
    pcall(tune, alias, plan) -- slices may inherit these; set them anyway where allowed
  end
  return function(note)
    if note.slice then
      return notes[note.slice] or error(plan.name .. " has no slice " .. note.slice)
    end
    return note.note or M.C4
  end
end

-- One sample per clip, each on its own key from C-4 up, at its own pitch. Autoseek
-- plays a clip from the right place when playback starts in its middle, and
-- autofade keeps its cuts free of clicks.
local function setup_clips(instrument, plan)
  instrument.name = plan.name
  while #instrument.samples < #plan.clips do
    instrument:insert_sample_at(#instrument.samples + 1)
  end
  for k, clip in ipairs(plan.clips) do
    slice.pause()
    local sample = instrument.samples[k]
    if not sample.sample_buffer:load_from(clip.file) then
      error("Renoise could not load " .. clip.file)
    end
    sample.name = clip.name
    tune(sample, plan)
    sample.autoseek = true
    sample.autofade = true
    local key = M.C4 + k - 1
    sample.sample_mapping.base_note = key
    sample.sample_mapping.note_range = { key, key }
  end
  return function(note)
    return M.C4 + note.clip - 1
  end
end

-- A volume envelope that holds a note until its note-off, then releases it
-- over the synth's own release time (REQ-REN-09). Its parameters go in
-- `described`, like the mixer's devices.
local function release_envelope(instrument, release_s, described)
  if #instrument.sample_modulation_sets == 0 then
    instrument:insert_sample_modulation_set_at(1)
  end
  local set = instrument.sample_modulation_sets[1]
  set:init()
  set.name = "Gate"
  local volume = renoise.SampleModulationDevice.TARGET_VOLUME
  local ok, envelope = pcall(set.insert_device_at, set, M.AHDSR, volume, 1)
  if not ok or envelope == nil then
    error(string.format("%s: Renoise has no modulation device %s (it has %s)", instrument.name,
      M.AHDSR, mixer.near(set.available_devices, M.AHDSR)), 0)
  end
  if described[M.AHDSR] == nil then
    described[M.AHDSR] = mixer.describe(envelope)
  end
  if envelope.tempo_sync_switching_allowed then
    envelope.tempo_synced = false -- times in ms
  end
  envelope.attack.value = envelope.attack.value_min
  envelope.hold.value = envelope.hold.value_min
  envelope.sustain.value = envelope.sustain.value_max
  local release = mixer.value_for(M.AHDSR, envelope.release, "ms", release_s * 1000)
  if release == nil then
    error(string.format("%s: the AHDSR's %s never shows %g ms", instrument.name,
      envelope.release.name, release_s * 1000), 0)
  end
  envelope.release.value = release
end

-- A sampled synth (REQ-REN-09): one sample per sound, each on its own key and
-- the keys nearest it, and a new note releasing the one before.
local function setup_synth(instrument, plan, zones, name, described)
  instrument.name = name
  while #instrument.samples < #zones do
    instrument:insert_sample_at(#instrument.samples + 1)
  end
  while #instrument.samples > #zones do
    instrument:delete_sample_at(#instrument.samples)
  end
  release_envelope(instrument, plan.release or 0, described)
  for k, zone in ipairs(zones) do
    slice.pause()
    local sample = instrument.samples[k]
    if not sample.sample_buffer:load_from(zone.file) then
      error("Renoise could not load " .. zone.file)
    end
    sample.name = name .. " " .. M.note_name(zone.note)
    tune(sample, plan)
    sample.new_note_action = renoise.Sample.NEW_NOTE_ACTION_NOTE_OFF
    sample.modulation_set_index = 1
    sample.sample_mapping.base_note = zone.note
    sample.sample_mapping.note_range = { zone.low, zone.high }
  end
end

-- The path of the plug-in called `name` among those Renoise found, of `kind`
-- ("AU", "VST3") when the plan asks for one: one with that name, else one
-- whose name has it in. Else nil, and the names of the plug-ins that look
-- like it, for the error.
function M.find_plugin(properties, name, kind)
  local infos = properties.available_plugin_infos or {}
  if #infos == 0 then -- only paths: the name must be in one
    infos = {}
    for _, path in ipairs(properties.available_plugins or {}) do
      infos[#infos + 1] = { path = path, name = path }
    end
  end
  local want, names = name:lower(), {}
  local function kind_of(path)
    return kind == nil or kind == "" or path:find("/" .. kind .. "/", 1, true) ~= nil
  end
  for _, exact in ipairs({ true, false }) do
    for _, info in ipairs(infos) do
      local path = info.path or ""
      local short, long = (info.short_name or ""):lower(), (info.name or ""):lower()
      local named = (short == want or long == want)
        or (not exact and (short:find(want, 1, true) or long:find(want, 1, true)))
      if named and kind_of(path) then
        return path
      end
    end
  end
  for _, info in ipairs(infos) do
    names[#names + 1] = info.name or info.path
  end
  return nil, mixer.near(names, name)
end

-- A chunk's base64, out of the CDATA section Renoise keeps it in.
local function bare_chunk(chunk)
  return chunk:match("^%s*<!%[CDATA%[(.-)%]%]>%s*$") or chunk
end
M.bare_chunk = bare_chunk

-- Loads a plug-in's patch: its own saved state, given as Renoise keeps it in
-- the device's preset data (REQ-REN-13): base64, in a CDATA section when the
-- device's own chunk is in one, as Renoise 3.5.4 writes it.
function M.load_chunk(device, chunk, label)
  local data = device.active_preset_data
  local open = "<ParameterChunk>"
  local first = data:find(open, 1, true)
  local last = data:find("</ParameterChunk>", 1, true)
  if not first or not last then
    error(string.format("%s: %s keeps no <ParameterChunk> in its preset data", label, device.name), 0)
  end
  local body = bare_chunk(chunk)
  if data:sub(first + #open, last - 1):find("<![CDATA[", 1, true) then
    body = "<![CDATA[" .. body .. "]]>"
  end
  device.active_preset_data = data:sub(1, first + #open - 1) .. body .. data:sub(last)
end

-- Whether a parameter showing `shown` shows what `wanted` says: the same text
-- in any case, or the same number and unit to within a step of the last
-- digit either shows ("233.08 Hz" is "233.1 Hz"), since a host may round a
-- hair apart from the one the lab used.
function M.shows_as(shown, wanted)
  local a = tostring(shown):lower():gsub("^%s+", ""):gsub("%s+$", "")
  local b = tostring(wanted):lower():gsub("^%s+", ""):gsub("%s+$", "")
  if a == b then
    return true
  end
  local x, x_unit = a:match("^([%+%-]?%d*%.?%d+)%s*(.-)$")
  local y, y_unit = b:match("^([%+%-]?%d*%.?%d+)%s*(.-)$")
  if x == nil or y == nil or x_unit ~= y_unit then
    return false
  end
  local digits = math.min(#(x:match("%.(%d+)$") or ""), #(y:match("%.(%d+)$") or ""))
  return math.abs(tonumber(x) - tonumber(y)) <= 1.001 * 10 ^ -digits
end

local turned = {} -- each plug-in's settings that say what they show, to check again later

-- The parameter at `place` among a plug-in instrument's, as it is now: Renoise
-- makes a plug-in's parameters anew once it takes a patch, so one found
-- before is gone (REQ-REN-15).
local function knob(instrument, place)
  local device = instrument.plugin_properties.plugin_device
  if place == nil or device == nil then
    return nil
  end
  return device.parameters[place]
end

-- Adds a problem for each of a plug-in's settings that doesn't show what its
-- plan says (REQ-REN-15).
local function check_turned(entry, problems, when)
  for n, setting in ipairs(entry.settings) do
    local parameter = knob(entry.instrument, entry.places[n])
    if parameter ~= nil and setting.shows and not M.shows_as(parameter.value_string, setting.shows) then
      problems[#problems + 1] = string.format("%s%s: %s shows %s, not %s", when, entry.label,
        setting.name, tostring(parameter.value_string), setting.shows)
    end
  end
end

-- What's wrong with the last song's plug-ins now, as after its renders: each
-- setting must still show what its plan says (REQ-REN-15). A plug-in that
-- took its patch or a type late, only once the render played it, has lost
-- the knobs turned after it.
function M.check_plugins()
  local problems = {}
  for _, entry in ipairs(turned) do
    check_turned(entry, problems, "after the renders, ")
  end
  return problems
end

-- A plug-in instrument (REQ-REN-13, REQ-REN-15): the plug-in, then its patch,
-- then each setting in order, set by the value it shows or by its raw value;
-- the level-matching gain is its volume. While it is set up, Renoise keeps
-- the plug-in playing (no auto suspend), because Surge XT takes a new patch,
-- or a turned knob, on the next block it plays, and turning a type gives that
-- unit the type's own settings then. So the build lets a block go by after
-- the patch, after the settings that pick a type (the plan's first `types`)
-- and after the rest; then each setting the plan says what to show must show
-- it, and the plug-in suspends again as Renoise had it: kept playing through
-- the renders, Surge XT rendered a steadied patch a hair differently each
-- time (0.00014 of its peak apart; renoise-check, Dean's Mac, 2026-12-04). The
-- settings' parameters are found as soon as the plug-in loads, by the names
-- it gives them then, as the lab named them, and each is kept by its place
-- among them: once the plug-in takes a patch, Renoise has made them anew,
-- and a parameter found before is "a nil object ... no longer available"
-- (renoise-check, Dean's Mac, 2026-12-04). Asked to, it first records what
-- each parameter shows across its range, once for each plug-in, in
-- `described` (which turns every knob: the patch comes after). Renoise names
-- an instrument after the plug-in it loads ("AU: Surge XT (Init)"), so the
-- voice's name goes back on last.
local function setup_plugin(instrument, plan, described)
  local wanted = plan.plugin
  local properties = instrument.plugin_properties
  local path, near = M.find_plugin(properties, wanted.name, wanted.kind)
  if path == nil then
    local kind = (wanted.kind and wanted.kind ~= "") and (" as " .. wanted.kind) or ""
    error(string.format("%s: Renoise has no plug-in %s%s (it has %s)", plan.name, wanted.name, kind,
      near), 0)
  end
  if not properties:load_plugin(path) then
    error(string.format("%s: Renoise could not load the plug-in %s", plan.name, path), 0)
  end
  local suspends = properties.auto_suspend
  properties.auto_suspend = false
  local device = properties.plugin_device
  local settings, places, problems = wanted.settings or {}, {}, {}
  for n, setting in ipairs(settings) do
    local entry = { names = { setting.name }, unit = setting.unit, value = setting.value }
    local _, place = mixer.find(device, entry, problems, plan.name)
    places[n] = place
  end
  if wanted.describe and described[path] == nil then
    described[path] = mixer.describe(device)
  end
  if wanted.chunk then
    M.load_chunk(device, wanted.chunk, plan.name)
    slice.wait(M.BLOCK_STEPS)
  end
  local types = wanted.types or 0
  for n, setting in ipairs(settings) do
    slice.pause()
    local parameter = knob(instrument, places[n])
    if parameter ~= nil then
      local entry = { names = { setting.name }, unit = setting.unit, value = setting.value }
      mixer.turn(path, parameter, entry, problems, plan.name)
    end
    if n == types or n == #settings then
      slice.wait(M.BLOCK_STEPS)
    end
  end
  local entry = { label = plan.name, settings = settings, instrument = instrument, places = places }
  check_turned(entry, problems, "")
  if #problems > 0 then
    error(table.concat(problems, "\n"), 0)
  end
  turned[#turned + 1] = entry
  properties.auto_suspend = suspends
  properties.volume = plan.volume
  instrument.name = plan.name
  return function(note)
    return note.note or M.C4
  end
end

-- Sets up a track's instrument(s) and returns how its notes map to Renoise notes.
local function setup_sound(song, plan, index, described)
  local instrument = song:instrument(plan.instrument or index)
  if plan.plugin then
    return setup_plugin(instrument, plan, described)
  elseif plan.clips then
    return setup_clips(instrument, plan)
  elseif plan.zones then
    setup_synth(instrument, plan, plan.zones, plan.label or plan.name, described)
    for _, more in ipairs(plan.more or {}) do
      setup_synth(song:instrument(more.instrument), plan, more.zones, more.name, described)
    end
    return function(note)
      return note.note
    end
  end
  local own = setup_instrument(instrument, plan)
  if not plan.more then
    return own
  end
  -- A chopped break's copies (REQ-REN-16): each sliced and tuned as the break is.
  local copies = {}
  for k, more in ipairs(plan.more) do
    slice.pause()
    copies[k] = setup_instrument(song:instrument(more.instrument), more)
  end
  return function(note)
    if note.sound then
      return copies[note.sound](note)
    end
    return own(note)
  end
end

local function write_note(song, starts, index, plan, note, pitch)
  local position = #starts
  while starts[position] > note.line do
    position = position - 1
  end
  local pattern = song:pattern(song.sequencer.pattern_sequence[position])
  local line = pattern:track(index):line(note.line - starts[position] + 1)
  local column = line:note_column(note.column or 1)
  if note.off then
    column.note_value = M.NOTE_OFF
  elseif note.glide then -- tied into: the playing note bends to this one
    column.note_value = pitch
    local effect = line:effect_column(1)
    effect.number_string = M.GLIDE
    effect.amount_value = note.glide
  else
    local instrument = (note.sound and plan.more[note.sound].instrument) or plan.instrument or index
    column.note_value = pitch
    column.instrument_value = instrument - 1
    column.volume_value = note.volume
  end
  column.delay_value = note.delay
end

-- Builds the song. Each kind of mixer device's parameters go in `described`;
-- anything Renoise doesn't have, or can't show, fails the build with all of
-- it named.
function M.build(song, plan, described)
  described = described or {}
  mixer.reset()
  turned = {}
  song.transport.bpm = plan.bpm
  song.transport.lpb = plan.lpb
  if plan.tpl then
    song.transport.tpl = plan.tpl
  end
  if plan.headroom_db then
    song.transport.track_headroom = math.db2lin(plan.headroom_db) -- REQ-REN-12
  end
  ensure_tracks(song, #plan.tracks)
  mixer.ensure_sends(song, plan.mix and plan.mix.sends or {})
  ensure_instruments(song, plan.instruments or #plan.tracks)
  local starts = ensure_patterns(song, plan)
  for index, track_plan in ipairs(plan.tracks) do
    slice.pause()
    setup_track(song:track(index), track_plan, plan.mix == nil)
    local pitch_of = setup_sound(song, track_plan, index, described)
    for _, note in ipairs(track_plan.notes) do
      slice.pause()
      write_note(song, starts, index, track_plan, note, (not note.off) and pitch_of(note) or nil)
    end
  end
  local problems = {}
  if plan.mix then
    mixer.build(song, plan, described, problems)
  end
  if #problems > 0 then
    error(table.concat(problems, "\n"), 0) -- level 0: the problems alone, for Dean to read
  end
end

-- Turns the mixer's devices on or off for a kind of render (mixer.lua).
M.switch = mixer.switch

-- A plug-in instrument as built (REQ-REN-13): its track, its path, what each
-- parameter shows, its volume and its preset data.
local function plugin_shown(instrument, track)
  local properties = instrument.plugin_properties
  local device = properties.plugin_device
  local parameters = {}
  for _, parameter in ipairs(device.parameters) do
    parameters[#parameters + 1] = { name = parameter.name, shows = parameter.value_string }
  end
  local listed = nil -- how Renoise lists it among the plug-ins it found
  for _, info in ipairs(properties.available_plugin_infos or {}) do
    if info.path == device.device_path then
      listed = { name = info.name, short_name = info.short_name, favorite_name = info.favorite_name }
    end
  end
  return {
    track = track,
    instrument = instrument.name,
    path = device.device_path,
    name = device.name,
    listed = listed,
    volume = properties.volume,
    presets = #(device.presets or {}),
    parameters = parameters,
    preset = device.active_preset_data,
  }
end

-- What the song's mixer devices (mixer.lua), synth envelopes and plug-ins
-- show once built, for the result file; nil for a song with none of them.
function M.shown(song, plan)
  local plugins = {}
  for index, track in ipairs(plan.tracks) do
    if track.plugin then
      plugins[#plugins + 1] = plugin_shown(song:instrument(track.instrument or index), track.name)
    end
  end
  local envelopes = {}
  for index, track in ipairs(plan.tracks) do
    local numbers = track.zones and { track.instrument or index } or {}
    for _, more in ipairs(track.zones and track.more or {}) do
      numbers[#numbers + 1] = more.instrument
    end
    for _, k in ipairs(numbers) do
      local instrument = song:instrument(k)
      local set = instrument.sample_modulation_sets[1]
      local envelope = set and set.devices[1]
      if envelope then
        envelopes[#envelopes + 1] = { instrument = instrument.name, release = envelope.release.value_string }
      end
    end
  end
  if plan.mix == nil and #envelopes == 0 and #plugins == 0 then
    return nil
  end
  return {
    tracks = plan.mix and mixer.shown(song, plan) or {},
    envelopes = envelopes,
    plugins = plugins,
    refused_ends = mixer.refused(), -- automations kept to their pattern's last line
  }
end

-- Mutes every sequencer track except `solo` (nil: none muted), and the
-- tracks `muted` lists (their numbers) besides.
function M.solo(song, solo, muted)
  local silent = {}
  for _, index in ipairs(muted or {}) do
    silent[index] = true
  end
  for index = 1, song.sequencer_track_count do
    local track = song:track(index)
    if (solo == nil or index == solo) and not silent[index] then
      track.mute_state = renoise.Track.MUTE_STATE_ACTIVE
    else
      track.mute_state = renoise.Track.MUTE_STATE_MUTED
    end
  end
end

return M
