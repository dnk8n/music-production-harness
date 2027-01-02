from __future__ import annotations

import sys
from pathlib import Path

import pytest

from mph import config
from mph.proc import SubprocessRunner


def write(path: Path, text: str) -> Path:
    path.write_text(text, "utf-8")
    return path


@pytest.mark.req("REQ-ENG-03")
def test_tests_never_see_the_real_library(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A test of a script opened Dean's on the Mac, and so upgraded it (2027-01-02)."""
    asked = "from mph import config; print(config.load().data_dir)"
    started = SubprocessRunner(60).run([sys.executable, "-c", asked]).stdout.strip()
    assert Path(started) == config.load().data_dir == tmp_path / "library"
    monkeypatch.delenv("MPH_CONFIG")  # and with the settings of somebody who has none
    assert config.load().data_dir == tmp_path / "home/Library/Application Support/mph"


@pytest.mark.req("REQ-CFG-01")
def test_defaults_load_without_user_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("MPH_CONFIG", str(tmp_path / "absent.toml"))
    cfg = config.load()
    assert cfg.audio.delivery_sample_rate == 48000
    assert cfg.audio.delivery_bit_depth == 24
    assert cfg.loaded_from == ()


@pytest.mark.req("REQ-CFG-01")
def test_user_file_overrides_defaults_and_merges_tables(tmp_path: Path) -> None:
    user = write(tmp_path / "c.toml", "[master]\ntarget_lufs_integrated = -9.0\n")
    cfg = config.load(user)
    assert cfg.master.target_lufs_integrated == -9.0
    assert cfg.master.max_true_peak_dbtp == -0.3  # untouched sibling key survives
    assert (cfg.master.streaming_lufs_integrated, cfg.master.streaming_true_peak_dbtp) == (
        -14.0,
        -1.0,
    )  # REQ-MST-06
    assert cfg.loaded_from == (user,)


@pytest.mark.req("REQ-CFG-01")
def test_env_var_selects_user_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    user = write(tmp_path / "env.toml", "[llm]\nollama_model = 'x'\n")
    monkeypatch.setenv(config.ENV_CONFIG, str(user))
    assert config.load().ollama_model == "x"


@pytest.mark.req("REQ-CFG-01")
def test_explicit_missing_file_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(config.ConfigError, match="not found"):
        config.load(tmp_path / "nope.toml")


@pytest.mark.req("REQ-CFG-01")
def test_arrays_replace_rather_than_merge() -> None:
    merged = config.deep_merge({"a": [1, 2], "t": {"x": 1}}, {"a": [3], "t": {"y": 2}})
    assert merged == {"a": [3], "t": {"x": 1, "y": 2}}


@pytest.mark.req("REQ-CFG-02")
def test_all_problems_reported_together(tmp_path: Path) -> None:
    user = write(
        tmp_path / "c.toml",
        """
[audio]
production_sample_rate = 12345
delivery_bit_depth = 32
delivery_format = "mp3"
""",
    )
    with pytest.raises(config.ConfigError) as err:
        config.load(user)
    assert len(err.value.problems) == 4  # rate, rate ordering, depth, format


@pytest.mark.req("REQ-CFG-02")
def test_unknown_key_is_reported(tmp_path: Path) -> None:
    user = write(tmp_path / "c.toml", "[master]\nceiling = 0\n")
    with pytest.raises(config.ConfigError, match=r"\[master\]"):
        config.load(user)


@pytest.mark.req("REQ-CFG-03")
def test_sources_parsed(tmp_path: Path) -> None:
    samples = tmp_path / "samples"
    user = write(
        tmp_path / "c.toml",
        f"""
[paths]
data_dir = "{tmp_path / "data"}"
[[sources]]
id = "dj"
kind = "local"
path = "{samples}"
license = "commercial-pack"
[[sources]]
id = "ia"
kind = "remote"
url = "https://archive.org"
""",
    )
    cfg = config.load(user)
    assert [s.id for s in cfg.sources] == ["dj", "ia"]
    assert cfg.sources[0].local_path == samples
    assert cfg.sources[1].local_path is None
    assert cfg.sources[1].license == "unknown"


@pytest.mark.req("REQ-CFG-03")
@pytest.mark.parametrize(
    ("body", "message"),
    [
        (
            'id = "a"\nkind = "local"\npath = "/x"\n'
            '[[sources]]\nid = "a"\nkind = "local"\npath = "/y"',
            "duplicate source id",
        ),
        ('id = "a"\nkind = "ftp"\npath = "/x"', "kind must be"),
        ('id = "a"\nkind = "local"', "needs a path"),
        ('kind = "local"', "missing"),
    ],
)
def test_bad_sources_rejected(tmp_path: Path, body: str, message: str) -> None:
    user = write(tmp_path / "c.toml", f'[paths]\ndata_dir = "{tmp_path}/d"\n[[sources]]\n{body}\n')
    with pytest.raises(config.ConfigError, match=message):
        config.load(user)


@pytest.mark.req("REQ-CFG-04")
@pytest.mark.parametrize("data_rel", ["samples", "samples/cache", "."])
def test_data_dir_may_not_overlap_source(tmp_path: Path, data_rel: str) -> None:
    user = write(
        tmp_path / "c.toml",
        f"""
[paths]
data_dir = "{tmp_path / data_rel}"
[[sources]]
id = "dj"
kind = "local"
path = "{tmp_path / "samples"}"
""",
    )
    with pytest.raises(config.ConfigError, match="overlaps read-only source"):
        config.load(user)


@pytest.mark.req("REQ-CFG-05")
def test_production_rate_below_delivery_rejected(tmp_path: Path) -> None:
    user = write(tmp_path / "c.toml", "[audio]\nproduction_sample_rate = 44100\n")
    with pytest.raises(config.ConfigError, match=">= delivery_sample_rate"):
        config.load(user)


@pytest.mark.req("REQ-CFG-03")
def test_example_config_is_valid() -> None:
    example = Path(__file__).resolve().parents[1] / "config" / "example.toml"
    cfg = config.load(example)
    assert cfg.sources[0].id == "dj-samples"


@pytest.mark.req("REQ-CFG-08")
def test_projects_default_to_every_example_and_no_folders() -> None:
    assert config.load().projects == config.Projects(True, ())


@pytest.mark.req("REQ-CFG-08")
def test_projects_take_a_list_of_examples_and_folders(tmp_path: Path) -> None:
    user = write(
        tmp_path / "c.toml",
        '[projects]\nexamples = ["sidechain", "bass"]\nfolders = ["~/mph-projects"]\n',
    )
    found = config.load(user).projects
    assert found.examples == ("sidechain", "bass")
    assert found.folders == (Path("~/mph-projects").expanduser(),)
    off = write(tmp_path / "off.toml", "[projects]\nexamples = false\n")
    assert config.load(off).projects.examples is False


@pytest.mark.req("REQ-CFG-08")
@pytest.mark.parametrize(
    ("body", "message"),
    [
        ('examples = "all"', "projects.examples must be true, false or a list"),
        ("examples = [1]", "projects.examples must be true, false or a list"),
        ('folders = "~/p"', "projects.folders must be a list of paths"),
        ('colour = "red"', r"unknown keys \['colour'\]"),
    ],
)
def test_bad_projects_are_rejected(tmp_path: Path, body: str, message: str) -> None:
    user = write(tmp_path / "c.toml", f"[projects]\n{body}\n")
    with pytest.raises(config.ConfigError, match=message):
        config.load(user)
    with pytest.raises(config.ConfigError, match="must be a table"):
        config.parse({**config.defaults(), "projects": ["x"]})


@pytest.mark.req("REQ-CFG-08")
def test_a_project_folder_may_not_be_inside_a_source(tmp_path: Path) -> None:
    user = write(
        tmp_path / "c.toml",
        f"""
[paths]
data_dir = "{tmp_path / "data"}"
[projects]
folders = ["{tmp_path / "samples" / "projects"}"]
[[sources]]
id = "dj"
kind = "local"
path = "{tmp_path / "samples"}"
""",
    )
    with pytest.raises(config.ConfigError, match="inside read-only source dj"):
        config.load(user)


@pytest.mark.req("REQ-CFG-08")
def test_deans_own_config_is_valid() -> None:
    dean = Path(__file__).resolve().parents[1] / "examples" / "config" / "dean.toml"
    cfg = config.load(dean)
    assert cfg.sources and cfg.projects.examples is True


@pytest.mark.req("REQ-CFG-09")
def test_the_app_listens_on_8765_with_a_512_mb_decode_cache_by_default() -> None:
    assert config.load().app == config.App(8765, 512)


@pytest.mark.req("REQ-CFG-09")
def test_the_apps_port_and_cache_can_be_set(tmp_path: Path) -> None:
    user = write(tmp_path / "c.toml", "[app]\nport = 9000\ndecode_cache_mb = 1024\n")
    assert config.load(user).app == config.App(9000, 1024)


@pytest.mark.req("REQ-CFG-09")
@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("port = 80", "app.port must be a whole number from 1024 to 65535"),
        ("port = 70000", "app.port must be a whole number from 1024 to 65535"),
        ('port = "8765"', "app.port must be a whole number"),
        ("port = true", "app.port must be a whole number"),
        ("decode_cache_mb = 8", "app.decode_cache_mb must be a whole number from 64 to 65536"),
        ("decode_cache_mb = 1.5", "app.decode_cache_mb must be a whole number"),
        ('colour = "red"', r"\[app\]: .*colour"),
    ],
)
def test_bad_app_settings_are_rejected(tmp_path: Path, body: str, message: str) -> None:
    user = write(tmp_path / "c.toml", f"[app]\n{body}\n")
    with pytest.raises(config.ConfigError, match=message):
        config.load(user)


@pytest.mark.req("REQ-CFG-10")
def test_parts_take_folders(tmp_path: Path) -> None:
    assert config.load().parts == config.Parts(())
    user = write(tmp_path / "c.toml", '[parts]\nfolders = ["~/mph-parts"]\n')
    assert config.load(user).parts.folders == (Path("~/mph-parts").expanduser(),)


@pytest.mark.req("REQ-CFG-10")
@pytest.mark.parametrize(
    ("body", "message"),
    [
        ('folders = "~/p"', "parts.folders must be a list of paths"),
        ('colour = "red"', r"\[parts\]: unknown keys \['colour'\]"),
    ],
)
def test_bad_parts_are_rejected(tmp_path: Path, body: str, message: str) -> None:
    user = write(tmp_path / "c.toml", f"[parts]\n{body}\n")
    with pytest.raises(config.ConfigError, match=message):
        config.load(user)
    with pytest.raises(config.ConfigError, match=r"\[parts\] must be a table"):
        config.parse({**config.defaults(), "parts": ["x"]})


@pytest.mark.req("REQ-CFG-10")
def test_a_parts_folder_may_not_be_inside_a_source(tmp_path: Path) -> None:
    user = write(
        tmp_path / "c.toml",
        f"""
[paths]
data_dir = "{tmp_path / "data"}"
[parts]
folders = ["{tmp_path / "samples" / "parts"}"]
[[sources]]
id = "dj"
kind = "local"
path = "{tmp_path / "samples"}"
""",
    )
    with pytest.raises(config.ConfigError, match=r"parts.folders: .* inside read-only source dj"):
        config.load(user)


@pytest.mark.req("REQ-CFG-11")
def test_what_finished_tracks_say_is_kept_as_it_is_written(tmp_path: Path) -> None:
    assert config.load().release == {}
    body = '[release]\nartist = "Someone"\nartwork = "~/Pictures/cover.png"\n'
    said = {"artist": "Someone", "artwork": "~/Pictures/cover.png"}
    assert config.load(write(tmp_path / "c.toml", body)).release == said


@pytest.mark.req("REQ-CFG-11")
@pytest.mark.parametrize(
    ("body", "message"),
    [
        ("artits = 'Someone'", "unknown field 'artits'"),
        ("artist = 3", "artist is a text"),
        ("year = 26", "year is a number from 1000 to 9999"),
        ("artwork = 'cover.png'", "artwork is a whole path, or one from ~, not 'cover.png'"),
    ],
)
def test_a_release_mph_cant_use_is_rejected(tmp_path: Path, body: str, message: str) -> None:
    with pytest.raises(config.ConfigError, match=message):
        config.load(write(tmp_path / "c.toml", f"[release]\n{body}\n"))
    with pytest.raises(config.ConfigError, match=r"\[release\] is a table"):
        config.parse({**config.defaults(), "release": ["x"]})


@pytest.mark.req("REQ-CFG-12")
def test_covers_are_drawn_by_setart_unless_a_fork_is_named(tmp_path: Path) -> None:
    assert config.load().artwork == config.Artwork("dnk8n/setart", "")
    body = '[artwork]\nsetart = "some-one/my.setart_2"\nref = "wild/paper"\n'
    mine = config.load(write(tmp_path / "c.toml", body)).artwork
    assert mine == config.Artwork("some-one/my.setart_2", "wild/paper")


@pytest.mark.req("REQ-CFG-12")
@pytest.mark.parametrize(
    "setart",
    ["setart", "a/b/c", "https://github.com/a/b", "-x/setart", "a/..", "a/b c", "/setart", "a/"],
)
def test_a_repository_that_isnt_one_on_github_is_rejected(tmp_path: Path, setart: str) -> None:
    with pytest.raises(config.ConfigError, match=r"artwork\.setart must be a GitHub repository"):
        config.load(write(tmp_path / "c.toml", f'[artwork]\nsetart = "{setart}"\n'))


@pytest.mark.req("REQ-CFG-12")
@pytest.mark.parametrize("ref", ["--upload-pack=x", "a..b", "a b", "/main", "x:y"])
def test_a_ref_that_git_could_misread_is_rejected(tmp_path: Path, ref: str) -> None:
    with pytest.raises(config.ConfigError, match=r"artwork\.ref must be a branch"):
        config.load(write(tmp_path / "c.toml", f'[artwork]\nref = "{ref}"\n'))
    with pytest.raises(config.ConfigError, match=r"unknown|unexpected"):
        config.load(write(tmp_path / "d.toml", '[artwork]\nmodel = "x"\n'))
