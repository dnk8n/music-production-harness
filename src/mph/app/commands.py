"""``mph app``: start Booth and open it in the browser
(spec/components/companion-app.md, REQ-APP-01).

It listens on 127.0.0.1 only (REQ-APP-16). When Booth already holds the port,
it opens the view there instead; when another program does, it says so.
``--demo`` serves a made-up library from a temporary folder (REQ-APP-25).
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable
from contextlib import ExitStack, suppress
from pathlib import Path

from mph.app import demo, guard, server, views
from mph.bench import projects
from mph.catalogue import db
from mph.config import Config
from mph.proc import Runner

MB = 1024 * 1024
OPENERS = ("open", "xdg-open")  # macOS, then Linux


def address(port: int, view: str = "/") -> str:
    """The address of a view: ``/benchmarks/BM-DRUM-02`` on Booth's port."""
    return f"http://{guard.HOST}:{port}/{view.strip().lstrip('/')}"


def open_in_browser(runner: Runner, url: str) -> bool:
    opener = next((name for name in OPENERS if runner.which(name)), None)
    return opener is not None and runner.run([opener, url]).ok


def cmd_app(
    cfg: Config,
    runner: Runner,
    *,
    view: str = "/",
    port: int | None = None,
    open_page: bool = True,
    made_up: bool = False,
    listen: Callable[[int], server.Listening] = server.listen,
    serve: Callable[[server.App, server.Listening], None] = server.serve,
    is_booth: Callable[[int], bool] = server.is_booth,
) -> int:
    port = cfg.app.port if port is None else port
    url = address(port, view)
    try:
        sock = listen(port)
    except OSError:
        if is_booth(port):
            print(f"Booth is already running: {url}")
            if open_page:
                open_in_browser(runner, url)
            return 0
        print(
            f"Another program is using port {port}, so Booth can't start there. "
            f"Try another: mph app --port {port + 1}",
            file=sys.stderr,
        )
        return 1
    with ExitStack() as stack:
        stack.callback(sock.close)
        if made_up:
            folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="booth-demo-")))
            library = demo.make(folder)
            projects.use(library.settings)
            state = server.Booth(library.lib, library.runner, port)
            data_dir, what = library.lib.data_dir, "a made-up library (--demo)"
        else:
            lib = views.Library(cfg.data_dir / db.FILENAME, cfg.data_dir)
            state = server.Booth(lib, runner, port, decode_limit=cfg.app.decode_cache_mb * MB)
            data_dir, what = cfg.data_dir, str(cfg.data_dir)
        server.keep_log(data_dir)
        print(f"Booth at {url}, showing {what}  (Ctrl-C to stop)")
        if open_page:
            open_in_browser(runner, url)
        with suppress(KeyboardInterrupt):
            serve(server.create(state), sock)
        print("stopped")
    return 0
