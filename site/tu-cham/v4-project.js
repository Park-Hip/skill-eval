export const VERSION = 4;

export const ANSWER_QUESTIONS = Object.freeze([
  Object.freeze({ id: "goal", name: "Goal", group: "Goal Completion", text: "Có ra đúng quyết định và đúng lựa chọn không?" }),
  Object.freeze({ id: "complete", name: "Complete", group: "Accuracy", text: "Có đủ mọi ý phải có không?" }),
  Object.freeze({ id: "factual", name: "Factual", group: "Accuracy", text: "Mọi thông tin và lý do có đúng với dữ liệu không?" }),
  Object.freeze({ id: "actionable", name: "Actionable", group: "Accuracy", text: "Có nói rõ việc tiếp theo và ai làm không?" }),
]);

export const MILESTONE_CHECKS = Object.freeze(["opened_all", "sums", "judge"]);
const COUNTED = new Set(["questions_between", "items_between", "words_between", "contains_all", "contains_none"]);
const EDITING = new WeakMap();
const LEGACY_FIELDS = new Set(["criteria", "milestones", "situations", "approved", "lapsed", "locked"]);
const CANONICAL_FIELDS = new Set(["version", "legacy", "forbidden", ...LEGACY_FIELDS]);
const OPTIONAL = ["sample", "fixing", "read", "fix", "requests", "seen"];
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
  if (EDITING.has(project)) return project;
  if (project.version < VERSION) return project;
  const view = project.legacy ? structuredClone(project.legacy) : {
    ...structuredClone(project),
    criteria: [],
    milestones: structuredClone(project.milestones),
    situations: project.situations.map((one) => ({
      ...structuredClone(one),
      data: one.files.map((file) => `${file.path}\n${file.text}`).join("\n\n"),
      answer: "",
      ending: one.decision?.ending ?? "",
    })),
  };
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
  if (!EDITING.get(project)?.legacy) return null;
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
  if (!legacy) return canonical;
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
    });
  });
  canonical.approved.contract = legacy.approved.contract;
  canonical.legacy = legacy;
  EDITING.set(project, canonical);
  return canonical;
}

export const isLegacyRun = (run) => (run?.frozen?.version ?? 3) < VERSION;
export const sameScoring = (before, after) => isLegacyRun(before) === isLegacyRun(after);
export const isLegacyEditing = (project) => project.version < VERSION || Boolean(EDITING.get(project)?.legacy);
