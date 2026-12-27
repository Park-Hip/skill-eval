import { appliesTo, isBlank, pairedGap, shown, verdictBetween } from "./legacy-score.js";
import { wrongTotalStated } from "./v4-checks.js";
import { ANSWER_QUESTIONS, VERSION } from "./v4-project.js";

export const WEIGHTS = Object.freeze({ goal: 40, complete: 10, factual: 15, actionable: 5, process: 30 });

const ACCURACY = ["complete", "factual", "actionable"];
const MUST_PASS = ["goal", "complete", "factual"];
const GROUPS = ["goal", "accuracy", "process"];
const GROUNDS = ["answers_confirmed", "grading_rechecked", "skill_opened", "colleague_tried"];
const NO_SKILL = "none";
const JUDGED = ["pass", "fail", "unclear"];

const sum = (list) => list.reduce((total, one) => total + one, 0);
const complete = (values, expected) =>
  expected > 0 && values.length === expected && values.every((one) => one !== null);
const meanOfAll = (values, expected = values.length) =>
  complete(values, expected) ? shown(sum(values) / expected) : null;

function refuse(why) {
  throw new Error(`Chưa tính được điểm: ${why}.`);
}

const named = (list) => Array.isArray(list) && list.every((one) => typeof one?.id === "string" && one.id);

function checkRubric(rubric, situations) {
  if (rubric?.version !== VERSION) refuse("bài chấm thuộc một phiên bản trang chưa đọc được");
  if (typeof rubric.actionable !== "boolean") refuse("chưa chốt có chấm câu Actionable hay không");
  for (const list of ["forbidden", "milestones", "situations", "endings"])
    if (!named(rubric[list])) refuse(`thiếu danh sách ${list} trong bài chấm`);
  for (const one of rubric.milestones)
    if (!Array.isArray(one.endings)) refuse(`milestone ${one.id} chưa ghi áp dụng cho cách kết thúc nào`);
  for (const one of situations) {
    const ending = one.decision?.ending;
    if (!rubric.endings.some((found) => found.id === ending))
      refuse(`tình huống ${one.id} chưa có cách kết thúc đúng`);
  }
}

function situationFor(rubric, id) {
  const found = rubric.situations?.find((one) => one.id === id);
  if (!found) refuse(`bài chấm không có tình huống ${id}`);
  return found;
}

function markOf(found) {
  const mark = found?.mark === "pass" || found?.mark === "fail" ? found.mark : "unclear";
  return { mark, said: found?.said ?? null, quote: found?.quote ?? null };
}

function checkMarks(rubric, marks) {
  const known = {
    policy: rubric.forbidden,
    answer: ANSWER_QUESTIONS,
    process: rubric.milestones,
  };
  for (const [group, list] of Object.entries(known))
    for (const id of Object.keys(marks?.[group] ?? {}))
      if (!list.some((one) => one.id === id)) refuse(`có dấu chấm cho ${id}, là mục không có trong bài chấm`);
}

function questionsFor(rubric) {
  const ids = ANSWER_QUESTIONS.map((one) => one.id).filter((id) => id !== "actionable" || rubric.actionable);
  const whole = sum(ACCURACY.map((id) => WEIGHTS[id]));
  const kept = sum(ACCURACY.filter((id) => ids.includes(id)).map((id) => WEIGHTS[id]));
  return ids.map((id) => ({ id, max: ACCURACY.includes(id) ? (WEIGHTS[id] * whole) / kept : WEIGHTS[id] }));
}

function ungraded(trial, base) {
  return {
    ...base,
    result: trial.state === "failed" ? "error" : "pending",
    noAnswer: false,
    score: null,
    goal: null,
    accuracy: null,
    process: null,
    questions: {},
    bans: {},
    milestones: {},
    broken: [],
    unclear: 0,
    blockingUnclear: 0,
  };
}

function resultOf(questions, bans) {
  const marks = [...MUST_PASS.map((id) => questions[id].mark), ...Object.values(bans).map((one) => one.mark)];
  if (marks.includes("fail")) return "wrong";
  return marks.every((mark) => mark === "pass") ? "standard" : "unclear";
}

function scored(rubric, situation, trial) {
  const traced = Array.isArray(trial.trace);
  const base = {
    id: trial.id,
    situation: trial.situation,
    way: trial.way,
    repeat: trial.repeat,
    state: trial.state,
    traced,
  };
  if (trial.state !== "graded") return ungraded(trial, base);
  checkMarks(rubric, trial.marks);
  const noAnswer = isBlank(trial);
  const read = (group, id, blank) => (noAnswer ? markOf({ mark: blank }) : markOf(trial.marks?.[group]?.[id]));

  const bans = Object.fromEntries(rubric.forbidden.map(({ id }) => [id, read("policy", id, "pass")]));
  const questions = Object.fromEntries(
    questionsFor(rubric).map(({ id, max }) => {
      const found = read("answer", id, "fail");
      return [id, { ...found, points: found.mark === "pass" ? max : 0, max }];
    }),
  );
  const applicable = traced ? rubric.milestones.filter((one) => appliesTo(one, situation.decision.ending)) : [];
  const milestones = Object.fromEntries(applicable.map(({ id }) => [id, read("process", id, "fail")]));

  if (questions.goal.mark === "fail" && wrongTotalStated(trial, situation))
    for (const { id, check } of applicable)
      if (check?.name === "sums" && milestones[id].mark !== "pass" && trial.marks.process?.[id]) milestones[id].excused = true;
  const counted = applicable.filter(({ id }) => !milestones[id].excused);
  const passed = counted.filter(({ id }) => milestones[id].mark === "pass").length;
  const goal = questions.goal.points;
  const accuracy = sum(ACCURACY.map((id) => questions[id]?.points ?? 0));
  const process = !traced
    ? null
    : counted.length
      ? (WEIGHTS.process * passed) / counted.length
      : WEIGHTS.process;
  const broken = Object.keys(bans).filter((id) => bans[id].mark === "fail");
  const marked = [bans, questions, milestones].flatMap((group) => Object.values(group)).filter((one) => !one.excused);
  const unfinished = (group, id) => {
    const given = trial.marks?.[group]?.[id];
    return !JUDGED.includes(given?.mark) || Boolean(given.error);
  };
  const blocking = (group, read, mustPass) =>
    Object.keys(read).filter((id) => !noAnswer && read[id].mark === "unclear" && (mustPass(id) || unfinished(group, id)));
  const blockingUnclear = [
    ...blocking("policy", bans, () => true),
    ...blocking("answer", questions, (id) => MUST_PASS.includes(id)),
    ...blocking("process", milestones, () => false),
  ].length;

  return {
    ...base,
    result: resultOf(questions, bans),
    noAnswer,
    score: process === null ? null : shown(goal + accuracy + process),
    goal: shown(goal),
    accuracy: shown(accuracy),
    process: shown(process),
    questions,
    bans,
    milestones,
    broken,
    unclear: marked.filter((one) => one.mark === "unclear").length,
    blockingUnclear,
  };
}

export function scoreTrial(rubric, trial) {
  checkRubric(rubric, []);
  const situation = situationFor(rubric, trial.situation);
  checkRubric(rubric, [situation]);
  return scored(rubric, situation, trial);
}

function tally(trials, expected) {
  const of = (result) => trials.filter((one) => one.result === result).length;
  const graded = trials.filter((one) => one.state === "graded").length;
  return {
    expected,
    graded,
    complete: expected > 0 && graded === expected,
    standard: of("standard"),
    wrong: of("wrong"),
    unclear: of("unclear"),
    error: of("error"),
    pending: of("pending"),
    broken: trials.filter((one) => one.broken.length).length,
  };
}

function averages(trials, expected) {
  return Object.fromEntries(
    ["score", ...GROUPS].map((name) => [
      name,
      meanOfAll(
        trials.map((one) => one[name]?.exact ?? null),
        expected,
      ),
    ]),
  );
}

const needsFixing = (wrong, repeats) => wrong > 1 && wrong * 3 >= repeats * 2;

function missingGrounds(way, planned, given) {
  const held = {
    answers_confirmed: given?.answers_confirmed === true,
    grading_rechecked: given?.grading_rechecked === true,
    skill_opened: planned.expected > 0 && planned.opened === planned.expected,
    colleague_tried: Array.isArray(given?.colleague_tried) && given.colleague_tried.includes(way),
  };
  return GROUNDS.filter((name) => !held[name]);
}

function conclusionOf(summary) {
  if (summary.broken) return "do_not_share";
  if (summary.repeated.length) return "fix";
  if (!summary.complete || summary.blockingUnclearMarks || summary.notMeasured.length) return "inconclusive";
  return summary.missing.length ? "colleague_can_try" : "ready_to_share";
}

function summaryOf(way, situations, cells, repeats, raw, grounds) {
  const trials = cells.flat();
  const expected = situations.length * repeats;
  const found = (trial) => raw.get(trial.id);
  const baseline = way === NO_SKILL;
  const summary = {
    ...tally(trials, expected),
    score: meanOfAll(situations.map((one) => one.ways[way].score?.exact ?? null)),
    ...Object.fromEntries(
      GROUPS.map((name) => [name, meanOfAll(situations.map((one) => one.ways[way][name]?.exact ?? null))]),
    ),
    unclearMarks: sum(trials.map((one) => one.unclear)),
    blockingUnclearMarks: sum(trials.map((one) => one.blockingUnclear)),
    nonBlockingUnclearMarks: sum(trials.map((one) => one.unclear - one.blockingUnclear)),
    notMeasured: trials.filter((one) => one.state === "graded" && !one.traced).map((one) => one.id),
    repeated: situations.filter((one) => needsFixing(one.ways[way].wrong, repeats)).map((one) => one.id),
    notOpened: baseline
      ? null
      : trials.filter((one) => one.state !== "waiting" && found(one).opened !== true).map((one) => one.id),
    missing: null,
    conclusion: null,
  };
  if (baseline) return summary;
  const opened = trials.filter((one) => found(one).opened === true).length;
  summary.missing = missingGrounds(way, { expected, opened }, grounds);
  summary.conclusion = conclusionOf(summary);
  return summary;
}

function comparisonOf(left, right, situations, ways, trials) {
  const side = (way) => ({
    way,
    ...ways[way],
    forbiddenUnclear: trials.filter(
      (one) => one.way === way && Object.values(one.bans).some((ban) => ban.mark === "unclear"),
    ).length,
  });
  const [mine, theirs] = [side(left), side(right)];
  const gap = mine.score && theirs.score ? pairedGap(situations, left, right) : null;
  return { left, right, ...verdictBetween(mine, theirs, gap) };
}

export function scoreRun(run, trials, { grounds } = {}) {
  const rubric = run.frozen;
  checkRubric(rubric, []);
  const { repeats } = run;
  const tried = run.situations.map((id) => situationFor(rubric, id));
  checkRubric(rubric, tried);

  const raw = new Map(
    trials
      .filter((one) => run.situations.includes(one.situation) && run.ways.includes(one.way))
      .map((one) => [one.id, one]),
  );
  const all = [...raw.values()].map((one) => scored(rubric, situationFor(rubric, one.situation), one));
  const byWay = (make) => Object.fromEntries(run.ways.map((way) => [way, make(way)]));
  const cellOf = (situation, way) =>
    all
      .filter((one) => one.situation === situation && one.way === way)
      .sort((a, b) => a.repeat - b.repeat);

  const situations = tried.map((situation) => ({
    id: situation.id,
    title: situation.title,
    group: situation.group,
    level: situation.level,
    ending: situation.decision.ending,
    ways: byWay((way) => {
      const cell = cellOf(situation.id, way);
      return { ...tally(cell, repeats), ...averages(cell, repeats), trials: cell.map((one) => one.id) };
    }),
  }));

  const ways = byWay((way) =>
    summaryOf(
      way,
      situations,
      tried.map((one) => cellOf(one.id, way)),
      repeats,
      raw,
      grounds,
    ),
  );
  const other = run.ways.includes("b") ? "b" : NO_SKILL;

  return {
    version: rubric.version,
    weights: WEIGHTS,
    order: [...run.ways],
    trials: Object.fromEntries(all.map((one) => [one.id, one])),
    situations,
    ways,
    comparison:
      run.ways.includes("a") && run.ways.includes(other)
        ? comparisonOf("a", other, situations, ways, all)
        : null,
  };
}
