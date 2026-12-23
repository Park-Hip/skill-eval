"""A throwaway copy of this project with its own git history, for running `batch` as the operator does.

The batch reads its inputs, checks the working tree and writes its artifacts inside the project,
so the copy keeps tests away from the real evidence and lets them make it dirty or change an input.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from contextlib import suppress
from functools import cache
from pathlib import Path

import fake_claude

ROOT = Path(__file__).resolve().parents[1]
GRADED_ANSWERS = {
    entry["id"]: entry for entry in json.loads((ROOT / "tests" / "graded_answers.json").read_text("utf-8"))
}
FOLDERS = ("src", "cases", "contracts", "prompts", "schemas", "skills", "archive")
FILES = (".gitignore", ".gitattributes")
PILOT_PASSED = {
    "source_type": "PILOT",
    "gate": {
        "executor_completed": True,
        "trace_reliable": True,
        "extractor_completed": True,
        "judge_completed": True,
    },
    "batch_timeout_s": 120,
}


# Ctrl+C reaches every process of a console, so on Windows the command gets a console of its own,
# and a process that joins that console presses it.
_PRESS = """
import ctypes, sys
kernel32 = ctypes.windll.kernel32
kernel32.FreeConsole()
assert kernel32.AttachConsole(int(sys.argv[1]))
kernel32.SetConsoleCtrlHandler(None, True)
assert kernel32.GenerateConsoleCtrlEvent(0, 0)
"""
# Whoever started the tests may have switched Ctrl+C off, and children inherit that.
_LISTEN = "import ctypes, runpy; ctypes.windll.kernel32.SetConsoleCtrlHandler(None, False); "


def _family(root: int) -> list[int]:
    """A process and everything it started, parents first. For systems without `taskkill /T`."""
    table = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=True)
    pairs = [tuple(map(int, line.split())) for line in table.stdout.splitlines()]
    family = [root]
    for parent in family:
        family += [pid for pid, ppid in pairs if ppid == parent]
    return family


SMALL = ("C07", "C01")
EVERY_CASE = ("C07", "C01", "C11", "C12", "C04", "C10")


@cache
def _gold(cases: tuple[str, ...], repeats: int) -> str:
    with tempfile.TemporaryDirectory(prefix="gold-", ignore_cleanup_errors=True) as folder:
        project = Project(Path(folder), cases, repeats)
        done = project.run("gold", "--claude", *fake_claude.command(project.state))
        assert done.returncode == 0, done.stdout + done.stderr
        return (project.root / "artifacts" / "gold.json").read_text(encoding="utf-8")


class Project:
    """`cases` and `repeats` make the plan of the copy smaller than the real one, to keep tests short."""

    def __init__(self, path: Path, cases: tuple[str, ...] = SMALL, repeats: int = 1):
        self.plan = cases, repeats
        self.root = path / "project"
        self.state = path / "fake"
        for folder in FOLDERS:
            shutil.copytree(ROOT / folder, self.root / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for name in FILES:
            shutil.copy(ROOT / name, self.root / name)
        self._shrink("CASE_IDS", EVERY_CASE, cases)
        self._shrink("REPEATS", 3, repeats)
        self.write("viewer/index.html", "<!doctype html><title>stub</title>")
        self.git("init", "--quiet")

    def _shrink(self, name: str, real, wanted) -> None:
        path = self.root / "src" / "skill_eval" / "inputs.py"
        before, after = (f"{name} = {json.dumps(value)}" for value in (real, wanted))
        before, after = (line.replace("[", "(").replace("]", ")") for line in (before, after))
        text = path.read_text(encoding="utf-8")
        assert text.count(before) == 1
        path.write_text(text.replace(before, after), encoding="utf-8", newline="\n")

    def ready(self, **pilot) -> "Project":
        """A passed pilot and a passed gold run, committed as the operator would."""
        self.write("artifacts/pilot.json", json.dumps(PILOT_PASSED | pilot))
        self.write("artifacts/gold.json", _gold(*self.plan))
        return self.commit()

    def commit(self) -> "Project":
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

    def run(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(**self._process(arguments), capture_output=True, encoding="utf-8", timeout=120)

    def start_batch(self, *judge: str, **plan) -> subprocess.Popen:
        """A batch to be killed while it runs."""
        command = fake_claude.command(self.state, *judge, **plan)
        return subprocess.Popen(
            **self._process(("batch", "--claude", *command)),
            stdout=subprocess.DEVNULL,
        )

    def start_in_a_terminal(self, *arguments: str) -> subprocess.Popen:
        """A command that `ctrl_c` can reach, as one an operator typed."""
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
        """Kill it with everything it started, as closing the terminal or the machine would."""
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        else:
            # An agent has a process group of its own, so killing the group of the batch misses it.
            # The batch goes first, so that it cannot record the death of its agent.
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

    def batch(self, *judge: str, **plan) -> subprocess.CompletedProcess[str]:
        return self.run("batch", "--claude", *fake_claude.command(self.state, *judge, **plan))

    def probe(self, *judge: str, **plan) -> subprocess.CompletedProcess[str]:
        return self.run("probe", "--claude", *fake_claude.command(self.state, *judge, **plan))

    def batches(self, folder: str = "batches") -> list[Path]:
        return sorted((self.root / "artifacts" / folder).glob("*/run.json"))

    def run_json(self, folder: str = "batches") -> dict:
        (path,) = self.batches(folder)
        return json.loads(path.read_text(encoding="utf-8"))
