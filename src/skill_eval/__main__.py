from __future__ import annotations

import argparse
import sys
from pathlib import Path

from skill_eval.gold import GOLD_ARTIFACT, run_gold
from skill_eval.pilot import PILOT_ARTIFACT, run_pilot


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="skill-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("pilot", help="one real run on C01 plus one judge call, outside the batch")
    gold = commands.add_parser("gold", help="check the grader on the hand-written answers G01-G06")
    gold.add_argument("--out", type=Path, default=GOLD_ARTIFACT, help="where to write the artifact")
    arguments = parser.parse_args()

    if arguments.command == "gold":
        passed = run_gold(arguments.out)
        print(f"G01-G04 {'correct' if passed else 'NOT correct'}. See {arguments.out}")
        return 0 if passed else 1
    passed = run_pilot()
    print(f"Pilot gate {'met' if passed else 'NOT met'}. See {PILOT_ARTIFACT}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
