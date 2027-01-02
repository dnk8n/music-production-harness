"""The breakbeat chop as it was until 2027-01-02 (BM-DRUM-09): a break's eighths in another
order. Dean had rated its takes, so what it plays and its hashes stay as they were."""

EIGHTHS = """
id = "BM-DRUM-09"
title = "Breakbeat chop"
styles = { breakbeat = 1.0 }
hear = "the original break's feel, with a repeated slice in bar 2 creating a stutter. No clicks at slice boundaries."
bpm = 130
project = "Drum patterns"
bars = 8

[voices.break]
slices = [1, 2, 3, 4, 1, 2, 7, 8, 1, 2, 3, 4, 5, 5, 7, 8]
sound = { role = "break", words = ["photek"] }

[variants.fresh-take.voices.break.sound]
hash = "4f2d6d33f5359ba304fd288983f9383b91c3dd85bd20a157f4a8d7620bad0c60"
why = "A 125 bpm funk breakbeat (4 bars, little low end). At 130 it plays only 4% faster, where the 170 bpm Think break plays 24% slower."
"""  # noqa: E501 - as the file had it
