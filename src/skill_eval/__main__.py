from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_eval import inputs
from skill_eval.batch import Refused, Stopped, run_batch
from skill_eval.gold import GOLD_ARTIFACT, GOLD_EVIDENCE, run_gold
from skill_eval.pilot import PILOT_ARTIFACT, run_pilot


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
    for command in (pilot, gold, batch):
        command.add_argument(
            "--claude",
            nargs=argparse.REMAINDER,
            default=["claude"],
            help="command that starts Claude Code; must be the last option",
        )
    arguments = parser.parse_args()

    if arguments.command == "batch":
        try:
            path = run_batch(arguments.claude, arguments.new)
        except Refused as refusal:
            print(f"Batch not started:\n{refusal}")
            return 2
        except Stopped as stop:
            print(f"Batch stopped: {stop}")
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


if __name__ == "__main__":
    sys.exit(main())
