"""Parts of every kind, as files, for the parts and brief tests."""

from __future__ import annotations

from pathlib import Path

SOURCE = """
[[source]]
benchmark = "BM-GRV-00"
variant = "supercollider"
score = "0123456789abcdef"
{voice}stars = {stars}
"""

PARTS = {
    "pattern/kick/four-floor": """
kind = "pattern"
role = "kick"
styles = { detroit-techno = 1.0, house = 0.8 }
tags = ["four-to-the-floor", "mechanical"]
why = "an even pulse"
bpm = 130
syncopation = "none"
"""
    + SOURCE.format(voice='voice = "kick"\n', stars=5)
    + """
[body]
grid = "X . . . X . . . X . . . X . . ."
""",
    "pattern/bass/rolling": """
kind = "pattern"
role = "bass"
styles = { detroit-techno = 0.7 }
why = "a rolling eighth-note bass"
bars = 2
"""
    + SOURCE.format(voice='voice = "bass"\n', stars=4)
    + """
[body]
notes = '''C2 C2 C2 C2 C2 C2 C3 C2 C2 C2 C2 C2 C2 C2 C3 F1 |
F1 F1 F1 F1 F1 F1 F2 F1 F1 F1 F1 F1 F2 F2 G1 G1'''
gate  = '''.  x  x  x  x  x  x  x  .  x  x  x  x  x  x  x  |
-  x  x  x  x  x  x  x  .  x  x  x  x  x  x  x'''
""",
    "sound/kick/909": """
kind = "sound"
role = "kick"
styles = { detroit-techno = 1.0 }
why = "a distorted techno kick"
made = "written by hand for the tests"

[body]
sound = { role = "kick", synth = "mph_kick909" }
params = { decay = 0.4 }
""",
    "sound/bass/acid": """
kind = "sound"
role = "bass"
styles = { detroit-techno = 0.5 }
pitched = true
why = "a squelchy acid line"
made = "written by hand for the tests"

[body]
sound = { synth = "mph_acid" }
params = { cutoff = 420.0, resonance = 0.6 }
""",
    "mix/detroit-techno/ducked": """
kind = "mix"
styles = { detroit-techno = 1.0 }
why = "the kick ducks the bass"
bars = 4
"""
    + SOURCE.format(voice="", stars=3)
    + """
[body.voices.bass.mix]
highpass = 30
lowpass = 250

[body.voices.bass.automate]
lowpass = [[1, 250], [4, 1400]]

[body.sends.hall]
kind = "reverb"
decay_s = 3.2

[body.master]
highpass = 25

[body.sidechain]
trigger = "kick"
targets = ["bass"]
depth_db = 12.0
attack_ms = 2.0
release_ms = 400.0
""",
    "form/detroit-techno/short": """
kind = "form"
styles = { detroit-techno = 1.0 }
why = "an intro, then the groove"
"""
    + SOURCE.format(voice="", stars=4)
    + """
[body]
sections = [
  { name = "Intro", bars = [1, 4], play = ["kick"] },
  { name = "Groove", bars = [5, 12], play = ["kick", "bass"] },
]
""",
}


def write_parts(root: Path, parts: dict[str, str] | None = None) -> Path:
    for part_id, text in (PARTS if parts is None else parts).items():
        path = root / f"{part_id}.toml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
    return root
