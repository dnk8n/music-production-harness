"""What stands in for the tools of long work in the demo (spec/components/companion-app.md,
REQ-APP-25, REQ-UX-03, REQ-UX-18): the pictures Setart draws, GitHub, and rendering a take.

Around them mph's own code runs: the facts a cover is drawn from, the text, the zip, and
what is kept of it all. Nothing is fetched or offered. Each step waits for ``pace``, so a
person sees it happen and a test can look in between.

A person who tries the demo is at a real computer (``mac``): its windows and Renoise open, its
ffmpeg makes the covers, and what they finalize is saved where they say. In a test nobody is
there, so somebody made up chooses, and nothing is written outside the demo's folder.
"""

from __future__ import annotations

import random
import struct
import tempfile
import wave
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from mph import jpeg
from mph.bench import covers, delivery, feedback, own, releases, score
from mph.bench.delivery import Asked
from mph.config import Config
from mph.proc import Result, Runner

PULL = "https://example.org/setart/pull/1"  # nobody's: nothing is offered
Render = Callable[[str, str, bool], bool]  # a take, and all of it or not; whether it passes
HERE = {"osascript", "open", "ffmpeg", "git", "uv", "gh"}  # what the demo pretends to have
SIDE = 1400  # pixels of a cover at full size: the least that Bandcamp takes
SMALL = 600
OUTSIDE = "not delivered: the demo saves only in its own folder"
WINDOWS = ("osascript", "open")  # what opens the Mac's own windows
NO_FFMPEG = "this computer has no ffmpeg, and without it the demo reads only its own pictures"
MIX_RATE = 44100


@dataclass(slots=True)
class Tools:
    """The stand-ins, for one demo library."""

    root: Path
    cfg: Config
    home: Path
    render: Render
    pace: Callable[[], object] = lambda: None  # what each long step waits for
    mac: Runner | None = None  # the computer of the person who tries it, when there is one
    closes_windows: bool = False  # as a person who changes their mind
    signed_in: bool = True  # to GitHub
    breaks: str = ""  # why a take can't be rendered

    def which(self, name: str) -> str | None:
        if self.mac is not None and name in WINDOWS:
            return self.mac.which(name)
        return f"/demo/{name}" if name in HERE else None

    def run(self, runner: Runner, argv: Sequence[str]) -> Result:
        match argv[0]:
            case "osascript" | "open" if self.mac is not None:
                return self.mac.run(argv)
            case "osascript":
                return self._window(kind=argv[5])
            case "git":
                return self._git(argv)
            case "gh":
                return self._gh(argv)
            case _:
                return Result(0)

    def capture(self, argv: Sequence[str]) -> Result:
        """ffmpeg making a cover: the person's own, for any picture. Without it one of the
        demo's pictures is drawn again at the size that a tag has."""
        if self.mac is not None and self.mac.which("ffmpeg"):
            return self.mac.capture(argv)
        name = name_of(Path(argv[argv.index("-i") + 1]).read_bytes())
        if name is None:
            return Result(1, stderr=NO_FFMPEG)
        return Result(0, data=picture(jpeg.SIDE if jpeg.SQUARE in argv else SIDE, name))

    def follow(self, runner: Runner, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        """Setart drawing, or a command of mph's own (REQ-APP-26)."""
        if argv[0] == "uv":
            return self._setart(argv, said)
        from mph import cli  # noqa: PLC0415 - which has Booth among its commands

        asked = cli.build_parser().parse_args(argv[argv.index("mph") + 1 :])
        if asked.command == "bench":
            wanted = {"stems": asked.stems, "forced": asked.force_rerender}
            return self._render(asked.ids[0], asked.variant[0], said, **wanted)
        found = releases.whole_track(asked.id)
        self.pace()
        if asked.command == "deliver":
            return self._deliver(runner, found, delivery.asked_for(asked), said)
        if asked.offer:
            offered = covers.offer(self.cfg, runner, found, said)
            said(f"offered: {offered.url}" if offered.url else f"not offered: {offered.why}")
            return Result(1 if offered.failed else 0)
        covers.choices(self.cfg, runner, found, asked.start, said)
        return Result(0)

    # --- Setart, git and GitHub --------------------------------------------------------------

    def _git(self, argv: Sequence[str]) -> Result:
        if "clone" in argv:
            (Path(argv[-1]) / ".git").mkdir(parents=True)
        if "--quiet" in argv and "--cached" in argv:  # there is something to commit
            return Result(1)
        return Result(0, stdout="1" if "rev-list" in argv or "rev-parse" in argv else "")

    def _gh(self, argv: Sequence[str]) -> Result:
        if not self.signed_in:
            return Result(1, stderr="run `gh auth login`")
        if "user" in argv:
            return Result(0, stdout="demo 1")
        return Result(0, stdout=PULL if "POST" in argv else "" if "GET" in argv else "main true")

    def _setart(self, argv: Sequence[str], said: Callable[[str], None]) -> Result:
        """Draws the covers it is asked for, one after the other."""
        out = Path(argv[argv.index("--out") + 1])
        out.mkdir(parents=True, exist_ok=True)
        for seed in [argv[n + 1] for n, word in enumerate(argv) if word == "--seed"]:
            self.pace()
            file = out / f"{seed}.jpg"
            file.write_bytes(picture(SMALL if "--scale" in argv else SIDE, seed))
            said(str(file))
        return Result(0)

    # --- a render ---------------------------------------------------------------------------------

    def _render(
        self,
        benchmark_id: str,
        take: str,
        said: Callable[[str], None],
        *,
        stems: bool = True,
        forced: bool = False,
    ) -> Result:
        """`mph bench render ID --variant TAKE`, its master alone or with `--stems`, in the
        words of the command, which ends with 1 for a take that fails a check too."""
        name = f"{benchmark_id} [{take}]"
        said(f"{name}: rendering, {'asked to (--force-rerender)' if forced else 'never rendered'}")
        self.pace()
        if self.breaks:
            said(f"{name}: {self.breaks}")
            return Result(1)
        passed = self.render(benchmark_id, take, stems)
        said(f"{name}: {'pass' if passed else 'FAIL'}")
        said("")
        said("listen and rate them: mph bench serve")
        return Result(0 if passed else 1)

    # --- the release ------------------------------------------------------------------------------

    def _deliver(
        self, runner: Runner, track: score.Score, asked: Asked, said: Callable[[str], None]
    ) -> Result:
        """Hands over the render there is, made in full when a stem is asked for and they
        aren't there, or the user's own file. The demo's audio is made into what a club player
        takes."""
        if self.mac is None and not asked.to.resolve().is_relative_to(self.root.resolve()):
            said(OUTSIDE)
            return Result(1)
        found, _ = score.variant_of(track, asked.variant)
        renders = self.cfg.data_dir / "renders"
        report = feedback.latest(renders, track.id, asked.variant)
        file = report and feedback.delivered(renders, report)
        if not report or not file:
            said("not delivered: the demo renders nothing, and this take has no render")
            return Result(1)
        there = report["files"]["stems"] and feedback.has_stems(renders, report)
        if asked.stems and not there:
            self._render(track.id, asked.variant, said)
            report = feedback.latest(renders, track.id, asked.variant) or report
        said(f"{track.id} [{asked.variant}]: every check passes")
        self.pace()
        with tempfile.TemporaryDirectory(prefix="booth-demo-") as folder:
            work = Path(folder)
            aiff = own.finished(asked.own or file, work / "own.aiff", self.cfg.audio)
            mine = aiff if asked.own else None
            take = delivery.Take(found, report, file.parent, aiff.file, mine)
            try:
                done, _ = delivery.hand_over(self.cfg, runner, asked, take, work=work, say=said)
            except delivery.NotDeliveredError as exc:
                said(f"not delivered: {exc}")
                return Result(1)
        said(f"delivered {done.path}")
        return Result(delivery.UNSAFE if done.unsafe else 0)

    # --- the Mac's windows ------------------------------------------------------------------------

    def _window(self, kind: str) -> Result:
        """Somebody at once chooses a folder, or a mix of their own, that is made for it."""
        self.pace()
        if self.closes_windows:
            return Result(0, stdout="\n")
        music = self.home / "Music"
        music.mkdir(parents=True, exist_ok=True)
        if kind == "folder":
            return Result(0, stdout=f"{music}/\n")
        return Result(0, stdout=f"{_mix(music / 'my own mix.wav')}\n")


def _mix(file: Path) -> Path:
    """Two seconds of a made-up stereo mix."""
    noise = random.Random(0)  # noqa: S311 - made-up noise
    with wave.open(str(file), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(MIX_RATE)
        frames = (round(noise.uniform(-9000, 9000)) for _ in range(2 * MIX_RATE))
        out.writeframes(b"".join(struct.pack("<hh", one, one) for one in frames))
    return file


# --- made-up pictures ------------------------------------------------------------------------

BLOCK = 8  # pixels: a JPEG is made of squares of this size
SQUARES = 6  # across a made-up picture
SIGNED = b"made up by mph's demo: "  # in each picture, before its name
PALETTES = (  # as brightness and two colour differences, each from -128 to 127
    ((60, -40, 20), (-60, 30, -10), (100, 0, 0)),
    ((40, 20, 60), (-80, 40, 10), (90, -20, 30)),
    ((70, -60, 40), (-50, -10, 50), (20, 40, -40)),
    ((-90, 10, 10), (50, 50, -50), (100, -30, 0)),
)


def picture(side: int, name: str) -> bytes:
    """A made-up picture of coloured squares, its own for each name, as a baseline JPEG."""
    chance = random.Random(name)  # noqa: S311 - made-up colours, the same every time
    colours = chance.choice(PALETTES)
    grid = [[chance.choice(colours) for _ in range(SQUARES)] for _ in range(SQUARES)]
    blocks = -(-side // BLOCK)
    at = [n * SQUARES // blocks for n in range(blocks)]
    rows = [_row([row[x] for x in at]) for row in grid]
    parts = [_segment(0xFE, SIGNED + name.encode())]
    parts.append(_segment(0xDB, bytes([0, *[BLOCK] * 64])))  # how finely it is measured: evenly
    frame = struct.pack(">BHHB", 8, side, side, 3)
    parts.append(_segment(0xC0, frame + bytes([1, 0x11, 0, 2, 0x11, 0, 3, 0x11, 0])))
    parts.append(_segment(0xC4, bytes([0x00, 0, 0, 0, 9, *[0] * 12, *range(9)])))
    parts.append(_segment(0xC4, bytes([0x10, 1, *[0] * 15, 0])))
    parts.append(_segment(0xDD, struct.pack(">H", blocks)))  # each row starts afresh
    parts.append(_segment(0xDA, bytes([3, 1, 0, 2, 0, 3, 0, 0, 63, 0])))
    scan = b"".join(rows[y] + bytes([0xFF, 0xD0 + n % 8]) for n, y in enumerate(at))
    return b"\xff\xd8" + b"".join(parts) + scan[:-2] + b"\xff\xd9"


def name_of(data: bytes) -> str | None:
    """Which of these pictures it is, so that it can be drawn again; None for any other."""
    _, signed, rest = data.partition(SIGNED)
    return rest[: rest.index(0xFF)].decode() if signed else None


def _segment(marker: int, data: bytes) -> bytes:
    return bytes([0xFF, marker]) + struct.pack(">H", len(data) + 2) + data


def _row(colours: Sequence[tuple[int, int, int]]) -> bytes:
    """A row of flat blocks: each only says how it differs from the one before."""
    bits = "".join(_flat(colours))
    bits += "1" * (-len(bits) % 8)
    data = int(bits, 2).to_bytes(len(bits) // 8)
    return data.replace(b"\xff", b"\xff\x00")


def _flat(colours: Sequence[tuple[int, int, int]]) -> Iterator[str]:
    before = (0, 0, 0)
    for colour in colours:
        for now, last in zip(colour, before, strict=True):
            step = now - last
            size = abs(step).bit_length()
            value = step if step >= 0 else step + (1 << size) - 1
            yield f"{size:04b}" + (f"{value:0{size}b}" if size else "") + "0"
        before = colour
