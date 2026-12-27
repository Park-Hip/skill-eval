import { VERSION, migrateProject } from "./v4-project.js";

export {
  ANSWER_QUESTIONS,
  DEFAULT_CHECK,
  MILESTONE_CHECKS,
  VERSION,
  adoptNewScoring,
  anchored,
  editingProject,
  isLegacyEditing,
  isLegacyRun,
  legacySnapshot,
  missingSums,
  needsCheck,
  openAllByDefault,
  runnableV4,
  sameScoring,
  storedProject,
  syncEditingProject,
  unfoundFigure,
} from "./v4-project.js";
export const PARTS = ["contract", "milestones", "situations"];
export const RUN = "run";
export const WRITTEN = { ai: "AI soạn", ai_edited: "AI soạn, bạn đã sửa", mentor: "Bạn viết" };

export const LEVELS = { easy: "Dễ", medium: "Vừa", hard: "Khó" };

export const MODELS = {
  "claude-haiku-5-5": "Haiku 5.5",
  "claude-sonnet-5-6": "Sonnet 5.6",
  "claude-opus-5-6": "Opus 5.6",
};

export function modelName(id) {
  if (MODELS[id]) return MODELS[id];
  const [family, ...version] = String(id).replace(/^claude-/, "").split("-");
  return `${family.charAt(0).toUpperCase()}${family.slice(1)} ${version.join(".")}`.trim();
}

const PART_OF = {
  contract: "contract",
  endings: "milestones",
  milestones: "milestones",
  criteria: "milestones",
  forbidden: "milestones",
  actionable: "milestones",
  situations: "situations",
};

export function emptyProject(name) {
  const now = new Date().toISOString();
  return {
    version: VERSION,
    id: crypto.randomUUID(),
    name,
    created_at: now,
    updated_at: now,
    model: "claude-haiku-5-5",
    makes_files: false,
    skills: [],
    interview: { job: "", good: "", mistakes: "", never: "" },
    contract: { goal: "", input: "", output: "", requirements: [], exceptions: "", duties: "", evidence: "" },
    actionable: true,
    endings: [],
    forbidden: [],
    milestones: [],
    situations: [],
    written: {},
    approved: { contract: null, milestones: null, situations: null },
    lapsed: {},
    locked: null,
    ran: null,
  };
}

const DIMENSIONS = {
  steps: "số bước",
  branches: "nhánh và phụ thuộc",
  missing: "thông tin thiếu",
  systems: "số hệ thống",
  changes: "biến động trạng thái",
};

export function withLevel(situation) {
  if (!situation.complexity) return situation;
  const { complexity, ...rest } = situation;
  const level = Object.keys(LEVELS).findLast((one) => Object.values(complexity).includes(one)) ?? "easy";
  const reasons = Object.keys(DIMENSIONS).filter((name) => complexity[name] === level);
  const why = level === "easy" ? "" : `Khó ở: ${reasons.map((name) => DIMENSIONS[name]).join(", ")}.`;
  return { ...rest, level, level_why: why };
}

function withoutPilot(project) {
  for (const { id } of project.situations.filter((one) => one.use === "tune")) removeItem(project, "situations", id);
  for (const one of project.situations) delete one.use;
  delete project.pilot;
  delete project.approved.ruler;
  delete project.lapsed?.ruler;
  Object.assign(project, { locked: null, ran: null });
}

export function upgraded(project) {
  if (project.version === VERSION && !Object.hasOwn(project, "actionable")) return { ...project, actionable: null };
  if (project.version >= VERSION) return project;
  const old = structuredClone(project);
  if (old.version === 1) withoutPilot(old);
  delete old.dimensions;
  for (const path of within(old, "dimensions")) delete old.written[path];
  return migrateProject({ ...old, version: VERSION - 1, situations: old.situations.map(withLevel) });
}

export const partOf = (path) => PART_OF[path.split(".")[0]] ?? null;

export function markChanged(project, part) {
  if (!part) return;
  const lapse = (one) => (project.lapsed = { ...project.lapsed, [one]: true });
  for (const one of part === RUN ? [] : PARTS.slice(PARTS.indexOf(part))) {
    if (!project.approved[one]) continue;
    project.approved[one] = null;
    lapse(one);
  }
  if (!project.locked) return;
  project.locked = null;
  lapse(RUN);
}

export function lock(project, run) {
  project.locked = run;
  delete project.lapsed?.[RUN];
}

export function approve(project, part) {
  project.approved[part] = new Date().toISOString();
  delete project.lapsed?.[part];
}

export const approvedAll = (project) => PARTS.every((part) => Boolean(project.approved[part]));

const child = (node, key) => (Array.isArray(node) ? (node.find((one) => one?.id === key) ?? node[key]) : node?.[key]);

export const valueAt = (project, path) => path.split(".").reduce(child, project);

function setAt(project, path, value) {
  const keys = path.split(".");
  const last = keys.pop();
  keys.reduce(child, project)[last] = value;
}

export function editByMentor(project, path, value) {
  setAt(project, path, value);
  const before = project.written[path];
  project.written[path] = before === "ai" || before === "ai_edited" ? "ai_edited" : "mentor";
}

export function draftByAi(project, path, value) {
  setAt(project, path, value);
  project.written[path] = "ai";
}

const within = (project, path) => Object.keys(project.written).filter((one) => one === path || one.startsWith(`${path}.`));

export const touchedByMentor = (project, path) => within(project, path).some((one) => project.written[one] !== "ai");

export function removeItem(project, path, id) {
  const list = valueAt(project, path);
  list.splice(0, list.length, ...list.filter((one) => one.id !== id));
  for (const one of within(project, `${path}.${id}`)) delete project.written[one];
}

export function removeAt(project, path, index) {
  valueAt(project, path).splice(index, 1);
  const moved = (one) => {
    if (!one.startsWith(`${path}.`)) return one;
    const [at, ...rest] = one.slice(path.length + 1).split(".");
    return Number(at) > index ? [path, Number(at) - 1, ...rest].join(".") : one;
  };
  const gone = `${path}.${index}.`;
  const kept = Object.entries(project.written).filter(([one]) => !one.startsWith(gone));
  project.written = Object.fromEntries(kept.map(([one, by]) => [moved(one), by]));
}

export function nextId(list, prefix) {
  const used = list.map((one) => Number(one.id.slice(prefix.length)) || 0);
  return `${prefix}${Math.max(0, ...used) + 1}`;
}
