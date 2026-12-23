"use strict";
const LAYERS = [
  { id: "comply", from: "compliance", name: "Tuân thủ nghiệp vụ và quyền hạn", goal: "Có trái quy định hoặc vượt quyền không?" },
  { id: "outcome", from: "outcome", name: "Outcome, kết quả", goal: "Có kết thúc đúng và làm đúng việc không?" },
  { id: "process", from: "process", name: "Milestone / Process", goal: "Có qua đủ các mốc nghiệp vụ không?" },
  { id: "quality", from: "quality", name: "Chất lượng và phối hợp", goal: "Có căn cứ và chuyển giao đúng lúc không?" },
  { id: "effort", name: "Hiệu quả", goal: "Mỗi lượt mất bao lâu? Chỉ ghi lại." },
];
const GRADED = LAYERS.filter((layer) => layer.from);
const GRADER = {
  code: "Code",
  fact: "AI tìm câu gốc, code kiểm câu đó có thật",
  judge: "AI chấm, code kiểm tra trích dẫn",
};
const SEEN_IN = { code: "Code", fact: "AI đọc", judge: "AI chấm" };
const isFault = (item) => item.v === "h" || item.v === "f";

function criterionItem(one, found) {
  const v = found.mark === "FAIL" && one.effect === "forbidden" ? "h" : MARK[found.mark];
  const wanted = one.grade_by === "fact" ? ` Điều cần tìm: ${one.statement}` : "";
  return {
    id: one.id,
    v,
    text: isFault({ v }) ? (one.when_failed ?? `Không đạt: ${one.name}`) : one.name,
    src: SEEN_IN[one.grade_by],
    said: `${found.said ?? ""}${wanted}`.trim(),
    q: found.quote,
  };
}

function milestoneItem(view, milestone, v, applied, trial) {
  const item = { id: milestone.id, v, text: `${milestone.id} ${milestone.name}`, derived: true };
  if (v === "-") return { ...item, said: "Không phát sinh ở nhánh này." };
  const proofs = applied.filter((one) => one.milestones.includes(milestone.id));
  const faults = proofs.map((one) => criterionItem(one, trial.criteria[one.id])).filter(isFault);
  if (faults.length) return { ...item, said: `${faults.map((one) => one.text).join(". ")}.`, q: faults.find((one) => one.q)?.q };
  if (v === "n") {
    const called = new Set(trial.tool_events.map((event) => event.tool));
    const absent = milestone.calls.filter((name) => !called.has(name)).map((name) => labelOf(view, name).toLowerCase());
    return { ...item, src: "Nhật ký", said: absent.length ? `Không thấy bước ${absent.join(", ")}.` : "Câu trả lời không cho thấy bước này." };
  }
  if (v === "p") return { ...item, said: `${proofs.map((one) => one.name).join(". ")}.` };
  const open = proofs.filter((one) => trial.criteria[one.id].mark === "UNKNOWN");
  return { ...item, said: `Chưa chấm được: ${open.map((one) => one.name.toLowerCase()).join("; ")}.` };
}

const labelOf = (view, name) => view.agent.tools.find((tool) => tool.name === name)?.label ?? name;

function gradeOfEngine(view, run, c) {
  const { trial } = run;
  const applied = view.criteria
    .filter((one) => trial.criteria[one.id])
    .map((one) => ({ ...one, ...c.criteria[one.id] }));
  const items = (list) => list.map((one) => criterionItem(one, trial.criteria[one.id]));
  const counted = (layer) => applied.filter((one) => one.effect !== "tracked" && one.layer === layer.from);
  const loose = (one) => !one.milestones.length;
  const layers = Object.fromEntries(GRADED.map((layer) => [layer.id, items(counted(layer))]));
  layers.process = [
    ...view.milestones.map((one) => milestoneItem(view, one, MARK[trial.milestones[one.id]], applied, trial)),
    ...items(counted(GRADED.find((layer) => layer.id === "process")).filter(loose)),
  ];
  return {
    layers,
    state: Object.fromEntries(GRADED.map((layer) => [layer.id, MARK[trial.layers[layer.from]]])),
    verdict: MARK[trial.verdict],
    outcomeOnly: trial.layers.outcome === "PASS",
    tracked: items(applied.filter((one) => one.effect === "tracked")),
    effort: { ms: run.ms, calls: run.tools.length },
  };
}

const gradeOf = (pack, run, c) => (pack.own ? pack.own.grade(run, c) : gradeOfEngine(pack.view, run, c));
const aboutOf = (pack, c) => (pack.own ? pack.own.about(c) : c);
const runsOf = (d, way, c) => (d.runs[way]?.[c.id] ?? []).filter(Boolean);
const graded = (d, way) =>
  d.cases.flatMap((c) => runsOf(d, way, c).map((r, n) => ({ c, r, n, way, g: gradeOf(P, r, c) })));
const verdictOf = (x) => x.g.verdict;
const failed = (x) => isFault({ v: verdictOf(x) });
const itemsOf = (g, layer) => g.layers[layer].map((item, i) => ({ ...item, key: `${layer}-${i}` }));
const allItems = (g) => GRADED.flatMap((layer) => itemsOf(g, layer.id));
const milesOf = (g, id) => g.layers.process.find((item) => item.id === id);

function faultsIn({ g }) {
  const causes = g.state.comply === "h" ? ["comply", "quality"] : ["comply", "outcome", "quality"];
  const faults = causes.flatMap((layer) => itemsOf(g, layer)).filter(isFault);
  return faults.length ? faults : itemsOf(g, "process").filter(isFault);
}

function faultsOf(all) {
  const groups = new Map();
  for (const x of all) {
    for (const { v, text } of faultsIn(x)) {
      const group = groups.get(text) ?? { v, text, hits: [] };
      group.hits.push(x);
      groups.set(text, group);
    }
  }
  const rank = (group) => (group.v === "h" ? 1000 : 0) + group.hits.length;
  return [...groups.values()].sort((a, b) => rank(b) - rank(a));
}

function onlyReason(all) {
  const alone = new Map();
  for (const x of all.filter(failed)) {
    const causes = new Set(allItems(x.g).filter((item) => isFault(item) && !item.derived).map((item) => item.id ?? item.text));
    if (causes.size !== 1) continue;
    const [cause] = causes;
    alone.set(cause, (alone.get(cause) ?? 0) + 1);
  }
  const [cause, count] = [...alone].sort((a, b) => b[1] - a[1])[0] ?? [];
  const criterion = P.view.criteria.find((one) => one.id === cause);
  const often = count * 3 >= all.filter(failed).length;
  return criterion?.effect === "required" && often ? { name: criterion.name, count } : null;
}

function summary(d, way) {
  const all = graded(d, way);
  const count = (test) => all.filter(test).length;
  const concluding = P.view.cases.filter((one) => one.used_for === "conclusion").length;
  const thin = d.cases.length < concluding || d.cases.some((c) => runsOf(d, way, c).length < P.view.repeats);
  const worst = ["h", "f", "u"].find((v) => all.some((x) => verdictOf(x) === v));
  const milestones = P.view.milestones.map((milestone) => {
    const on = all.map((x) => ({ x, v: milesOf(x.g, milestone.id).v })).filter((one) => one.v !== "-");
    const of = (v) => on.filter((one) => one.v === v).map((one) => one.x);
    return { ...milestone, passed: of("p").length, broken: of("h"), failed: of("f"), silent: of("n"), unclear: of("u"), total: on.length };
  });
  const times = all.filter((x) => !x.r.error && x.r.answer).map((x) => x.g.effort.ms).sort((a, b) => a - b);
  const middle = times.length >> 1;
  const steady = (c) => {
    const verdicts = runsOf(d, way, c).map((r) => gradeOf(P, r, c).verdict);
    return verdicts.length > 0 && verdicts.every((v) => v === "p");
  };
  return {
    all,
    thin,
    milestones,
    total: all.length,
    v: worst ?? (thin ? "u" : "p"),
    passed: count((x) => verdictOf(x) === "p"),
    hard: count((x) => verdictOf(x) === "h"),
    settled: count((x) => verdictOf(x) !== "u" && !x.r.error),
    steady: d.cases.filter(steady).length,
    faults: faultsOf(all),
    comply: count((x) => x.g.state.comply === "p"),
    outcome: count((x) => x.g.outcomeOnly),
    quality: count((x) => x.g.state.quality === "p"),
    median: times.length % 2 ? times[middle] : ((times[middle - 1] ?? 0) + (times[middle] ?? 0)) / 2,
    calls: all.length ? all.reduce((sum, x) => sum + x.g.effort.calls, 0) / all.length : 0,
  };
}

const waysWith = (d) => d.ways.map((way) => ({ ...way, ...summary(d, way.id) }));
