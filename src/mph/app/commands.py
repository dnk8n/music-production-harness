"""``mph app``: start Booth and open it in the browser
(spec/components/companion-app.md, REQ-APP-01).

It listens on 127.0.0.1 only (REQ-APP-16). When Booth already holds the port,
it opens the view there instead; when another program does, it says so.
``--demo`` serves a made-up library from a temporary folder (REQ-APP-25).
"""

from __future__ import annotations

import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import ExitStack, suppress
from functools import partial
from pathlib import Path

from mph.app import demo, guard, health, server, views
from mph.bench import projects
from mph.catalogue import db
from mph.components import Context
from mph.config import Config
from mph.platform_info import current_host
from mph.proc import Runner
from mph.secrets import SecretStore

MB = 1024 * 1024
OPENERS = ("open", "xdg-open")  # macOS, then Linux
DEMO_PACE_S = 0.6  # between the demo's made-up steps, so that a person sees them happen


def address(port: int, view: str = "/") -> str:
    """The address of a view: ``/benchmarks/BM-DRUM-02`` on Booth's port."""
    return f"http://{guard.HOST}:{port}/{view.strip().lstrip('/')}"


def open_in_browser(runner: Runner, url: str) -> bool:
    opener = next((name for name in OPENERS if runner.which(name)), None)
    return opener is not None and runner.run([opener, url]).ok


def this_mph(cfg: Config) -> tuple[str, ...]:
    """What starts this very mph with the config it has now, for long work beside the app
    (REQ-APP-26). ``-u`` hands on each line as it is said."""
    settings = [f"--config={cfg.loaded_from[-1]}"] if cfg.loaded_from else []
    return (sys.executable, "-u", "-m", "mph.cli", *settings)


def cmd_app(
    cfg: Config,
    runner: Runner,
    *,
    slow: Runner | None = None,
    view: str = "/",
    port: int | None = None,
    open_page: bool = True,
    made_up: bool = False,
    ctx: Context | None = None,
    store: SecretStore | None = None,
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
            library = demo.make(folder, pace=partial(time.sleep, DEMO_PACE_S), mac=slow or runner)
            projects.use(library.settings)
            state = server.Booth(
                *(library.lib, library.runner, port, library.cfg),
                home=library.home,
                check=demo.check(library),
                tilde=Path.home(),  # whoever tries it finds what they finalize there
            )
            data_dir, what = library.lib.data_dir, "a made-up library (--demo)"
        else:
            lib = views.Library(cfg.data_dir / db.FILENAME, cfg.data_dir)
            doctor = ctx or Context(runner, current_host())  # Health's check (REQ-UX-15)
            state = server.Booth(
                *(lib, runner, port, cfg),
                slow=slow,
                mph=this_mph(cfg),
                decode_limit=cfg.app.decode_cache_mb * MB,
                check=health.checking(cfg, doctor, store),
            )
            data_dir, what = cfg.data_dir, str(cfg.data_dir)
        server.keep_log(data_dir)
        print(f"Booth at {url}, showing {what}  (Ctrl-C to stop)")
        if open_page:
            open_in_browser(runner, url)
        with suppress(KeyboardInterrupt):
            serve(server.create(state), sock)
        print("stopped")
    return 0
