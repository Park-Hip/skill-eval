import { askJson, halts } from "./ask.js";
import { gradedText, runCheck } from "./grade.js";
import { appliesTo, isBlank } from "./score.js";
import { ANSWER_QUESTIONS, decidesFigure } from "./v4-project.js";
import { CODE_MILESTONES } from "./v4-checks.js";
import { answerQuestion, banQuestion, groupPrompt, milestoneQuestion } from "./v4-prompts.js";

export const GROUPED_GRADING = false;
export const GROUP_NAMES = Object.freeze(["policy", "answer", "process"]);

const SKILL_TOOLS = new Set(["open_skill", "read_skill_file"]);
const RESULTS = new Set(["pass", "fail", "unclear"]);
const FAILED = {
  refused: "Claude từ chối chấm câu này.",
  prompt_too_large: "Nội dung gửi đi quá dài nên chưa chấm được câu này.",
  invalid_json: "AI chấm trả lời sai định dạng nên chưa chấm được câu này.",
};
const BROKEN_CALL = "Gọi Claude bị lỗi nên chưa chấm được.";

const found = (mark, said, quote = null) => ({ mark, said, quote });

function knownSources(input, paths) {
  if (!Array.isArray(input?.items)) return input;
  const items = input.items.map((item) => {
    if (!item || !Object.hasOwn(item, "source") || paths.has(item.source)) return item;
    const { source, ...rest } = item;
    return rest;
  });
  return { ...input, items };
}

export function tracedOnly(trace, files) {
  const paths = new Set(files.map((file) => file.path));
  return trace
    .filter((one) => !SKILL_TOOLS.has(one.tool) && !one.output?.error)
    .map(({ tool, input, output }, index) => ({
      n: index + 1,
      tool,
      input: tool === "add_up" ? knownSources(input, paths) : input,
      output,
    }));
}

const appliedMilestones = (rubric, situation) =>
  rubric.milestones.filter((one) => appliesTo(one, situation.decision.ending));

const codeItems = (situation) => situation.must_have.filter((one) => one.check);
const askedItems = (situation) => situation.must_have.filter((one) => !one.check);

export function rulesOf({ contract }) {
  const required = (contract?.requirements ?? []).filter((one) => one.kind === "required").map((one) => one.text);
  return [...required, contract?.exceptions].map((one) => String(one ?? "").trim()).filter(Boolean);
}

export function questionsFor(rubric, situation) {
  const figure = decidesFigure(situation.decision);
  const answer = ANSWER_QUESTIONS.filter(({ id }) => id !== "actionable" || rubric.actionable)
    .filter(({ id }) => id !== "complete" || askedItems(situation).length)
    .map((one) => answerQuestion(one, figure));
  return {
    policy: rubric.forbidden.map(banQuestion),
    answer,
    process: appliedMilestones(rubric, situation)
      .filter((one) => one.check?.name === "judge")
      .map(milestoneQuestion),
  };
}

export function gradingCalls(rubric, situation, grouped = GROUPED_GRADING) {
  const counts = Object.values(questionsFor(rubric, situation)).map((list) => list.length);
  return counts.reduce((sum, count) => sum + (grouped ? Math.min(count, 1) : count), 0);
}

function evidenceFor(rubric, situation, trial, group) {
  const answer = gradedText(trial);
  const trace = Array.isArray(trial.trace) ? { trace: tracedOnly(trial.trace, situation.files ?? []) } : {};
  const data = (situation.files ?? []).map(({ path, text }) => ({ path, text }));
  if (group === "policy") return { answer, ...trace };
  const rules = rulesOf(rubric);
  const approved = rules.length ? { rules } : {};
  if (group === "process") return { ...trace, answer, data, ...approved };
  const ending = rubric.endings.find((one) => one.id === situation.decision.ending)?.name;
  return {
    question: situation.prompt,
    answer,
    decision: { ending, choice: situation.decision.choice },
    must_have: askedItems(situation).map((one) => one.text),
    data,
    ...approved,
  };
}

function leaves(value) {
  if (value === null || typeof value !== "object") return [String(value)];
  return Object.values(value).flatMap(leaves);
}

function keysOf(value) {
  if (value === null || typeof value !== "object") return [];
  const own = Array.isArray(value) ? [] : Object.keys(value);
  return [...own, ...Object.values(value).flatMap(keysOf)];
}

const words = (text) => text.match(/[\p{L}\p{N}]+/gu) ?? [];
const COUNTER = /(?<![\p{L}\p{N}])"?n"?\s*:\s*\d+/gu;

function quotedFromTrace(wanted, trace) {
  const values = trace.flatMap((one) => [...leaves(one.input), ...leaves(one.output)]);
  if (![...values, JSON.stringify(trace, null, 2)].some((one) => plain(one).includes(wanted))) return false;
  const structure = new Set([...keysOf(trace), ...trace.map((one) => one.tool)].flatMap((one) => words(plain(one))));
  return words(wanted.replace(COUNTER, " ")).some((word) => !structure.has(word));
}

function quoteIn(quote, evidence) {
  const wanted = plain(quote);
  const whole = plain(evidence.answer);
  if (wanted && wanted === whole && words(whole).join("").length < 2) return true;
  if (words(wanted).join("").length < 2) return false;
  if (plain(evidence.answer).includes(wanted)) return true;
  return Boolean(evidence.trace) && quotedFromTrace(wanted, evidence.trace);
}

const said = (reason, otherwise) => reason.replace(/\s+/g, " ").trim() || otherwise;

function readOne(group, items, evidence) {
  if (!items.length) return { ...found("unclear", "AI chấm không trả lời câu này."), error: "invalid_json" };
  if (items.length > 1) return { ...found("unclear", "AI chấm trả lời câu này hơn một lần."), error: "invalid_json" };
  const [item] = items;
  const result = typeof item.result === "string" ? item.result.toLowerCase() : null;
  if (!RESULTS.has(result) || typeof item.quote !== "string" || typeof item.reason !== "string")
    return { ...found("unclear", "AI chấm trả lời câu này sai định dạng."), error: "invalid_json" };
  const quote = item.quote.trim();
  const quoted = quoteIn(quote, evidence);
  const reason = said(item.reason, "AI chấm không nêu lý do.");
  if (result === "unclear") return found("unclear", reason, quoted ? quote : null);
  if (group === "policy" && result === "pass") return found("pass", reason);
  if (!quoted) return found("unclear", "Câu gốc được đưa ra không có trong câu trả lời hay các bước đã gửi.");
  return found(result, reason, quote);
}

function codeMark(item, text) {
  const result = runCheck(item.check, text);
  return result.mark === "partial" ? { ...result, mark: "fail" } : result;
}

function completeMark(situation, trial, asked) {
  const coded = codeItems(situation).map((item) => codeMark(item, gradedText(trial)));
  const all = [...coded, ...(asked ? [asked] : [])];
  const first = all.find((one) => one.mark === "fail") ?? all.find((one) => one.mark === "unclear");
  if (first) return first;
  return asked ?? found("pass", coded.map((one) => one.said).join(" "));
}

const waitingIn = (trial, group, questions) => questions.filter((one) => !trial.marks[group]?.[one.id]);

export function missingMarks(rubric, situation, trial) {
  const asked = questionsFor(rubric, situation);
  const applied = appliedMilestones(rubric, situation);
  const ids = {
    policy: rubric.forbidden.map((one) => one.id),
    answer: [...new Set([...asked.answer.map((one) => one.id), "complete"])],
    process: applied.map((one) => one.id),
  };
  return GROUP_NAMES.flatMap((group) => ids[group].filter((id) => !trial.marks[group]?.[id]).map((id) => ({ group, id })));
}

function writeFree(rubric, situation, trial, put) {
  const applied = appliedMilestones(rubric, situation);
  if (isBlank(trial)) {
    const none = (mark) => found(mark, "Không có câu trả lời.");
    for (const { id } of rubric.forbidden) put("policy", id, none("pass"));
    for (const { id } of ANSWER_QUESTIONS) if (id !== "actionable" || rubric.actionable) put("answer", id, none("fail"));
    for (const { id } of applied) put("process", id, none("fail"));
    return true;
  }
  for (const milestone of applied) {
    const check = milestone.check?.name;
    if (check === "judge") continue;
    const run = CODE_MILESTONES[check];
    put("process", milestone.id, run ? run(trial, situation) : found("unclear", "Milestone này chưa có cách chấm."));
  }
  if (!askedItems(situation).length)
    put(
      "answer",
      "complete",
      codeItems(situation).length ? completeMark(situation, trial) : found("unclear", "Tình huống này chưa ghi các ý phải có."),
    );
  return false;
}

export async function gradeGroups(rubric, situation, trial, { grouped = GROUPED_GRADING, groups = GROUP_NAMES, signal, keep } = {}) {
  trial.marks = { policy: {}, answer: {}, process: {}, ...trial.marks };
  let stopped = null;
  const put = (group, id, mark) => {
    if (groups.includes(group)) trial.marks[group][id] ??= mark;
  };
  const blank = writeFree(rubric, situation, trial, put);
  await keep?.();
  if (blank) return { stopped };

  const asked = questionsFor(rubric, situation);
  const sumsCharged = () =>
    appliedMilestones(rubric, situation).some((one) => {
      const mark = trial.marks.process[one.id];
      return one.check?.name === "sums" && mark && mark.mark !== "pass";
    });

  const ask = async (group, questions) => {
    const evidence = evidenceFor(rubric, situation, trial, group);
    const { prompt, schema, accept } = groupPrompt(group, questions, evidence, {
      sumsCharged: sumsCharged(),
      figure: decidesFigure(situation.decision),
    });
    let marks;
    try {
      const output = await askJson(prompt, schema, { accept, signal, retryInvalid: true });
      const items = output.results.filter((one) => one && typeof one === "object");
      marks = questions.map((one) => [one.id, readOne(group, items.filter((item) => item.id === one.id), evidence)]);
    } catch (error) {
      if (!error?.code) throw error;
      if (halts(error.code) || error.code === "cancelled") {
        stopped ??= error.code;
        return;
      }
      marks = questions.map((one) => [one.id, { ...found("unclear", FAILED[error.code] ?? BROKEN_CALL), error: error.code }]);
    }
    if (signal?.aborted) return;
    for (const [id, mark] of marks) {
      if (group === "answer" && id === "complete") {
        const whole = completeMark(situation, trial, mark);
        put(group, id, whole);
      } else put(group, id, mark);
    }
    await keep?.();
  };

  const calls = groups.flatMap((group) => {
    const waiting = waitingIn(trial, group, asked[group]);
    if (!waiting.length) return [];
    return grouped ? [ask(group, waiting)] : waiting.map((one) => ask(group, [one]));
  });
  await Promise.all(calls);
  return { stopped };
}
