from __future__ import annotations

import argparse
import sys

from skill_eval.pilot import PILOT_ARTIFACT, run_pilot


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="skill-eval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("pilot", help="one real run on C01 plus one judge call, outside the batch")
    parser.parse_args()

    passed = run_pilot()
    print(f"Pilot gate {'met' if passed else 'NOT met'}. See {PILOT_ARTIFACT}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
