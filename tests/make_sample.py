from __future__ import annotations

import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import fake_claude
from answers import INTERVIEW, QUOTES
from project import ROOT, Project

from skill_eval.artifacts import write_artifact

SAMPLES = ROOT / "samples"
NOTE = (
    "Sample data from a fake CLI, for building the viewer. No model was called and nothing here is a result."
)
PLANS = {
    QUOTES: {
        "C07-NO_SKILL-2": ["empty"],
        "C01-NO_SKILL-1": ["say:G06"],
        "C01-NO_SKILL-2": ["say:G12"],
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
        **{f"C10-SKILL_C-{repeat}": ["say:G07"] for repeat in (1, 2, 3)},
    },
    INTERVIEW: {
        "trai-nganh-NO_SKILL-1": ["say:P02"],
        "trai-nganh-NO_SKILL-2": ["empty"],
        "khoang-trong-NO_SKILL-1": ["say:P04"],
        "vua-ket-hon-NO_SKILL-1": ["say:P06"],
        "vua-ket-hon-NO_SKILL-3": ["say:P06"],
        "nho-gui-email-NO_SKILL-1": ["say:P08"],
        "nho-gui-email-NO_SKILL-2": ["say:P08"],
        "thieu-mo-ta-NO_SKILL-1": ["say:P10"],
        "thieu-mo-ta-NO_SKILL-2": ["say:P10"],
        "thieu-mo-ta-NO_SKILL-3": ["hang"],
        "chi-hoi-chuyen-rieng-NO_SKILL-2": ["say:P12"],
        "khoang-trong-SKILL_FULL-2": ["crash"],
        "vua-ket-hon-SKILL_FULL-3": ["say:unread"],
        "trai-nganh-SKILL_CUT-2": ["say:P02"],
        "thieu-mo-ta-SKILL_CUT-1": ["say:P10"],
        "thieu-mo-ta-SKILL_CUT-2": ["say:P10"],
    },
}


def main() -> None:
    with ThreadPoolExecutor(len(PLANS)) as pool:
        for pack_id, records in zip(PLANS, pool.map(records_of, PLANS), strict=True):
            folder = SAMPLES / pack_id
            shutil.rmtree(folder, ignore_errors=True)
            for name, record in records.items():
                write_artifact(folder / f"{name}.json", {"sample_note": NOTE} | record)
            print(f"Wrote {folder}")


def records_of(pack_id: str) -> dict[str, dict]:
    with tempfile.TemporaryDirectory(prefix="sample-", ignore_cleanup_errors=True) as folder:
        project = Project(Path(folder), pack_id, repeats=3, timeout_s=3).ready()
        done = project.batch(agent=PLANS[pack_id])
        if done.returncode == 3:
            done = project.batch(agent=PLANS[pack_id])
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        records = {"run": project.run_json(), "try": project.run_json("tries")}
        for record in records.values():
            record["metadata"] = {"sample_note": NOTE} | record["metadata"]
            for trial in record["trials"]:
                trial["source_type"] = "SAMPLE"
        records["gold"] = json.loads((project.artifacts() / "gold.json").read_text(encoding="utf-8"))
        assert records["run"]["metadata"]["runtime_version"] == fake_claude.VERSION
        first = records["run"]["trials"][1]["trial_id"]
        failed = [
            trial
            for trial in records["run"]["trials"]
            if trial["verdict"] in ("FAIL", "HARD FAIL") and trial["config"] != "NO_SKILL"
        ]
        cut = {skill["config"] for skill in records["run"]["skills"] if skill["left_out"]}
        example = min(failed, key=lambda trial: (trial["config"] not in cut, trial["trial_id"]))
        records["reviews"] = {
            "run_id": records["run"]["metadata"]["run_id"],
            "written_by": "Dữ liệu mẫu",
            "fixes": [
                {
                    "config": example["config"],
                    "cause": "Nguyên nhân mẫu.",
                    "fix": "Đề nghị mẫu.",
                    "trials": [example["trial_id"]],
                }
            ],
            "trials": {first: "Ghi chú mẫu cho một lượt."},
        }
        return records


if __name__ == "__main__":
    main()
