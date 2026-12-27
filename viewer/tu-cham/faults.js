import { ANSWER_QUESTIONS, isLegacyRun } from "./project.js";
import { scoreRun } from "./score.js";

const WRONG = {
  goal: "Chưa ra đúng quyết định",
  complete: "Thiếu ý phải có",
  factual: "Nêu sai thông tin",
  actionable: "Không nói rõ việc tiếp theo",
};
const MUST_PASS = ["goal", "complete", "factual"];
const GROUPS = ["bans", "questions", "milestones"];

export function groundsOf(run) {
  return {
    answers_confirmed: Boolean(run.grounds?.answers_confirmed),
    grading_rechecked: Boolean(run.grounds?.grading_rechecked),
    colleague_tried: Object.keys(run.grounds?.colleague_tried ?? {}),
  };
}

function ruleOf(frozen, group, id) {
  if (group === "bans") return frozen.forbidden.find((one) => one.id === id);
  if (group === "milestones") return frozen.milestones.find((one) => one.id === id);
  return ANSWER_QUESTIONS.find((one) => one.id === id);
}

function wordsOf(frozen, group, id) {
  const rule = ruleOf(frozen, group, id);
  if (group === "bans") return { name: rule.name, group: "Policy Compliance" };
  if (group === "milestones") return { name: `Milestone "${rule.name}" chưa đạt`, group: "Process Adherence" };
  return { name: WRONG[id], group: rule.group };
}

export function lostIn(frozen, trial) {
  return GROUPS.flatMap((group) =>
    Object.entries(trial[group])
      .filter(([, found]) => found.mark === "fail" && !found.excused)
      .map(([id, found]) => ({ id, ...wordsOf(frozen, group, id), forbidden: group === "bans", ...found })),
  );
}

function repeated(hits, trials, repeats) {
  const counts = new Map();
  for (const { id } of hits) counts.set(trials[id].situation, (counts.get(trials[id].situation) ?? 0) + 1);
  return [...counts.values()].some((count) => count > 1 && count * 3 >= repeats * 2);
}

const weight = (error) => (error.forbidden ? 0 : MUST_PASS.includes(error.criterion) ? 1 : 2);
const worstFirst = (a, b) => weight(a) - weight(b) || b.repeated - a.repeated || b.count - a.count;

function together(errors) {
  const kept = new Map();
  for (const error of errors) {
    const key = JSON.stringify(error.trials.map((one) => one.id).sort());
    const first = kept.get(key);
    if (first) first.also.push(error);
    else kept.set(key, { ...error, also: [] });
  }
  return [...kept.values()];
}

function errorsOf(run, report, way) {
  const found = new Map();
  for (const trial of Object.values(report.trials).filter((one) => one.way === way)) {
    for (const { id, name, group, forbidden, mark, said, quote } of lostIn(run.frozen, trial)) {
      if (!found.has(id)) found.set(id, { criterion: id, name, group, forbidden, result: forbidden ? "broken" : "failed", trials: [] });
      found.get(id).trials.push({ id: trial.id, mark, said, quote, noAnswer: trial.noAnswer });
    }
  }
  const errors = [...found.values()].map((error) => ({
    ...error,
    count: error.trials.length,
    repeated: repeated(error.trials, report.trials, run.repeats),
  }));
  return together(errors.sort(worstFirst));
}

export function scoredRun(run, trials) {
  if (isLegacyRun(run)) return scoreRun(run, trials);
  const report = scoreRun(run, trials, { grounds: groundsOf(run) });
  return { ...report, errors: Object.fromEntries(report.order.map((way) => [way, errorsOf(run, report, way)])) };
}

export function criterionOf(run, id) {
  if (isLegacyRun(run)) return run.frozen.criteria.find((one) => one.id === id);
  const ban = run.frozen.forbidden.find((one) => one.id === id);
  if (ban) return ban;
  const milestone = run.frozen.milestones.find((one) => one.id === id);
  if (milestone) return { name: milestone.name, levels: { pass: milestone.duty ?? "", fail: "Chưa làm được việc trên." } };
  return { name: WRONG[id], levels: { pass: ANSWER_QUESTIONS.find((one) => one.id === id).text, fail: `${WRONG[id]}.` } };
}
