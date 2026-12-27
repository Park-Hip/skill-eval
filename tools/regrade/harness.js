import { resume } from "./tu-cham/ask.js";
import { migrateProject } from "./tu-cham/v4-project.js";
import { gradeGroups, questionsFor } from "./tu-cham/v4-grade.js";
import { MODES, report } from "./compare.js";

const EXAMPLES = ["bao-gia", "phong-van"];
const TESTED = ["policy", "answer"];
const SAVED = "skill-eval-regrade";
const WORKERS = 2;
export const LIMITS = [
  "Đáp án dùng ở đây là bản nháp trong draft-key.json, chưa được ai xác nhận.",
  "Các câu trả lời này không có trace. Nhóm policy được thử khi không có trace và không có dữ liệu, nên chưa nói được gì về cách chấm điều cấm khi chạy thật.",
  "Nhóm process chưa thử được.",
  "Bảng đối chiếu với dấu cũ chỉ là gần đúng: câu hỏi cũ và câu hỏi mới không hoàn toàn giống nhau.",
  "Mỗi cách chỉ chạy một lần, nên chỗ lệch có thể do AI chấm trả lời khác nhau giữa các lần chứ không phải do gộp.",
];

const $ = (id) => document.getElementById(id);
const load = async (path) => {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response.json();
};

function rubricOf(data, key) {
  const rubric = migrateProject(data.run.frozen);
  Object.assign(rubric, { actionable: key.actionable, milestones: key.milestones });
  for (const situation of rubric.situations) {
    const drafted = key.situations[situation.id];
    const { ending } = data.run.frozen.situations.find((one) => one.id === situation.id);
    situation.decision = { ending, choice: drafted.choice };
    situation.must_have = [...situation.must_have, ...drafted.must_have.map((one) => ({ ...one, check: null }))];
  }
  return rubric;
}

async function casesOf() {
  const draft = await load("./draft-key.json");
  const found = [];
  for (const example of EXAMPLES) {
    const data = await load(`./data/vi-du/${example}.json`);
    const key = draft.examples[example];
    const rubric = rubricOf(data, key);
    for (const trial of data.trials) {
      const situation = rubric.situations.find((one) => one.id === trial.situation);
      const questions = questionsFor(rubric, situation);
      const asked = TESTED.flatMap((group) => questions[group].map((one) => ({ group, id: one.id })));
      found.push({ example, trial, rubric, situation, asked, mapping: key.old_marks });
    }
  }
  return found;
}

function stored() {
  try {
    return JSON.parse(localStorage.getItem(SAVED)) ?? {};
  } catch {
    return {};
  }
}

const results = Object.assign(Object.fromEntries(MODES.map((mode) => [mode, {}])), stored());

function keep() {
  try {
    localStorage.setItem(SAVED, JSON.stringify(results));
  } catch {}
}

const sound = (marks = {}) =>
  Object.fromEntries(
    Object.entries(marks).map(([group, all]) => [group, Object.fromEntries(Object.entries(all).filter(([, one]) => !one.error))]),
  );

function show(cases, said) {
  $("status").textContent = said;
  $("report").textContent = JSON.stringify({ limits: LIMITS, ...report(cases, results) }, null, 2);
}

async function run(cases, signal) {
  resume();
  const queue = MODES.flatMap((mode) => cases.map((one) => ({ mode, ...one })));
  let next = 0;
  let done = 0;
  let stopped = null;
  const worker = async () => {
    while (!stopped && !signal.aborted && next < queue.length) {
      const { mode, example, trial, rubric, situation } = queue[next++];
      const name = `${example} ${trial.id}`;
      const copy = { ...trial, marks: sound(results[mode][name]) };
      delete copy.trace;
      const found = await gradeGroups(rubric, situation, copy, { grouped: mode === "grouped", groups: TESTED, signal });
      stopped ??= found.stopped;
      results[mode][name] = copy.marks;
      keep();
      $("status").textContent = `Đang chấm: ${++done}/${queue.length}`;
    }
  };
  await Promise.all(Array.from({ length: WORKERS }, worker));
  show(cases, stopped || signal.aborted ? `Đã dừng (${stopped ?? "bạn bấm Dừng"}). Bấm Chạy để làm nốt.` : "Đã chạy xong.");
}

const cases = await casesOf();
let control;
show(cases, `Sẵn sàng: ${cases.length} câu trả lời, mỗi câu chấm theo hai cách.`);
$("start").addEventListener("click", async () => {
  $("start").disabled = true;
  control = new AbortController();
  await run(cases, control.signal);
  $("start").disabled = false;
});
$("stop").addEventListener("click", () => control?.abort());
$("clear").addEventListener("click", () => {
  for (const mode of MODES) results[mode] = {};
  keep();
  show(cases, "Đã xóa kết quả.");
});
