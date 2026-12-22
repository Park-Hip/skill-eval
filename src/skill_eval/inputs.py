"""The frozen inputs of a trial: case, contract, skill, prompts and schemas."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from skill_eval import claude_cli, mock_server

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "contracts" / "quote-001.md"
SKILL = ROOT / "skills" / "quotation-selection" / "SKILL.md"
EXECUTOR_PROMPT = ROOT / "prompts" / "executor.md"
JUDGE_PROMPT = ROOT / "prompts" / "judge.md"
OUTPUT_SCHEMA = ROOT / "schemas" / "output.schema.json"
JUDGE_SCHEMA = ROOT / "schemas" / "judge.schema.json"

CASE_IDS = ("C07", "C01", "C10", "C04")
DATASET_VERSION = "0.1"
CONTRACT_VERSION = "QUOTE-001@0.1"
RUBRIC_VERSION = "JUDGE-001@0.1"
Config = Literal["NO_SKILL", "SKILL"]


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    prompt: str
    snapshot: dict[str, Any]


def case_path(case_id: str) -> Path:
    return ROOT / "cases" / f"{case_id}.json"


def load_case(case_id: str) -> Case:
    return Case(**json.loads(read(case_path(case_id))))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def input_hashes() -> dict[str, str]:
    """SHA-256 of every frozen input. `read` turns line endings into LF, so the machine does not matter."""
    mcp_template = claude_cli.mcp_config(["<python>", "<mock server>", "<case>", "<log>"])
    contents = {
        "skill": read(SKILL),
        "contract": read(CONTRACT),
        **{f"case:{case_id}": read(case_path(case_id)) for case_id in CASE_IDS},
        "executor_prompt": read(EXECUTOR_PROMPT),
        "judge_prompt": read(JUDGE_PROMPT),
        "output_schema": read(OUTPUT_SCHEMA),
        "judge_schema": read(JUDGE_SCHEMA),
        "mock_server": read(Path(mock_server.__file__)),
        "mcp_config": json.dumps(mcp_template, sort_keys=True),
    }
    return {name: hashlib.sha256(text.encode()).hexdigest() for name, text in contents.items()}


def executor_system_prompt(config: Config) -> str:
    """Both configs get the same text; SKILL only adds the skill block at the end."""
    parts = [read(EXECUTOR_PROMPT).strip(), f"<contract>\n{read(CONTRACT).strip()}\n</contract>"]
    if config == "SKILL":
        parts.append(f"<skill>\n{skill_body()}\n</skill>")
    return "\n\n".join(parts)


def skill_body() -> str:
    """The skill without its frontmatter, which is what an agent sees once a skill is loaded."""
    _, _, body = read(SKILL).split("---\n", 2)
    return body.strip()
