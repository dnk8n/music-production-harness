"""scripts/heard.py: how well a background is heard in its track (spec/components/briefs.md:
REQ-ASM-22)."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from tests.bench.test_render import runner

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "heard.py"
RATE, SECONDS = 48000, 4.0
Script = Callable[..., tuple[int, str, str]]
RAINY = """
id = "BM-WET-00"
bpm = 120
bars = 16
[voices.kick]
grid = "X . . . X . . . X . . . X . . ."
sound = { role = "kick" }
mix = { level = -3 }
[voices.place]
grid = "x x x x x x x x x x x x x x x x"
sound = { role = "place" }
automate = { level = [[1, -60], [17, 0]] }
[voices.place_b]
grid = ". . . . . . . . x . . . . . . ."
sound = { role = "place" }
mix = { level = -90 }
[master]
maximizer = { boost = 6, ceiling = -1 }
"""


@pytest.fixture(scope="module")
def heard() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("heard", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["heard"] = module  # its dataclasses look their module up
    spec.loader.exec_module(module)
    yield module
    del sys.modules["heard"]


def noise(low: float, high: float, db: float, seed: int) -> np.ndarray:
    """A band of noise, other on each side."""
    frames = round(SECONDS * RATE)
    spectrum = np.fft.rfft(np.random.default_rng(seed).standard_normal((frames, 2)), axis=0)
    hz = np.fft.rfftfreq(frames, 1 / RATE)
    spectrum[(hz < low) | (hz > high)] = 0
    found = np.fft.irfft(spectrum, frames, axis=0)
    return np.asarray(found / np.sqrt(np.mean(found**2)) * 10 ** (db / 20))


def over(heard: ModuleType, background: np.ndarray, rest: np.ndarray) -> float:
    return float(np.median(heard.listen(background, rest)[0]))


@pytest.mark.req("REQ-ASM-22")
def test_a_sound_is_hidden_by_a_louder_one_where_it_is_and_not_far_from_it(
    heard: ModuleType,
) -> None:
    low, high = noise(100, 800, -20, 1), noise(3000, 9000, -20, 2)
    rain = noise(3000, 9000, -50, 3)
    assert over(heard, rain, high) < -15 and over(heard, rain, low) > 15
    # As far as it is under what hides it, less the few dB a masker lets through.
    assert over(heard, noise(3000, 9000, -20, 3), high) == pytest.approx(3.5, abs=2)
    # Louder by 10 dB is 10 dB nearer, whatever the level it is played at.
    louder = over(heard, 10**0.5 * rain, high)
    assert louder - over(heard, rain, high) == pytest.approx(10, abs=0.1)
    assert over(heard, 0.1 * rain, 0.1 * high) == pytest.approx(over(heard, rain, high), abs=0.1)
    # A masker hides more of what is over its pitch than of what is under it.
    middle = noise(1500, 2000, -20, 4)
    above, under = noise(3000, 3500, -50, 5), noise(700, 850, -50, 6)
    assert over(heard, above, middle) < over(heard, under, middle)


@pytest.mark.req("REQ-ASM-22")
def test_the_ear_holds_on_to_a_hit_for_a_moment(heard: ModuleType) -> None:
    hit = noise(3000, 9000, -20, 1)
    hit[round(2 * RATE) :] = 0
    after = heard.masking(heard.bands(hit))[round(2 * RATE / heard.HOP) :].sum(axis=1)
    falls = 10 * np.log10(after / after[0])
    assert -20 < falls[2] < -8 and falls[20] < -60  # 43 ms later, and 0.4 s


@pytest.mark.req("REQ-ASM-22")
def test_its_share_of_the_loudness_goes_from_nothing_to_all(heard: ModuleType) -> None:
    rest = noise(200, 9000, -20, 1)
    shares = [
        float(np.mean(heard.listen(noise(200, 9000, db, 2), rest)[1])) for db in (-70, -40, -20, 20)
    ]
    assert shares == sorted(shares)
    assert shares[0] < 0.001 and 0.05 < shares[2] < 0.5 and shares[3] > 0.8


@pytest.fixture
def script(
    heard: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> Script:
    """The script run on a project of its own, with the fake SuperCollider: how it ended,
    what it printed and what it complained of."""
    folder = tmp_path / "mine" / "wet"
    folder.mkdir(parents=True)
    dry = RAINY.replace("BM-WET-00", "BM-DRY-00").split("[master]")[0].splitlines()
    unmixed = "\n".join(s for s in dry if not s.startswith(("mix", "automate")))
    (folder / "project.toml").write_text('name = "Wet"\n', "utf-8")
    (folder / "BM-WET-00.toml").write_text(RAINY, "utf-8")
    (folder / "BM-DRY-00.toml").write_text(unmixed, "utf-8")
    settings = tmp_path / "config.toml"
    settings.write_text(
        f'[paths]\ndata_dir = "{tmp_path / "data"}"\n[audio]\nproduction_sample_rate = 48000\n'
        f'[projects]\nexamples = false\nfolders = ["{tmp_path / "mine"}"]\n',
        "utf-8",
    )
    monkeypatch.setenv("MPH_CONFIG", str(settings))

    def run(*argv: str) -> tuple[int, str, str]:
        code = heard.main(argv, runner())
        said = capsys.readouterr()
        return code, said.out, said.err

    return run


@pytest.mark.req("REQ-ASM-22")
def test_it_tells_a_background_that_grows_from_the_rest_of_its_track(
    script: Script, tmp_path: Path
) -> None:
    code, out, _ = script("BM-WET-00", "place", "--bars", "4")
    title, _, _, *rows = out.splitlines()
    assert code == 0 and title.startswith("BM-WET-00: how well its place is heard")
    assert [row.split()[0] for row in rows] == ["1-4", "5-8", "9-12", "13-16"]
    grows = [float(row.split()[1]) for row in rows]
    assert grows == sorted(grows) and grows[-1] - grows[0] > 30
    assert len({row.split()[-1] for row in rows}) == 1  # the kick plays on alike throughout
    assert not (tmp_path / "data" / "renders").exists()  # and nothing is kept


@pytest.mark.req("REQ-ASM-22")
@pytest.mark.parametrize(
    ("track", "role", "says"),
    [
        (
            "BM-WET-00",
            "crackle",
            "no voice of BM-WET-00 plays crackle (it has kick, place, place_b)",
        ),
        ("BM-DRY-00", "place", "BM-DRY-00 has no mix for a background to be heard in"),
        ("BM-GONE-00", "place", "BM-GONE-00"),
    ],
)
def test_it_says_what_it_cant_measure(script: Script, track: str, role: str, says: str) -> None:
    code, _, err = script(track, role)
    assert code == 2 and says in err
