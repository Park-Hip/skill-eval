"""Serve the viewer with some data, under a subpath as GitHub Pages does.

    uv run python tests/preview.py
    uv run python tests/preview.py real
    uv run python tests/preview.py site

Without an argument it shows the sample files, and the page says so.
With `real` it shows the packs and results as they are now, also when a pack has not run yet.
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
from typing import Any

from skill_eval.pack_view import pack_view
from skill_eval.packs import load_pack, pack_ids
from skill_eval.publish import EARLIER, data_files, data_of, read_folder

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "viewer"
SAMPLES = ROOT / "samples"
RETIRED = ROOT / "archive" / "vi-du-cach-cham-cu"


class Handler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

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


def build(site: Path, data: dict[str, dict[str, Any]]) -> None:
    """Put the viewer in `site`, with the data of each pack."""
    shutil.copytree(VIEWER, site)
    catalog = site / "data/packs.json"
    for name, content in (
        data_files(data, catalog=catalog.read_bytes() if catalog.exists() else None)
        | {f"v0.1/{n}": c for n, c in read_folder(EARLIER).items()}
    ).items():
        (site / name).parent.mkdir(parents=True, exist_ok=True)
        (site / name).write_bytes(content)


def sample_data() -> dict[str, dict[str, Any]]:
    def saved(pack_id: str, name: str) -> Any:
        return json.loads((SAMPLES / pack_id / f"{name}.json").read_text(encoding="utf-8"))

    return {
        pack_id: {"pack": pack_view(load_pack(pack_id)), "probe": None}
        | {name: saved(pack_id, name) for name in ("run", "try", "gold", "reviews")}
        for pack_id in pack_ids()
    }


def real_data() -> dict[str, dict[str, Any]]:
    return {pack_id: data_of(load_pack(pack_id)) for pack_id in pack_ids()}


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
        if sys.argv[1:] == ["real"]:
            build(site, real_data())
        elif len(sys.argv) > 1:
            shutil.copytree(sys.argv[1], site)
        else:
            build(site, sample_data())
        with serve(Path(folder), 8000) as url:
            print(f"Open {url}skill-eval/ and stop with Ctrl+C.", flush=True)
            with suppress(KeyboardInterrupt):
                threading.Event().wait()


if __name__ == "__main__":
    main()
