from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from skill_eval import claude_cli, mock_server

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "contracts" / "quote-001.md"
EXECUTOR_PROMPT = ROOT / "prompts" / "executor.md"
EXTRACT_PROMPT = ROOT / "prompts" / "extract.md"
JUDGE_PROMPT = ROOT / "prompts" / "judge.md"
EXTRACT_SCHEMA = ROOT / "schemas" / "extract.schema.json"
JUDGE_SCHEMA = ROOT / "schemas" / "judge.schema.json"

Config = Literal["NO_SKILL", "SKILL_A", "SKILL_B", "SKILL_C"]
CASE_IDS = ("C07", "C01", "C11", "C12", "C04", "C10")
CONFIGS: tuple[Config, ...] = ("NO_SKILL", "SKILL_A", "SKILL_B")
PROBE_CONFIGS: tuple[Config, ...] = ("SKILL_C",)
REPEATS = 3
SKILLS: dict[Config, Path] = {
    "SKILL_A": ROOT / "skills" / "quotation-selection-a" / "SKILL.md",
    "SKILL_B": ROOT / "skills" / "quotation-selection-b" / "SKILL.md",
    "SKILL_C": ROOT / "skills" / "quotation-selection-c" / "SKILL.md",
}

DATASET_VERSION = "0.2"
CONTRACT_VERSION = "QUOTE-001@0.2"
EXTRACTOR_VERSION = "EXTRACT-001@0.2"
RUBRIC_VERSION = "JUDGE-001@0.2"


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    prompt: str
    snapshot: dict[str, Any]


@dataclass(frozen=True)
class Skill:
    config: Config
    written_by: str
    left_out: str | None
    body: str


def case_path(case_id: str) -> Path:
    return ROOT / "cases" / f"{case_id}.json"


def load_case(case_id: str) -> Case:
    return Case(**json.loads(read(case_path(case_id))))


def load_skill(config: Config) -> Skill:
    _, header, body = read(SKILLS[config]).split("---\n", 2)
    fields = dict(line.split(": ", 1) for line in header.splitlines())
    return Skill(config, fields["written_by"], fields.get("left_out"), body.strip())


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def input_hashes(configs: tuple[Config, ...] = CONFIGS) -> dict[str, str]:
    mcp_template = claude_cli.mcp_config(["<python>", "<mock server>", "<case>", "<log>"])
    contents = {
        **{f"skill:{config}": load_skill(config).body for config in configs if config in SKILLS},
        "contract": read(CONTRACT),
        **{f"case:{case_id}": read(case_path(case_id)) for case_id in CASE_IDS},
        "executor_prompt": read(EXECUTOR_PROMPT),
        "extract_prompt": read(EXTRACT_PROMPT),
        "judge_prompt": read(JUDGE_PROMPT),
        "extract_schema": read(EXTRACT_SCHEMA),
        "judge_schema": read(JUDGE_SCHEMA),
        "mock_server": read(Path(mock_server.__file__)),
        "mcp_config": json.dumps(mcp_template, sort_keys=True),
    }
    return {name: hashlib.sha256(text.encode()).hexdigest() for name, text in contents.items()}


def without_skills(hashes: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in hashes.items() if not name.startswith("skill:")}


def executor_system_prompt(config: Config) -> str:
    role = read(EXECUTOR_PROMPT).strip()
    if config == "NO_SKILL":
        return role
    return f"{role}\n\n<skill>\n{load_skill(config).body}\n</skill>"
