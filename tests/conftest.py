import os
import shutil
import tempfile
from pathlib import Path

import pytest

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
