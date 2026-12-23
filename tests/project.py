from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from contextlib import suppress
from functools import cache
from pathlib import Path
from typing import Any

import fake_claude
from answers import TINY, folder_of, pack_of

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ("src", "archive")
FILES = (".gitignore", ".gitattributes")
UNSIGNED = "{by: null, date: null}"
SIGNED = "{by: Người vận hành, date: 2026-12-24}"

_PRESS = """
import ctypes, sys
kernel32 = ctypes.windll.kernel32
kernel32.FreeConsole()
assert kernel32.AttachConsole(int(sys.argv[1]))
kernel32.SetConsoleCtrlHandler(None, True)
assert kernel32.GenerateConsoleCtrlEvent(0, 0)
"""
_LISTEN = "import ctypes, runpy; ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False); "


def _family(root: int) -> list[int]:
    table = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=True)
    pairs = [tuple(map(int, line.split())) for line in table.stdout.splitlines()]
    family = [root]
    for parent in family:
        family += [pid for pid, ppid in pairs if ppid == parent]
    return family


def _shared_file(name: str) -> Path:
    run = os.environ.get("PYTEST_XDIST_TESTRUNUID", str(os.getpid()))
    folder = Path(tempfile.gettempdir()) / f"skill-eval-tests-{run}"
    folder.mkdir(exist_ok=True)
    return folder / name


def made_once(name: str, make: Callable[[], Any]) -> Any:
    kept, lock = _shared_file(f"{name}.json"), _shared_file(f"{name}.lock")
    with suppress(FileExistsError):
        lock.mkdir()
        draft = kept.with_suffix(".tmp")
        draft.write_text(json.dumps(make()), encoding="utf-8")
        draft.rename(kept)
    deadline = time.monotonic() + 100
    while not kept.exists():
        assert time.monotonic() < deadline, f"another worker did not make {kept}"
        time.sleep(0.1)
    return json.loads(kept.read_text(encoding="utf-8"))


@cache
def made_before_a_batch(pack_id: str) -> tuple[str, str]:
    return tuple(made_once(pack_id, lambda: _make_before_a_batch(pack_id)))


def _make_before_a_batch(pack_id: str) -> tuple[str, str]:
    with tempfile.TemporaryDirectory(prefix="made-", ignore_cleanup_errors=True) as folder:
        project = Project(Path(folder), pack_id).commit()
        for command in ("gold", "try"):
            done = project.do(command)
            assert done.returncode == 0, done.stdout + done.stderr
        gold = project.artifacts() / "gold.json"
        (tried,) = project.runs("tries")
        return gold.read_text(encoding="utf-8"), tried.read_text(encoding="utf-8")


class Project:
    def __init__(self, path: Path, *pack_ids: str, repeats: int = 1, timeout_s: int | None = None):
        self.pack_ids = pack_ids or (TINY,)
        self.pack_id = self.pack_ids[0]
        self.root = path / "project"
        self.state = path / "fake"
        for folder in FOLDERS:
            shutil.copytree(ROOT / folder, self.root / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for name in FILES:
            shutil.copy(ROOT / name, self.root / name)
        for pack_id in self.pack_ids:
            target = self.root / "packs" / pack_id
            shutil.copytree(folder_of(pack_id), target, ignore=shutil.ignore_patterns("__pycache__"))
            self.sign(pack_id)
            if repeats != 3:
                self.edit(f"packs/{pack_id}/pack.yaml", "repeats: 3", f"repeats: {repeats}")
        if timeout_s:
            wanted = f"MIN_BATCH_TIMEOUT_S = {timeout_s}"
            self.edit("src/skill_eval/batch.py", "MIN_BATCH_TIMEOUT_S = 120", wanted)
        self.write("viewer/index.html", "<!doctype html><title>stub</title>")
        self.git("init", "--quiet")

    @property
    def pack(self):
        return pack_of(self.pack_id)

    def ready(self) -> Project:
        for pack_id in self.pack_ids:
            gold, tried = made_before_a_batch(pack_id)
            self.write(f"artifacts/{pack_id}/gold.json", gold)
            self.write(f"artifacts/{pack_id}/tries/20261223T000000Z/run.json", tried)
        return self.commit()

    def commit(self) -> Project:
        self.git("add", "--all")
        identity = ["-c", "user.name=test", "-c", "user.email=test@localhost"]
        self.git(*identity, "commit", "--quiet", "--allow-empty", "--message", "test")
        return self

    def git(self, *arguments: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(self.root), *arguments], capture_output=True, encoding="utf-8", check=True
        )
        return done.stdout.strip()

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")

    def edit(self, name: str, old: str, new: str, times: int = 1) -> None:
        text = (self.root / name).read_text(encoding="utf-8")
        assert text.count(old) >= times, (name, old)
        self.write(name, text.replace(old, new, times))

    def sign(self, pack_id: str) -> None:
        name = f"packs/{pack_id}/pack.yaml"
        self.write(name, (self.root / name).read_text(encoding="utf-8").replace(UNSIGNED, SIGNED))

    def run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(**self._process(arguments), capture_output=True, encoding="utf-8", timeout=120)

    def do(self, command: str, *options: str, pack_id: str | None = None, **plan):
        pack_id = pack_id or self.pack_id
        fake = fake_claude.command(self.state, pack_id, **plan)
        return self.run(command, pack_id, *options, "--claude", *fake)

    def batch(self, **plan) -> subprocess.CompletedProcess[str]:
        return self.do("batch", **plan)

    def start_batch(self, **plan) -> subprocess.Popen:
        command = fake_claude.command(self.state, self.pack_id, **plan)
        return subprocess.Popen(
            **self._process(("batch", self.pack_id, "--claude", *command)),
            stdout=subprocess.DEVNULL,
        )

    def start_in_a_terminal(self, *arguments: str) -> subprocess.Popen:
        options = self._process(arguments)
        if sys.platform == "win32":
            python, _, _, *command = options["args"]
            code = _LISTEN + "runpy.run_module('skill_eval', run_name='__main__')"
            options["args"] = [python, "-c", code, *command]
            hidden = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW)
            options |= {"creationflags": subprocess.CREATE_NEW_CONSOLE, "startupinfo": hidden}
        else:
            options["start_new_session"] = True
        return subprocess.Popen(**options, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")

    def ctrl_c(self, process: subprocess.Popen) -> None:
        if sys.platform == "win32":
            subprocess.run([sys.executable, "-c", _PRESS, str(process.pid)], check=True, timeout=30)
        else:
            os.killpg(process.pid, signal.SIGINT)

    def kill(self, process: subprocess.Popen) -> None:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        else:
            for pid in _family(process.pid):
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
        process.wait()

    def _process(self, arguments) -> dict:
        environment = os.environ | {"PYTHONPATH": str(self.root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        return {
            "args": [sys.executable, "-m", "skill_eval", *arguments],
            "cwd": self.root,
            "env": environment,
        }

    def artifacts(self, pack_id: str | None = None) -> Path:
        return self.root / "artifacts" / (pack_id or self.pack_id)

    def runs(self, folder: str = "batches", pack_id: str | None = None) -> list[Path]:
        return sorted((self.artifacts(pack_id) / folder).glob("*/run.json"))

    def run_json(self, folder: str = "batches", pack_id: str | None = None) -> dict:
        (path,) = self.runs(folder, pack_id)
        return json.loads(path.read_text(encoding="utf-8"))
