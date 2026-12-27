import json
import os
import re
import shutil
import tempfile
from pathlib import Path

import preview
import pytest
import self_project

MADE_ONCE = ("happy", "mixed", "tried", "right", "stopped", "private")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    for item in items:
        if group := next((name for name in MADE_ONCE if name in item.fixturenames), None):
            item.add_marker(pytest.mark.xdist_group(f"{item.path.stem}-{group}"))


def pytest_unconfigure(config):
    if hasattr(config, "workerinput"):
        return
    names = {f"skill-eval-tests-{os.getpid()}"}
    manager = config.pluginmanager.get_plugin("dsession")
    if manager and manager.nodemanager:
        names.add(f"skill-eval-tests-{manager.nodemanager.testrunuid}")
    for name in names:
        shutil.rmtree(Path(tempfile.gettempdir()) / name, ignore_errors=True)


@pytest.fixture(scope="session")
def self_url(tmp_path_factory):
    root = tmp_path_factory.mktemp("self")
    preview.build(root / "site", preview.sample_data())
    with preview.serve(root) as url:
        yield f"{url}site/"


@pytest.fixture
def retired_examples(page):
    """Offer the archived examples again, as the page did when people opened them."""
    catalog = json.loads((preview.VIEWER / "data/packs.json").read_text(encoding="utf-8"))
    catalog += json.loads((preview.RETIRED / "packs.json").read_text(encoding="utf-8"))
    samples = (preview.VIEWER / "tu-cham/samples.js").read_text(encoding="utf-8")
    listed = 'const IDS = ["hoan-cong-tac-phi"];'
    assert listed in samples
    offered = samples.replace(listed, f"const IDS = {json.dumps([one['id'] for one in catalog])};")
    served = {
        "**/data/packs.json": ("application/json", json.dumps(catalog)),
        "**/tu-cham/samples.js": ("text/javascript", offered),
    } | {
        f"**/data/vi-du/{name}.json": (
            "application/json",
            (preview.RETIRED / f"{name}.json").read_text(encoding="utf-8"),
        )
        for name in ("bao-gia", "phong-van")
    }

    def serve(address, kind, body):
        page.route(address, lambda route: route.fulfill(content_type=f"{kind}; charset=utf-8", body=body))

    for address, (kind, body) in served.items():
        serve(address, kind, body)

    def withdraw():
        for address in served:
            page.unroute(address)

    return withdraw


@pytest.fixture
def mentor(self_url, page):
    """Open an address of the self-graded evaluation, with a project stored first when one is given."""
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("console", lambda message: message.type == "error" and problems.append(message.text))
    page.route(
        re.compile(r"^https://"), lambda route: route.fulfill(status=200, content_type="text/css", body="")
    )
    page.set_viewport_size({"width": 1440, "height": 900})
    page.set_default_timeout(10_000)

    def visit(place="tu-cham", project=None):
        if project:
            self_project.open_at(page, self_url, project, place)
        else:
            page.goto("about:blank")
            page.goto(f"{self_url}#{place}")
            page.wait_for_selector("h1")
        return page

    visit.url = self_url
    yield visit
    assert problems == []
