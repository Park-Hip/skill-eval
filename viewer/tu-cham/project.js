const VERSION = 2;
export const PARTS = ["contract", "milestones", "situations"];
export const RUN = "run";
export const WRITTEN = { ai: "AI soạn", ai_edited: "AI soạn, bạn đã sửa", mentor: "Bạn viết" };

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
    dimensions: [],
    endings: [],
    milestones: [],
    criteria: [],
    situations: [],
    written: {},
    approved: { contract: null, milestones: null, situations: null },
    lapsed: {},
    locked: null,
    ran: null,
  };
}

export function upgraded(project) {
  if (project.version === VERSION) return project;
  for (const { id } of project.situations.filter((one) => one.use === "tune")) removeItem(project, "situations", id);
  for (const one of project.situations) delete one.use;
  delete project.pilot;
  delete project.approved.ruler;
  delete project.lapsed?.ruler;
  return Object.assign(project, { version: VERSION, locked: null, ran: null });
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

export function nextId(list, prefix) {
  const used = list.map((one) => Number(one.id.slice(prefix.length)) || 0);
  return `${prefix}${Math.max(0, ...used) + 1}`;
}
