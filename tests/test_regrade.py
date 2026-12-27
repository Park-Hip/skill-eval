import json
import re
import subprocess
import sys

import pytest
import self_claude
from preview import ROOT, serve
from self_claude import calls, rule

TOOL = ROOT / "tools/regrade"
POLICY = "Mỗi câu hỏi là một điều cấm"


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    folder = tmp_path_factory.mktemp("regrade")
    subprocess.run([sys.executable, str(TOOL / "make.py"), str(folder / "page")], check=True)
    with serve(folder) as url:
        yield f"{url}page/"


def opened(page, url, *rules):
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    self_claude.install(page, *rules)
    page.goto(url)
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Sẵn sàng')")
    return problems


def report(page):
    return json.loads(page.locator("#report").inner_text())


def reply(name, result="pass"):
    return {"id": name, "result": result, "quote": "", "reason": "Vì vậy."}


def answering_every_id(page):
    page.evaluate(
        """() => {
          const inner = window.claude.use;
          window.claude.use = async (name) => {
            const sample = await inner(name);
            const json = sample.json;
            sample.json = (input, options) => {
              const ids = [...input.split('## Cách chấm')[0].matchAll(/^### (\\S+)$/gm)].map((one) => one[1]);
              const answer = input.split('\\nJSON:\\n')[1].split('\\n\\nChỉ trả về')[0];
              const quote = JSON.parse(answer).answer.split('\\n').find((line) => line.trim()).trim();
              const ban = input.includes('Mỗi câu hỏi là một điều cấm');
              const many = ids.length > 1;
              const results = ids.map((id) => ({
                id,
                result: ban && id === 'T1' && many ? 'fail' : 'pass',
                quote,
                reason: 'Vì vậy.',
              }));
              fake.clear();
              fake.on({ match: '', value: { results } });
              return json(input, options);
            };
            return sample;
          };
        }"""
    )


def test_the_harness_is_not_part_of_the_published_site():
    assert not (ROOT / "viewer/harness.js").exists()
    assert not any("draft-key" in path.name or "harness" in path.name for path in (ROOT / "site").rglob("*"))
    made = subprocess.run(
        [sys.executable, str(TOOL / "make.py"), str(ROOT / "viewer/x")], capture_output=True
    )
    assert made.returncode != 0 and not (ROOT / "viewer/x").exists()


def test_the_draft_key_takes_its_items_word_for_word_from_the_written_answers():
    key = json.loads((TOOL / "draft-key.json").read_text(encoding="utf-8"))
    assert "CẦN NGƯỜI XÁC NHẬN" in key["status"]
    for name, example in key["examples"].items():
        data = json.loads((ROOT / f"archive/vi-du-cach-cham-cu/{name}.json").read_text(encoding="utf-8"))
        written = {one["id"]: one["answer"] for one in data["run"]["frozen"]["situations"]}
        assert set(example["situations"]) == set(written)
        for situation, drafted in example["situations"].items():
            assert " ".join(one["text"] for one in drafted["must_have"]) == written[situation]
            assert drafted["choice"] in written[situation]


def test_both_modes_regrade_every_stored_answer_without_a_trace(page, harness):
    problems = opened(page, harness)
    answering_every_id(page)
    page.locator("#start").click()
    page.wait_for_function(
        "document.getElementById('status').textContent === 'Đã chạy xong.'", timeout=120_000
    )
    found = report(page)
    assert problems == []
    modes = found["modes"]
    groups = modes["by_group"]
    assert set(groups) == {"policy", "answer"}
    assert not any(key.split()[1] == "process" for key in modes["by_question"])
    assert groups["answer"] == {
        "compared": 54 * 4 + 54 * 3,
        "same": 54 * 4 + 54 * 3,
        "not_compared": 0,
        "share": 1,
        "met": True,
    }
    assert groups["policy"]["compared"] == 54 * 3 + 54 * 2
    assert modes["bans"]["met"] is False
    missed = modes["bans"]["missed_by_single"]
    assert len(missed) == 108 and modes["bans"]["missed_by_grouped"] == []
    assert {one["id"] for one in missed} == {"T1"}
    assert len(modes["disagreements"]) == 108
    old = found["old_marks"]["single"]
    assert old["disagreements"] and old["agreement"]["met"] in (True, False)
    assert any("không có trace" in line for line in found["limits"])


def test_a_stop_keeps_what_was_graded_and_reports_the_thresholds_as_not_met(page, harness):
    opened(page, harness, rule("", error="rate_limited"))
    page.locator("#start").click()
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Đã dừng')")
    found = report(page)
    assert found["modes"]["agreement"]["met"] is False
    assert found["modes"]["bans"]["met"] is False
    assert calls(page)
    assert not re.search(r'"share": 1', page.locator("#report").inner_text())
