import { answerTrial } from "./agent.js";
import { ASKING_MODEL, availability, halts } from "./ask.js";
import { criteriaFor, grade } from "./grade.js";
import { approvedAll, isLegacyEditing, isLegacyRun, legacySnapshot, lock, missingSums, runnableV4, storedProject, unfoundFigure } from "./project.js";
import * as store from "./store.js";
import { GROUPED_GRADING, gradeGroups, gradingCalls, missingMarks } from "./v4-grade.js";

const REPEATS = 3;
const WORKERS = 2;
const FAILURES = 3;
const PATIENCE = 500;
const DONE = new Set(["graded", "failed"]);
const PASSING = new Set(["upstream_error", "invalid_json", "transform_error", "queue_overflow"]);
const WAYS = { full: (project) => waysOf(project), fix: () => ["a", "b"] };

const BUSY_HERE = "Bài chấm này đang có một lần chạy. Chờ xong hoặc dừng nó đã.";
export const BUSY_ELSEWHERE = "Bài chấm này đang chạy ở một tab khác. Theo dõi hoặc dừng ở tab đó.";
export const NO_CLAUDE = "Trang này chưa gọi được AI. Hãy làm theo hướng dẫn ở đầu trang.";
export const NO_TOOLS =
  "Nơi bạn đang mở trang chưa cho AI gọi công cụ, nên trang không biết skill có được mở hay không. Hãy mở trang trên claude.ai.";

export const NOT_APPROVED = "Duyệt đủ đặc tả, milestone và tình huống rồi mới chạy được.";
export const V4_NOT_READY = "Bài chấm còn thiếu chỗ để chấm. Xem lại bước 2 và bước 3 rồi duyệt lại.";

const sessions = new Map();
const claiming = new Map();
const holding = new Set();
const listeners = new Set();
const lockName = (project) => `skill-eval-tu-cham/run/${project}`;
const no = (say) => ({ say });

export const waysOf = (project) => [...project.skills.map((skill) => skill.id), "none"];
export const isDone = (trial) => DONE.has(trial.state);
const faulty = (one) => PASSING.has(one.error);
const marksOf = (trial) => Object.values(trial.marks).flatMap((one) => ("mark" in one ? [one] : Object.values(one)));
export const faultsOf = (trials) => trials.filter((trial) => faulty(trial) || marksOf(trial).some(faulty));

const sound = (marks) =>
  Object.fromEntries(
    Object.entries(marks)
      .filter(([, one]) => !faulty(one))
      .map(([name, one]) => [name, "mark" in one ? one : sound(one)]),
  );
export const sameModel = (applied, wanted) => applied === wanted || applied.startsWith(`${wanted}-`);

export function plan(situations, ways, repeats) {
  const ids = situations.map((one) => one.id ?? one);
  const found = [];
  for (let repeat = 1; repeat <= repeats; repeat++) {
    ids.forEach((situation, index) => {
      const first = (index + repeat - 1) % ways.length;
      for (const way of [...ways.slice(first), ...ways.slice(0, first)])
        found.push({ id: `${situation}/${way}/${repeat}`, situation, way, repeat });
    });
  }
  return found;
}

function chosen(project, { kind = "full", ways, situations, repeats = REPEATS }) {
  if (!WAYS[kind]) throw new Error(`unknown kind ${kind}`);
  const wanted = situations?.map((one) => one.id ?? one);
  return {
    kind,
    ways: ways ?? WAYS[kind](project),
    situations: project.situations.filter((one) => !wanted || wanted.includes(one.id)),
    repeats,
  };
}

export function estimate(project, options = {}) {
  const legacy = isLegacyEditing(project);
  const rubric = legacy ? project : storedProject(project);
  const { ways, situations, repeats } = chosen(rubric, options);
  const each = ways.length * repeats;
  const trials = situations.length * each;
  const perTrial = (one) => (legacy ? criteriaFor(rubric, one).ai.length : gradingCalls(rubric, one));
  const grading = situations.reduce((sum, one) => sum + perTrial(one) * each, 0);
  return { situations: situations.length, ways: ways.length, repeats, trials, grading, calls: trials + grading };
}

export function onProgress(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function tell(run, trials) {
  const event = { project: run.project, run, trials, active: sessions.has(run.project) };
  for (const listener of listeners) listener(event);
}

export function elapsedOf(run) {
  const session = sessions.get(run.project);
  return session?.run === run.id ? session.base + Date.now() - session.since : (run.elapsed ?? 0);
}

export const activeRun = (project) => sessions.get(project)?.run ?? null;

export async function activity(project) {
  if (sessions.has(project)) return "here";
  if (holding.has(project) || !navigator.locks) return null;
  try {
    return await navigator.locks.request(lockName(project), { mode: "shared", ifAvailable: true }, (lock) => (lock ? null : "elsewhere"));
  } catch {
    return null;
  }
}

async function alone(project, work) {
  if (!navigator.locks) return work();
  let mine = false;
  try {
    return await navigator.locks.request(lockName(project), { signal: AbortSignal.timeout(PATIENCE) }, () => {
      mine = true;
      holding.add(project);
      return work();
    });
  } catch (error) {
    if (mine) throw error;
    if (error?.name === "TimeoutError" || error?.name === "AbortError") throw no(BUSY_ELSEWHERE);
    return work();
  }
}

function inOrder(run, trials) {
  const found = new Map(trials.map((trial) => [trial.id, trial]));
  return plan(run.situations, run.ways, run.repeats)
    .map((one) => found.get(one.id))
    .filter(Boolean);
}

export async function readProgress(id) {
  const run = await store.readRun(id);
  if (!run) return null;
  return { run, trials: inOrder(run, await store.readTrials(id)) };
}

export async function latestRun(project, kind = "full") {
  const run = (await store.listRuns(project)).filter((one) => one.kind === kind).at(-1);
  return run ? readProgress(run.id) : null;
}

export function notReady(project) {
  const lacking = missingSums(project);
  if (lacking) {
    const { milestone, situation } = lacking;
    return `${V4_NOT_READY} Tình huống "${situation.title}" chưa có phép cộng nào cho milestone "${milestone.name}". Nhập đáp án phép cộng, hoặc bỏ áp dụng milestone này cho tình huống đó.`;
  }
  const unfound = unfoundFigure(project);
  if (!unfound) return V4_NOT_READY;
  const { milestone, situation, sum, item } = unfound;
  return `${V4_NOT_READY} Tình huống "${situation.title}", milestone "${milestone.name}": không tìm thấy số "${item.name}" (${item.value}) của phép cộng "${sum.name}" trong file ${item.path}. Sửa câu trích cho đúng với nội dung file.`;
}

async function ready() {
  const found = await availability();
  if (!found) throw no(NO_CLAUDE);
  if (!found.tools) throw no(NO_TOOLS);
}

const blank = (run, one) => ({
  ...one,
  run,
  state: "waiting",
  answer: "",
  files: [],
  cut_short: false,
  opened: null,
  model: null,
  ms: null,
  calls: 0,
  error: null,
  marks: {},
});

export async function startRun(project, options = {}) {
  const { kind, ways, situations, repeats } = chosen(project, options);
  if (!approvedAll(project)) throw no(NOT_APPROVED);
  let frozen = legacySnapshot(project);
  if (!frozen) {
    const canonical = storedProject(project);
    if (!runnableV4(canonical)) throw no(notReady(canonical));
    frozen = structuredClone(canonical);
  }
  if (options.skills) frozen.skills = options.skills.map((skill, index) => ({ ...structuredClone(skill), id: "ab"[index] }));
  if (!situations.length) throw no("Chưa có tình huống nào để chạy.");
  if (ways.some((way) => way !== "none" && !frozen.skills.some((skill) => skill.id === way)))
    throw no("Chưa đưa lên đủ skill để chạy.");
  await ready();
  if (claiming.has(project.id) || (await activity(project.id))) throw no(BUSY_HERE);
  const run = await store.createRun({
    project: project.id,
    kind,
    frozen,
    ways,
    repeats,
    situations: situations.map((one) => one.id),
    stopped: null,
    elapsed: 0,
    grader: ASKING_MODEL,
    ...(isLegacyRun({ frozen }) ? {} : { grouped: GROUPED_GRADING }),
  });
  const trials = plan(run.situations, ways, repeats).map((one) => blank(run.id, one));
  await Promise.all(trials.map(store.writeTrial));
  if (kind === "full") lock(project, run.id);
  tell(run, trials);
  return run;
}

async function drive(run, trials, signal, say, again) {
  const { frozen } = run;
  const session = sessions.get(run.project);
  let reason = null;
  let failures = 0;

  const report = () => say?.(`Đang chạy: xong ${trials.filter(isDone).length}/${trials.length} lượt`);
  const lost = () => {
    session.deleted = true;
    reason = "deleted";
  };
  const keep = async (trial) => {
    if (signal.aborted) return;
    if (await store.keepTrial(trial)) tell(run, trials);
    else lost();
  };
  const keepRun = async () => {
    if (signal.aborted) return;
    run.elapsed = session.base + Date.now() - session.since;
    if (!(await store.keepRun(run))) lost();
  };
  const finished = async (trial) => {
    await keep(trial);
    await keepRun();
    report();
  };

  async function answer(trial, situation) {
    let result;
    try {
      result = await answerTrial(frozen, situation, trial.way, { signal });
    } catch (error) {
      if (signal.aborted || error?.code === "cancelled") return;
      if (!error?.code) throw error;
      if (halts(error.code)) {
        reason ??= error.code;
        return;
      }
      Object.assign(trial, { state: "failed", error: error.code, calls: error.calls ?? 0 });
      if (++failures >= FAILURES) reason ??= "failures";
      await finished(trial);
      return;
    }
    if (signal.aborted) return;
    if (result.model && !sameModel(result.model, frozen.model)) {
      reason ??= "model";
      run.stopped_model = result.model;
      return;
    }
    Object.assign(trial, result, { state: "answered" });
    await keep(trial);
  }

  async function markGroups(trial, situation) {
    const { stopped } = await gradeGroups(frozen, situation, trial, {
      grouped: run.grouped,
      signal,
      keep: () => keep(trial),
    });
    if (stopped && stopped !== "cancelled") reason ??= stopped;
    if (signal.aborted || missingMarks(frozen, situation, trial).length) return;
    await graded(trial);
  }

  async function graded(trial) {
    trial.state = "graded";
    failures = 0;
    await finished(trial);
  }

  async function mark(trial, situation) {
    if (!isLegacyRun(run)) return markGroups(trial, situation);
    const wanted = criteriaFor(frozen, situation).all.filter((one) => !trial.marks[one.id]);
    await Promise.all(
      wanted.map(async ({ id }) => {
        const { marks, errors, stopped } = await grade(frozen, situation, trial, [id], { signal });
        if (stopped && stopped !== "cancelled") reason ??= stopped;
        if (!marks[id] || signal.aborted) return;
        trial.marks[id] = errors[id] ? { ...marks[id], error: errors[id] } : marks[id];
        await keep(trial);
      }),
    );
    if (signal.aborted || !criteriaFor(frozen, situation).all.every((one) => trial.marks[one.id])) return;
    await graded(trial);
  }

  const redone = run.stopped === "failures" ? trials.filter((one) => one.state === "failed") : again ? faultsOf(trials) : [];
  for (const trial of redone) {
    if (trial.state === "failed") {
      Object.assign(trial, blank(run.id, trial));
      delete trial.trace;
    } else {
      trial.state = "answered";
      trial.marks = sound(trial.marks);
    }
    await keep(trial);
  }
  run.finished_at = null;
  run.stopped = null;
  delete run.stopped_model;
  await keepRun();
  if (session.deleted) return;
  tell(run, trials);
  report();

  const queue = trials.filter((trial) => !isDone(trial));
  let next = 0;
  const worker = async () => {
    while (!reason && !signal.aborted && next < queue.length) {
      const trial = queue[next++];
      const situation = frozen.situations.find((one) => one.id === trial.situation);
      if (trial.state === "waiting") await answer(trial, situation);
      if (trial.state === "answered" && !signal.aborted && !session.deleted) await mark(trial, situation);
    }
  };
  await Promise.all(Array.from({ length: WORKERS }, worker));
  if (signal.aborted || session.deleted) return;
  if (reason) run.stopped = reason;
  else run.finished_at = new Date().toISOString();
  await keepRun();
}

export async function continueRun(id, { signal = new AbortController().signal, say, again = false } = {}) {
  const found = await store.readRun(id);
  if (!found) return { run: null, trials: [], stopped: "deleted" };
  if (!isLegacyRun(found) && !runnableV4(found.frozen)) throw no(V4_NOT_READY);
  await ready();
  const { project } = found;
  if (sessions.has(project) || claiming.has(project)) throw no(BUSY_HERE);
  const session = { run: id, base: 0, since: Date.now() };
  claiming.set(project, session);
  let last = null;
  const leave = () => {
    if (claiming.get(project) === session) claiming.delete(project);
    if (sessions.get(project) !== session) return;
    sessions.delete(project);
    if (last) tell(last.run, last.trials);
  };
  const work = async () => {
    sessions.set(project, session);
    last = await readProgress(id);
    if (!last) return;
    const { run, trials } = last;
    session.base = run.elapsed ?? 0;
    session.since = Date.now();
    if (signal.aborted || (run.finished_at && !(again && faultsOf(trials).length))) return;
    const stopped = new Promise((resolve) => {
      signal.addEventListener(
        "abort",
        () => {
          run.elapsed = session.base + Date.now() - session.since;
          store.keepRun(run);
          leave();
          resolve();
        },
        { once: true },
      );
    });
    await Promise.race([drive(run, trials, signal, say, again), stopped]);
    if (session.deleted) last = null;
  };
  try {
    await alone(project, work);
  } finally {
    leave();
    if (!sessions.has(project)) holding.delete(project);
  }
  if (!last) return { run: null, trials: [], stopped: "deleted" };
  const { run, trials } = last;
  return { run, trials, stopped: signal.aborted ? "cancelled" : run.stopped };
}
