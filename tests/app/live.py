"""Booth served for real on a free port, for the tests that need a socket
and a browser (spec/components/companion-app.md, REQ-APP-23)."""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import uvicorn

from mph.app import demo, server


def booth(library: demo.Demo, port: int) -> server.Booth:
    """What Booth serves a demo library with."""
    return server.Booth(
        library.lib,
        library.runner,
        port,
        library.cfg,
        home=library.home,
        check=demo.check(library),
    )


@contextmanager
def serving(booth: server.Booth) -> Iterator[str]:
    """Serve ``booth`` on 127.0.0.1 at ``booth.port`` (0 picks a free one) in
    a thread, and yield its address."""
    sock = server.listen(booth.port)
    port = sock.getsockname()[1]
    booth.port = port  # Host and Origin checks use the port it really has
    config = uvicorn.Config(
        server.create(booth), log_config=None, access_log=False, lifespan="off", server_header=False
    )
    running = uvicorn.Server(config)
    thread = threading.Thread(target=running.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not running.started:
            if time.monotonic() > deadline or not thread.is_alive():
                raise RuntimeError("Booth didn't start")
            time.sleep(0.02)
        yield f"http://127.0.0.1:{port}"
    finally:
        running.should_exit = True
        thread.join(timeout=10)
        sock.close()
