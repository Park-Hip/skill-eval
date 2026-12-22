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
from pathlib import Path

import fake_claude

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ("src", "cases", "contracts", "prompts", "schemas", "skills", "viewer")
FILES = (".gitignore", ".gitattributes")
PILOT_PASSED = {
    "source_type": "PILOT",
    "gate": {"executor_completed": True, "trace_reliable": True, "judge_completed": True},
    "batch_timeout_s": 120,
}


class Project:
    def __init__(self, path: Path):
        self.root = path / "project"
        self.state = path / "fake"
        for folder in FOLDERS:
            shutil.copytree(ROOT / folder, self.root / folder, ignore=shutil.ignore_patterns("__pycache__"))
        for name in FILES:
            shutil.copy(ROOT / name, self.root / name)
        self.git("init", "--quiet")

    def ready(self, **pilot) -> "Project":
        """A passed pilot and a passed gold run, committed as the operator would."""
        self.write("artifacts/pilot.json", json.dumps(PILOT_PASSED | pilot))
        done = self.run("gold", "--claude", *fake_claude.command(self.state / "gold"))
        assert done.returncode == 0, done.stdout + done.stderr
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

    def start_batch(self, *judge: str, agent=None) -> subprocess.Popen:
        """A batch to be killed while it runs."""
        command = fake_claude.command(self.state, *judge, agent=agent)
        return subprocess.Popen(
            **self._process(("batch", "--claude", *command)),
            stdout=subprocess.DEVNULL,
            start_new_session=sys.platform != "win32",
        )

    def kill(self, process: subprocess.Popen) -> None:
        """Kill it with everything it started, as closing the terminal or the machine would."""
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
        else:
            os.killpg(process.pid, signal.SIGKILL)
        process.wait()

    def _process(self, arguments) -> dict:
        environment = os.environ | {"PYTHONPATH": str(self.root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        return {
            "args": [sys.executable, "-m", "skill_eval", *arguments],
            "cwd": self.root,
            "env": environment,
        }

    def batch(self, *judge: str, agent=None) -> subprocess.CompletedProcess[str]:
        return self.run("batch", "--claude", *fake_claude.command(self.state, *judge, agent=agent))

    def batches(self) -> list[Path]:
        return sorted((self.root / "artifacts" / "batches").glob("*/run.json"))

    def run_json(self) -> dict:
        (path,) = self.batches()
        return json.loads(path.read_text(encoding="utf-8"))
