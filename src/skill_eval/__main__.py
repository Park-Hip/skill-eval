from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_eval import inputs
from skill_eval.batch import Refused, Stopped, run_batch
from skill_eval.gold import GOLD_ARTIFACT, GOLD_EVIDENCE, run_gold
from skill_eval.pilot import PILOT_ARTIFACT, run_pilot
from skill_eval.publish import out_of_date, private_data_in, publish, read_folder


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="skill-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    pilot = commands.add_parser("pilot", help="one real run on C01 plus one judge call, outside the batch")
    gold = commands.add_parser("gold", help="check the grader on the hand-written answers G01-G06")
    gold.add_argument("--out", type=Path, default=GOLD_ARTIFACT, help="where to write the artifact")
    gold.add_argument("--evidence", type=Path, default=GOLD_EVIDENCE, help="where raw judge streams go")
    batch = commands.add_parser("batch", help="run the eight trials, or continue an unfinished batch")
    batch.add_argument("--new", action="store_true", help="leave an unfinished batch and start another")
    publisher = commands.add_parser("publish", help="build the site folder from the batch to report")
    publisher.add_argument("--check", action="store_true", help="write nothing, only compare with site/")
    scan = commands.add_parser("scan", help="look for emails and home paths in every file of a folder")
    scan.add_argument("folder", type=Path)
    for command in (pilot, gold, batch):
        command.add_argument(
            "--claude",
            nargs=argparse.REMAINDER,
            default=["claude"],
            help="command that starts Claude Code; must be the last option",
        )
    arguments = parser.parse_args()

    if arguments.command == "scan":
        return _scan(arguments.folder)
    if arguments.command == "publish":
        return _publish(arguments.check)
    if arguments.command == "batch":
        try:
            path = run_batch(arguments.claude, arguments.new)
        except Refused as refusal:
            print(f"Batch not started:\n{refusal}")
            return 2
        except Stopped as stop:
            print(f"Batch stopped: {stop}")
            return 3
        except KeyboardInterrupt:
            # Before the batch had anything to save: the checks had not passed yet.
            print("Batch stopped with Ctrl+C before it started. Run the same command again: skill-eval batch")
            return 3
        print(f"Batch done. See {path.relative_to(inputs.ROOT).as_posix()}")
        return 0
    if arguments.command == "gold":
        outcome = run_gold(arguments.out, arguments.evidence, arguments.claude)
        print(f"G01-G04 {'correct' if outcome.code_correct else 'NOT correct'}. See {arguments.out}")
        if outcome.interrupted:
            print(
                f"Judge stopped, out of quota or logged out ({outcome.interrupted}). "
                "Rename the result and run gold again later."
            )
        if not outcome.code_correct:
            return 1
        return 3 if outcome.interrupted else 0
    passed = run_pilot(arguments.claude)
    print(f"Pilot gate {'met' if passed else 'NOT met'}. See {PILOT_ARTIFACT}")
    return 0 if passed else 1


def _publish(check: bool) -> int:
    try:
        if not check:
            run_id = publish()
            print(f"Batch {run_id} written to site/. Commit that folder and push to deploy it.")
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
