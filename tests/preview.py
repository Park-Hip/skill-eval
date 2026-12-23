"""Serve the viewer with some data, under a subpath as GitHub Pages does.

    uv run python tests/preview.py
    uv run python tests/preview.py site

Without an argument it shows the sample files, and the page says so.
With a folder written by `skill-eval publish`, it shows that site as it will be deployed.
"""

import functools
import json
import shutil
import sys
import tempfile
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from skill_eval.publish import engine_inputs

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "viewer"
SAMPLES = ROOT / "samples"
DATA_FILES = ("run.json", "probe.json", "gold.json", "reviews.json")


class Handler(SimpleHTTPRequestHandler):
    # Windows can take MIME types from the registry, so pin them.
    extensions_map = {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
    }

    def log_message(self, *arguments) -> None:
        pass


class Server(ThreadingHTTPServer):
    request_queue_size = 128


def build(site: Path, data: dict[str, str]) -> None:
    """Put the viewer in `site`, with the given text of each data file."""
    shutil.copytree(VIEWER, site)
    (site / "data").mkdir()
    for name, text in data.items():
        (site / "data" / name).write_text(text, encoding="utf-8")


def sample_data() -> dict[str, str]:
    saved = {name: (SAMPLES / name).read_text(encoding="utf-8") for name in DATA_FILES}
    return saved | {"engine.json": json.dumps(engine_inputs(), ensure_ascii=False)}


@contextmanager
def serve(folder: Path, port: int = 0) -> Iterator[str]:
    handler = functools.partial(Handler, directory=str(folder))
    with Server(("127.0.0.1", port), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/"
        finally:
            server.shutdown()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="viewer-", ignore_cleanup_errors=True) as folder:
        site = Path(folder) / "skill-eval"
        if len(sys.argv) > 1:
            shutil.copytree(sys.argv[1], site)
        else:
            build(site, sample_data())
        with serve(Path(folder), 8000) as url:
            print(f"Open {url}skill-eval/ and stop with Ctrl+C.", flush=True)
            with suppress(KeyboardInterrupt):
                threading.Event().wait()


if __name__ == "__main__":
    main()
