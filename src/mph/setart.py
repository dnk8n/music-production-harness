"""Setart, which draws covers, run in mph's own copy of its repository
(spec/components/release.md, REQ-REL-08 and REQ-REL-09; ADR-0018).

The copy is a clone that mph makes and may reset. Setart runs in it as a program, in its
own environment, and is told where to put what it makes. A cover goes back as a pull
request through ``git`` and the GitHub CLI, whose login mph uses and never sees.
"""

from __future__ import annotations

import re
import tempfile
import unicodedata
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from mph.config import Artwork
from mph.proc import Result, Runner

GITHUB = "https://github.com"
FOLDER = "setart"  # in data_dir: a copy of each repository that was used
BRANCH = "mph/"  # and the album's name: where a cover is offered
SMALL = 0.2  # of the full size, for covers to choose from: 600 x 600
ENOUGH = 300  # characters of what a program says went wrong
PLAIN = ("commit.gpgsign=false", "core.hooksPath=/dev/null")  # nothing of the user's own git
Say = Callable[[str], None]


class SetartError(RuntimeError):
    """Why there is no cover, or no pull request, in a sentence for people."""


@dataclass(frozen=True, slots=True)
class Studio:
    """mph's copy of Setart, ready to draw."""

    repo: str
    folder: Path
    commit: str

    @property
    def page(self) -> str:
        return page_of(self.repo)


def page_of(repo: str) -> str:
    return f"{GITHUB}/{repo}"


@dataclass(frozen=True, slots=True)
class Album:
    """A track as Setart knows it: its album's name, and the JSON it is drawn from."""

    name: str
    track: Path
    seed: int = 0


def album_name(title: str, otherwise: str) -> str:
    """A title as the name of an album: "Ünter den Linden" is unter-den-linden."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    name = "-".join(re.findall(r"[a-z0-9]+", plain.lower().replace("'", "")))
    return name or album_name(otherwise, "track")


# --- the copy ------------------------------------------------------------------------------


def _copy_of(data_dir: Path, artwork: Artwork) -> Path:
    return data_dir / FOLDER / artwork.setart.replace("/", "--")


def is_here(data_dir: Path, artwork: Artwork) -> bool:
    """Whether mph has its copy already, so nothing much is fetched."""
    return (_copy_of(data_dir, artwork) / ".git").is_dir()


def ready(runner: Runner, data_dir: Path, artwork: Artwork, say: Say) -> Studio:
    """mph's copy of the repository in the config: cloned the first time, brought up to
    date after that, and used as it is when that can't be done."""
    for tool, how in (("git", "run `xcode-select --install`"), ("uv", "run `mph install uv`")):
        if runner.which(tool) is None:
            raise SetartError(f"drawing a cover needs {tool}: {how}")
    folder = _copy_of(data_dir, artwork)
    if is_here(data_dir, artwork):
        fetched = runner.run(_git(folder, "fetch", "--quiet", "--prune", "origin"))
        if not fetched.ok:
            say(f"couldn't bring Setart up to date ({_why(fetched)}), so an older copy draws")
    else:
        _clone(runner, artwork.setart, folder, say)
    _check_out(runner, folder, artwork.ref)
    commit = runner.run(_git(folder, "rev-parse", "HEAD")).stdout.strip()
    return Studio(artwork.setart, folder, commit)


def _git(folder: Path, *words: str) -> list[str]:
    return ["git", "-C", str(folder), *words]


def _why(result: Result) -> str:
    """The last thing a program said, which is where it says what went wrong."""
    lines = [line for line in f"{result.stdout}\n{result.stderr}".splitlines() if line.strip()]
    return lines[-1].strip()[:ENOUGH] if lines else f"exit {result.code}"


def _clone(runner: Runner, repo: str, folder: Path, say: Say) -> None:
    say(f"fetching Setart from {GITHUB}/{repo}, as this is the first time")
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".new-", dir=folder.parent) as work:
        new = Path(work) / "clone"
        cloned = runner.run(["git", "clone", "--quiet", f"{GITHUB}/{repo}.git", str(new)])
        if not cloned.ok:
            raise SetartError(f"couldn't fetch {GITHUB}/{repo}: {_why(cloned)}")
        new.rename(folder)


def _check_out(runner: Runner, folder: Path, ref: str) -> None:
    """Its newest commit, or the branch, tag or commit in the config."""
    tried = [f"origin/{ref}", ref] if ref else ["origin/HEAD"]
    for target in tried:
        found = runner.run(_git(folder, "checkout", "--quiet", "--force", "--detach", target))
        if found.ok:
            return
    raise SetartError(f"Setart has no {ref or 'newest commit'} to draw with: {_why(found)}")


# --- drawing -------------------------------------------------------------------------------


def _setart(studio: Studio, albums: Path, *words: str) -> list[str]:
    run = ["uv", "run", "--quiet", "--frozen", "--no-dev", "--project", str(studio.folder)]
    return [*run, "setart", "--albums", str(albums), *words]


def draw(
    runner: Runner,
    studio: Studio,
    album: Album,
    seeds: Sequence[int],
    each: Callable[[int, Path], None],
    *,
    scale: float = 1.0,
) -> None:
    """Draws an album's covers, one for each seed, and hands on each as it is done."""
    with tempfile.TemporaryDirectory(prefix="mph-") as work:
        albums, out = Path(work) / "albums", Path(work) / "out"
        write_album(runner, studio, album, albums)
        wanted = iter(seeds)
        numbers = [word for seed in seeds for word in ("--seed", str(seed))]
        size = [] if scale == 1 else ["--scale", f"{scale:g}"]

        def heard(line: str) -> None:
            if (picture := Path(line)).suffix == ".jpg" and picture.is_file():
                each(next(wanted), picture)

        drawn = runner.follow(
            _setart(studio, albums, "render", album.name, "--out", str(out), *size, *numbers),
            heard,
        )
        if not drawn.ok or next(wanted, None) is not None:
            raise SetartError(f"Setart couldn't draw the cover: {_why(drawn)}")


def write_album(runner: Runner, studio: Studio, album: Album, albums: Path) -> None:
    """Has Setart write an album of the track, in place of an earlier one."""
    words = ["new", album.name, "--track", str(album.track), "--seed", str(album.seed)]
    made = runner.run(_setart(studio, albums, *words, "--replace"))
    if not made.ok:
        old = "invalid choice" in made.stderr or "unrecognized arguments" in made.stderr
        why = "it is a version that can't draw from a track yet" if old else _why(made)
        raise SetartError(f"Setart can't make an album of this track: {why}")


# --- a pull request ------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Login:
    """Who offers it, and where they can push."""

    name: str
    email: str  # the one GitHub gives every login, so nobody's own is published
    base: str  # the branch it goes into
    repo: str  # the user's fork, or the repository itself


def offer(runner: Runner, studio: Studio, album: Album, title: str, body: str) -> str:
    """Offers an album to its repository from the user's own GitHub login, and returns
    the address of the pull request, or "" when the repository has it already."""
    login = _login(runner, studio.repo)
    branch = f"{BRANCH}{album.name}"
    with _workplace(runner, studio, login, branch) as work:
        write_album(runner, studio, album, work / "albums")
        _must(runner, _git(work, "add", "--all", "albums", "README.md"), "couldn't add the album")
        if not runner.run(_git(work, "diff", "--cached", "--quiet")).ok:
            said = [f"user.name={login.name}", f"user.email={login.email}", *PLAIN]
            who = [word for each in said for word in ("-c", each)]
            _must(runner, _git(work, *who, "commit", "--quiet", "-m", title), "couldn't commit it")
        base = f"origin/{login.base}"
        ahead = runner.run(_git(work, "rev-list", "--count", f"{base}..HEAD")).stdout.strip()
        if ahead == "0":
            return ""
        _push(runner, work, login, branch)
    return _pull_request(runner, studio.repo, login, branch, (title, body))


def _must(runner: Runner, argv: Sequence[str], problem: str) -> str:
    done = runner.run(argv)
    if not done.ok:
        raise SetartError(f"{problem}: {_why(done)}")
    return done.stdout.strip()


def _login(runner: Runner, repo: str) -> _Login:
    if runner.which("gh") is None:
        raise SetartError("a pull request needs GitHub's own command, gh: run `mph install gh`")
    who = runner.run(["gh", "api", "user", "--jq", '"\\(.login) \\(.id)"'])
    if not who.ok or len(who.stdout.split()) != len(("login", "id")):
        raise SetartError("gh isn't signed in to GitHub: run `gh auth login`")
    name, number = who.stdout.split()
    asked = '"\\(.default_branch) \\(.permissions.push)"'
    about = _must(
        runner, ["gh", "api", f"repos/{repo}", "--jq", asked], f"couldn't read {GITHUB}/{repo}"
    )
    base, _, may_push = about.rpartition(" ")
    if may_push != "true":
        fork = ["gh", "api", "-X", "POST", f"repos/{repo}/forks", "--jq", ".full_name"]
        mine = _must(runner, fork, f"couldn't fork {GITHUB}/{repo}")
    else:
        mine = repo
    return _Login(name, f"{number}+{name}@users.noreply.github.com", base, mine)


@contextmanager
def _workplace(runner: Runner, studio: Studio, login: _Login, branch: str) -> Iterator[Path]:
    """A worktree of mph's copy to make the change in: at the cover's own branch when it
    was offered before and that isn't merged, or else at the newest of the repository."""
    _must(
        runner, _git(studio.folder, "fetch", "--quiet", "origin", login.base), "couldn't fetch it"
    )
    start, earlier = f"origin/{login.base}", f"refs/{branch}"
    url = f"{GITHUB}/{login.repo}.git"
    found = runner.run(
        _git(studio.folder, "fetch", "--quiet", url, f"+refs/heads/{branch}:{earlier}")
    )
    merged = _git(studio.folder, "merge-base", "--is-ancestor", earlier, start)
    if found.ok and not runner.run(merged).ok:
        start = earlier
    with tempfile.TemporaryDirectory(prefix="mph-") as folder:
        work = Path(folder) / "setart"
        add = _git(studio.folder, "worktree", "add", "--quiet", "--detach", str(work), start)
        _must(runner, add, "couldn't open a place to work in")
        try:
            yield work
        finally:
            runner.run(_git(studio.folder, "worktree", "remove", "--force", str(work)))


def _push(runner: Runner, work: Path, login: _Login, branch: str) -> None:
    """With the login that `gh` keeps, whatever git itself is set up with."""
    helper = ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]
    url = f"{GITHUB}/{login.repo}.git"
    _must(
        runner,
        _git(work, *helper, "push", "--quiet", url, f"HEAD:refs/heads/{branch}"),
        f"couldn't push to {GITHUB}/{login.repo}",
    )


def _pull_request(
    runner: Runner, repo: str, login: _Login, branch: str, says: tuple[str, str]
) -> str:
    """The open pull request from this branch, which the push has added to, or a new one."""
    head = f"{login.repo.split('/')[0]}:{branch}"
    pulls, problem = f"repos/{repo}/pulls", "couldn't open the pull request"
    asked = ["gh", "api", "-X", "GET", pulls, "-f", f"head={head}", "-f", "state=open"]
    if there := _must(runner, [*asked, "--jq", '.[0].html_url // ""'], problem):
        return there
    title, body = says
    fields = {"title": title, "head": head, "base": login.base, "body": body}
    words = [word for name, value in fields.items() for word in ("-f", f"{name}={value}")]
    if login.repo != repo:  # so that Setart's own checks can put something small right
        words += ["-F", "maintainer_can_modify=true"]
    return _must(runner, ["gh", "api", "-X", "POST", pulls, *words, "--jq", ".html_url"], problem)
