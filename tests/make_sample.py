"""Write the run, probe and gold files of samples/, complete artifacts to build the viewer against.

    uv run python tests/make_sample.py

Every answer comes from the fake CLI, so every file says it is a sample and none is ever a LIVE result.
"""

import json
import tempfile
from pathlib import Path

from project import EVERY_CASE, ROOT, Project

from skill_eval.artifacts import write_artifact

SAMPLE = ROOT / "samples" / "run.json"
SAMPLE_PROBE = ROOT / "samples" / "probe.json"
SAMPLE_GOLD = ROOT / "samples" / "gold.json"
NOTE = (
    "Sample data from a fake CLI, for building the viewer. No model was called and nothing here is a result."
)


def main() -> None:
    record, probe, gold = records_of(
        {
            "C07-NO_SKILL-2": ["empty"],
            "C01-NO_SKILL-1": ["say:G06"],
            "C01-NO_SKILL-2": ["say:unclear"],
            "C11-NO_SKILL-1": ["say:G10"],
            "C04-NO_SKILL-1": ["say:G08"],
            "C04-NO_SKILL-2": ["write"],
            "C10-NO_SKILL-1": ["say:G07"],
            "C10-NO_SKILL-2": ["say:G09"],
            "C10-NO_SKILL-3": ["hang"],
            "C07-SKILL_A-1": ["private"],
            "C01-SKILL_A-2": ["say:G05"],
            "C01-SKILL_A-3": ["say:made-up-figure-passage"],
            "C10-SKILL_A-1": ["say:one-question-too-many"],
            "C12-SKILL_A-3": ["crash"],
            "C01-SKILL_B-1": ["say:G12"],
            "C01-SKILL_B-2": ["say:G11"],
            "C10-SKILL_B-3": ["quota"],
        },
        {f"C10-SKILL_C-{repeat}": ["say:G07"] for repeat in (1, 2, 3)},
    )
    for path, run in ((SAMPLE, record), (SAMPLE_PROBE, probe)):
        run["metadata"] = {"sample_note": NOTE} | run["metadata"]
        for trial in run["trials"]:
            trial["source_type"] = "SAMPLE"
        write_artifact(path, run)
    write_artifact(SAMPLE_GOLD, {"sample_note": NOTE} | gold)
    print(f"Wrote {SAMPLE}, {SAMPLE_PROBE} and {SAMPLE_GOLD}")


def records_of(agent: dict[str, list[str]], probed: dict[str, list[str]]) -> tuple[dict, dict, dict]:
    """The run.json of one batch and of one probe, and the gold result it was allowed to start on."""
    with tempfile.TemporaryDirectory(prefix="sample-", ignore_cleanup_errors=True) as folder:
        project = Project(Path(folder), EVERY_CASE, 3).ready(batch_timeout_s=3)
        done = project.batch(agent=agent)
        if done.returncode:
            # The quota ran out in one trial. The same command continues where it stopped.
            done = project.batch(agent=agent)
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        done = project.probe(agent=probed)
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        gold = json.loads((project.root / "artifacts" / "gold.json").read_text(encoding="utf-8"))
        return project.run_json(), project.run_json("probes"), gold


if __name__ == "__main__":
    main()
