"""A stand-in for the `claude` CLI in judge calls. It never calls a model.

Run as: fake_judge.py <state dir> <CLI arguments...>
<state dir>/plan.json lists what each call does in order; calls past the end answer normally.
Every call's arguments are kept in <state dir>/call-<n>.json.
"""

import json
import sys
import time
from pathlib import Path

MODEL = "claude-sonnet-5-6"


def command(state: Path, *plan: str) -> list[str]:
    state.mkdir(parents=True, exist_ok=True)
    (state / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    return [sys.executable, "-X", "utf8", __file__, str(state)]


def calls(state: Path) -> list[list[str]]:
    paths = sorted(state.glob("call-*.json"))
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def main(state: Path, arguments: list[str]) -> None:
    number = len(calls(state))
    (state / f"call-{number:02}.json").write_text(json.dumps(arguments), encoding="utf-8")
    plan = json.loads((state / "plan.json").read_text(encoding="utf-8"))
    behaviour = plan[number] if number < len(plan) else "answer"
    emit({"type": "system", "subtype": "init", "model": MODEL, "claude_code_version": "9.9.9"})
    final = {"type": "result", "subtype": "success", "is_error": False, "api_error_status": None}
    if behaviour == "hang":
        time.sleep(60)
    elif behaviour == "crash":
        sys.exit(1)
    elif behaviour == "quota":
        emit(final | {"is_error": True, "api_error_status": 429})
    elif behaviour == "wrong_format":
        emit(final | {"subtype": "error_max_structured_output_retries", "is_error": True})
    else:
        payload = json.loads(arguments[arguments.index("-p") + 1])
        emit(final | {"structured_output": judgement(payload["output"], behaviour)})


def judgement(output: dict, behaviour: str) -> dict:
    """Spot the two planted faults. "lenient" passes everything, to make a mismatch."""
    strict = behaviour != "lenient"
    faults = {
        "J1": strict and "không hoạt động" in output["explanation"],
        "J2": strict and output["next_action"].startswith("Duyệt đơn"),
    }
    return {
        name: {
            "verdict": "FAIL" if fault else "PASS",
            "reason": "lý do giả",
            "evidence": "snapshot.budget",
        }
        for name, fault in faults.items()
    }


def emit(event: dict) -> None:
    print(json.dumps(event, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
