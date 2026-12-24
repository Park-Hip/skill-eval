import { askJson } from "./ask.js";
import { criteriaFor, grade, gradedText } from "./grade.js";
import { faultsOf, plan } from "./run.js";
import { rewritePrompt } from "./steps/pilot-prompt.js";

const BEFORE = ["contract", "milestones", "situations"];
const LEVELS = ["pass", "partial", "fail"];
const UNCLEAR_AT = 2;

const skillOf = (project) => project.skills.find((skill) => skill.id === "a");
const inputsOf = (project) => JSON.stringify([project.model, project.makes_files, skillOf(project)]);
const stamp = () => new Date().toISOString();

export const readyForPilot = (project) => BEFORE.every((part) => Boolean(project.approved[part]));

function shuffled(list) {
  const out = [...list];
  for (let index = out.length - 1; index > 0; index--) {
    const other = Math.floor(Math.random() * (index + 1));
    [out[index], out[other]] = [out[other], out[index]];
  }
  return out;
}

export function newPilot(run) {
  const order = shuffled(plan(run.situations, run.ways, run.repeats).map((one) => one.id));
  return { run: run.id, order, mentor: {}, ai_first: {}, ai_now: {}, rewritten: [], unclear: [] };
}

export const isCompared = (pilot) => Object.keys(pilot.ai_first).length > 0;

export function staleReason(project, found) {
  const { pilot, approved } = project;
  if (!pilot || approved.ruler) return null;
  if (pilot.locked) return "unlocked";
  if (!found) return isCompared(pilot) ? null : "lost";
  const { frozen } = found.run;
  if (BEFORE.some((part) => frozen.approved[part] !== approved[part])) return "approved";
  return inputsOf(frozen) === inputsOf(project) ? null : "inputs";
}

export function phaseOf(project, found) {
  if (project.approved.ruler) return "locked";
  if (!readyForPilot(project)) return "early";
  if (!project.pilot || staleReason(project, found)) return "start";
  if (isCompared(project.pilot)) return "compare";
  return !found.run.finished_at || faultsOf(found.trials).length ? "run" : "mark";
}

export const trialOf = (found, id) => found?.trials.find((one) => one.id === id) ?? null;

export const situationOf = (found, id) => found.run.frozen.situations.find((one) => one.id === trialOf(found, id).situation);

export function rowsOf(project, found, id) {
  const trial = trialOf(found, id);
  return trial?.state === "graded" ? criteriaFor(project, situationOf(found, id)).ai : [];
}

export const unfinished = (project, found) =>
  project.pilot.order.filter((id) => rowsOf(project, found, id).some((one) => !project.pilot.mentor[id]?.[one.id]));

export function setMark(pilot, id, criterion, mark) {
  if (isCompared(pilot)) return;
  pilot.mentor[id] = { ...pilot.mentor[id], [criterion]: mark };
}

export function openComparison(project, found) {
  const { pilot } = project;
  const first = pilot.order.map((id) => [
    id,
    Object.fromEntries(rowsOf(project, found, id).map((one) => [one.id, structuredClone(trialOf(found, id).marks[one.id])])),
  ]);
  pilot.ai_first = Object.fromEntries(first);
  pilot.ai_now = structuredClone(pilot.ai_first);
}

export function sidesOf(pilot, marks, criterion) {
  const found = { counted: 0, unsure: 0, off: [] };
  for (const id of pilot.order) {
    const mine = pilot.mentor[id]?.[criterion];
    const theirs = marks[id]?.[criterion];
    if (!mine || !theirs) continue;
    if (mine === "unsure") found.unsure++;
    else {
      found.counted++;
      if (mine !== theirs.mark) found.off.push(id);
    }
  }
  return found;
}

export const askedCriteria = (project) =>
  project.criteria.filter((one) => project.pilot.order.some((id) => project.pilot.mentor[id]?.[one.id]));

export function agreement(project, marks) {
  const sides = askedCriteria(project).map((one) => sidesOf(project.pilot, marks, one.id));
  const total = sides.reduce((sum, one) => sum + one.counted, 0);
  return { total, same: total - sides.reduce((sum, one) => sum + one.off.length, 0) };
}

export const unclearCriteria = (project) =>
  askedCriteria(project).filter((one) => sidesOf(project.pilot, project.pilot.ai_now, one.id).off.length >= UNCLEAR_AT);

export function lockPilot(project) {
  project.pilot.unclear = unclearCriteria(project).map((one) => one.id);
  project.pilot.locked = stamp();
}

export const pendingOf = (project, found, criterion) =>
  project.pilot.order.filter(
    (id) => rowsOf(project, found, id).some((one) => one.id === criterion) && !project.pilot.ai_now[id]?.[criterion],
  );

export const pendingCriteria = (project, found) =>
  project.pilot.rewritten.filter((id) => pendingOf(project, found, id).length);

function casesOf(project, found, criterion) {
  const { pilot } = project;
  return sidesOf(pilot, pilot.ai_now, criterion.id).off.map((id) => {
    const situation = situationOf(found, id);
    const theirs = pilot.ai_now[id][criterion.id];
    return {
      question: situation.prompt,
      data: situation.data,
      correct_answer: situation.answer,
      answer: gradedText(trialOf(found, id)),
      mentor_mark: pilot.mentor[id][criterion.id],
      grader_mark: theirs.mark,
      grader_reason: theirs.said,
      grader_quote: theirs.quote,
    };
  });
}

export async function draftLevels(project, found, criterion, { signal } = {}) {
  const { prompt, schema, accept, levels } = rewritePrompt(criterion, casesOf(project, found, criterion));
  const answer = await askJson(prompt, schema, { accept, signal, retryInvalid: true });
  if (levels.some((level) => !answer[level].trim())) throw { say: "AI chưa viết được mô tả mới. Thử lại nhé." };
  return Object.fromEntries(LEVELS.map((level) => [level, levels.includes(level) ? answer[level].trim() : null]));
}

export function acceptLevels(project, found, id, drafted, edited) {
  const criterion = project.criteria.find((one) => one.id === id);
  for (const level of LEVELS) {
    if (criterion.levels[level] === null) continue;
    criterion.levels[level] = edited[level].trim();
    project.written[`criteria.${id}.levels.${level}`] = edited[level].trim() === drafted[level] ? "ai" : "ai_edited";
  }
  project.pilot.rewritten.push(id);
  for (const marks of Object.values(project.pilot.ai_now)) delete marks[id];
}

export async function regrade(project, found, id, { signal, save } = {}) {
  let stopped = null;
  let broken = 0;
  await Promise.all(
    pendingOf(project, found, id).map(async (trial) => {
      const result = await grade(project, situationOf(found, trial), trialOf(found, trial), [id], { signal });
      stopped ??= result.stopped;
      const mark = result.marks[id];
      if (!mark || signal?.aborted) return;
      if (faultsOf([{ error: null, marks: { [id]: { error: result.errors[id] } } }]).length) broken++;
      else {
        project.pilot.ai_now[trial] = { ...project.pilot.ai_now[trial], [id]: mark };
        save?.();
      }
    }),
  );
  if (stopped && stopped !== "cancelled") throw { code: stopped };
  if (broken) throw { say: `${broken} câu chưa chấm lại được vì lỗi kỹ thuật. Bấm chấm tiếp sau ít phút.` };
}
