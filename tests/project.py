"""A throwaway copy of this project with its own git history, for running `batch` as the operator does.

The batch reads its inputs, checks the working tree and writes its artifacts inside the project,
so the copy keeps tests away from the real evidence and lets them make it dirty or change an input.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import fake_claude

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ("src", "cases", "contracts", "prompts", "schemas", "skills")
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
        environment = os.environ | {"PYTHONPATH": str(self.root / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        return subprocess.run(
            [sys.executable, "-m", "skill_eval", *arguments],
            cwd=self.root,
            env=environment,
            capture_output=True,
            encoding="utf-8",
            timeout=120,
        )

    def batch(self, *judge: str, agent=None) -> subprocess.CompletedProcess[str]:
        return self.run("batch", "--claude", *fake_claude.command(self.state, *judge, agent=agent))

    def batches(self) -> list[Path]:
        return sorted((self.root / "artifacts" / "batches").glob("*/run.json"))

    def run_json(self) -> dict:
        (path,) = self.batches()
        return json.loads(path.read_text(encoding="utf-8"))
