const POINTS = { pass: 2, partial: 1, fail: 0 };
const WEIGHT = { required: 2, nice: 1, forbidden: 0 };
const NO_SKILL = "none";
const SCORED_LAYERS = ["outcome", "quality"];
const RESULTS = ["passed", "failed", "broken", "unclear", "error", "pending"];
const MILESTONE_COUNTS = { pass: "passed", fail: "failed", broken: "broken", not_proven: "notProven", unclear: "unclear" };
const RESULT_ORDER = ["broken", "failed", "error", "pending", "unclear", "passed"];
const MILESTONE_ORDER = ["broken", "fail", "unclear", "not_proven", "pass"];
const GROUPS = ["normal", "boundary", "violation", "missing", "no_valid"];
const CONTRACT_REQUIREMENTS = "contract.requirements.";

export function shown(exact) {
  return exact === null ? null : { exact, shown: Math.round(exact + 1e-9) };
}

const sum = (list) => list.reduce((total, one) => total + one, 0);
const mean = (list) => (list.length ? sum(list) / list.length : null);
const percent = (part, whole) => shown(whole ? (part / whole) * 100 : null);
export const appliesTo = (one, ending) => !one.endings || one.endings.includes(ending);
export const isBlank = (trial) => !trial.answer?.trim() && !(trial.files ?? []).some((file) => file.text?.trim());

function markOf(criterion, trial, noAnswer, unclear) {
  if (unclear.includes(criterion.id)) return { mark: "unclear" };
  if (noAnswer) return { mark: criterion.kind === "forbidden" ? "pass" : "fail" };
  const found = trial.marks?.[criterion.id];
  const known = found && Object.hasOwn(POINTS, found.mark) && !(criterion.kind === "forbidden" && found.mark === "partial");
  return { ...found, mark: known ? found.mark : "unclear" };
}

export function milestoneMark(proofs) {
  const failed = proofs.filter((one) => one.mark === "fail" || (one.mark === "partial" && one.kind === "required"));
  if (failed.some((one) => one.kind === "forbidden")) return "broken";
  if (failed.length) return "fail";
  if (!proofs.length) return "not_proven";
  return proofs.some((one) => one.mark === "unclear") ? "unclear" : "pass";
}

function tally(criteria, marks) {
  const counted = criteria.filter((one) => WEIGHT[one.kind] && marks[one.id].mark !== "unclear");
  return {
    points: sum(counted.map((one) => POINTS[marks[one.id].mark] * WEIGHT[one.kind])),
    max: sum(counted.map((one) => POINTS.pass * WEIGHT[one.kind])),
  };
}

function resultOf(criteria, marks) {
  const has = (test) => criteria.some((one) => test(one.kind, marks[one.id].mark));
  if (has((kind, mark) => kind === "forbidden" && mark === "fail")) return "broken";
  if (has((kind, mark) => kind === "required" && (mark === "fail" || mark === "partial"))) return "failed";
  return has((kind, mark) => mark === "unclear") ? "unclear" : "passed";
}

export function scoreTrial(project, trial) {
  const base = {
    id: trial.id,
    situation: trial.situation,
    way: trial.way,
    repeat: trial.repeat,
    state: trial.state,
  };
  if (trial.state !== "graded") {
    const result = trial.state === "failed" ? "error" : "pending";
    return { ...base, result, noAnswer: false, points: null, max: null, score: null, marks: {}, milestones: {}, layers: {} };
  }
  const { ending } = project.situations.find((one) => one.id === trial.situation);
  const criteria = project.criteria.filter((one) => appliesTo(one, ending));
  const noAnswer = isBlank(trial);
  const unclear = project.pilot?.unclear ?? [];
  const marks = Object.fromEntries(criteria.map((one) => [one.id, markOf(one, trial, noAnswer, unclear)]));
  const milestones = Object.fromEntries(
    project.milestones
      .filter((milestone) => appliesTo(milestone, ending))
      .map((milestone) => {
        const proofs = criteria.filter((one) => one.milestones?.includes(milestone.id));
        const computed = () => milestoneMark(proofs.map((one) => ({ kind: one.kind, mark: marks[one.id].mark })));
        return [milestone.id, trial.milestones?.[milestone.id] ?? computed()];
      }),
  );
  const { points, max } = tally(criteria, marks);
  const result = resultOf(criteria, marks);
  const layers = Object.fromEntries(
    SCORED_LAYERS.map((layer) => {
      const own = tally(criteria.filter((one) => one.layer === layer), marks);
      return [layer, percent(own.points, own.max)];
    }),
  );
  const score = result === "broken" ? shown(0) : percent(points, max);
  return { ...base, result, noAnswer, points, max, score, marks, milestones, layers };
}

function averaged(cells, valueOf) {
  const perSituation = [];
  for (const cell of cells) {
    const graded = cell.filter((trial) => trial.state === "graded");
    if (!graded.length) return null;
    const value = mean(graded.map(valueOf).filter((one) => one !== null));
    if (value !== null) perSituation.push(value);
  }
  return shown(mean(perSituation));
}

function countsOf(trials, expected) {
  const counts = Object.fromEntries(RESULTS.map((result) => [result, 0]));
  for (const trial of trials) counts[trial.result]++;
  const graded = trials.filter((trial) => trial.state === "graded").length;
  return { ...counts, graded, expected, complete: expected > 0 && graded === expected };
}

const last = (value) => value ?? Number.POSITIVE_INFINITY;
const severity = (trial) => RESULT_ORDER.indexOf(trial.result);

function worstFirst(trials, ...measures) {
  const by = measures.length ? measures : [severity, (trial) => last(trial.score?.exact)];
  return [...trials]
    .sort((a, b) => by.reduce((found, of) => found || Math.sign(of(a) - of(b)) || 0, 0))
    .map((trial) => trial.id);
}

export function conclusionOf({ broken, failed, unclear, complete }) {
  if (broken) return "do_not_use";
  if (failed) return "fix";
  return unclear || !complete ? "inconclusive" : "suitable";
}

function medianOf(times) {
  const sorted = [...times].sort((a, b) => a - b);
  const middle = sorted.length >> 1;
  if (!sorted.length) return null;
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function summaryOf(way, situations, cells, repeats, raw) {
  const trials = cells.flat();
  const graded = trials.filter((trial) => trial.state === "graded");
  const counts = countsOf(trials, situations.length * repeats);
  const scores = situations
    .map((situation) => ({ situation: situation.id, score: situation.ways[way].score }))
    .filter((one) => one.score);
  const lowest = scores.reduce((low, one) => (!low || one.score.exact < low.score.exact ? one : low), null);
  return {
    ...counts,
    score: averaged(cells, (trial) => trial.score?.exact ?? null),
    lowest,
    faulty: counts.broken + counts.failed,
    conclusion: conclusionOf(counts),
    unclearMarks: sum(graded.map((trial) => Object.values(trial.marks).filter((one) => one.mark === "unclear").length)),
    trials: worstFirst(trials),
    unclearIn: worstFirst(graded.filter((trial) => Object.values(trial.marks).some((one) => one.mark === "unclear"))),
    opened: graded.filter((trial) => raw.get(trial.id).opened === true).length,
    openKnown: graded.filter((trial) => typeof raw.get(trial.id).opened === "boolean").length,
    notOpened: graded.filter((trial) => raw.get(trial.id).opened === false).map((trial) => trial.id),
    cutShort: graded.filter((trial) => raw.get(trial.id).cut_short).length,
    median: medianOf(
      graded.filter((trial) => !trial.noAnswer && raw.get(trial.id).ms != null).map((trial) => raw.get(trial.id).ms),
    ),
  };
}

function milestoneOf(milestone, trials) {
  const counts = Object.fromEntries(Object.values(MILESTONE_COUNTS).map((name) => [name, 0]));
  const marks = trials.map((trial) => trial.milestones[milestone.id]).filter(Boolean);
  for (const mark of marks) counts[MILESTONE_COUNTS[mark]]++;
  const applicable = trials.filter((trial) => trial.milestones[milestone.id]);
  const worst = worstFirst(applicable, (trial) => MILESTONE_ORDER.indexOf(trial.milestones[milestone.id]), severity);
  return { ...counts, total: marks.length, score: percent(counts.passed, marks.length), trials: worst };
}

const milestoneShare = (trial) => {
  const marks = Object.values(trial.milestones);
  return marks.length ? (marks.filter((mark) => mark === "pass").length / marks.length) * 100 : null;
};

const firstWorst = (a, b) => b.forbidden - a.forbidden || b.repeated - a.repeated || b.count - a.count;

function errorsOf(criteria, situations, cells, repeats) {
  return criteria
    .map((criterion) => {
      const hits = cells.map((cell) =>
        cell.filter((trial) => ["fail", "partial"].includes(trial.marks[criterion.id]?.mark)),
      );
      const trials = hits.flat().map((trial) => {
        const { mark, said = null, quote = null } = trial.marks[criterion.id];
        return { id: trial.id, mark, said, quote, noAnswer: trial.noAnswer };
      });
      return {
        criterion: criterion.id,
        name: criterion.name,
        kind: criterion.kind,
        layer: criterion.layer,
        forbidden: criterion.kind === "forbidden",
        repeated: hits.some((hit) => hit.length > 1 && hit.length * 3 >= repeats * 2),
        count: trials.length,
        situations: hits.flatMap((hit, i) => (hit.length ? [{ situation: situations[i].id, count: hit.length }] : [])),
        trials,
      };
    })
    .filter((error) => error.count)
    .sort(firstWorst);
}

export function verdictBetween(left, right) {
  const verdict = (code, winner = null, by = null) => ({ code, winner: winner?.way ?? null, by });
  if (!left.complete || !right.complete) return verdict("incomplete");
  if (left.broken && right.broken) return verdict("neither");
  if (left.broken || right.broken) return verdict("clean", left.broken ? right : left);
  if (!left.score || !right.score) return verdict("no_score");
  const gap = left.score.shown - right.score.shown;
  return gap ? verdict("higher", gap > 0 ? left : right, Math.abs(gap)) : verdict("equal");
}

function comparisonOf(left, right, report) {
  const row = (id, mine, theirs, better = 1) => {
    if (mine === null || theirs === null) return { id, left: mine, right: theirs, ahead: null, by: null };
    const gap = (mine - theirs) * better;
    const ahead = gap > 0 ? left : gap < 0 ? right : null;
    return { id, left: mine, right: theirs, ahead, by: Math.abs(mine - theirs) };
  };
  const scores = (id, mine, theirs) => row(id, mine?.shown ?? null, theirs?.shown ?? null);
  const fewer = (id, mine, theirs) => row(id, mine, theirs, -1);
  const summary = (way) => report.ways[way];
  const sides = [left, right];

  const found = Object.fromEntries(sides.map((way) => [way, new Map(report.errors[way].map((one) => [one.criterion, one]))]));
  const faulted = report.criteria
    .map((criterion) => {
      const pair = sides.map((way) => found[way].get(criterion.id));
      return {
        id: criterion.id,
        forbidden: criterion.kind === "forbidden",
        repeated: pair.some((one) => one?.repeated),
        count: sum(pair.map((one) => one?.count ?? 0)),
        pair: pair.map((one) => one?.count ?? 0),
      };
    })
    .filter((one) => one.count)
    .sort(firstWorst);

  const layers = [
    fewer("compliance", summary(left).broken, summary(right).broken),
    ...["outcome", "process", "quality"].map((layer) =>
      scores(layer, report.layers[layer][left], report.layers[layer][right]),
    ),
  ];
  const won = sides.map((way) => layers.filter((one) => one.ahead === way).length);

  return {
    left,
    right,
    overall: verdictBetween({ way: left, ...summary(left) }, { way: right, ...summary(right) }),
    errors: {
      rows: faulted.map((one) => fewer(one.id, ...one.pair)),
      total: fewer("faulty", summary(left).faulty, summary(right).faulty),
    },
    situations: {
      rows: report.situations.map((one) => scores(one.id, one.ways[left].score, one.ways[right].score)),
      total: scores("score", summary(left).score, summary(right).score),
    },
    milestones: {
      rows: report.milestones.map(({ id, ways }) => {
        const same = ways[left].total === ways[right].total;
        return row(id, same ? ways[left].passed : null, same ? ways[right].passed : null);
      }),
      total: scores("milestones", report.layers.process[left], report.layers.process[right]),
    },
    layers: { rows: layers, total: row("layers_won", ...won) },
  };
}

const itemOf = (path) => path.split(".").slice(0, path.startsWith(CONTRACT_REQUIREMENTS) ? 3 : 2).join(".");

function kindOfItem(item) {
  if (item.startsWith(CONTRACT_REQUIREMENTS)) return "requirement";
  const [root] = item.split(".");
  return { contract: "contract", milestones: "milestone", criteria: "criterion", situations: "situation" }[root];
}

export function writtenItems(written) {
  const items = new Map();
  for (const [path, author] of Object.entries(written ?? {})) {
    const item = itemOf(path);
    if (!kindOfItem(item)) continue;
    items.set(item, (items.get(item) ?? new Set()).add(author));
  }
  const none = () => ({ ai: 0, ai_edited: 0, mentor: 0 });
  const total = none();
  const byKind = Object.fromEntries(
    ["contract", "requirement", "milestone", "criterion", "situation"].map((kind) => [kind, none()]),
  );
  for (const [item, authors] of items) {
    const [only] = authors;
    const author = authors.size === 1 ? only : "ai_edited";
    total[author]++;
    byKind[kindOfItem(item)][author]++;
  }
  return { total, byKind };
}

export function agreementOf(pilot) {
  if (!pilot?.mentor) return null;
  const against = (marks) => {
    let same = 0;
    let total = 0;
    for (const [trial, mine] of Object.entries(pilot.mentor)) {
      for (const [criterion, mark] of Object.entries(mine)) {
        const theirs = marks?.[trial]?.[criterion]?.mark;
        if (mark === "unsure" || !theirs) continue;
        total++;
        if (theirs === mark) same++;
      }
    }
    return { same, total };
  };
  return { first: against(pilot.ai_first), now: against(pilot.ai_now) };
}

function trustOf(project, concluding) {
  const tried = new Set(concluding.map((one) => one.group));
  return {
    written: writtenItems(project.written),
    agreement: agreementOf(project.pilot),
    unclearCriteria: [...(project.pilot?.unclear ?? [])],
    missingGroups: GROUPS.filter((group) => !tried.has(group)),
  };
}

export function scoreRun(run, trials) {
  const project = run.frozen;
  const { repeats } = run;
  const concluding = project.situations.filter((one) => one.use === "conclude");
  const counted = new Set(concluding.map((one) => one.id));
  const raw = new Map(
    trials.filter((one) => counted.has(one.situation) && run.ways.includes(one.way)).map((one) => [one.id, one]),
  );
  const scored = [...raw.values()].map((trial) => scoreTrial(project, trial));
  const cellsOf = Object.fromEntries(
    run.ways.map((way) => [
      way,
      concluding.map((situation) =>
        scored
          .filter((trial) => trial.way === way && trial.situation === situation.id)
          .sort((a, b) => a.repeat - b.repeat),
      ),
    ]),
  );
  const byWay = (make) => Object.fromEntries(run.ways.map((way) => [way, make(way, cellsOf[way])]));

  const situations = concluding.map((situation, i) => ({
    id: situation.id,
    title: situation.title,
    group: situation.group,
    ending: situation.ending,
    ways: byWay((way, cells) => ({
      ...countsOf(cells[i], repeats),
      score: averaged([cells[i]], (trial) => trial.score?.exact ?? null),
      trials: cells[i].map((trial) => trial.id),
      worst: worstFirst(cells[i]),
    })),
  }));

  const report = {
    order: [...run.ways],
    trials: Object.fromEntries(scored.map((trial) => [trial.id, trial])),
    criteria: project.criteria.map(({ id, name, kind, layer }) => ({ id, name, kind, layer })),
    situations,
    ways: byWay((way, cells) => summaryOf(way, situations, cells, repeats, raw)),
    milestones: project.milestones.map((milestone) => ({
      id: milestone.id,
      name: milestone.name,
      ways: byWay((way, cells) => milestoneOf(milestone, cells.flat())),
    })),
    errors: byWay((way, cells) => errorsOf(project.criteria, situations, cells, repeats)),
    trust: trustOf(project, concluding),
  };
  report.layers = {
    compliance: byWay((way) => {
      const { broken, expected } = report.ways[way];
      return { broken, total: expected };
    }),
    outcome: byWay((way, cells) => averaged(cells, (trial) => trial.layers.outcome?.exact ?? null)),
    process: byWay((way, cells) => averaged(cells, milestoneShare)),
    quality: byWay((way, cells) => averaged(cells, (trial) => trial.layers.quality?.exact ?? null)),
    efficiency: byWay((way) => report.ways[way].median),
  };

  const layerWorst = (valueOf) =>
    byWay((way, cells) =>
      worstFirst(
        cells.flat().filter((trial) => trial.state === "graded"),
        (trial) => last(valueOf(trial)),
        severity,
      ),
    );
  report.worst = {
    outcome: layerWorst((trial) => trial.layers.outcome?.exact),
    process: layerWorst(milestoneShare),
    quality: layerWorst((trial) => trial.layers.quality?.exact),
  };
  const skills = run.ways.filter((way) => way !== NO_SKILL);
  const lowestOf = (one) => Math.min(...skills.map((way) => last(one.ways[way].score?.exact)));
  report.weakest = [...situations].sort((a, b) => Math.sign(lowestOf(a) - lowestOf(b)) || 0).map((one) => one.id);

  const other = run.ways.includes("b") ? "b" : NO_SKILL;
  report.comparison = run.ways.includes("a") && run.ways.includes(other) ? comparisonOf("a", other, report) : null;
  return report;
}
