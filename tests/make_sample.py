"""Write samples/run.json, a complete run.json to build the viewer against.

    uv run python tests/make_sample.py

Every answer comes from the fake CLI, so the file is marked SAMPLE and is never a LIVE result.
"""

import tempfile
from pathlib import Path

from project import ROOT, Project

from skill_eval.artifacts import write_artifact

SAMPLE = ROOT / "samples" / "run.json"
NOTE = (
    "Sample data from a fake CLI, for building the viewer. No model was called and nothing here is a result."
)


def main() -> None:
    record = record_of(
        {
            "C07-NO_SKILL": ["wrong"],
            "C01-NO_SKILL": ["write"],
            "C10-NO_SKILL": ["hang"],
            "C10-SKILL": ["extra_field"],
            "C04-SKILL": ["crash"],
        }
    )
    record["metadata"] = {"sample_note": NOTE} | record["metadata"]
    for trial in record["trials"]:
        trial["source_type"] = "SAMPLE"
    write_artifact(SAMPLE, record)
    print(f"Wrote {SAMPLE}")


def record_of(agent: dict[str, list[str]]) -> dict:
    with tempfile.TemporaryDirectory(prefix="sample-", ignore_cleanup_errors=True) as folder:
        project = Project(Path(folder)).ready(batch_timeout_s=3)
        done = project.batch(agent=agent)
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        return project.run_json()


if __name__ == "__main__":
    main()
