export const VERSION = 4;

export const ANSWER_QUESTIONS = Object.freeze([
  Object.freeze({ id: "goal", name: "Goal", group: "Goal Completion", text: "Có ra đúng quyết định và đúng lựa chọn không?" }),
  Object.freeze({ id: "complete", name: "Complete", group: "Accuracy", text: "Có đủ mọi ý phải có không?" }),
  Object.freeze({ id: "factual", name: "Factual", group: "Accuracy", text: "Mọi thông tin và lý do có đúng với dữ liệu và quy định không?" }),
  Object.freeze({ id: "actionable", name: "Actionable", group: "Accuracy", text: "Có nói rõ việc tiếp theo và ai làm không?" }),
]);

export const MILESTONE_CHECKS = Object.freeze(["opened_all", "sums", "judge"]);
const COUNTED = new Set(["questions_between", "items_between", "words_between", "contains_all", "contains_none"]);
const EDITING = new WeakMap();
const LEGACY_FIELDS = new Set(["criteria", "milestones", "situations", "approved", "lapsed", "locked"]);
const CANONICAL_FIELDS = new Set(["version", "legacy", "forbidden", ...LEGACY_FIELDS]);
const OPTIONAL = ["sample", "fixing", "read", "fix", "requests", "seen"];
const KEPT_ANSWER = "Y1";
export const DEFAULT_CHECK = "judge";
const same = (left, right) => JSON.stringify(left) === JSON.stringify(right);

function bansOf(project) {
  const criteria = (project.criteria ?? []).filter((one) => one.kind === "forbidden");
  const known = new Set(criteria.map((one) => one.from).filter(Boolean));
  const bans = criteria.map(({ kind, layer, levels, ...one }) => ({
    ...structuredClone(one),
    levels: { pass: levels?.pass ?? "", fail: levels?.fail ?? "" },
  }));
  for (const requirement of project.contract.requirements ?? []) {
    if (requirement.kind !== "forbidden" || known.has(requirement.id)) continue;
    bans.push({ id: requirement.id, name: requirement.text, from: requirement.id, levels: { pass: "", fail: "" } });
  }
  return bans;
}

function completeChecks(project, ending) {
  return (project.criteria ?? [])
    .filter((one) => one.kind === "required" && COUNTED.has(one.check?.name) && (!one.endings || one.endings.includes(ending)))
    .map((one) => ({
      id: one.id,
      text: one.name,
      check: { name: one.check.name, value: structuredClone(one.check.value) },
    }));
}

function mustHaveAfter(kept, before, after) {
  const derived = new Set(before.map((one) => one.id));
  const refreshed = after.flatMap((one) =>
    same(before.find((old) => old.id === one.id), one) ? kept.filter((item) => item.id === one.id) : [one],
  );
  return [...refreshed, ...apart(kept.filter((one) => !derived.has(one.id)), refreshed)];
}

function apart(own, others) {
  const taken = new Set([...others, ...own].map((one) => one.id));
  const clashing = new Set(others.map((one) => one.id));
  return own.map((one) => {
    if (!clashing.has(one.id)) return one;
    let number = 2;
    while (taken.has(`${one.id}-${number}`)) number++;
    taken.add(`${one.id}-${number}`);
    return { ...one, id: `${one.id}-${number}` };
  });
}

function situationOf(one) {
  const { data, answer, ending, ...rest } = structuredClone(one);
  return {
    ...rest,
    files: rest.files ?? (data ? [{ path: "du-lieu.txt", text: data }] : []),
    decision: rest.decision ?? null,
    must_have: rest.must_have ?? [],
    needs: rest.needs ?? [],
    sums: rest.sums ?? null,
  };
}

export function migrateProject(project) {
  if (project.version >= VERSION) return project;
  const legacy = structuredClone(project);
  const { criteria, ...rest } = structuredClone(project);
  const migrated = {
    ...rest,
    version: VERSION,
    actionable: null,
    forbidden: bansOf(project),
    milestones: project.milestones.map((one) => ({ ...structuredClone(one), check: one.check ?? null })),
    situations: project.situations.map(situationOf),
    legacy,
    approved: { ...project.approved, milestones: null, situations: null },
    lapsed: { ...project.lapsed, milestones: true, situations: true },
    locked: null,
  };
  for (const one of migrated.situations) {
    const source = project.situations.find((old) => old.id === one.id);
    one.must_have = completeChecks(project, source.ending);
  }
  return migrated;
}

export function editingProject(project) {
  if (EDITING.has(project) || !project.legacy) return project;
  const view = structuredClone(project.legacy);
  for (const [key, value] of Object.entries(project)) {
    if (!CANONICAL_FIELDS.has(key)) view[key] = structuredClone(value);
  }
  for (const key of OPTIONAL) if (!Object.hasOwn(project, key)) delete view[key];
  view.version = VERSION;
  EDITING.set(view, project);
  return view;
}

export function syncEditingProject(target, fresh) {
  const canonical = EDITING.get(fresh);
  if (canonical) EDITING.set(target, canonical);
}

export function legacySnapshot(project) {
  if (project.version < VERSION) return structuredClone(project);
  if (!EDITING.has(project)) return null;
  const { actionable, ...rubric } = structuredClone(project);
  return { ...rubric, version: VERSION - 1 };
}

export function storedProject(project) {
  const before = EDITING.get(project);
  if (!before) return project;
  const canonical = structuredClone(before);
  const legacy = legacySnapshot(project);
  for (const key of new Set([...Object.keys(canonical), ...Object.keys(project)])) {
    if (CANONICAL_FIELDS.has(key)) continue;
    if (Object.hasOwn(project, key)) canonical[key] = structuredClone(project[key]);
    else delete canonical[key];
  }
  const bans = bansOf(legacy);
  if (!same(bansOf(before.legacy), bans)) canonical.forbidden = bans;
  canonical.milestones = legacy.milestones.map((one) => {
    const old = before.legacy.milestones.find((item) => item.id === one.id);
    const converted = canonical.milestones.find((item) => item.id === one.id);
    return { ...structuredClone(one), check: same(old, one) ? (converted?.check ?? null) : null };
  });
  canonical.situations = legacy.situations.map((one) => {
    const old = before.legacy.situations.find((item) => item.id === one.id);
    const converted = canonical.situations.find((item) => item.id === one.id);
    if (same(old, one) && same(before.legacy.criteria, legacy.criteria)) return structuredClone(converted);
    const fresh = situationOf(one);
    const checks = completeChecks(legacy, one.ending);
    if (!old || !converted) return { ...fresh, must_have: checks };
    const files = old.data === one.data ? converted.files : fresh.files;
    const answered = old.answer === one.answer && old.ending === one.ending;
    return structuredClone({
      ...fresh,
      files,
      decision: answered ? converted.decision : null,
      must_have: answered ? mustHaveAfter(converted.must_have, completeChecks(before.legacy, old.ending), checks) : checks,
      needs: converted.needs.filter((path) => files.some((file) => file.path === path)),
      sums: answered && old.data === one.data ? (converted.sums ?? null) : null,
    });
  });
  canonical.approved.contract = legacy.approved.contract;
  canonical.legacy = legacy;
  EDITING.set(project, canonical);
  return canonical;
}

const MOVED = [
  [/^criteria\.(.+)$/, "forbidden.$1"],
  [/^(situations\.\w+)\.data$/, "$1.files.0.text"],
  [/^(situations\.\w+)\.answer$/, `$1.must_have.${KEPT_ANSWER}.text`],
];

function movedPath(path) {
  const [from, to] = MOVED.find(([pattern]) => pattern.test(path)) ?? [];
  return from ? path.replace(from, to) : path;
}

const holds = (project, path) => {
  const step = (node, key) => (Array.isArray(node) ? (node.find((one) => one?.id === key) ?? node[key]) : node?.[key]);
  return path.split(".").reduce(step, project) !== undefined;
};

function answeredAgain(situation, before) {
  if (situation.decision) return situation;
  const kept = before.answer?.trim() ? [{ id: KEPT_ANSWER, text: before.answer, check: null }] : [];
  return { ...situation, decision: { ending: before.ending, choice: "" }, must_have: [...kept, ...situation.must_have] };
}

export function adoptNewScoring(project) {
  const { legacy, ...fresh } = structuredClone(storedProject(project));
  fresh.situations = fresh.situations.map((one) => answeredAgain(one, legacy.situations.find((old) => old.id === one.id)));
  fresh.actionable ??= true;
  fresh.milestones = fresh.milestones.map((one) => ({ ...one, check: one.check ?? { name: DEFAULT_CHECK } }));
  const written = Object.entries(fresh.written).map(([path, by]) => [movedPath(path), by]);
  fresh.written = Object.fromEntries(written.filter(([path]) => holds(fresh, path)));
  Object.assign(fresh, { seen: [], locked: null, lapsed: { ...fresh.lapsed, milestones: true, situations: true } });
  Object.assign(fresh.approved, { milestones: null, situations: null });
  EDITING.delete(project);
  for (const key of Object.keys(project)) delete project[key];
  Object.assign(project, fresh);
}

export const isLegacyRun = (run) => (run?.frozen?.version ?? 3) < VERSION;
export const sameScoring = (before, after) => isLegacyRun(before) === isLegacyRun(after);
export const isLegacyEditing = (project) => project.version < VERSION || EDITING.has(project);

const filled = (value) => typeof value === "string" && value.trim() !== "";
const distinct = (values) => values.every(filled) && new Set(values).size === values.length;
const listed = (list) => Array.isArray(list) && distinct(list.map((one) => one?.id));

function checkable(check) {
  if (!check) return true;
  if (!COUNTED.has(check.name)) return false;
  if (check.name.startsWith("contains")) return Array.isArray(check.value) && check.value.length > 0 && check.value.every(filled);
  return Array.isArray(check.value) && check.value.length === 2 && check.value.every(Number.isFinite);
}

export const decidesFigure = (decision) => /(?<![\p{L}\p{N}.,_/-])\d/u.test(decision?.choice ?? "");

export const anchored = (item, situation) => {
  const file = situation.files?.find((one) => one.path === item?.path);
  return Boolean(file && plain(item.quote) && plain(file.text).includes(plain(item.quote)));
};

const expected = (situation, sum) =>
  filled(sum?.name) &&
  Array.isArray(sum.items) &&
  sum.items.length > 0 &&
  sum.items.every((item) => Number.isFinite(item?.value) && anchored(item, situation));

function specified(situation, project) {
  const { decision, files, must_have: items } = situation;
  return (
    filled(situation.prompt) &&
    project.endings.some((one) => one.id === decision?.ending) &&
    typeof decision.choice === "string" &&
    Array.isArray(files) &&
    files.length > 0 &&
    distinct(files.map((file) => file?.path)) &&
    files.every((file) => typeof file.text === "string") &&
    listed(items) &&
    items.length > 0 &&
    items.every((one) => filled(one.text) && checkable(one.check))
  );
}

function measurable(milestone, project) {
  if (!filled(milestone.name) || !Array.isArray(milestone.endings)) return false;
  if (!MILESTONE_CHECKS.includes(milestone.check?.name)) return false;
  const applied = project.situations.filter((one) => milestone.endings.includes(one.decision.ending));
  if (milestone.check.name === "opened_all")
    return applied.every(
      (one) => one.needs?.length > 0 && one.needs.every((path) => one.files.some((file) => file.path === path)),
    );
  if (milestone.check.name === "sums")
    return applied.every((one) => one.sums?.length > 0 && one.sums.every((sum) => expected(one, sum)));
  return true;
}

export const needsCheck = (project, situation, name) =>
  project.milestones.some((one) => one.check?.name === name && one.endings?.includes(situation.decision?.ending));

export function openAllByDefault(project) {
  for (const one of project.situations)
    if (!one.needs.length && needsCheck(project, one, "opened_all")) one.needs = one.files.map((file) => file.path).filter(filled);
}

export function missingSums(project) {
  for (const milestone of project?.milestones ?? []) {
    if (milestone.check?.name !== "sums") continue;
    const situation = project.situations?.find((one) => milestone.endings?.includes(one.decision?.ending) && !one.sums?.length);
    if (situation) return { milestone, situation };
  }
  return null;
}

export function unfoundFigure(project) {
  for (const milestone of project?.milestones ?? []) {
    if (milestone.check?.name !== "sums") continue;
    for (const situation of project.situations ?? []) {
      if (!milestone.endings?.includes(situation.decision?.ending)) continue;
      for (const sum of situation.sums ?? []) {
        const item = sum?.items?.find((one) => !anchored(one, situation));
        if (item) return { milestone, situation, sum, item };
      }
    }
  }
  return null;
}

export function runnableV4(project) {
  if (project?.version !== VERSION || project.legacy) return false;
  if (!["contract", "milestones", "situations"].every((part) => project.approved?.[part])) return false;
  if (typeof project.actionable !== "boolean") return false;
  if (!["endings", "forbidden", "milestones", "situations"].every((name) => listed(project[name]))) return false;
  if (!project.situations.length || !project.forbidden.every((one) => filled(one.name))) return false;
  if (!project.situations.every((one) => specified(one, project))) return false;
  return project.milestones.every((one) => measurable(one, project));
}
