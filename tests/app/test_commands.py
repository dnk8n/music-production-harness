"""``mph app`` (spec/components/companion-app.md, REQ-APP-01): one command
starts Booth on 127.0.0.1, opens the view it names, finds Booth already
running, and says when another program holds the port."""

from __future__ import annotations

import dataclasses
import socket
from collections.abc import Callable
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mph import cli, config, secrets
from mph.app import commands, demo, server
from mph.bench import projects
from mph.components import Context
from mph.config import App, Config
from mph.platform_info import Host
from mph.proc import SubprocessRunner
from tests.app import live
from tests.fakes import FakeRunner

pytestmark = pytest.mark.req("REQ-APP-01")


def a_config(tmp_path: Path, port: int = 8765) -> Config:
    return dataclasses.replace(config.load(), data_dir=tmp_path / "data", app=App(port=port))


class Fake:
    """Stands in for the socket and the server, and records what happened."""

    def __init__(self, *, taken: bool = False, booth_there: bool = False) -> None:
        self.taken, self.booth_there = taken, booth_there
        self.ports: list[int] = []
        self.served: list[object] = []
        self.closed = False
        self.on_serve: Callable[[object], None] | None = None

    def listen(self, port: int) -> socket.socket:
        self.ports.append(port)
        if self.taken:
            raise OSError("in use")
        fake = self

        class Sock(socket.socket):
            def close(self) -> None:
                fake.closed = True
                super().close()

        return Sock()

    def serve(self, app: object, sock: socket.socket) -> None:
        self.served.append(app)
        if self.on_serve is not None:
            self.on_serve(app)
        raise KeyboardInterrupt  # Ctrl-C

    def is_booth(self, port: int) -> bool:
        return self.booth_there


def run(cfg: Config, runner: FakeRunner, fake: Fake, **kw: object) -> int:
    return commands.cmd_app(
        cfg,
        runner,
        listen=fake.listen,
        serve=fake.serve,
        is_booth=fake.is_booth,
        **kw,  # type: ignore[arg-type]
    )


def test_an_address_names_the_view() -> None:
    assert commands.address(8765) == "http://127.0.0.1:8765/"
    assert commands.address(9000, "/benchmarks/BM-DEMO-01?take=renoise") == (
        "http://127.0.0.1:9000/benchmarks/BM-DEMO-01?take=renoise"
    )
    assert commands.address(8765, "projects ") == "http://127.0.0.1:8765/projects"


@pytest.mark.parametrize(
    ("on_path", "opener"), [({"open": "/usr/bin/open"}, "open"), ({"xdg-open": "/x"}, "xdg-open")]
)
def test_the_browser_opens_with_the_systems_opener(on_path: dict[str, str], opener: str) -> None:
    runner = FakeRunner(on_path=on_path)
    assert commands.open_in_browser(runner, "http://127.0.0.1:8765/")
    assert runner.calls == [((opener, "http://127.0.0.1:8765/"), False)]
    assert not commands.open_in_browser(FakeRunner(), "http://127.0.0.1:8765/")


def test_it_starts_booth_opens_the_view_and_stops_on_ctrl_c(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner, fake = FakeRunner(on_path={"open": "/usr/bin/open"}), Fake()
    code = run(a_config(tmp_path), runner, fake, view="/benchmarks/BM-DEMO-01")
    assert code == 0
    assert fake.ports == [8765] and len(fake.served) == 1 and fake.closed
    assert runner.calls == [(("open", "http://127.0.0.1:8765/benchmarks/BM-DEMO-01"), False)]
    out = capsys.readouterr().out
    assert (
        f"Booth at http://127.0.0.1:8765/benchmarks/BM-DEMO-01, showing {tmp_path / 'data'}" in out
    )
    assert out.rstrip().endswith("stopped")
    assert (tmp_path / "data" / "logs" / "app.log").exists()


def test_the_port_comes_from_the_config_or_the_command(tmp_path: Path) -> None:
    fake = Fake()
    run(a_config(tmp_path, port=9100), FakeRunner(), fake, open_page=False)
    run(a_config(tmp_path, port=9100), FakeRunner(), fake, open_page=False, port=9200)
    assert fake.ports == [9100, 9200]


def test_no_open_only_prints_the_address(tmp_path: Path) -> None:
    runner = FakeRunner(on_path={"open": "/usr/bin/open"})
    assert run(a_config(tmp_path), runner, Fake(), open_page=False) == 0
    assert runner.calls == []


def test_when_booth_is_already_running_it_opens_the_view_there(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    runner = FakeRunner(on_path={"open": "/usr/bin/open"})
    fake = Fake(taken=True, booth_there=True)
    assert run(a_config(tmp_path), runner, fake, view="/projects") == 0
    assert "Booth is already running: http://127.0.0.1:8765/projects" in capsys.readouterr().out
    assert runner.calls == [(("open", "http://127.0.0.1:8765/projects"), False)]
    assert fake.served == []


def test_when_another_program_holds_the_port_it_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(a_config(tmp_path), FakeRunner(), Fake(taken=True)) == 1
    err = capsys.readouterr().err
    assert "Another program is using port 8765" in err and "mph app --port 8766" in err


@pytest.mark.req("REQ-APP-25")
def test_demo_serves_a_made_up_library_and_removes_it_after(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake, folders, pages = Fake(), list[Path](), list[str]()
    mine = FakeRunner(on_path={"osascript": "/usr/bin/osascript"})

    def look(app: object) -> None:
        folders.append(projects.chosen().folders[0])
        desk = app.app.state.booth.desk  # type: ignore[attr-defined]
        assert desk.tilde == Path.home() != desk.home  # what is made there is found there
        assert desk.runner.which("osascript") == "/usr/bin/osascript"  # its windows are real
        with TestClient(app, base_url="http://127.0.0.1:8765") as client:  # type: ignore[arg-type]
            pages.append(client.get("/projects").text)

    fake.on_serve = look
    assert run(a_config(tmp_path), mine, fake, made_up=True, open_page=False) == 0
    assert "Demo drums" in pages[0]
    assert "showing a made-up library (--demo)" in capsys.readouterr().out
    assert not folders[0].exists()  # gone with its temporary folder
    assert not (tmp_path / "data").exists()  # the real data folder isn't touched


@pytest.mark.parametrize("system", ["Darwin", "Linux"])
def test_the_command_line_reaches_the_app(
    system: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: dict[str, object] = {}
    host = Host(system, "arm64", tmp_path)
    monkeypatch.setattr(cli, "current_host", lambda: host)

    def fake_app(cfg: Config, runner: object, **kw: object) -> int:
        asked.update(kw)
        return 0

    monkeypatch.setattr(commands, "cmd_app", fake_app)
    argv = ["app", "/benchmarks/BM-DEMO-01", "--port", "9000", "--no-open", "--demo"]
    assert cli.main(argv) == 0
    assert isinstance(asked.pop("slow"), SubprocessRunner)  # for long work (REQ-APP-26)
    checked = asked.pop("ctx")
    assert isinstance(checked, Context) and checked.host is host  # Health's check (REQ-UX-15)
    store = asked.pop("store")  # the Keychain, which is on macOS only
    assert isinstance(store, secrets.KeychainStore) if system == "Darwin" else store is None
    assert asked == {
        "view": "/benchmarks/BM-DEMO-01",
        "port": 9000,
        "open_page": False,
        "made_up": True,
    }
    assert "    app" in cli.build_parser().format_help()
    defaults = cli.build_parser().parse_args(["app"])
    assert (defaults.view, defaults.port, defaults.no_open, defaults.demo) == (
        "/",
        None,
        False,
        False,
    )


@pytest.mark.req("REQ-APP-26")
def test_long_work_is_this_very_mph_with_the_config_it_has(tmp_path: Path) -> None:
    file = tmp_path / "my config.toml"
    file.write_text(f'[paths]\ndata_dir = "{tmp_path}"\n')
    start = commands.this_mph(config.load(file))
    assert f"--config={file}" in start
    found = SubprocessRunner(60).capture([*start, "cover", "BM-NOPE-00"])
    assert found.code == 1 and "no such benchmark: BM-NOPE-00" in found.stderr
    without = dataclasses.replace(config.load(), loaded_from=())
    assert commands.this_mph(without)[-2:] == ("-m", "mph.cli")


@pytest.mark.req("REQ-APP-16")
def test_booth_listens_on_127_0_0_1_only() -> None:
    sock = server.listen(0)
    try:
        assert sock.getsockname()[0] == "127.0.0.1"
        with pytest.raises(OSError):
            server.listen(sock.getsockname()[1])  # taken
    finally:
        sock.close()


def test_it_starts_again_at_once_after_it_stops() -> None:
    """Ctrl-C and `mph app` again (Dean, 2026-12-19): the old Booth's
    connections, closed or still closing, don't hold the port."""
    sock = server.listen(0)
    port = sock.getsockname()[1]
    closed = socket.create_connection(("127.0.0.1", port))
    still_open = socket.create_connection(("127.0.0.1", port))
    first, _ = sock.accept()
    second, _ = sock.accept()
    first.close()  # Booth closes first, so its end waits out TIME_WAIT
    assert closed.recv(1) == b""
    closed.close()
    sock.close()  # stopped
    try:
        again = server.listen(port)
        again.close()
    finally:
        second.close()
        still_open.close()


def test_is_booth_tells_booth_from_another_program(library: demo.Demo) -> None:
    other = socket.socket()
    other.bind(("127.0.0.1", 0))
    other.listen(1)
    try:
        port = other.getsockname()[1]

        def answer() -> None:
            conn, _ = other.accept()
            with conn:
                conn.recv(4096)
                conn.sendall(b"HTTP/1.1 200 OK\r\nServer: something else\r\n\r\n")

        import threading  # noqa: PLC0415

        threading.Thread(target=answer, daemon=True).start()
        assert not server.is_booth(port)
    finally:
        other.close()
    assert not server.is_booth(port)  # nothing there now
    with live.serving(live.booth(library, 0)) as url:
        assert server.is_booth(int(url.rsplit(":", 1)[1]))


def test_the_default_config_has_booths_port() -> None:
    assert config.load().app.port == 8765
