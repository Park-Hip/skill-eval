"""Write samples/run.json and samples/gold.json, complete artifacts to build the viewer against.

    uv run python tests/make_sample.py

Every answer comes from the fake CLI, so both files say they are samples and neither is ever a LIVE result.
"""

import json
import tempfile
from pathlib import Path

from project import ROOT, Project

from skill_eval.artifacts import write_artifact

SAMPLE = ROOT / "samples" / "run.json"
SAMPLE_GOLD = ROOT / "samples" / "gold.json"
NOTE = (
    "Sample data from a fake CLI, for building the viewer. No model was called and nothing here is a result."
)


def main() -> None:
    record, gold = records_of(
        {
            "C07-NO_SKILL": ["rejected"],
            "C01-NO_SKILL": ["careless"],
            "C10-NO_SKILL": ["hang"],
            "C10-SKILL": ["noisy"],
            "C07-SKILL": ["private"],
            "C04-SKILL": ["crash"],
            "C04-NO_SKILL": ["quota"],
        }
    )
    record["metadata"] = {"sample_note": NOTE} | record["metadata"]
    for trial in record["trials"]:
        trial["source_type"] = "SAMPLE"
    write_artifact(SAMPLE, record)
    write_artifact(SAMPLE_GOLD, {"sample_note": NOTE} | gold)
    print(f"Wrote {SAMPLE} and {SAMPLE_GOLD}")


def records_of(agent: dict[str, list[str]]) -> tuple[dict, dict]:
    """The run.json of one batch, and the gold result it was allowed to start on."""
    with tempfile.TemporaryDirectory(prefix="sample-", ignore_cleanup_errors=True) as folder:
        project = Project(Path(folder)).ready(batch_timeout_s=3)
        done = project.batch(agent=agent)
        if done.returncode:
            # The quota ran out in the last trial. The same command continues where it stopped.
            done = project.batch(agent=agent)
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        gold = json.loads((project.root / "artifacts" / "gold.json").read_text(encoding="utf-8"))
        return project.run_json(), gold


if __name__ == "__main__":
    main()
