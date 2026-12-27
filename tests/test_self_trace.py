import json

import pytest
import self_claude
import self_project
from self_claude import calls, rule
from test_self_run import ANSWER, GRADES, TEXT, answers, done, go_on, of_kind, opened, start, stored

ROLE = "Bạn là trợ lý. Hãy làm việc người dùng nhờ dưới đây."
TOOLS_SAID = (
    "Bạn có công cụ để mở tệp dữ liệu (open_file), cộng số (add_up) và ghi một ghi chú ngắn (note). "
    "Khi cần cộng các số, hãy dùng add_up. Khi giữ lại hoặc loại một mục, hãy ghi một note kèm lý do. "
    "Người dùng chỉ đọc câu trả lời, không thấy các ghi chú."
)
OFFER = (
    "Bạn có một skill dùng được, mới biết tên và mô tả của nó.\n"
    "Muốn đọc nội dung thì gọi công cụ open_skill.\n"
    "Bạn tự quyết định có mở hay không.\n\n"
    "Tên skill: xin-nghi\n"
    "Mô tả: Soạn đơn xin nghỉ và hỏi lại khi thiếu thông tin."
)
FILES = [
    {"path": "phep.txt", "text": "Còn 9 ngày phép."},
    {"path": "lich/thang-1.txt", "text": "Chị Mai trực cả tuần."},
]
PROMPT = self_project.SITUATIONS[0][4]
SHARED = ["open_file", "add_up", "note"]
SKILL_ONLY = ["open_skill", "read_skill_file"]
PARTS_SAID = (
    "Nội dung dài được chia thành nhiều phần: khi kết quả có parts, gọi lại với part từ 2 đến parts "
    "để đọc đủ, có thể gọi nhiều phần cùng lúc."
)

SETUP = """const load = (name) => import(new URL(`tu-cham/${name}.js`, document.baseURI));
  const data = await load("project");
  const agent = await load("agent");
  const project = data.upgraded(given.project);
  project.makes_files = given.makes;
  const situation = { ...project.situations[0], files: given.files };
  const ask = (way) => agent.answerTrial(project, situation, way);
  const until = async (test) => { while (!test()) await new Promise((next) => setTimeout(next, 5)); };"""


def run_js(page, body, *, makes=False, files=FILES, given=None):
    return page.evaluate(
        f"async (given) => {{ {SETUP}\n{body} }}",
        {
            "project": self_project.situations_approved(),
            "makes": makes,
            "files": files,
            **(given or {}),
        },
    )


def page_with(mentor, page, *rules):
    self_claude.install(page, *rules)
    return mentor()


def steps(trace):
    return [(one["n"], one["tool"], one["input"], one["output"]) for one in trace]


def test_the_two_ways_get_the_same_request_except_for_the_skill(mentor, page):
    page_with(mentor, page, answers())
    for makes in (False, True):
        page.evaluate("fake.clear()")
        page.evaluate("(one) => fake.on(one)", answers())
        run_js(page, 'await ask("none"); await ask("a");', makes=makes)
        without, with_skill = calls(page)
        writing = ["write_file"] if makes else []
        assert without["options"]["tools"] == SHARED + writing
        assert with_skill["options"]["tools"] == SHARED + writing + SKILL_ONLY
        assert with_skill["offered"][: len(without["offered"])] == without["offered"]
        assert with_skill["options"] | {"tools": None} == without["options"] | {"tools": None}
        assert without["input"] == [
            {"role": "user", "content": f"{ROLE}\n\n{TOOLS_SAID}"},
            {
                "role": "user",
                "content": f"{PROMPT}\n\nTệp dữ liệu đi kèm:\n- phep.txt\n- lich/thang-1.txt",
            },
        ]
        assert with_skill["input"] == [
            {"role": "user", "content": f"{ROLE}\n\n{TOOLS_SAID}\n\n{OFFER}"},
            without["input"][1],
        ]


def test_nothing_about_the_data_or_the_ruler_is_sent_before_a_file_is_opened(mentor, page):
    page_with(mentor, page, answers())
    run_js(page, 'await ask("none"); await ask("a");')
    project = self_project.situations_approved()
    hidden = [one["text"] for one in FILES] + [project["skills"][0]["body"]]
    hidden += [one["name"] for one in project["milestones"]] + [one["name"] for one in project["criteria"]]
    hidden += [project["situations"][0]["answer"], "milestone", "needs", "chấm", "đáp án", "tiêu chí"]
    for call in calls(page):
        sent = json.dumps([call["input"], call["offered"]], ensure_ascii=False)
        assert not [text for text in hidden if text in sent]


def test_a_situation_without_files_names_none_and_keeps_the_tools(mentor, page):
    used = [["open_file", {"path": "phep.txt"}]]
    page_with(mentor, page, answers(tool_calls=used))
    found = run_js(page, 'return await ask("none");', files=[])
    [call] = calls(page)
    assert call["input"][1]["content"] == PROMPT
    assert call["options"]["tools"] == SHARED
    assert found["trace"][0]["output"] == {"error": "Không có tệp này.", "files": []}


def test_every_call_is_kept_in_order_with_what_went_in_and_came_out(mentor, page):
    sum_of = {
        "label": "Phép đã dùng",
        "items": [
            {"name": "tuần một", "value": 0.1, "source": "phep.txt"},
            {"name": "tuần hai", "value": 0.2},
        ],
    }
    noted = {"item": "Đơn một", "status": "giữ", "reason": "Đủ ngày phép."}
    unreadable = {"path": {"toString": 1, "valueOf": 1}, "content": "x"}
    used = [
        ["open_file", {"path": "phep.txt"}],
        ["open_file", {"path": "khong-co.txt"}],
        ["open_file", None],
        ["add_up", sum_of],
        ["add_up", {"label": "Sai", "items": [{"name": "a", "value": "3"}]}],
        ["note", noted],
        ["note", {"item": "Đơn một"}],
        ["write_file", {"path": "don.md", "content": "Đơn"}],
        ["write_file", unreadable],
        ["open_skill", {}],
        ["read_skill_file", {"path": "mau-don.md"}],
        ["read_skill_file", {"path": "khong-co.md"}],
    ]
    page_with(mentor, page, answers(tool_calls=used))
    found = run_js(page, 'return await ask("a");', makes=True)
    trace = found["trace"]
    assert [one["n"] for one in trace] == list(range(1, 13))
    assert [(one["tool"], one["input"]) for one in trace] == [(name, given) for name, given in used]
    assert all(set(one) == {"n", "tool", "input", "output", "ms"} for one in trace)
    assert all(isinstance(one["ms"], int) and one["ms"] >= 0 for one in trace)
    missing = {"error": "Không có tệp này.", "files": ["phep.txt", "lich/thang-1.txt"]}
    skill = self_project.SKILL
    outputs = [one["output"] for one in trace]
    assert outputs[:4] == [{"content": "Còn 9 ngày phép."}, missing, missing, {"total": 0.3}]
    assert outputs[4] == {"error": "Mục thứ 1 phải có name là chữ, value là số và source (nếu ghi) là chữ."}
    assert outputs[5:8] == [
        {"saved": True},
        {"error": "Ghi chú phải có đủ item, status và reason."},
        {"saved": "don.md"},
    ]
    assert list(outputs[8]) == ["error"] and outputs[8]["error"]
    assert outputs[9:] == [
        {"content": skill["body"], "files": ["mau-don.md"]},
        {"content": skill["files"][0]["text"]},
        {"error": "Không có tệp này.", "files": ["mau-don.md"]},
    ]
    assert found["opened"] is True
    assert found["files"] == [{"path": "don.md", "text": "Đơn"}]


def test_add_up_takes_only_finite_numbers_and_never_turns_text_into_one(mentor, page):
    page_with(mentor, page, answers(wait=200))
    found = run_js(
        page,
        """const asking = ask("none");
           await until(() => fake.kits.length);
           const add = fake.kits[0].add_up;
           const one = (value, more) => ({ label: "Tổng", items: [{ name: "a", value, ...more }] });
           const inputs = [one(NaN), one(Infinity), one("12"), one(null), one(1, { source: 3 }),
             one(1, { name: " " }),
             { label: "Tổng", items: [] }, { label: "Tổng" }, { items: [{ name: "a", value: 1 }] }, undefined,
             { label: "Tổng", items: [{ name: "a", value: 1e308 }, { name: "b", value: 1e308 }] },
             { label: "Tổng", items: [{ name: "a", value: 1000000.1 }, { name: "b", value: -1000000 }] },
             { label: "Tổng", items: [{ name: "a", value: 1e-7 }, { name: "b", value: 2e-7 }] },
             { label: "Tổng", items: [{ name: "a", value: 12000000 }, { name: "b", value: 12000000 }] }];
           inputs.forEach(add);
           const result = await asking;
           const first = (entry) => (entry.input === null ? null : String(entry.input.items?.[0]?.value));
           return result.trace.map((entry) => ({ kept: first(entry), error: Boolean(entry.output.error),
             total: entry.output.total ?? null }));""",
    )
    assert [one["kept"] for one in found[:5]] == ["NaN", "Infinity", "12", "null", "1"]
    assert found[9]["kept"] is None
    assert [one["error"] for one in found] == [True] * 10 + [False] * 4
    assert found[10]["total"] == "2" + "0" * 308
    assert [one["total"] for one in found[11:]] == [0.1, 3e-7, 24000000]


def test_add_up_is_exact_and_gives_the_digits_when_a_number_cannot_hold_them(mentor, page):
    page_with(mentor, page, answers(wait=200))
    sums = [
        [0.1, 0.2],
        [10000000000000.01, 0.01],
        [90000000000000.02, 0.01],
        [1e16, 1, -1e16],
        [1e16, 1],
        [9007199254740991, 2],
        [1e21, 1e21],
        [-2.5, 1.25],
        [-0.5, 0.5],
        [5e-324, 0],
    ]
    found = run_js(
        page,
        """const asking = ask("none");
           await until(() => fake.kits.length);
           for (const values of given.sums)
             fake.kits[0].add_up({ label: "T", items: values.map((value) => ({ name: "a", value })) });
           const seen = (one) => [one.input.items.map((item) => item.value), one.output.total];
           return (await asking).trace.map(seen);""",
        given={"sums": sums},
    )
    assert [kept for kept, _ in found] == sums
    assert [total for _, total in found] == [
        0.3,
        10000000000000.02,
        90000000000000.03,
        1,
        "10000000000000001",
        "9007199254740993",
        2e21,
        -1.25,
        0,
        5e-324,
    ]


def test_an_input_that_cannot_be_copied_still_leaves_an_entry(mentor, page):
    page_with(mentor, page, answers(wait=200))
    trace = run_js(
        page,
        """const asking = ask("none");
           await until(() => fake.kits.length);
           try {
             fake.kits[0].open_file({ path: () => 1 });
           } catch {}
           fake.kits[0].open_file({ path: "phep.txt" });
           return (await asking).trace;""",
    )
    assert [(one["n"], one["input"]) for one in trace] == [(1, None), (2, {"path": "phep.txt"})]
    assert trace[0]["output"]["error"]


def bytes_of(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())


READ_ALL = """const asking = ask(given.way);
   await until(() => fake.kits.length);
   const tool = fake.kits[0][given.tool];
   const first = tool(given.input);
   const rest = Array.from({ length: (first.parts ?? 1) - 1 }, (_, index) => index + 2);
   await Promise.all(rest.map(async (part) => tool({ ...given.input, part })));
   return (await asking).trace;"""


def read_all(page, tool, given_input, *, way="none", files=FILES, project=None):
    page.evaluate("fake.clear()")
    page.evaluate("(one) => fake.on(one)", answers(wait=1500))
    given = {"way": way, "tool": tool, "input": given_input}
    if project:
        given["project"] = project
    return run_js(page, READ_ALL, files=files, given=given)


def assert_whole(trace, content, paths=None):
    outputs = [one["output"] for one in sorted(trace, key=lambda one: one["output"]["part"])]
    assert [one["part"] for one in outputs] == list(range(1, len(outputs) + 1))
    assert {one["parts"] for one in outputs} == {len(outputs)} and len(outputs) > 1
    assert all(bytes_of(one) <= 30_000 for one in outputs)
    assert "".join(one["content"] for one in outputs) == content
    if paths is not None:
        assert [path for one in outputs for path in one["files"]] == paths


@pytest.mark.parametrize(
    "text",
    [
        "ề" * 29_999,
        "a" + "😀" * 29_999,
        '\x01"\\\n' * 7_500,
    ],
    ids=["vietnamese", "surrogate-pairs", "escapes"],
)
def test_the_longest_data_a_situation_may_carry_is_read_whole_in_parts(mentor, page, text):
    page_with(mentor, page)
    files = [{"path": "du-lieu.txt", "text": text}]
    trace = read_all(page, "open_file", {"path": "du-lieu.txt"}, files=files)
    assert_whole(trace, text)


def test_a_result_that_fits_is_not_split_and_one_byte_more_is(mentor, page):
    page_with(mentor, page)
    frame = bytes_of({"content": ""})
    fits = "a" * (30_000 - frame)
    trace = read_all(page, "open_file", {"path": "f"}, files=[{"path": "f", "text": fits}])
    assert [one["output"] for one in trace] == [{"content": fits}]
    trace = read_all(page, "open_file", {"path": "f"}, files=[{"path": "f", "text": fits + "a"}])
    assert_whole(trace, fits + "a")


def test_a_part_that_does_not_exist_is_an_error_that_is_kept(mentor, page):
    wrong = [0, 3, -1, 1.5, "2", None]
    used = [["open_file", {"path": "f", "part": part}] for part in wrong]
    used += [["open_file", {"path": "phep.txt", "part": 1}], ["open_skill", {"part": 2}]]
    page_with(mentor, page, answers(tool_calls=used))
    files = [{"path": "f", "text": "ề" * 15_000}, FILES[0]]
    found = run_js(page, 'return await ask("a");', files=files)
    outputs = [one["output"] for one in found["trace"]]
    assert outputs[:6] == [{"error": "Không có phần này. part phải là số nguyên từ 1 đến 2.", "parts": 2}] * 6
    assert outputs[6] == {"content": FILES[0]["text"]}
    assert outputs[7] == {"error": "Không có phần này. part phải là số nguyên từ 1 đến 1.", "parts": 1}
    assert found["opened"] is False


def test_a_skill_of_the_largest_size_is_read_whole_in_parts(mentor, page):
    page_with(mentor, page)
    project = self_project.situations_approved()
    skill = project["skills"][0]
    body = "Quy định nghỉ phép. " * 3_000
    paths = [f"tham-khao/{'mục-' * 20}{number}.md" for number in range(400)]
    skill["body"] = body
    skill["files"] = [
        {"path": path, "text": "ữ" * 20_000 if not index else "x"} for index, path in enumerate(paths)
    ]
    trace = read_all(page, "open_skill", {}, way="a", project=project)
    assert_whole(trace, body, paths)
    trace = read_all(page, "read_skill_file", {"path": paths[0]}, way="a", project=project)
    assert_whole(trace, "ữ" * 20_000)
    trace = read_all(page, "read_skill_file", {"path": "khong-co"}, way="a", project=project)
    assert [one["output"] for one in trace] == [{"error": "Không có tệp này."}]


def test_the_tools_say_how_to_read_parts_and_say_it_the_same_to_both_ways(mentor, page):
    page_with(mentor, page, answers())
    run_js(page, 'await ask("none"); await ask("a");')
    without, with_skill = calls(page)
    described = {one["name"]: one for one in with_skill["offered"]}
    part = {
        "type": "integer",
        "description": "Số thứ tự phần cần đọc, bắt đầu từ 1. Bỏ trống thì đọc phần 1.",
    }
    assert (
        without["offered"][0]
        == described["open_file"]
        == {
            "name": "open_file",
            "description": f"Mở một tệp dữ liệu đi kèm công việc và đọc nội dung của tệp. {PARTS_SAID}",
            "inputSchema": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "part": part},
                "required": ["path"],
                "additionalProperties": False,
            },
        }
    )
    assert described["open_skill"]["description"] == f"Đọc nội dung của skill xin-nghi. {PARTS_SAID}"
    assert described["open_skill"]["inputSchema"]["properties"] == {"part": part}
    assert described["read_skill_file"]["inputSchema"] == described["open_file"]["inputSchema"]


def test_later_changes_to_what_went_in_or_came_out_do_not_change_the_trace(mentor, page):
    page_with(mentor, page, answers(wait=200))
    trace = run_js(
        page,
        """const asking = ask("none");
           await until(() => fake.kits.length);
           const sent = { label: "Tổng", items: [{ name: "a", value: 2 }] };
           const sum = fake.kits[0].add_up(sent);
           const missing = fake.kits[0].open_file({ path: "x" });
           sent.items[0].value = 100;
           sent.items.push({ name: "b", value: 1 });
           sum.total = 100;
           missing.files.length = 0;
           return (await asking).trace;""",
    )
    assert trace[0]["input"] == {"label": "Tổng", "items": [{"name": "a", "value": 2}]}
    assert trace[0]["output"] == {"total": 2}
    assert trace[1]["output"]["files"] == ["phep.txt", "lich/thang-1.txt"]


def test_calls_made_at_the_same_time_each_get_their_own_number(mentor, page):
    page_with(mentor, page, answers(wait=200))
    trace = run_js(
        page,
        """const asking = ask("none");
           await until(() => fake.kits.length);
           await Promise.all(given.files.map(async (file) => fake.kits[0].open_file({ path: file.path })));
           return (await asking).trace;""",
    )
    assert [(one["n"], one["input"]["path"]) for one in trace] == [(1, "phep.txt"), (2, "lich/thang-1.txt")]


def test_a_failed_attempt_and_its_late_calls_stay_out_of_the_next_trace(mentor, page):
    failed = rule(
        ANSWER,
        error="upstream_error",
        times=1,
        tool_calls=[["open_file", {"path": "phep.txt"}], ["open_skill", {}]],
    )
    good = answers(wait=150, tool_calls=[["open_file", {"path": "lich/thang-1.txt"}]])
    page_with(mentor, page, failed, good)
    during, after, later = run_js(
        page,
        """const asking = ask("a");
           await until(() => fake.kits.length === 2);
           fake.kits[0].add_up({ label: "Muộn", items: [{ name: "a", value: 1 }] });
           const result = await asking;
           const seen = structuredClone(result);
           fake.kits[0].open_file({ path: "phep.txt" });
           fake.kits[1].open_file({ path: "phep.txt" });
           return [seen, result, fake.kits.length];""",
    )
    assert later == 2
    assert during == after
    assert during["calls"] == 2 and during["opened"] is False
    assert [(one["n"], one["tool"], one["input"]) for one in during["trace"]] == [
        (1, "open_file", {"path": "lich/thang-1.txt"})
    ]


def test_no_call_gives_an_empty_trace_and_an_empty_answer_keeps_its_own(mentor, page):
    empty = rule(ANSWER, error="empty_completion", times=1, tool_calls=[["open_file", {"path": "phep.txt"}]])
    page_with(mentor, page, empty, answers())
    cut, quiet = run_js(page, 'return [await ask("none"), await ask("none")];')
    assert cut["answer"] == ""
    assert [one["tool"] for one in cut["trace"]] == ["open_file"]
    assert quiet["answer"] == TEXT and quiet["trace"] == []


def test_a_trace_survives_storage_and_a_reload(mentor, page):
    used = [["open_file", None], ["add_up", {"label": "T", "items": [{"name": "a", "value": 1}]}]]
    page_with(mentor, page, answers(tool_calls=used))
    saved = run_js(
        page,
        """const store = await load("store");
           const result = await ask("none");
           const trial = { id: "S1/none/1", run: "thu", state: "answered", ...result };
           await store.writeTrial(trial);
           await store.writeTrial({ id: "S2/none/1", run: "thu", state: "waiting" });
           return trial;""",
    )
    page.reload()
    page.wait_for_selector("h1")
    found = page.evaluate(
        """async () => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          return store.readTrials('thu');
        }"""
    )
    assert found[0] == saved
    assert steps(found[0]["trace"])[0][:3] == (1, "open_file", None)
    assert "trace" not in found[1]


V3_OFFERED = [
    {
        "name": "write_file",
        "description": (
            "Tạo một tệp chữ để giao cho người dùng. Ghi lại cùng đường dẫn thì bản sau thay bản trước."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"],
            "additionalProperties": False,
        },
    }
]
V3_SKILL_OFFERED = [
    {
        "name": "open_skill",
        "description": "Đọc nội dung của skill xin-nghi.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "read_skill_file",
        "description": "Đọc một tệp đi kèm skill xin-nghi.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
            "additionalProperties": False,
        },
    },
]


def test_an_old_scoring_request_is_unchanged_and_records_no_trace(mentor, page):
    page_with(mentor, page, answers())
    found = page.evaluate(
        """async (project) => {
          const agent = await import(new URL('tu-cham/agent.js', document.baseURI));
          project.makes_files = true;
          const results = [];
          for (const way of ['none', 'a'])
            results.push(await agent.answerTrial(project, project.situations[0], way));
          return results;
        }""",
        self_project.situations_approved(),
    )
    without, with_skill = calls(page)
    asked = {"role": "user", "content": f"{PROMPT}\n\nDữ liệu đi kèm:\nCòn 9 ngày phép."}
    assert without["input"] == [{"role": "user", "content": ROLE}, asked]
    assert with_skill["input"] == [{"role": "user", "content": f"{ROLE}\n\n{OFFER}"}, asked]
    assert without["offered"] == V3_OFFERED
    assert with_skill["offered"] == V3_SKILL_OFFERED + V3_OFFERED
    assert not any("trace" in one for one in found)


def test_an_old_run_resumed_half_way_stays_in_the_old_condition(mentor, page):
    opened(mentor, page, answers(times=5), rule(ANSWER, error="rate_limited"), *GRADES)
    start(page)
    page.locator(".run-flag").wait_for()
    page.reload()
    page.evaluate("fake.clear()")
    page.evaluate("(rules) => fake.on(...rules)", [answers(), *GRADES])
    go_on(page)
    done(page)
    made = of_kind(page, "text")
    assert len(made) == 31
    assert all("Dữ liệu đi kèm:\n" in one["input"][1]["content"] for one in made)
    assert not any("open_file" in json.dumps([one["input"], one["offered"]]) for one in made)
    assert not any("trace" in trial for trial in stored(page)[0]["trials"])


def test_a_trial_redone_from_scratch_loses_its_trace_and_the_others_keep_theirs(mentor, page):
    broken = rule([ANSWER, "đám cưới", "Tên skill:"], error="upstream_error", times=2)
    opened(mentor, page, broken, answers(), *GRADES)
    start(page)
    done(page)
    kept = [{"n": 1, "tool": "open_file", "input": {"path": "a"}, "output": {"content": "b"}, "ms": 0}]
    page.evaluate(
        """async (trace) => {
          const store = await import(new URL('tu-cham/store.js', document.baseURI));
          const [run] = await store.listRuns('bai-cham-mau');
          const trials = await store.readTrials(run.id);
          for (const id of ['S1/a/1', 'S1/a/2'])
            await store.writeTrial({ ...trials.find((one) => one.id === id), trace });
        }""",
        kept,
    )
    page.get_by_role("button", name="Chạy lại phần lỗi").click()
    page.get_by_role("button", name="Chạy lại phần lỗi").wait_for(state="detached")
    done(page)
    trials = {one["id"]: one for one in stored(page)[0]["trials"]}
    assert trials["S1/a/1"]["state"] == "graded" and "trace" not in trials["S1/a/1"]
    assert trials["S1/a/2"]["trace"] == kept
    assert [one["id"] for one in trials.values() if "trace" in one] == ["S1/a/2"]
