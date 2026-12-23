from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_eval.batch import Refused, Stopped, Suite, batch_of, run_batch, try_of
from skill_eval.gold import gold_path, run_gold
from skill_eval.packs import ROOT, Pack, PackError, load_pack, not_approved, warnings
from skill_eval.publish import out_of_date, private_data_in, publish, read_folder
from skill_eval.readers import BY_LLM, reader_of
from skill_eval.trace import Trace

SUITES = {"batch": batch_of, "try": try_of}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    arguments = _parser().parse_args()
    if arguments.command == "scan":
        return _scan(arguments.folder)
    try:
        if arguments.command == "publish":
            return _publish(arguments.check)
        pack = load_pack(arguments.pack)
    except PackError as error:
        print(f"The pack cannot be used:\n{error}")
        return 2
    if arguments.command == "check":
        return _check(pack)
    if arguments.command == "prompt":
        return _prompt(pack, arguments.criterion, arguments.case)
    if arguments.command == "gold":
        return _gold(pack, arguments)
    return _run(SUITES[arguments.command](pack), arguments)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skill-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="look for mistakes in a pack, without calling a model")
    prompt = commands.add_parser("prompt", help="show what the model that grades a criterion is given")
    trying = commands.add_parser("try", help="run the cases kept for improving skills, apart from any result")
    gold = commands.add_parser("gold", help="check the grader on the answers whose result is known")
    batch = commands.add_parser("batch", help="run every trial, or continue an unfinished batch")
    for command in (check, prompt, trying, gold, batch):
        command.add_argument("pack", help="name of a folder in packs/")
    prompt.add_argument("criterion")
    prompt.add_argument("case")
    gold.add_argument("--out", type=Path, help="where to write the artifact")
    gold.add_argument("--evidence", type=Path, help="where raw streams go")
    for command in (trying, batch):
        command.add_argument("--new", action="store_true", help="leave an unfinished run and start another")
    for command in (trying, gold, batch):
        command.add_argument(
            "--claude",
            nargs=argparse.REMAINDER,
            default=["claude"],
            help="command that starts Claude Code; must be the last option",
        )
    publisher = commands.add_parser("publish", help="build the site folder from the batches to report")
    publisher.add_argument("--check", action="store_true", help="write nothing, only compare with site/")
    scan = commands.add_parser("scan", help="look for emails and home paths in every file of a folder")
    scan.add_argument("folder", type=Path)
    return parser


def _run(suite: Suite, arguments: argparse.Namespace) -> int:
    name = suite.command.capitalize()
    try:
        path = run_batch(suite, arguments.claude, arguments.new)
    except Refused as refusal:
        print(f"{name} not started:\n{refusal}")
        return 2
    except Stopped as stop:
        print(f"{name} stopped: {stop}")
        return 3
    except KeyboardInterrupt:
        print(f"{name} stopped with Ctrl+C before it started. Run the same command again: {suite.again}")
        return 3
    print(f"{name} done. See {path.relative_to(ROOT).as_posix()}")
    return 0


def _gold(pack: Pack, arguments: argparse.Namespace) -> int:
    out = arguments.out or gold_path(pack)
    outcome = run_gold(pack, arguments.claude, out, arguments.evidence)
    if outcome.interrupted:
        print(
            f"Gold stopped, out of quota or logged out ({outcome.interrupted}). "
            f"Rename {out} and run gold again later."
        )
        return 3
    gate = f"NOT met by {', '.join(outcome.wrong)}" if outcome.wrong else "met"
    print(f"Gold gate {gate}. See {out}")
    return 1 if outcome.wrong else 0


def _check(pack: Pack) -> int:
    print(
        f"{pack.id}: {len(pack.cases_for('conclusion'))} concluding cases, "
        f"{len(pack.cases_for('improvement'))} improving cases, {len(pack.criteria)} criteria, "
        f"{len(pack.milestones)} milestones, {len(pack.gold)} gold answers, {len(pack.ways)} ways to run."
    )
    for text in warnings(pack):
        print(f"Warning: {text}")
    for text in not_approved(pack):
        print(f"Before a batch: {text}")
    return 0


def _prompt(pack: Pack, criterion_id: str, case_id: str) -> int:
    if case_id not in [case.id for case in pack.cases]:
        print(f"There is no case {case_id}. Cases: {', '.join(case.id for case in pack.cases)}")
        return 2
    case = pack.case(case_id)
    names = [one.id for one in pack.criteria_of(case) if one.grade_by in BY_LLM]
    if criterion_id not in names:
        print(
            f"No model grades {criterion_id} for {case_id}. Graded by a model: {', '.join(names) or 'none'}"
        )
        return 2
    reader = reader_of(pack, case, criterion_id, "<câu trả lời của agent>", Trace((), ()))
    print(f"{reader.system_prompt}\n\n---\n\n{reader.prompt}")
    return 0


def _publish(check: bool) -> int:
    try:
        if not check:
            shown = "\n".join(publish())
            print(f"Written to site/:\n{shown}\nCommit that folder and push to deploy it.")
        elif stale := out_of_date():
            print(f"site/ is not what `publish` writes now ({', '.join(stale)}). Run `skill-eval publish`.")
            return 1
        else:
            print("site/ is up to date.")
    except Refused as refusal:
        print(f"Nothing was published:\n{refusal}")
        return 2
    return 0


def _scan(folder: Path) -> int:
    files = read_folder(folder)
    if not files:
        print(f"Nothing scanned: no files in {folder}.")
        return 2
    if found := private_data_in(files):
        print("\n".join(["Private data found:", *found]))
        return 1
    print(f"No private data in {len(files)} files of {folder}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
