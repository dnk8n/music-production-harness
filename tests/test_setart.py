"""mph's own copy of Setart, and the pull request back to it (spec/components/release.md:
REQ-REL-08, REQ-REL-09)."""

from __future__ import annotations

from pathlib import Path

import pytest

from mph import setart
from mph.config import Artwork
from tests.fake_setart import GitHub, github, track_file

__all__ = ["github"]
OURS = Artwork()
BRANCH = "mph/night-bus"


def ready(hub: GitHub, tmp_path: Path, artwork: Artwork = OURS) -> tuple[setart.Studio, list[str]]:
    said: list[str] = []
    return setart.ready(hub, tmp_path / "data", artwork, said.append), said


def offered(hub: GitHub, tmp_path: Path, seed: int = 0, title: str = "Night bus") -> str:
    studio, _ = ready(hub, tmp_path)
    album = setart.Album("night-bus", track_file(tmp_path, title=title), seed)
    return setart.offer(hub, studio, album, f'Cover for "{title}"', "Drawn from the track.")


@pytest.mark.req("REQ-REL-08")
def test_the_first_cover_fetches_setart_and_says_so(github: GitHub, tmp_path: Path) -> None:
    studio, said = ready(github, tmp_path)
    assert said == [
        "fetching Setart from https://github.com/dnk8n/setart, as this is the first time"
    ]
    assert studio.folder == tmp_path / "data" / "setart" / "dnk8n--setart"
    assert (studio.folder / "albums" / "old").is_dir() and len(studio.commit) == 40
    assert studio.page == "https://github.com/dnk8n/setart"
    assert [p.name for p in studio.folder.parent.iterdir()] == ["dnk8n--setart"]  # nothing else


@pytest.mark.req("REQ-REL-08")
def test_the_copy_is_brought_up_to_date_and_works_without_a_network(
    github: GitHub, tmp_path: Path
) -> None:
    before, _ = ready(github, tmp_path)
    work = github.root / "work" / "dnk8n" / "setart"
    (work / "new.txt").write_text("newer")
    (before.folder / "README.md").write_text("changed by accident")
    github.commit("dnk8n/setart", "Newer")
    github._must("git", "-C", str(work), "push", "-q", "origin", "main")
    after, said = ready(github, tmp_path)
    assert (after.folder / "new.txt").read_text() == "newer" and said == []
    assert after.commit != before.commit
    assert "By hand" in (after.folder / "README.md").read_text()  # mph's copy, so it is reset
    github.offline = True
    offline, said = ready(github, tmp_path)
    assert offline.commit == after.commit
    assert "could not resolve host" in said[0] and "an older copy draws" in said[0]


@pytest.mark.req("REQ-REL-08")
def test_a_fork_and_a_branch_of_ones_own_are_used(github: GitHub, tmp_path: Path) -> None:
    github.make("me/covers", like="dnk8n/setart")
    fork = str(github.root / "me" / "covers.git")
    github._must("git", "-C", fork, "branch", "wild", "main")
    studio, _ = ready(github, tmp_path, Artwork("me/covers", "wild"))
    assert studio.folder.name == "me--covers"
    same, _ = ready(github, tmp_path, Artwork("me/covers", studio.commit[:9]))
    assert same.commit == studio.commit
    with pytest.raises(setart.SetartError, match="Setart has no tame to draw with"):
        ready(github, tmp_path, Artwork("me/covers", "tame"))


@pytest.mark.req("REQ-REL-08")
def test_what_is_missing_is_said_in_a_line(github: GitHub, tmp_path: Path) -> None:
    github.offline = True
    with pytest.raises(setart.SetartError, match=r"couldn't fetch .* could not resolve host"):
        ready(github, tmp_path)
    assert list((tmp_path / "data" / "setart").iterdir()) == []  # no half of a copy stays
    github.tools = ("git",)
    with pytest.raises(setart.SetartError, match="needs uv: run `mph install uv`"):
        ready(github, tmp_path)


@pytest.mark.req("REQ-REL-08")
def test_covers_come_one_by_one_from_setarts_own_environment(
    github: GitHub, tmp_path: Path
) -> None:
    studio, _ = ready(github, tmp_path)
    got: list[tuple[int, bytes]] = []
    album = setart.Album("night-bus", track_file(tmp_path))
    setart.draw(
        github, studio, album, [3, 4], lambda seed, p: got.append((seed, p.read_bytes())), scale=0.2
    )
    assert [seed for seed, _ in got] == [3, 4]
    assert got[0][1].endswith(b"night-bus 3-x0.2") and got[1][1].endswith(b"night-bus 4-x0.2")
    drew = next(call for call in github.calls if "render" in call)
    assert drew[:2] == ("uv", "run") and drew[drew.index("--project") + 1] == str(studio.folder)
    assert "--frozen" in drew  # the versions Setart was tested with
    assert not (studio.folder / "albums" / "night_bus").exists()  # its copy stays as it was
    github.draws = False
    with pytest.raises(setart.SetartError, match="a version that can't draw from a track yet"):
        setart.draw(github, studio, album, [0], lambda seed, p: None)


@pytest.mark.req("REQ-REL-09")
def test_a_cover_is_offered_from_the_users_own_fork(github: GitHub, tmp_path: Path) -> None:
    url = offered(github, tmp_path, seed=2)
    assert url == "https://github.com/dnk8n/setart/pull/1"
    (pull,) = github.pulls
    assert (pull["repo"], pull["head"], pull["base"]) == (
        "dnk8n/setart",
        f"someone:{BRANCH}",
        "main",
    )
    assert pull["title"] == 'Cover for "Night bus"' and pull["body"] == "Drawn from the track."
    assert pull["maintainer_can_modify"] == "true"  # Setart's checks may fix a small thing
    files = github.files("someone/setart", BRANCH)
    assert files["albums/night_bus/brief.md"] == "# Night bus\n\nSeed 2\n"
    assert "albums/night_bus/brief.md" in files["README.md"]
    assert not [name for name in files if name.endswith((".jpg", ".png"))]  # never the picture
    who = "someone <42+someone@users.noreply.github.com>"  # not an address of the user's own
    assert github.log("someone/setart", BRANCH)[0] == f'{who} Cover for "Night bus"'
    pushed = next(call for call in github.calls if "push" in call and call[0] == "git")
    assert "credential.helper=!gh auth git-credential" in pushed  # the login that gh keeps


@pytest.mark.req("REQ-REL-09")
def test_offered_again_it_adds_to_the_same_pull_request(github: GitHub, tmp_path: Path) -> None:
    first = offered(github, tmp_path, seed=2)
    assert offered(github, tmp_path, seed=4) == first and len(github.pulls) == 1
    assert "Seed 4" in github.files("someone/setart", BRANCH)["albums/night_bus/brief.md"]
    assert len(github.log("someone/setart", BRANCH)) == 3  # the first, and a commit for each
    assert offered(github, tmp_path, seed=4) == first  # nothing new to say
    assert len(github.log("someone/setart", BRANCH)) == 3


@pytest.mark.req("REQ-REL-09")
def test_after_a_merge_only_a_change_is_offered(github: GitHub, tmp_path: Path) -> None:
    github.login, github.may_push = "dnk8n", True  # an owner needs no fork
    offered(github, tmp_path, seed=2)
    assert not (github.root / "dnk8n" / "setart-1.git").exists()
    assert "maintainer_can_modify" not in github.pulls[0]  # it is their own branch
    github.merge("dnk8n/setart", BRANCH)
    github.pulls[0]["open"] = ""
    assert offered(github, tmp_path, seed=2) == ""  # it is there already
    assert offered(github, tmp_path, seed=5).endswith("/pull/2")
    assert "Seed 5" in github.files("dnk8n/setart", BRANCH)["albums/night_bus/brief.md"]


@pytest.mark.req("REQ-REL-09")
def test_without_a_login_nothing_is_offered_and_it_says_what_to_do(
    github: GitHub, tmp_path: Path
) -> None:
    github.signed_in = False
    with pytest.raises(setart.SetartError, match="run `gh auth login`"):
        offered(github, tmp_path)
    github.tools = ("git", "uv")
    with pytest.raises(setart.SetartError, match="run `mph install gh`"):
        offered(github, tmp_path)
    assert github.pulls == []


@pytest.mark.req("REQ-REL-07")
@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Acid clave", "acid-clave"),
        ("Ünter den Linden (Dub)", "unter-den-linden-dub"),
        ("Don't stop", "dont-stop"),
        ("日本", "bm-acl-05"),
    ],
)
def test_an_album_is_named_for_its_title(title: str, name: str) -> None:
    assert setart.album_name(title, "BM-ACL-05") == name
