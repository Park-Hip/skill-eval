from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path
from types import ModuleType
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from skill_eval import claude_cli, mock_server, pack_shapes
from skill_eval.marks import Effect, Layer
from skill_eval.pack_shapes import GROUPS, LEVELS

ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / "packs"
PROMPTS = Path(__file__).with_name("prompts")
BASE = "NO_SKILL"


class PackError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass(frozen=True)
class Way:
    id: str
    name: str
    skill: str | None = None
    fails_only_in: tuple[str, ...] = ()
    written_by: str | None = None
    left_out: str | None = None
    body: str | None = None


@dataclass(frozen=True)
class Ending:
    id: str
    name: str
    milestones: tuple[str, ...]


@dataclass(frozen=True)
class Milestone:
    id: str
    name: str
    duty: str
    proof: str
    outside: str
    calls: tuple[str, ...] = ()


@dataclass(frozen=True)
class Criterion:
    id: str
    name: str
    grade_by: str
    effect: Effect
    layer: Layer
    when_failed: str | None = None
    milestones: tuple[str, ...] = ()
    endings: tuple[str, ...] | None = None
    source: str | None = None
    check: tuple[str, Any] | None = None
    statement: str | None = None
    expect: str | None = None
    question: str | None = None
    pass_when: str | None = None
    fail_when: str | None = None
    ignore: str | None = None
    sees: tuple[str, ...] = ()
    by: str | None = None


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    prompt: str
    data: dict[str, Any]
    ending: str
    group: str = "normal"
    used_for: str = "conclusion"
    answer: str = ""
    complexity: dict[str, str] = field(default_factory=dict)
    criteria: dict[str, dict[str, Any]] = field(default_factory=dict)
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def level(self) -> str:
        return max(self.complexity.values(), key=LEVELS.index, default=LEVELS[0])


@dataclass(frozen=True)
class Gold:
    id: str
    case_id: str
    answer: str
    calls: tuple[tuple[str, dict[str, Any]], ...]
    verdict: str
    criteria: dict[str, str]
    quotes: dict[str, str]
    note: str | None


@dataclass(frozen=True)
class Pack:
    id: str
    folder: Path
    title: str
    summary: str
    role: str
    server: str
    repeats: int
    ways: tuple[Way, ...]
    approval: dict[str, dict[str, str | None]]
    gold_must_match: tuple[str, ...] | None
    overview: tuple[dict[str, str], ...]
    limits: tuple[str, ...]
    contract: str
    endings: tuple[Ending, ...]
    milestones: tuple[Milestone, ...]
    dimensions: tuple[dict[str, Any], ...]
    criteria: tuple[Criterion, ...]
    tools: tuple[dict[str, Any], ...]
    cases: tuple[Case, ...]
    gold: tuple[Gold, ...]
    checks: ModuleType | None

    def case(self, case_id: str) -> Case:
        return next(case for case in self.cases if case.id == case_id)

    def way(self, way_id: str) -> Way:
        return next(way for way in self.ways if way.id == way_id)

    def ending(self, case: Case) -> Ending:
        return next(ending for ending in self.endings if ending.id == case.ending)

    def cases_for(self, used_for: str) -> tuple[Case, ...]:
        return tuple(case for case in self.cases if case.used_for == used_for)

    def criteria_of(self, case: Case) -> tuple[Criterion, ...]:
        return tuple(applied for one in self.criteria if (applied := _applied(one, case)))

    def agent_prompt(self, way_id: str) -> str:
        way = self.way(way_id)
        return self.role if way.body is None else f"{self.role}\n\n<skill>\n{way.body}\n</skill>"

    @property
    def tool_list(self) -> list[dict[str, Any]]:
        return [
            {
                "name": tool["name"],
                "description": tool["description"],
                "inputSchema": tool.get("input", {"type": "object", "properties": {}}),
            }
            for tool in self.tools
        ]

    def server_setup(self, case: Case) -> dict[str, Any]:
        replies = {tool["name"]: _reply(tool, case.data) for tool in self.tools}
        return {"server": self.server, "tools": self.tool_list, "replies": replies}

    @cached_property
    def hashes(self) -> dict[str, str]:
        mcp = claude_cli.mcp_config(self.server, ["<python>", "<mock server>", "<setup>", "<log>"])
        texts = {
            path.relative_to(self.folder).as_posix(): read(path)
            for path in sorted(self.folder.rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts
        }
        texts |= {f"engine:{path.name}": read(path) for path in sorted(PROMPTS.iterdir())}
        texts["engine:mock_server"] = read(Path(mock_server.__file__))
        texts["engine:mcp_config"] = json.dumps(mcp, sort_keys=True)
        return {name: sha256(text) for name, text in texts.items()}


def grader_hashes(hashes: dict[str, str]) -> dict[str, str]:
    return {
        name: value
        for name, value in hashes.items()
        if name != "pack.yaml" and not name.startswith("skills/")
    }


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def pack_ids() -> list[str]:
    return sorted(path.parent.name for path in PACKS.glob("*/pack.yaml"))


def load_pack(pack_id: str) -> Pack:
    if pack_id not in pack_ids():
        raise PackError([f"there is no pack {pack_id} in packs/. Packs: {', '.join(pack_ids())}"])
    return load_folder(PACKS / pack_id)


def not_approved(pack: Pack) -> list[str]:
    words = {"contract": "the contract", "answers": "the answers of the cases"}
    missing = []
    for name, what in words.items():
        signed = pack.approval.get(name) or {}
        if lacks := [key for key in ("by", "date") if not signed.get(key)]:
            missing.append(
                f"pack.yaml: approval.{name}: {what} not approved yet, missing {' and '.join(lacks)}"
            )
    return missing


def warnings(pack: Pack) -> list[str]:
    concluding = pack.cases_for("conclusion")
    empty = [group for group in GROUPS if all(case.group != group for case in concluding)]
    flat = [
        one["id"]
        for one in pack.dimensions
        if all(case.complexity[one["id"]] == LEVELS[0] for case in concluding)
    ]
    return [f"cases/: no concluding case in group {group}" for group in empty] + [
        f"complexity.yaml: no concluding case is harder than easy in {name}" for name in flat
    ]


def load_folder(folder: Path) -> Pack:
    return _Loader(folder).load()


def _applied(criterion: Criterion, case: Case) -> Criterion | None:
    if criterion.endings is not None and case.ending not in criterion.endings:
        return None
    changes = {
        name: tuple(value) if isinstance(value, list) else value
        for name, value in case.criteria.get(criterion.id, {}).items()
    }
    applied = replace(criterion, **changes)
    if applied.grade_by == "fact" and applied.statement is None:
        return None
    return applied


def _reply(tool: dict[str, Any], data: dict[str, Any]) -> str | None:
    if tool.get("denied"):
        return None
    given = data if tool["gives"] == "all" else data.get(tool["gives"])
    if isinstance(given, str):
        return given
    if isinstance(given, dict):
        given = tool.get("adds", {}) | given
    return json.dumps(given, ensure_ascii=False)


class _Yaml(yaml.SafeLoader):
    pass


_Yaml.yaml_implicit_resolvers = {
    first: [(tag, pattern) for tag, pattern in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def _mapping(loader: _Yaml, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    seen = set()
    for key, _ in node.value:
        name = loader.construct_object(key, deep=True)
        if name in seen:
            raise yaml.MarkedYAMLError(problem=f"{name!r} is written twice", problem_mark=key.start_mark)
        seen.add(name)
    return yaml.SafeLoader.construct_mapping(loader, node, deep)


_Yaml.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, lambda loader, node: _mapping(loader, node, True)
)


class _Loader:
    def __init__(self, folder: Path):
        self.folder = folder
        self.problems: list[str] = []

    def load(self) -> Pack:
        checks = self._checks()
        main = self._yaml("pack.yaml", pack_shapes.PACK)
        contract = self._text("contract.md")
        steps = self._yaml("milestones.yaml", pack_shapes.MILESTONES)
        dimensions = self._yaml("complexity.yaml", pack_shapes.COMPLEXITY)
        tools = self._yaml("tools.yaml", pack_shapes.TOOLS)
        criteria = self._criteria(checks)
        cases = self._folder("cases", pack_shapes.CASE_WITH_CHECKS if checks else pack_shapes.CASE)
        gold = self._folder("gold", pack_shapes.GOLD)
        ways = [self._way(way) for way in main["ways"]] if main else []
        self._stop_on_problems()

        cases = {case_id: self._described(checks, case_id, case) for case_id, case in cases.items()}
        self._stop_on_problems()

        pack = Pack(
            id=self.folder.name,
            folder=self.folder,
            title=main["title"],
            summary=main["summary"],
            role=main["agent"]["role"].strip(),
            server=main["agent"]["server"],
            repeats=main["repeats"],
            ways=tuple(ways),
            approval=main.get("approval") or {},
            gold_must_match=tuple(main["gold_must_match"]) if "gold_must_match" in main else None,
            overview=tuple(main.get("overview", ())),
            limits=tuple(main.get("limits", ())),
            contract=contract,
            endings=tuple(Ending(**_tuples(one)) for one in steps["endings"]),
            milestones=tuple(Milestone(**_tuples(one)) for one in steps["milestones"]),
            dimensions=tuple(dimensions),
            criteria=tuple(_criterion(name, one) for name, one in criteria.items()),
            tools=tuple(tools),
            cases=tuple(sorted((_case(*item) for item in cases.items()), key=_from_easy_to_hard)),
            gold=tuple(_gold(name, one) for name, one in gold.items()),
            checks=checks,
        )
        self._cross_check(pack)
        self._stop_on_problems()
        return pack

    def _stop_on_problems(self) -> None:
        if self.problems:
            raise PackError(self.problems)

    def _problem(self, file: str, text: str) -> None:
        self.problems.append(f"{file}: {text}")

    def _text(self, file: str) -> str:
        path = self.folder / file
        text = read(path) if path.is_file() else ""
        if not text.strip():
            self._problem(file, "the file is empty" if path.is_file() else "the file is missing")
        return text

    def _yaml(self, file: str, wanted: dict[str, Any]) -> Any:
        value = self._parsed(file)
        return value if value is not None and self._fits(file, value, wanted) else None

    def _parsed(self, file: str) -> Any:
        if not (text := self._text(file)).strip():
            return None
        try:
            value = yaml.load(text, _Yaml)
        except yaml.MarkedYAMLError as error:
            place = f"line {error.problem_mark.line + 1}: " if error.problem_mark else ""
            self._problem(file, f"{place}{error.problem}")
            return None
        if value is None:
            self._problem(file, "the file says nothing")
        return value

    def _fits(self, file: str, value: Any, wanted: dict[str, Any]) -> bool:
        errors = sorted(
            Draft202012Validator(wanted).iter_errors(value), key=lambda error: list(map(str, error.path))
        )
        for error in errors:
            place = "".join(f"[{key}]" if isinstance(key, int) else f".{key}" for key in error.path).lstrip(
                "."
            )
            words = (
                "is empty"
                if error.validator == "pattern" and not str(error.instance).strip()
                else error.message
            )
            self._problem(file, f"{place}: {words}" if place else words)
        return not errors

    def _names(self, folder: str) -> list[str]:
        names = sorted(path.stem for path in (self.folder / folder).glob("*.yaml"))
        if not names:
            self._problem(f"{folder}/", "there is no .yaml file in this folder")
        for name in names:
            if not Draft202012Validator(pack_shapes.ID).is_valid(name):
                self._problem(f"{folder}/{name}.yaml", "the file name may only have letters, digits, - and _")
        return names

    def _folder(self, folder: str, wanted: dict[str, Any]) -> dict[str, Any]:
        found = {name: self._yaml(f"{folder}/{name}.yaml", wanted) for name in self._names(folder)}
        self._unique(f"{folder}/", "file name", found)
        return found

    def _criteria(self, checks: ModuleType | None) -> dict[str, Any]:
        found = {}
        for name in self._names("criteria"):
            file = f"criteria/{name}.yaml"
            value = self._parsed(file)
            if value is None:
                continue
            kind = value.get("grade_by") if isinstance(value, dict) else None
            if kind not in pack_shapes.CRITERION:
                kinds = ", ".join(pack_shapes.CRITERION)
                self._problem(file, f"grade_by: {kind!r} is not a way of grading. Use one of: {kinds}")
                continue
            if not self._fits(file, value, pack_shapes.CRITERION[kind]):
                continue
            self._check_criterion(file, value, checks)
            found[name] = value
        self._unique("criteria/", "file name", found)
        return found

    def _check_criterion(self, file: str, one: dict[str, Any], checks: ModuleType | None) -> None:
        kind, effect = one["grade_by"], one["effect"]
        if kind == "judge" and effect == "forbidden":
            self._problem(file, "effect: a judge criterion cannot be forbidden, use code or fact for that")
        if kind == "own" and not checks:
            self._problem(file, "grade_by: own needs a checks.py in the pack")
        if effect == "forbidden" and "layer" in one:
            self._problem(file, "layer: a forbidden criterion is always in the compliance layer, remove it")
        if effect != "forbidden" and "layer" not in one:
            self._problem(file, "layer: missing, use outcome, process or quality")
        if effect == "tracked" and "milestones" in one:
            self._problem(
                file, "milestones: a tracked criterion changes no result, so it proves no milestone"
            )
        if kind == "code":
            ((name, value),) = one["check"].items()
            if name not in pack_shapes.CHECK_VALUES:
                known = ", ".join(pack_shapes.CHECK_VALUES)
                self._problem(file, f"check: {name!r} is not a check. Use one of: {known}")
                return
            fits = self._fits(file, {"check": {name: value}}, _check_shape(name))
            if fits and name == "questions_between" and value[0] > value[1]:
                self._problem(file, f"check.{name}: from {value[0]} to {value[1]} is not a range")

    def _way(self, way: dict[str, Any]) -> Way:
        if "skill" not in way:
            return Way(way["id"], way["name"], fails_only_in=tuple(way.get("fails_only_in", ())))
        file = f"skills/{way['skill']}/SKILL.md"
        parts = self._text(file).split("---\n", 2)
        fields: dict[str, Any] = {}
        if len(parts) != 3 or parts[0].strip():
            self._problem(file, "the file has to start with a --- block that has written_by")
        else:
            fields = dict(line.split(": ", 1) for line in parts[1].splitlines() if ": " in line)
            if not fields.get("written_by", "").strip():
                self._problem(file, "written_by: missing, say who wrote this skill")
            if not parts[2].strip():
                self._problem(file, "the skill has no text")
        return Way(
            id=way["id"],
            name=way["name"],
            skill=way["skill"],
            fails_only_in=tuple(way.get("fails_only_in", ())),
            written_by=fields.get("written_by"),
            left_out=fields.get("left_out"),
            body=parts[-1].strip(),
        )

    def _checks(self) -> ModuleType | None:
        path = self.folder / "checks.py"
        if not path.exists():
            return None
        if ROOT not in self.folder.resolve().parents:
            self._problem("checks.py", "code of a pack outside this repository is never run")
            return None
        spec = importlib.util.spec_from_file_location(f"pack_checks_{sha256(str(path))[:8]}", path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module

    def _described(self, checks: ModuleType | None, case_id: str, case: dict[str, Any]) -> dict[str, Any]:
        if not checks:
            return case
        described = checks.describe(case["data"], case["prompt"]) | case
        file = f"cases/{case_id}.yaml"
        self._fits(file, {name: described.get(name) for name in pack_shapes.CASE_COMPUTED}, _computed_shape())
        return described

    def _unique(self, file: str, what: str, names: Iterable[str]) -> None:
        seen: dict[str, str] = {}
        for name in names:
            key = name.lower().replace("_", "-")
            if key in seen:
                self._problem(file, f"{what} {name!r} is used twice (also {seen[key]!r})")
            seen.setdefault(key, name)

    def _known(self, file: str, place: str, names: Iterable[str], known: Iterable[str], what: str) -> None:
        known = list(known)
        for name in names:
            if name not in known:
                self._problem(file, f"{place}: there is no {what} {name!r}. Known: {', '.join(known)}")

    def _cross_check(self, pack: Pack) -> None:
        endings = [one.id for one in pack.endings]
        milestones = [one.id for one in pack.milestones]
        tools = [tool["name"] for tool in pack.tools]
        self._unique("pack.yaml", "ways: id", [way.id for way in pack.ways])
        self._unique("milestones.yaml", "endings: id", endings)
        self._unique("milestones.yaml", "milestones: id", milestones)
        self._unique("complexity.yaml", "id", [one["id"] for one in pack.dimensions])
        self._unique("tools.yaml", "name", tools)

        if [way.id for way in pack.ways if way.skill is None] != [BASE]:
            self._problem("pack.yaml", f"ways: exactly one way has no skill, and its id is {BASE}")
        case_ids = [case.id for case in pack.cases]
        for i, way in enumerate(pack.ways):
            self._known("pack.yaml", f"ways[{i}].fails_only_in", way.fails_only_in, case_ids, "case")
        for one in pack.endings:
            self._known("milestones.yaml", f"ending {one.id}", one.milestones, milestones, "milestone")
        for one in pack.milestones:
            self._known("milestones.yaml", f"milestone {one.id}: calls", one.calls, tools, "tool")
        for tool in pack.tools:
            if ("gives" in tool) == ("denied" in tool):
                self._problem("tools.yaml", f"{tool['name']}: needs either gives or denied: true")
        for one in pack.criteria:
            file = f"criteria/{one.id}.yaml"
            self._known(file, "milestones", one.milestones, milestones, "milestone")
            self._known(file, "endings", one.endings or (), endings, "ending")
            if one.check and one.check[0] in ("tool_called", "tool_not_called"):
                self._known(file, f"check.{one.check[0]}", [one.check[1]], tools, "tool")
        self._cross_check_cases(pack, endings, milestones)
        if not self.problems:
            self._cross_check_milestones(pack)
            self._cross_check_gold(pack)

    def _cross_check_cases(self, pack: Pack, endings: list[str], milestones: list[str]) -> None:
        dimensions = [one["id"] for one in pack.dimensions]
        criteria = {one.id: one for one in pack.criteria}
        for case in pack.cases:
            file = f"cases/{case.id}.yaml"
            self._known(file, "ending", [case.ending], endings, "ending")
            self._known(file, "complexity", case.complexity, dimensions, "dimension")
            for name in dimensions:
                if name not in case.complexity:
                    self._problem(file, f"complexity: the level of {name!r} is missing")
            self._known(file, "criteria", case.criteria, criteria, "criterion")
            for name, changes in case.criteria.items():
                self._known(
                    file,
                    f"criteria.{name}.milestones",
                    changes.get("milestones", ()),
                    milestones,
                    "milestone",
                )
                if name in criteria and criteria[name].grade_by != "fact" and changes.keys() - {"milestones"}:
                    self._problem(file, f"criteria.{name}: only a fact criterion takes a statement or expect")
            for tool in pack.tools:
                key = tool.get("gives")
                if key and key != "all" and key not in case.data:
                    self._problem(file, f"data: {tool['name']} gives {key!r}, which is not in the data")
        for used_for, words in (("improvement", "to improve skills on"), ("conclusion", "to conclude from")):
            if not pack.cases_for(used_for):
                self._problem("cases/", f"no case {words}, so none has used_for: {used_for}")
        given = {name for case in pack.cases for name, one in case.criteria.items() if "statement" in one}
        for one in pack.criteria:
            if one.grade_by == "fact" and one.statement is None and one.id not in given:
                self._problem(f"criteria/{one.id}.yaml", "statement: missing, and no case gives one")

    def _cross_check_milestones(self, pack: Pack) -> None:
        for one in pack.milestones:
            if not any(one.id in ending.milestones for ending in pack.endings):
                self._problem("milestones.yaml", f"milestone {one.id}: no ending needs it")
        reported = set()
        for case in pack.cases:
            proven = {name for one in pack.criteria_of(case) for name in one.milestones}
            for name in pack.ending(case).milestones:
                if name not in proven and (name, case.ending) not in reported:
                    reported.add((name, case.ending))
                    self._problem(
                        "milestones.yaml",
                        f"milestone {name}: no criterion proves it at ending {case.ending!r}",
                    )

    def _cross_check_gold(self, pack: Pack) -> None:
        case_ids = [case.id for case in pack.cases]
        names = [one.id for one in pack.criteria]
        self._known("pack.yaml", "gold_must_match", pack.gold_must_match or (), names, "criterion")
        for one in pack.gold:
            file = f"gold/{one.id}.yaml"
            self._known(file, "case", [one.case_id], case_ids, "case")
            self._known(
                file, "calls", [name for name, _ in one.calls], [t["name"] for t in pack.tools], "tool"
            )
            if one.case_id not in case_ids:
                continue
            applied = [criterion.id for criterion in pack.criteria_of(pack.case(one.case_id))]
            self._known(file, "expect.criteria", one.criteria, applied, "criterion for this case")
            self._known(file, "quotes", one.quotes, applied, "criterion for this case")
            wanted = (
                applied if pack.gold_must_match is None else [n for n in applied if n in pack.gold_must_match]
            )
            if missing := [name for name in wanted if name not in one.criteria]:
                self._problem(file, f"expect.criteria: missing {', '.join(missing)}")


def _check_shape(name: str) -> dict[str, Any]:
    return pack_shapes.shape({"check": pack_shapes.shape({name: pack_shapes.CHECK_VALUES[name]})})


def _computed_shape() -> dict[str, Any]:
    return pack_shapes.shape(pack_shapes.CASE_COMPUTED)


def _tuples(one: dict[str, Any]) -> dict[str, Any]:
    return {name: tuple(value) if isinstance(value, list) else value for name, value in one.items()}


def _criterion(name: str, one: dict[str, Any]) -> Criterion:
    fields = _tuples(one)
    if "check" in fields:
        (fields["check"],) = one["check"].items()
    fields["effect"] = Effect(one["effect"])
    fields["layer"] = Layer(one.get("layer", Layer.COMPLIANCE))
    return Criterion(id=name, **fields)


def _case(case_id: str, case: dict[str, Any]) -> Case:
    known = {name for name in Case.__dataclass_fields__ if name not in ("id", "details")}
    details = {name: value for name, value in case.items() if name not in known}
    return Case(id=case_id, details=details, **{name: case[name] for name in case.keys() & known})


def _from_easy_to_hard(case: Case) -> tuple[int, int, str]:
    return LEVELS.index(case.level), GROUPS.index(case.group), case.id


def _gold(name: str, one: dict[str, Any]) -> Gold:
    calls = tuple(
        (call, {}) if isinstance(call, str) else (call["tool"], call.get("args", {}))
        for call in one.get("calls", ())
    )
    return Gold(
        id=name,
        case_id=one["case"],
        answer=one["answer"].strip(),
        calls=calls,
        verdict=one["expect"]["verdict"],
        criteria=one["expect"]["criteria"],
        quotes=one.get("quotes", {}),
        note=one.get("note"),
    )
