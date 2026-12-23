-- A fake of the parts of the Renoise Lua API the bridge tool uses, for tests.
-- It records state so a test can print the song the tool built.
--
-- It also keeps track of unsaved changes the way that is hardest on the tool
-- (REQ-REN-08). A tick is one step of Renoise's event loop. Any write to a
-- song during a tick counts as unsaved once the tick is over, even if the
-- tool saved the song during that tick; a save in a tick with no writes
-- leaves nothing unsaved. Starting a new song while the open one has unsaved
-- changes makes Renoise ask whether to save it. Nobody answers in a test, so
-- the question is recorded in `prompts` and the new song never starts.
--
-- Its mixer devices have the parameters Renoise 3.5.4 has, named and shown
-- as scripts/renoise-check listed them on Dean's Mac (2026-11-20): a
-- frequency as "1.20 kHz", a level as "-6.021 dB" or "-INF dB", a share as
-- "40.000 %", a pan as "25 L". Their scales are this fake's own, since the
-- tool only goes by what they show. A #Send's mode is in its preset data, as
-- in Renoise; this fake's #Send starts with its source muted, the harder case
-- for the tool, because Renoise's own default isn't known yet.

local fake = { renders = {}, writes = 0, plugins = {} }

-- A table whose field writes count as changes to the song.
local function watched(object)
  return setmetatable({}, {
    __index = object,
    __newindex = function(_, key, value)
      object[key] = value
      fake.writes = fake.writes + 1
    end,
  })
end

-- How parameters show their values.
local function khz(value) -- 0 to 1: 20 Hz to 20 kHz, evenly in octaves, always in kHz
  return string.format("%.2f kHz", 20 * 1000 ^ value / 1000)
end

local function percent(value) -- a share: 1 is 100 %
  return string.format("%.3f %%", value * 100)
end

local function pan(value) -- 0 to 1: hard left to hard right
  local side = math.floor((value - 0.5) * 100 + 0.5)
  if side == 0 then
    return "Center"
  end
  return string.format("%d %s", math.abs(side), side < 0 and "L" or "R")
end

local function whole_ms(low, high) -- 0 to 1: low to high ms, evenly in decades
  return function(value)
    return string.format("%d ms", math.floor(low * (high / low) ^ value + 0.5))
  end
end

local function db(value) -- a linear gain
  if value <= 0 then
    return "-INF dB"
  end
  return string.format("%.3f dB", 20 * math.log10(value))
end

local function decibels(value) -- already in dB, as the Maximizer's are
  return string.format("%.3f dB", value)
end

local function rounded(format) -- as the Bus Compressor shows its own
  return function(value)
    return string.format(format, value)
  end
end

local function plain_ms(value) -- already in ms
  return string.format("%.3f ms", value)
end

local function ms(value) -- 0 to 1: 1 ms to 10 s, evenly in decades
  local t = 10 ^ (value * 4)
  if t < 1000 then
    return string.format("%.1f ms", t)
  end
  return string.format("%.2f s", t / 1000)
end

local function number(value)
  return string.format("%.3f", value)
end

local function whole(value)
  return string.format("%d", math.floor(value + 0.5))
end

local function choice(names)
  return function(value)
    return names[math.floor(value + 0.5) + 1]
  end
end

local onoff = choice({ "Off", "On" })

-- Parameters Renoise has made anew, as it makes a plug-in's once the plug-in
-- takes a patch: using one found before fails as it does in Renoise 3.5.4
-- (renoise-check, Dean's Mac, 2026-12-04).
local gone = setmetatable({}, { __mode = "k" })
local GONE = "trying to access a nil object of type 'class FilterDeviceParameter'. "
  .. "the object is not or no longer available."

-- A parameter: { name, min, max, default, quantum, show }.
local function new_parameter(spec) -- its name, range, default, quantum, display, and
  -- what else changes when it's set (as a Surge XT oscillator's type sets its settings)
  local state = {
    name = spec[1],
    value_min = spec[2],
    value_max = spec[3],
    value_default = spec[4],
    value_quantum = spec[5],
    value = spec[4],
  }
  local show = spec[6]
  return setmetatable({}, {
    __index = function(parameter, key)
      if gone[parameter] then
        error(GONE, 2)
      end
      if key == "value_string" then
        return show(state.value)
      end
      return state[key]
    end,
    __newindex = function(parameter, key, value)
      if gone[parameter] then
        error(GONE, 2)
      end
      assert(key == "value", "can't set a parameter's " .. key)
      assert(value >= state.value_min - 1e-9 and value <= state.value_max + 1e-9, "out of range")
      if state.value_quantum > 0 then
        local steps = math.floor((value - state.value_min) / state.value_quantum + 0.5)
        value = state.value_min + steps * state.value_quantum
      end
      state.value = value
      fake.writes = fake.writes + 1
      if spec[7] then
        spec[7](value)
      end
    end,
  })
end

local function reads(text) -- a parameter that always shows the same
  return function()
    return text
  end
end

-- Each native device's parameters, as Renoise 3.5.4 names them (only those the
-- tool might touch). The filter's model is in its preset data, and the reverb
-- has no damping, so a plan's optional damping is missing, as it is in Renoise.
local DEVICES = {
  ["Audio/Effects/Native/Digital Filter"] = function()
    return {
      { "Type", 0, 3, 0, 1, choice({ "LowPass", "BandPass", "BandStop", "HighPass" }) },
      { "Cutoff", 0, 1, 1, 0, khz },
      { "Resonance", 0, 1, 0.125, 0, percent },
    }
  end,
  ["Audio/Effects/Native/Gainer"] = function()
    return {
      { "Gain", 0, 4, 1, 0, db },
      { "Panning", 0, 1, 0.5, 0, pan },
    }
  end,
  ["Audio/Effects/Native/#Send"] = function()
    return {
      { "Amount", 0, 1, 1, 0, db },
      { "Panning", 0, 1, 0.5, 0, pan },
      { "Receiver", 0, 255, 0, 1, whole }, -- the send track's number, from 0
    }
  end,
  ["Audio/Effects/Native/Multitap"] = function()
    local found = { { "No Panic", 0, 255, 0, 1, whole }, { "Mute Dry", 0, 1, 0, 1, onoff } }
    for tap = 1, 4 do
      local t = "T" .. tap .. " "
      found[#found + 1] = { t .. "Dly Left", 0, 1, 0.5, 0, ms }
      found[#found + 1] = { t .. "Dly Right", 0, 1, 0.5, 0, ms }
      found[#found + 1] = { t .. "Amount", 0, 1, tap == 1 and 1 or 0, 0, db }
      found[#found + 1] = { t .. "L Feedback", -1, 1, 0.5, 0, percent }
      found[#found + 1] = { t .. "R Feedback", -1, 1, 0.5, 0, percent }
      found[#found + 1] = { t .. "Ping Pong", 0, 1, 0, 1, onoff }
      found[#found + 1] =
        { t .. "Flt Mode", 0, 4, 3, 1, choice({ "Off", "Input", "Feedback", "In + Feed", "Output" }) }
      found[#found + 1] =
        { t .. "Flt Type", 0, 3, 0, 1, choice({ "Lowpass", "Highpass", "Bandpass", "Notch" }) }
      found[#found + 1] = { t .. "Flt Freq.", 0, 1, 1, 0, khz }
      found[#found + 1] = { t .. "Line Sync", 0, 1, 0, 1, onoff }
      -- A pattern command's target: Renoise always shows it as -1.
      found[#found + 1] = { t .. "Sync L DelayTime", 0, 255, 0, 1, reads("-1") }
      found[#found + 1] = { t .. "Sync R DelayTime", 0, 255, 0, 1, reads("-1") }
      found[#found + 1] = { t .. "L Sync Time", 0, 255, 1, 1, whole } -- lines, with line sync
      found[#found + 1] = { t .. "R Sync Time", 0, 255, 3, 1, whole }
    end
    return found
  end,
  -- As Renoise 3.5.4 lists it (Dean's Mac, 2026-12-23).
  ["Audio/Effects/Native/Bus Compressor"] = function()
    return {
      { "Threshold", -60, 0, -12, 0, rounded("%.2f dB") },
      { "Ratio", 1, 20, 1.25, 0, rounded("%.3f :1") },
      { "Attack", 0.1, 1000, 0.5, 0, rounded("%.2f ms") },
      { "Release", 1, 2000, 50, 0, rounded("%.2f ms") },
      { "Makeup", 0, 30, 0, 0, rounded("%.2f dB") },
      { "Knee", 0, 30, 10, 0, rounded("%.2f dB") },
    }
  end,
  -- As Renoise 3.5.4 lists it (renoise-check, 2026-12-12).
  ["Audio/Effects/Native/Maximizer"] = function()
    return {
      { "Boost", 0, 18, 0, 0, decibels },
      { "Threshold", -60, 0, -0.02, 0, decibels },
      { "Peak Rel.", 1, 160, 1, 0, plain_ms },
      { "Slow Rel.", 60, 400, 80, 0, plain_ms },
      { "Ceiling", -6, 3, 0, 0, decibels },
    }
  end,
  ["Audio/Effects/Native/mpReverb 2"] = function()
    return {
      { "Duration", 0, 1, 0.75, 0, whole_ms(100, 10000) },
      { "Predelay", 0, 1, 0.04, 0, whole_ms(1, 251) }, -- Renoise's starts at 0 ms
      { "Wet Mix", 0, 1, 0.4, 0, percent },
      { "Dry Mix", 0, 1, 1, 0, percent },
    }
  end,
}

-- Settings a device keeps in its preset data rather than in a parameter, in
-- the order the data lists them.
local PRESETS = {
  ["Audio/Effects/Native/Digital Filter"] = {
    { "IsMaximized", "true" },
    { "OversamplingFactor", "2x" },
    { "Model", "Biquad" },
    { "ShowResponseView", "true" },
    { "ResponseViewMaxGain", "18" },
  },
  ["Audio/Effects/Native/#Send"] = {
    { "MuteSource", "true" },
    { "SmoothParameterChanges", "true" },
    { "ApplyPostVolume", "true" },
  },
  -- The Gainer glides to each new gain unless this hidden setting is off, as
  -- a Renoise developer explained on Renoise's forum (2022).
  ["Audio/Effects/Native/Gainer"] = {
    { "SmoothParameterChanges", "true" },
  },
}

-- The values a preset setting can take, where they're a fixed list (the
-- filter's models, from Renoise's manual): data with any other isn't loaded.
-- A Butterworth filter has no resonance, so Renoise blanks that parameter's
-- name, as renoise-check found on Dean's Mac (2026-11-20).
local PRESET_CHOICES = {
  Model = {
    Biquad = true,
    ["Butterworth 4n"] = true,
    ["Butterworth 8n"] = true,
    ["Chebyshev 4n"] = true,
    ["Chebyshev 8n"] = true,
  },
}

-- A device's preset data, as XML like Renoise's: its active state, each
-- parameter's value, then its other settings.
local function preset_xml(path, parameters, settings)
  local lines = {
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<FilterDevicePreset doc_version="13">',
    '  <DeviceSlot type="' .. path:match("[^/]+$") .. '">',
    "    <IsActive>",
    "      <Value>1.0</Value>",
    "      <Visualization>Device only</Visualization>",
    "    </IsActive>",
  }
  for k, parameter in ipairs(parameters) do
    lines[#lines + 1] = string.format("    <Parameter%d>", k)
    lines[#lines + 1] = string.format("      <Value>%s</Value>", tostring(parameter.value))
    lines[#lines + 1] = "    </Parameter" .. k .. ">"
  end
  for _, setting in ipairs(settings) do
    lines[#lines + 1] = string.format("    <%s>%s</%s>", setting[1], setting[2], setting[1])
  end
  lines[#lines + 1] = "  </DeviceSlot>"
  lines[#lines + 1] = "</FilterDevicePreset>"
  return table.concat(lines, "\n")
end

local function new_device(path, song)
  local make = DEVICES[path]
  assert(make, "Renoise has no device " .. path)
  local parameters = {}
  for _, spec in ipairs(make(song)) do
    parameters[#parameters + 1] = new_parameter(spec)
  end
  local settings = {}
  for k, setting in ipairs(PRESETS[path] or {}) do
    settings[k] = { setting[1], setting[2] }
  end
  local object = {
    name = path,
    device_path = path,
    display_name = "",
    is_active = true,
    parameters = parameters,
  }
  return setmetatable({}, {
    __index = function(_, key)
      if key == "active_preset_data" then
        return preset_xml(path, parameters, settings)
      end
      return object[key]
    end,
    __newindex = function(_, key, value)
      if key == "active_preset_data" then -- Renoise loads it: each setting from its tag
        local loaded = {}
        for k, setting in ipairs(settings) do
          local found = value:match("<" .. setting[1] .. ">([^<]*)</" .. setting[1] .. ">")
          assert(found, "preset data without " .. setting[1])
          local choices = PRESET_CHOICES[setting[1]]
          assert(choices == nil or choices[found], "no " .. setting[1] .. " called " .. found)
          loaded[k] = found
        end
        for k, setting in ipairs(settings) do
          setting[2] = loaded[k]
          if setting[1] == "Model" then -- a parameter's name can't be set through the API
            rawset(parameters[3], "name", setting[2]:find("^Butterworth") and "(void)" or "Resonance")
          end
        end
      else
        object[key] = value
      end
      fake.writes = fake.writes + 1
    end,
  })
end

local function new_column()
  return { note_value = 121, instrument_value = 255, volume_value = 255, delay_value = 0 }
end

-- An automation; its points are checked as Renoise checks them.
local function new_automation(parameter, pattern)
  local state = { dest_parameter = parameter, playmode = 1, points = {} }
  return setmetatable({}, {
    __index = function(_, key)
      if key == "length" then
        return pattern.number_of_lines
      end
      return state[key]
    end,
    __newindex = function(_, key, value)
      if key == "points" then
        local seen = {}
        for _, point in ipairs(value) do
          local time = math.floor(point.time * 256 + 0.5)
          assert(not seen[time], "two automation points at one time")
          assert(time >= 256 and time < (pattern.number_of_lines + 1) * 256, "point out of the pattern")
          assert(point.value >= 0 and point.value <= 1, "automation value out of range")
          seen[time] = true
        end
      end
      state[key] = value
      fake.writes = fake.writes + 1
    end,
  })
end

local function new_pattern()
  local pattern = { name = "", number_of_lines = 64, tracks = {} }
  function pattern:clear()
    self.tracks = {}
  end
  function pattern:track(index)
    self.tracks[index] = self.tracks[index] or { lines = {}, automation = {} }
    local track = self.tracks[index]
    function track:line(line_index)
      assert(line_index >= 1 and line_index <= pattern.number_of_lines, "line out of range")
      self.lines[line_index] = self.lines[line_index] or { columns = {}, effects = {} }
      local line = self.lines[line_index]
      function line:note_column(column)
        self.columns[column] = self.columns[column] or new_column()
        return self.columns[column]
      end
      function line:effect_column(column)
        self.effects[column] = self.effects[column] or { number_string = "00", amount_value = 0 }
        return self.effects[column]
      end
      return line
    end
    function track:find_automation(parameter)
      return self.automation[parameter]
    end
    function track:create_automation(parameter)
      assert(not self.automation[parameter], "already automated")
      self.automation[parameter] = new_automation(parameter, pattern)
      return self.automation[parameter]
    end
    return track
  end
  return pattern
end

local function new_sample()
  local sample = {
    name = "",
    volume = 1.0,
    transpose = 0,
    fine_tune = 0,
    interpolation_mode = 3,
    new_note_action = 1,
    modulation_set_index = 0,
    slice_markers = {},
    autoseek = false,
    autofade = false,
    sample_mapping = { base_note = 48, note_range = { 0, 119 } },
    sample_buffer = {},
  }
  function sample.sample_buffer:load_from(path)
    local file = io.open(path, "rb")
    if not file then
      return false
    end
    file:close()
    sample.loaded = path
    return true
  end
  return sample
end

local function new_envelope()
  local envelope = {
    name = "AHDSR",
    display_name = "",
    tempo_sync_switching_allowed = true,
    tempo_synced = true,
    attack = new_parameter({ "Attack", 0, 1, 0.1, 0, ms }),
    hold = new_parameter({ "Hold", 0, 1, 0, 0, ms }),
    duration = new_parameter({ "Decay", 0, 1, 0.5, 0, ms }),
    sustain = new_parameter({ "Sustain", 0, 1, 0.5, 0, number }),
    release = new_parameter({ "Release", 0, 1, 0.5, 0, ms }),
  }
  envelope.parameters =
    { envelope.attack, envelope.hold, envelope.duration, envelope.sustain, envelope.release }
  return envelope
end

local function new_modulation_set()
  local set = { name = "", devices = {}, available_devices = { "Modulation/AHDSR" } }
  function set:init()
    self.devices = {}
  end
  function set:insert_device_at(path, target, index)
    assert(path == "Modulation/AHDSR", "this fake only has an AHDSR")
    local device = new_envelope()
    device.target = target
    table.insert(self.devices, index, device)
    return device
  end
  return set
end

-- Base64, for this fake plug-in's state (plain Lua: no bit library needed).
local B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"

local function to_base64(text)
  local out = {}
  for k = 1, #text, 3 do
    local a, b, c = text:byte(k, k + 2)
    local n = a * 65536 + (b or 0) * 256 + (c or 0)
    local digits = {}
    for d = 4, 1, -1 do
      digits[d] = n % 64
      n = math.floor(n / 64)
    end
    out[#out + 1] = B64:sub(digits[1] + 1, digits[1] + 1) .. B64:sub(digits[2] + 1, digits[2] + 1)
      .. (b and B64:sub(digits[3] + 1, digits[3] + 1) or "=")
      .. (c and B64:sub(digits[4] + 1, digits[4] + 1) or "=")
  end
  return table.concat(out)
end

local function from_base64(text)
  local out, n, bits = {}, 0, 0
  for char in text:gmatch("[%w%+/]") do
    n = n * 64 + (B64:find(char, 1, true) - 1)
    bits = bits + 6
    if bits >= 8 then
      bits = bits - 8
      local byte = math.floor(n / 2 ^ bits)
      out[#out + 1] = string.char(byte)
      n = n - byte * 2 ^ bits
    end
  end
  return table.concat(out)
end

-- The plug-ins this fake's Renoise found: Surge XT as an Audio Unit and as a
-- VST3, by the ids Renoise's plug-in cache held on Dean's Mac (2026-11-22).
-- Their names in the list, their parameters' names and how those show are
-- this fake's guesses until scripts/renoise-check reports Renoise's own.
local PLUGINS = {
  {
    path = "Audio/Generators/AU/aumu:SgXT:VmbA",
    name = "AU: Surge Synth Team: Surge XT",
    short_name = "Surge XT",
  },
  {
    path = "Audio/Generators/VST3/ABCDEF019182FAEB566D624153675854",
    name = "VST3: Surge Synth Team: Surge XT",
    short_name = "Surge XT",
  },
}

local OSCILLATORS = { "Classic", "Sine", "Wavetable", "S&H Noise", "Audio Input", "FM3", "FM2",
  "Window", "Modern", "String", "Twist", "Alias" }

local function stepped(names) -- 0 to 1, in even steps, one for each name
  return function(value)
    return names[math.floor(value * (#names - 1) + 0.5) + 1]
  end
end

local function cutoff(value) -- 0 to 1: 60 semitones under A440 to 70 over
  return string.format("%.2f Hz", 440 * 2 ^ ((value * 130 - 60) / 12))
end

local function envelope_time(value) -- 0 to 1: 2^-8 s to 2^5 s
  local s = 2 ^ (value * 13 - 8)
  if s < 1 then
    return string.format("%.1f ms", s * 1000)
  end
  return string.format("%.3f s", s)
end

local function semitones(value) -- 0 to 1: down 7 semitones to up 7
  return string.format("%.2f semitones", value * 14 - 7)
end

local CHOICES = {} -- each choice's number of choices, by its name

-- The first oscillator's seven settings as Surge XT writes them, for the
-- two types renoise-check uses: Surge XT sets them to the type's own when
-- its type is turned as a parameter, on the next block it plays, but a
-- patch is loaded as it is written (Dean's Mac, 2026-11-29). A Classic's
-- width 1 is a Sine's feedback.
local OSC_SETTINGS = {
  Classic = { 'type="2" value="0.000000"', 'type="2" value="0.500000"',
    'type="2" value="0.500000"', 'type="2" value="0.000000"', 'type="2" value="0.000000"',
    'type="2" value="0.100000"', 'type="0" value="1"' },
  Sine = { 'type="0" value="0"', 'type="2" value="0.000000"', 'type="0" value="1"',
    'type="2" value="-60.000000" deactivated="1"', 'type="2" value="70.000000" deactivated="1"',
    'type="2" value="0.100000"', 'type="0" value="1"' },
}

local function cents(value) -- 0 to 1: up to 100 cents
  return string.format("%.2f cents", value * 100)
end

-- Some of Surge XT's parameters for each of its two scenes, more than a
-- build lists when one isn't there (Surge XT has 775). Turning the first
-- oscillator's type is queued for the next block, which gives the
-- oscillator the type's own settings, its unison detune among them.
local function surge_parameters(settings)
  local found = {}
  local function add(...)
    found[#found + 1] = new_parameter({ ... })
  end
  local function first_type(value)
    settings.queued_type = stepped(OSCILLATORS)(value)
  end
  for _, scene in ipairs({ "A", "B" }) do
    for osc = 1, 3 do
      CHOICES[scene .. " Osc " .. osc .. " Type"] = #OSCILLATORS
      local turned = (scene == "A" and osc == 1) and first_type or nil
      add(scene .. " Osc " .. osc .. " Type", 0, 1, 0, 0, stepped(OSCILLATORS), turned)
      add(scene .. " Osc " .. osc .. " Pitch", 0, 1, 0.5, 0, semitones)
      CHOICES[scene .. " Osc " .. osc .. " Retrigger"] = 2
      add(scene .. " Osc " .. osc .. " Retrigger", 0, 1, 0, 0, stepped({ "Off", "On" }))
      add(scene .. " Osc " .. osc .. " Unison Detune", 0, 1, 0.1, 0, cents)
      if turned then
        settings.detune = found[#found]
      end
    end
    add(scene .. " Osc Drift", 0, 1, 0, 0, percent)
    add(scene .. " Filter 1 Cutoff", 0, 1, 0.5, 0, cutoff)
    add(scene .. " Filter 2 Cutoff", 0, 1, 0.5, 0, cutoff)
    for _, stage in ipairs({ "Attack", "Decay", "Release" }) do
      add(scene .. " Amp EG " .. stage, 0, 1, 0.5, 0, envelope_time)
    end
    add(scene .. " Amp EG Sustain", 0, 1, 1, 0, percent)
    add(scene .. " Volume", 0, 1, 0.8, 0, percent)
  end
  return found
end

-- Surge XT's name for a parameter in its patches: "A Osc 1 Type" is a_osc1_type.
local function storage_name(name)
  return (name:lower():gsub(" (%d)", "%1"):gsub(" ", "_"))
end

local function le32(n) -- a little-endian 32-bit number
  return string.char(n % 256, math.floor(n / 256) % 256, math.floor(n / 65536) % 256,
    math.floor(n / 16777216) % 256)
end

local function read_le32(text, at)
  local a, b, c, d = text:byte(at, at + 3)
  return a + b * 256 + c * 65536 + d * 16777216
end

-- JUCE's own data after a VST3's state: 8 zero bytes, the data, its size, a tag.
local JUCE_DATA = string.rep("\0", 8) .. "private" .. le32(7) .. le32(0) .. "JUCEPrivateData"

-- A plug-in's state is a Surge XT patch: "sub3", the size of its XML and of
-- its six wavetables (none here), then the XML, which gives each parameter's
-- value by its storage name (this fake's: each parameter's 0 to 1 value, or
-- a choice's number; Surge XT's own are in each parameter's units). As an
-- Audio Unit, JUCE keeps the patch in a property list, under the key
-- "jucePluginState"; as a VST3, with JUCE's own data after it. Renoise keeps
-- that state in base64, in a CDATA section, in the preset data's
-- <ParameterChunk> (renoise-check saw the CDATA, 2026-11-29), and loading
-- preset data loads the state. Inside, as renoise-check found on Dean's Mac
-- (2026-11-29): the VST3's state is a VST3 preset whose "Comp" chunk holds
-- the patch and JUCE's data, with an empty "Cont" chunk; the Audio Unit's is
-- a binary property list, which this fake writes as XML (mph reads both).
--
-- Surge XT takes a new state, or a turned type, on the next block it plays
-- (Dean's Mac, 2026-11-29), so loading preset data or turning the first
-- oscillator's type only queues it, and `play` (a block) takes what's
-- queued: the state first, then the type. Until then the preset data holds
-- the state it had. Taking a state, it has its parameters made anew, as
-- Renoise makes a plug-in's once it takes a patch, and those found before
-- are gone (renoise-check's job 6 on Dean's Mac, 2026-12-04).
local function new_plugin_device(info)
  local settings = { a_osc1 = OSC_SETTINGS.Classic }
  local parameters = surge_parameters(settings)
  local queued_chunk = nil
  local object = {
    name = info.short_name,
    device_path = info.path,
    display_name = "",
    is_active = true,
    parameters = parameters,
    presets = {},
    active_preset = 0,
    patch_name = "Init Saw",
  }
  local au = info.path:find("/AU/", 1, true) ~= nil
  local function state()
    local lines = {
      '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>',
      '<patch revision="21">',
      '    <meta name="' .. object.patch_name .. '" category="Templates" comment="" />',
      "    <parameters>",
    }
    for _, parameter in ipairs(parameters) do
      local storage, count = storage_name(parameter.name), CHOICES[parameter.name]
      if count then
        local index = math.floor(parameter.value * (count - 1) + 0.5)
        lines[#lines + 1] = string.format('        <%s type="0" value="%d" />', storage, index)
      else
        lines[#lines + 1] = string.format('        <%s type="2" value="%.6f" />', storage,
          parameter.value)
      end
    end
    for n, attributes in ipairs(settings.a_osc1) do
      lines[#lines + 1] = string.format("        <a_osc1_param%d %s />", n - 1, attributes)
    end
    lines[#lines + 1] = "    </parameters>"
    lines[#lines + 1] = "</patch>\n"
    local xml = table.concat(lines, "\n")
    local patch = "sub3" .. le32(#xml) .. string.rep(le32(0), 6) .. xml
    if not au then
      local comp, header = patch .. JUCE_DATA, 48 -- "VST3", its version, the class id, the list
      local listed = header + #comp
      return "VST3" .. le32(1) .. info.path:match("[^/]+$") .. le32(listed) .. le32(0) .. comp
        .. "List" .. le32(2) .. "Comp" .. le32(header) .. le32(0) .. le32(#comp) .. le32(0)
        .. "Cont" .. le32(listed) .. le32(0) .. le32(0) .. le32(0)
    end
    return table.concat({
      '<?xml version="1.0" encoding="UTF-8"?>',
      '<plist version="1.0">',
      "<dict>",
      "\t<key>jucePluginState</key>",
      "\t<data>" .. to_base64(patch) .. "</data>",
      "\t<key>name</key>",
      "\t<string>Untitled</string>",
      "</dict>",
      "</plist>\n",
    }, "\n")
  end
  local function load(chunk)
    local raw = from_base64(chunk)
    if au then
      raw = from_base64(assert(raw:match("<key>jucePluginState</key>%s*<data>(.-)</data>"),
        "no jucePluginState in the property list"))
    end
    local at = assert(raw:find("sub3", 1, true), "no Surge XT patch in the state")
    local xml = raw:sub(at + 32, at + 31 + read_le32(raw, at + 4))
    local loaded = {}
    for storage, number in xml:gmatch('<([%w_]+) type="%d" value="([^"]*)"') do
      loaded[storage] = assert(tonumber(number), "not a value: " .. number)
    end
    object.patch_name = xml:match('<meta name="([^"]*)"') or ""
    for _, parameter in ipairs(parameters) do
      gone[parameter] = true
    end
    parameters = surge_parameters(settings)
    object.parameters = parameters
    for _, parameter in ipairs(parameters) do
      local number, count = loaded[storage_name(parameter.name)], CHOICES[parameter.name]
      if number and count then
        number = number / (count - 1)
      end
      parameter.value = number or parameter.value_default
    end
    local written = {} -- the first oscillator's settings, as the patch writes them
    for n, attributes in xml:gmatch("<a_osc1_param(%d) (.-)%s*/>") do
      written[tonumber(n) + 1] = attributes
    end
    if #written == #OSC_SETTINGS.Classic then
      settings.a_osc1 = written
    end
    settings.queued_type = nil -- the patch is loaded as it is written
  end
  local function play() -- one block: what's queued takes effect
    if queued_chunk then
      load(queued_chunk)
      queued_chunk = nil
    end
    if settings.queued_type then
      settings.a_osc1 = OSC_SETTINGS[settings.queued_type] or settings.a_osc1
      settings.queued_type = nil
      settings.detune.value = settings.detune.value_default
    end
  end
  return setmetatable({}, {
    __index = function(_, key)
      if key == "active_preset_data" then
        return table.concat({
          '<?xml version="1.0" encoding="UTF-8"?>',
          '<FilterDevicePreset doc_version="13">',
          '  <DeviceSlot type="AudioPluginDevice">',
          "    <PluginIdentifier>" .. info.path:match("[^/]+$") .. "</PluginIdentifier>",
          "    <PluginDisplayName>" .. info.name .. "</PluginDisplayName>",
          "    <ParameterChunkType>Chunk</ParameterChunkType>",
          "    <ParameterChunk><![CDATA[" .. to_base64(state()) .. "]]></ParameterChunk>",
          "  </DeviceSlot>",
          "</FilterDevicePreset>",
        }, "\n")
      end
      return object[key]
    end,
    __newindex = function(_, key, value)
      if key == "active_preset_data" then
        local held = assert(value:match("<ParameterChunk>(.-)</ParameterChunk>"), "no chunk")
        local chunk = held:match("^<!%[CDATA%[(.-)%]%]>$") or held
        assert(not chunk:find("[^%w%+/=]"), "a chunk that isn't base64: " .. chunk:sub(1, 40))
        from_base64(chunk) -- a chunk that isn't a state fails here, as it would in Renoise
        queued_chunk, object.loaded_chunk = chunk, chunk
      else
        object[key] = value
      end
      fake.writes = fake.writes + 1
    end,
  }), play
end

-- Loading a plug-in names its instrument after it, as Renoise 3.5.4 does
-- ("AU: Surge XT (Init)", "VST3: Surge XT": renoise-check, 2026-11-29).
local function new_plugin_properties(instrument)
  local properties = { available_plugin_infos = {}, available_plugins = {}, plugin_loaded = false }
  for _, info in ipairs(PLUGINS) do
    properties.available_plugin_infos[#properties.available_plugin_infos + 1] = info
    properties.available_plugins[#properties.available_plugins + 1] = info.path
  end
  properties.volume = 1.0
  properties.auto_suspend = true -- suspended while silent: no blocks played (the hard case)
  function properties:load_plugin(path)
    for _, info in ipairs(PLUGINS) do
      if info.path == path then
        local device, play = new_plugin_device(info)
        self.plugin_device = device
        fake.plugins[#fake.plugins + 1] = { properties = self, play = play }
        self.plugin_loaded = true
        local au = info.path:find("/AU/", 1, true) ~= nil
        local kind = au and "AU: " or "VST3: "
        instrument.name = kind .. info.short_name .. (au and " (Init)" or "")
        return true
      end
    end
    return false
  end
  return watched(properties)
end

fake.to_base64 = to_base64

-- Renoise's audio engine plays a block: each loaded plug-in that isn't
-- suspended plays it, unless the audio is off (`silent`). A render plays
-- every plug-in.
function fake.play_blocks(rendering)
  for _, plugin in ipairs(fake.plugins) do
    if rendering or not (fake.silent or plugin.properties.auto_suspend) then
      plugin.play()
    end
  end
end

local function new_instrument()
  local instrument = {
    name = "",
    samples = {},
    sample_modulation_sets = {},
  }
  instrument.plugin_properties = new_plugin_properties(instrument)
  function instrument:insert_sample_at(index)
    local sample = new_sample()
    function sample.insert_slice_marker(this, position)
      this.slice_markers[#this.slice_markers + 1] = position
      local alias = new_sample()
      alias.sample_mapping.base_note = 48 + #this.slice_markers
      instrument.samples[#instrument.samples + 1] = alias
    end
    table.insert(self.samples, index, sample)
    return sample
  end
  function instrument:delete_sample_at(index)
    table.remove(self.samples, index)
  end
  function instrument:insert_sample_modulation_set_at(index)
    table.insert(self.sample_modulation_sets, index, new_modulation_set())
  end
  return instrument
end

local function new_track(name, song, kind)
  local track = {
    name = name,
    type = kind or 1,
    mute_state = 1,
    devices = { { name = "TrackVolPan", is_active = true, parameters = {} } },
    visible_note_columns = 1,
    visible_effect_columns = 0,
    volume_column_visible = false,
    delay_column_visible = false,
    available_devices = {},
  }
  for path in pairs(DEVICES) do
    track.available_devices[#track.available_devices + 1] = path
  end
  table.sort(track.available_devices)
  function track:insert_device_at(path, index)
    assert(index >= 2, "nothing goes before a track's mixer device")
    local device = new_device(path, song)
    table.insert(self.devices, index, device)
    return device
  end
  function track:device(index)
    return self.devices[index]
  end
  function track:delete_device_at(index)
    assert(index >= 2, "a track's mixer device stays")
    table.remove(self.devices, index)
  end
  return watched(track)
end

-- A new song; `file_name` is where it was loaded from or last saved ("" for none).
function fake.new_song(file_name)
  local song = {
    file_name = file_name or "",
    transport = watched({ bpm = 120, lpb = 4, tpl = 6, track_headroom = math.db2lin(-6) }),
    sequencer_track_count = 0,
    send_track_count = 0,
    tracks = {},
    instruments = { new_instrument() },
    patterns = { new_pattern() },
    sequencer = { pattern_sequence = { 1 }, sections = {} },
  }
  for n = 1, 8 do
    song.tracks[n] = new_track("Track 0" .. n, song)
  end
  song.tracks[9] = new_track("Master", song, 2)
  song.tracks[9]:insert_device_at("Audio/Effects/Native/Gainer", 2) -- as a template might
  song.sequencer_track_count = 8
  -- At or behind the master, a new track is a send track (the API's own
  -- words), and send tracks always come after the master.
  function song:insert_track_at(index)
    if index <= self.sequencer_track_count then
      table.insert(self.tracks, index, new_track("new", self))
      self.sequencer_track_count = self.sequencer_track_count + 1
    else
      assert(index <= #self.tracks + 1, "no such track position")
      local at = math.max(index, self.sequencer_track_count + 2)
      table.insert(self.tracks, at, new_track("send", self, 3))
      self.send_track_count = self.send_track_count + 1
    end
  end
  function song:delete_track_at(index)
    local master = self.sequencer_track_count + 1
    assert(index ~= master, "can't delete the master")
    if index < master then
      assert(self.sequencer_track_count > 1, "can't delete the last track")
      self.sequencer_track_count = self.sequencer_track_count - 1
    else
      self.send_track_count = self.send_track_count - 1
    end
    table.remove(self.tracks, index)
  end
  function song:track(index)
    return self.tracks[index]
  end
  function song:insert_instrument_at(index)
    table.insert(self.instruments, index, new_instrument())
  end
  function song:delete_instrument_at(index)
    table.remove(self.instruments, index)
  end
  function song:instrument(index)
    return self.instruments[index]
  end
  function song:pattern(index)
    return self.patterns[index]
  end
  local sequencer = song.sequencer
  function sequencer:insert_new_pattern_at(position)
    song.patterns[#song.patterns + 1] = new_pattern()
    table.insert(self.pattern_sequence, position, #song.patterns)
  end
  function sequencer:delete_sequence_at(position)
    table.remove(self.pattern_sequence, position)
  end
  -- Section starts and their names, by position in the sequence.
  function sequencer:set_sequence_is_start_of_section(position, is_section)
    assert(position >= 1 and position <= #self.pattern_sequence, "no such sequence slot")
    self.sections[position] = is_section and (self.sections[position] or "") or nil
  end
  function sequencer:set_sequence_section_name(position, name)
    assert(self.sections[position], "only a section's start has a name")
    self.sections[position] = name
  end
  function song:render(options, file, done)
    local active, on = {}, {}
    for index = 1, self.sequencer_track_count do
      if self.tracks[index].mute_state == 1 then
        active[#active + 1] = self.tracks[index].name
      end
    end
    for index, track in ipairs(self.tracks) do
      for k = 2, #track.devices do
        if track.devices[k].is_active then
          on[#on + 1] = index .. ":" .. (track.devices[k].display_name or track.devices[k].name)
        end
      end
    end
    fake.play_blocks(true)
    fake.renders[#fake.renders + 1] =
      {
        file = file,
        active = active,
        rate = options.sample_rate,
        bits = options.bit_depth,
        devices_on = on,
      }
    local handle = assert(io.open(file, "w"))
    handle:write(table.concat(active, ","))
    handle:close()
    fake.pending_render = done
    return true
  end
  return song
end

-- The global `renoise` the tool sees.
function fake.install(bundle_path)
  local idle, new_document = {}, {}
  renoise = {
    RENOISE_VERSION = "3.5.4 (fake)",
    Sample = { INTERPOLATE_SINC = 4, NEW_NOTE_ACTION_NOTE_OFF = 2 },
    SampleModulationDevice = { TARGET_VOLUME = 1 },
    PatternTrackAutomation = { PLAYMODE_POINTS = 1, PLAYMODE_LINES = 2, PLAYMODE_CURVES = 3 },
    Track = { MUTE_STATE_ACTIVE = 1, MUTE_STATE_OFF = 2, MUTE_STATE_MUTED = 3 },
  }
  local state = {
    song = fake.new_song(),
    saved = {},
    muted_at_save = {}, -- for each save, the sequencer tracks muted then
    prompts = {}, -- songs Renoise asked about saving
    unsaved = false, -- whether the open song has unsaved changes
    refuse_new_song = false,
  }
  function renoise.song()
    if state.loading then
      return nil -- Renoise is still loading a song
    end
    return state.song
  end
  local app = {}
  function app:new_song_no_template()
    state.new_song_wanted = true -- like Renoise: not now, but soon after this call
  end
  function app:save_song_as(path)
    local handle = assert(io.open(path, "w"))
    handle:write("xrns")
    handle:close()
    state.saved[#state.saved + 1] = path
    local muted = {}
    for index = 1, state.song.sequencer_track_count do
      if state.song.tracks[index].mute_state ~= renoise.Track.MUTE_STATE_ACTIVE then
        muted[#muted + 1] = state.song.tracks[index].name
      end
    end
    state.muted_at_save[#state.muted_at_save + 1] = muted
    state.song.file_name = path
    state.saved_this_tick = true
  end
  function renoise.app()
    return app
  end
  local tool = {
    bundle_path = bundle_path,
    app_idle_observable = {
      add_notifier = function(_, f)
        idle[#idle + 1] = f
      end,
    },
    app_new_document_observable = {
      add_notifier = function(_, f)
        new_document[#new_document + 1] = f
      end,
    },
  }
  function renoise.tool()
    return tool
  end
  -- Renoise's additions to the standard library.
  function io.exists(path)
    local handle = io.open(path, "r")
    if handle then
      handle:close()
      return true
    end
    return os.rename(path, path) and true or false
  end
  function os.filenames(path, patterns)
    local names = {}
    local listing = io.popen('ls -1 "' .. path .. '" 2>/dev/null')
    for name in listing:lines() do
      for _, pattern in ipairs(patterns or { "*" }) do
        local lua_pattern = "^" .. pattern:gsub("%.", "%%."):gsub("%*", ".*") .. "$"
        if name:match(lua_pattern) then
          names[#names + 1] = name
        end
      end
    end
    listing:close()
    return names
  end

  local function arrive(song)
    state.song = song
    for _, f in ipairs(new_document) do
      f()
    end
  end

  -- Someone opens a song in this Renoise, and maybe changes it without saving.
  function state.open(path, changed)
    arrive(fake.new_song(path))
    state.unsaved = changed
  end

  -- Drives Renoise's event loop: blocks played, new documents, finished
  -- renders, idle notifiers.
  function state.tick()
    local writes = fake.writes
    fake.play_blocks() -- what a block changes counts as a change in this step
    state.saved_this_tick = false
    if state.new_song_wanted then
      state.new_song_wanted = false
      if state.unsaved then
        state.prompts[#state.prompts + 1] = state.song.file_name
      elseif not state.refuse_new_song then
        arrive(fake.new_song())
      end
    end
    if fake.pending_render then
      local done = fake.pending_render
      fake.pending_render = nil
      done()
    end
    for _, f in ipairs(idle) do
      f()
    end
    if fake.writes > writes then
      state.unsaved = true -- recorded once the tick is over, after any save in it
    elseif state.saved_this_tick then
      state.unsaved = false
    end
  end
  return state
end

-- Renoise's additions to Lua's math library, which a new song already uses.
function math.db2lin(value)
  return 10 ^ (value / 20)
end

function math.lin2db(value)
  return 20 * math.log10(value)
end

return fake
