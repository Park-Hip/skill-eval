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
