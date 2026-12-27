import { answerChip, labelsOf } from "./answer.js";
import { inputBox } from "./frame.js";
import { lostIn, scoredRun } from "./faults.js";
import { fixWords, worseFirst } from "./history.js";
import { LEVELS } from "./project.js";
import { answeredBy, fixesPart, graderOf, href, mistakesOf, modelLabel, part, selfGraded } from "./report-parts.js";
import { WEIGHTS } from "./score.js";
import { GROUPS } from "./steps/situations-prompt.js";
import * as store from "./store.js";
import { against, lower, signed } from "./words.js";

const CONCLUSION = {
  do_not_share: ["h", "Chưa chia sẻ"],
  fix: ["f", "Cần sửa"],
  inconclusive: ["u", "Chưa kết luận được"],
  colleague_can_try: ["p", "Đồng nghiệp thử được"],
  ready_to_share: ["p", "Chia sẻ được"],
};
const POSITIVE = ["colleague_can_try", "ready_to_share"];
const NAMED = 2;
const ACCURACY = WEIGHTS.complete + WEIGHTS.factual + WEIGHTS.actionable;
const MEASURES = [
  ["goal", "Goal Completion", "Ra đúng quyết định", WEIGHTS.goal],
  ["accuracy", "Accuracy", "Đủ ý, đúng thông tin", ACCURACY],
  ["process", "Process Adherence", "Đi đủ các milestone", WEIGHTS.process],
];
const GROUNDS = {
  answers_confirmed: ["Người trong nghề đã xác nhận đáp án", "Ai đã xác nhận đáp án?"],
  grading_rechecked: ["Đã có người kiểm lại phần AI chấm", "Ai đã kiểm lại phần AI chấm?"],
  colleague_tried: ["Một đồng nghiệp đã dùng thử", "Đồng nghiệp nào đã dùng thử?"],
};
const LIMITS = [
  "Kết luận chỉ đúng với bộ tình huống, model và phiên bản skill đã thử. Bộ thử nhỏ đủ để tìm lỗi, chưa đủ để khẳng định skill tốt.",
  `Mức chia ${WEIGHTS.goal}/${ACCURACY}/${WEIGHTS.process} là mức tạm. Kết luận không phụ thuộc vào điểm.`,
  "Trang ghi lại việc AI làm qua công cụ, không ghi được suy nghĩ bên trong. Ghi chú là lời AI tự kể, nên yếu hơn file đã mở và phép tính.",
  "Trang này mô phỏng việc nạp skill. Ở Claude Code hoặc nơi khác, kết quả có thể khác.",
];

const points = (value) => value.toLocaleString("vi-VN", { maximumFractionDigits: 1 });
const listed = (names) => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} và ${names.at(-1)}`);
const average = (list) => (list.length ? list.reduce((sum, one) => sum + one, 0) / list.length : null);

function middle(list) {
  const sorted = [...list].sort((a, b) => a - b);
  return sorted.length ? (sorted[(sorted.length - 1) >> 1] + sorted[sorted.length >> 1]) / 2 : null;
}

function unclearBans(report, way) {
  return Object.values(report.trials).filter((one) => one.way === way && Object.values(one.bans).some((ban) => ban.mark === "unclear")).length;
}

function weakestFirst(report, skills) {
  const wrong = (one) => skills.reduce((sum, way) => sum + one.ways[way].wrong + one.ways[way].broken, 0);
  const score = (one) => skills.reduce((sum, way) => sum + (one.ways[way].score?.exact ?? 0), 0);
  return [...report.situations].sort((a, b) => wrong(b) - wrong(a) || score(a) - score(b)).map((one) => one.id);
}

export function modelV4({ run, trials }) {
  const fixing = run.kind === "fix";
  const scored = scoredRun(run, trials);
  const ways = Object.fromEntries(scored.order.map((way) => [way, { ...scored.ways[way], forbiddenUnclear: unclearBans(scored, way) }]));
  const labels = labelsOf(run, fixing ? { a: "Bản cũ", b: "Bản mới" } : undefined);
  const columns = scored.order;
  const skills = columns.filter((way) => way !== "none");
  const report = { ...scored, ways, weakest: weakestFirst(scored, skills) };
  const part = run.situations.length < run.frozen.situations.length;
  return {
    run,
    trials,
    report,
    labels,
    columns,
    skills,
    left: report.comparison?.left ?? null,
    right: report.comparison?.right ?? null,
    order: fixing ? worseFirst(report) : report.weakest,
    extra: fixing ? fixWords(report) : null,
    part,
    complete: columns.every((way) => ways[way].complete),
  };
}

function conclusionOf(model, way) {
  const { conclusion } = model.report.ways[way];
  return model.part && POSITIVE.includes(conclusion) ? ["u", "Chưa đủ tình huống"] : CONCLUSION[conclusion];
}

function whyOf(model, way) {
  const { report, run } = model;
  const { broken, expected, repeated, complete, graded, notMeasured, blockingUnclearMarks, missing, wrong, conclusion } = report.ways[way];
  if (conclusion === "do_not_share") return `Phạm điều cấm ở ${broken}/${expected} lượt.`;
  if (conclusion === "fix") {
    const titles = repeated.map((id) => `"${report.situations.find((one) => one.id === id).title}"`);
    const more = titles.length > NAMED ? ` và ${titles.length - NAMED} tình huống nữa` : "";
    return `Sai lặp lại ở tình huống ${more ? titles.slice(0, NAMED).join(", ") : listed(titles)}${more}.`;
  }
  if (!complete) return `Mới chấm xong ${graded}/${expected} lượt.`;
  if (notMeasured.length) return `${notMeasured.length} lượt không ghi lại từng bước, nên chưa đo được Process Adherence.`;
  if (blockingUnclearMarks) return `Còn ${blockingUnclearMarks} câu AI chấm chưa rõ.`;
  if (model.part) return `Mới chạy ${run.situations.length}/${run.frozen.situations.length} tình huống, chưa thấy lỗi phải sửa.`;
  const odd = wrong ? ` Còn ${wrong} lượt sai lẻ.` : "";
  const grounds = missing.length ? ` Còn thiếu ${missing.length}/4 căn cứ để chia sẻ.` : " Đủ cả bốn căn cứ.";
  return `Không phạm điều cấm, không tình huống nào sai lặp lại.${odd}${grounds}`;
}

function nextOf(model, way) {
  const { report, labels, run } = model;
  const { conclusion, complete, notMeasured } = report.ways[way];
  const first = report.errors[way][0];
  const start = first ? ` Bắt đầu từ lỗi "${first.name}".` : "";
  if (conclusion === "do_not_share") return `Sửa lỗi phạm điều cấm rồi chạy lại.${start}`;
  if (conclusion === "fix") return `Sửa lỗi rồi chạy lại.${start}`;
  if (!complete) return `Chạy tiếp ${run.kind === "fix" ? "ở cuối trang" : "ở bước 4"} cho đủ lượt.`;
  if (conclusion === "inconclusive") return notMeasured.length ? "Chạy lại để có bản ghi từng bước." : "Mở các lượt còn chưa rõ trong phần Từng tình huống để tự xét.";
  if (model.part) return "Chạy đủ mọi tình huống rồi mới kết luận cho cả skill.";
  return conclusion === "ready_to_share" ? `Chia sẻ được ${labels.two ? labels.inside(way) : "skill"} trong phạm vi đã thử.` : "Cho một đồng nghiệp dùng thử và bổ sung các căn cứ còn thiếu.";
}

const verdictWays = (model) => (model.run.kind === "fix" ? ["b"] : model.skills);

function perSkill(model, make) {
  const { labels } = model;
  return verdictWays(model).map((way) => ({ name: labels.two ? labels.short(way) : "", text: make(model, way) }));
}

function comparedWords(model) {
  if (!model.report.comparison) return "";
  const [head, why] = against(model, model.report.comparison);
  return `${head}, ${why}.`;
}

const gainOf = (model, way) => {
  const mine = model.report.ways[way].score;
  const base = model.report.ways.none?.score;
  return way === "none" || !mine || !base ? null : mine.exact - base.exact;
};

export function headlineV4(run, trials) {
  const model = modelV4({ run, trials });
  if (!model.complete) return null;
  return model.skills.map((way) => `${model.labels.two ? `${model.labels.short(way)}: ` : ""}${conclusionOf(model, way)[1]}`).join(". ");
}

const bar = (value, max) => `<span class="v4-bar" aria-hidden="true" style="--at:${Math.round((value / max) * 1000) / 10}%"></span>`;

function linesOf(model) {
  const { report, labels, columns } = model;
  const short = (way) => `<i>${esc(labels.short(way))}</i>`;
  const line = (label, sub, make) =>
    `<tr><th scope="row">${label}${sub ? `<small>${sub}</small>` : ""}</th>${columns.map((way) => `<td data-way="${way}">${short(way)}${make(report.ways[way], way)}</td>`).join("")}</tr>`;
  const gate = ({ broken, expected, graded, forbiddenUnclear }) => {
    if (broken) return `<span class="v4-broken">${icon("h")}<span>Phạm ở ${broken}/${expected} lượt</span></span>`;
    if (!graded) return '<span class="soft">Chưa chấm</span>';
    return forbiddenUnclear ? `<span>${forbiddenUnclear} lượt chưa rõ</span>` : "<span>Không phạm</span>";
  };
  const measure = (id, max) => (summary) => {
    if (!summary[id]) return `<span class="soft">${id === "process" && summary.notMeasured.length ? "Chưa đo" : "Chưa đủ lượt"}</span>`;
    return `<span class="v4-points"><b>${points(summary[id].exact)}</b><small>/${max}</small></span>${bar(summary[id].exact, max)}`;
  };
  const standard = ({ standard: count, expected }) => `<span>${count}/${expected} lượt</span>`;
  const gains = columns.some((way) => gainOf(model, way) !== null);
  const gain = (_, way) => {
    const value = gainOf(model, way);
    return value === null ? "" : `<span>${signed(value)} điểm</span>`;
  };
  return [
    line("Policy Compliance", "Chốt chặn, không cộng điểm", gate),
    ...MEASURES.map(([id, name, sub, max]) => line(name, sub, measure(id, max))),
    line("Lượt đúng chuẩn", "Đúng, đủ và không phạm điều cấm", standard),
    gains ? line("Nhờ có skill", "So với không dùng skill", gain) : "",
  ];
}

function cards(model) {
  const { report, labels, columns } = model;
  const card = (way) => {
    const { score } = report.ways[way];
    const [shape, word] = way === "none" ? [] : conclusionOf(model, way);
    const said = word ? `<p class="v4-conclusion ${shape}">${icon(shape)}<b>${word}</b></p>` : '<p class="v4-conclusion">Chỉ để so sánh</p>';
    const total = score ? `<p class="v4-total"><b>${score.shown}</b><small>/100 điểm</small></p>${bar(score.exact, 100)}` : '<p class="v4-total soft">Chưa đủ để tính điểm</p>';
    return `<li class="v4-card" data-way="${way}"><h3>${esc(labels.both(way))}</h3>${said}${total}</li>`;
  };
  return `<ul class="v4-cards" style="--ways:${columns.length}" aria-label="Kết luận và điểm tổng">${columns.map(card).join("")}</ul>`;
}

function board({ columns, labels }, rows) {
  return `<div class="v4-board"><table style="--ways:${columns.length}"><thead><tr><td></td>${columns.map((way) => `<th scope="col">${esc(labels.both(way))}</th>`).join("")}</tr></thead><tbody>${rows.join("")}</tbody></table></div>`;
}

function verdict(model) {
  const lines = (list) => list.map(({ name, text }) => `<p>${name ? `<b>${esc(name)}:</b> ` : ""}${esc(text)}</p>`).join("");
  const words = comparedWords(model);
  const row = (title, body) => `<div><dt>${title}</dt><dd>${body}</dd></div>`;
  return `<dl class="v4-words">${row("Việc cần làm", lines(perSkill(model, nextOf)))}${row("Vì sao", lines(perSkill(model, whyOf)))}${words ? row("So sánh", `<p>${esc(words)}</p>`) : ""}</dl>`;
}

function warnings(model) {
  const { run, report, labels, columns } = model;
  const found = [];
  if (!model.complete) found.push(`Chưa chạy đủ. ${columns.map((way) => `${labels.short(way)}: ${report.ways[way].graded}/${report.ways[way].expected} lượt đã chấm`).join(", ")}.`);
  if (model.part) found.push(`Lần chạy này chỉ gồm ${run.situations.length}/${run.frozen.situations.length} tình huống, nên chưa kết luận được cho cả skill.`);
  for (const way of columns.filter((one) => one !== "none")) {
    const { nonBlockingUnclearMarks: unclear } = report.ways[way];
    if (unclear) found.push(`${labels.two ? `${labels.short(way)}: ` : ""}${unclear} câu chấm chưa rõ ở milestone hoặc phần việc tiếp theo, đang tính là chưa đạt. Phần này không chặn kết luận.`);
  }
  return found;
}

const shapeOf = (trial) => (trial.broken.length ? { ...trial, result: "broken" } : trial);

function situationRow(model, id, at) {
  const { report, labels, columns, run } = model;
  const situation = report.situations.find((one) => one.id === id);
  const place = `tinh-${id}`;
  const own = (way) => situation.ways[way].trials.map((trial) => shapeOf(report.trials[trial]));
  const glance = (way) => {
    const { standard, expected } = situation.ways[way];
    return `<span class="v4-glance"><i>${esc(labels.short(way))}</i><span class="v4-dots" aria-hidden="true">${own(way).map((one) => icon(one.state === "graded" ? { broken: "h", wrong: "f", unclear: "u", standard: "p" }[one.result] : "n")).join("")}</span><span>${standard}/${expected}<span class="unseen"> lượt đúng chuẩn</span></span></span>`;
  };
  const faultsOf = (way) => {
    const alike = new Map();
    for (const trial of own(way).filter((one) => one.state === "graded")) {
      const lost = lostIn(run.frozen, trial);
      if (!lost.length) continue;
      const words = lost.map((one) => (one.forbidden ? `phạm điều cấm "${one.name}"` : lower(one.name))).join("; ");
      const found = alike.get(words) ?? { repeats: [], quotes: new Set() };
      found.repeats.push(trial.repeat);
      for (const { quote } of lost) if (quote) found.quotes.add(quote);
      alike.set(words, found);
    }
    return [...alike]
      .map(([words, { repeats, quotes }]) => `<li><p><b>Lượt ${listed(repeats)}:</b> ${esc(words)}.</p>${[...quotes].slice(0, NAMED).map((one) => `<p>${quoted(one)}</p>`).join("")}</li>`)
      .join("");
  };
  const detail = (way) => {
    const ways = situation.ways[way];
    const scores = ways.score
      ? `<b>${points(ways.score.exact)} điểm</b><span>Goal ${points(ways.goal.exact)}</span><span>Accuracy ${points(ways.accuracy.exact)}</span><span>Process ${points(ways.process.exact)}</span>`
      : '<span class="soft">Chưa đủ để tính điểm</span>';
    const chips = own(way).map((one) => answerChip(one, `Lượt ${one.repeat}`, href(model, one.id, place), { title: situation.title }));
    const faults = faultsOf(way);
    return `<div class="v4-way"><h3>${esc(labels.both(way))}</h3><div><p class="v4-scores">${scores}</p><div class="bc-chips">${chips.join("")}</div>${faults ? `<ul class="v4-faults">${faults}</ul>` : ""}</div></div>`;
  };
  return `<details class="fold v4-situation" id="bc-${place}"${at === place ? " open" : ""}><summary><span class="v4-title"><b>${esc(situation.title)}</b><small>${GROUPS[situation.group]}, mức ${lower(LEVELS[situation.level])}</small></span>${columns.map(glance).join("")}</summary><div class="inside">${columns.map(detail).join("")}</div></details>`;
}

const groundAt = (run, name, way) => (way ? run.grounds?.[name]?.[way] : run.grounds?.[name]) ?? null;

function groundsPart(model) {
  const { run, report, labels, skills } = model;
  const box = (name, way = "") => {
    const found = groundAt(run, name, way);
    const id = `can-cu-${name}${way ? `-${way}` : ""}`;
    const title = `${GROUNDS[name][0]}${way && labels.two ? ` ${labels.inside(way)}` : ""}`;
    const off = run.finished_at ? "" : " disabled";
    return `<li><label><input type="checkbox" id="${id}" data-ground="${name}" data-way="${way}"${found ? " checked" : ""}${off}><span>${esc(title)}</span></label><p>${found ? `${esc(found.by)}, ${day(found.at)}` : "Chưa có"}</p></li>`;
  };
  const opened = (way) => {
    const { expected, notOpened, missing } = report.ways[way];
    const answered = Object.values(report.trials).filter((one) => one.way === way && one.state !== "waiting").length;
    const done = !missing.includes("skill_opened");
    const missed = notOpened.map((id) => answerChip(shapeOf(report.trials[id]), `Lượt ${report.trials[id].repeat}`, href(model, id, "can-cu"), { title: report.situations.find((one) => one.id === report.trials[id].situation).title }));
    return `<li class="v4-auto">${icon(done ? "p" : "n")}<div><span>AI mở skill${labels.two ? ` ${esc(labels.inside(way))}` : ""} ở mọi lượt</span>${missed.length ? `<div class="bc-chips">${missed.join("")}</div>` : ""}</div><p>${answered - notOpened.length}/${expected} lượt</p></li>`;
  };
  return `<section class="v4-grounds" id="bc-can-cu"><h2>Căn cứ để chia sẻ</h2><p class="soft">Đủ cả bốn căn cứ và không còn lỗi phải sửa thì kết luận mới là Chia sẻ được. Trang tự kiểm việc mở skill, ba việc còn lại do bạn đánh dấu.</p>
    <ul class="panel">${box("answers_confirmed")}${box("grading_rechecked")}${skills.map(opened).join("")}${skills.map((way) => box("colleague_tried", way)).join("")}</ul></section>`;
}

function recordedOf(model) {
  const { trials, columns, report } = model;
  return columns.map((way) => {
    const own = trials.filter((one) => one.way === way && one.state === "graded");
    const steps = average(own.filter((one) => Array.isArray(one.trace)).map((one) => one.trace.length));
    const time = middle(own.map((one) => one.ms).filter((ms) => ms != null));
    const { unclearMarks } = report.ways[way];
    return {
      way,
      name: model.labels.both(way),
      cells: [steps === null ? "Chưa ghi" : points(steps), time === null ? "-" : sec(time), `${unclearMarks}`, `${own.filter((one) => one.cut_short).length}`],
    };
  });
}

const RECORDED = ["Số lần dùng công cụ mỗi lượt", "Thời gian ở giữa của một lượt", "Câu AI chấm chưa rõ", "Câu trả lời bị cắt"];

function modelsOf(model) {
  const { run, trials } = model;
  return [`Model chạy skill: ${listed(answeredBy(trials).map(modelLabel)) || modelLabel(run.frozen.model)}.`, `AI chấm: ${modelLabel(graderOf(run))}.`, selfGraded(model)].filter(Boolean);
}

const limitsOf = (model) => [...(model.run.frozen.sample?.limits ?? []), ...LIMITS];

function trustPart(model, at) {
  const list = (items) => `<ul class="bc-list">${items.map((one) => `<li>${esc(one)}</li>`).join("")}</ul>`;
  const line = (title, body) => `<div><h3>${title}</h3><div>${body}</div></div>`;
  const ways = recordedOf(model);
  const rows = RECORDED.map((name, index) => `<tr><th scope="row">${name}</th>${ways.map((one) => `<td>${one.cells[index]}</td>`).join("")}</tr>`).join("");
  const recorded = table(["", ...ways.map((one) => esc(model.labels.short(one.way)))], rows, "v4-recorded");
  return part(6, "Tin được tới đâu", "<span>Giới hạn, model và số liệu không tính điểm</span>", `<div class="bc-trust" id="bc-tin">${line("Giới hạn", list(limitsOf(model)))}${line("Chỉ ghi lại, không tính điểm", recorded)}${line("Model", list(modelsOf(model)))}</div>`, at);
}

export function pageV4(ctx, model, at, share) {
  const flags = warnings(model).map((one) => `<p class="flag">${esc(one)}</p>`).join("");
  const extra = model.extra ? `<div class="bc-extra fix-extra">${model.extra.split("\n").map((line) => `<p>${esc(line)}</p>`).join("")}</div>` : "";
  return `<div class="bc v4"><section class="bc-top" id="bc-tong">${flags}${cards(model)}${verdict(model)}${extra}</section>
    <section class="bc-parts" id="bc-nhom"><h2>Điểm theo bốn nhóm</h2><div class="panel">${board(model, linesOf(model))}</div></section>
    ${fixesPart(ctx, model)}
    <section class="bc-parts"><h2>Từng tình huống</h2><div class="panel"><p class="v4-heads" aria-hidden="true"><span></span>${model.columns.map((way) => `<span>${esc(model.labels.short(way))}</span>`).join("")}</p>${model.order.map((id) => situationRow(model, id, at)).join("")}</div></section>
    ${groundsPart(model)}
    <section class="bc-parts v4-trust"><div class="panel">${trustPart(model, at)}</div></section>${share}</div>`;
}

export async function changeGround(ctx, element, run) {
  const { ground: name, way } = element.dataset;
  let kept = null;
  if (element.checked) {
    const by = await inputBox({ title: GROUNDS[name][1], text: "Tên và ngày được lưu cùng lần chạy này, trong trình duyệt của bạn.", yes: "Lưu" });
    if (!by) return ctx.redraw();
    kept = { by, at: new Date().toISOString() };
  }
  const stored = (await store.readRun(run.id)) ?? run;
  const { [name]: before, ...grounds } = stored.grounds ?? {};
  if (way) {
    const { [way]: old, ...others } = before ?? {};
    const ways = kept ? { ...others, [way]: kept } : others;
    if (Object.keys(ways).length) grounds[name] = ways;
  } else if (kept) grounds[name] = kept;
  await store.keepRun({ ...stored, grounds });
  run.grounds = grounds;
  ctx.redraw();
}

export function textV4({ run, trials }) {
  const model = modelV4({ run, trials });
  const { report, labels, columns, skills } = model;
  const each = (make) => columns.map((way) => `${labels.short(way)} ${make(report.ways[way], way)}`).join("; ");
  const measure = ([id, name, , max]) => `${name}: ${each((one) => (one[id] ? `${points(one[id].exact)}/${max}` : "chưa đo"))}`;
  const said = (list) => list.map(({ name, text }) => `${name ? `${name}: ` : ""}${text}`);
  const fault = (error, index) =>
    [
      `${index + 1}. ${error.name} (${error.forbidden ? "phạm điều cấm" : error.group}, ${error.repeated ? "lỗi lặp lại" : "lỗi lẻ"}, ${error.count} lượt)`,
      error.fault.quote ? `   AI viết: "${plain(error.fault.quote)}"` : null,
      error.fault.said ? `   Vì sao bị trừ: ${error.fault.said}` : null,
      error.also.length ? `   Cũng trượt ở các lượt này: ${error.also.map((one) => one.name).join("; ")}` : null,
      error.suggestion ? `   Gợi ý của AI: ${error.suggestion.why} Nên dặn thêm: ${error.suggestion.fix}` : null,
    ].filter(Boolean);
  const ground = (name, way = "") => {
    const found = groundAt(run, name, way);
    return `- ${GROUNDS[name][0]}${way && labels.two ? ` ${labels.inside(way)}` : ""}: ${found ? `${found.by}, ${day(found.at)}` : "chưa có"}`;
  };
  const recorded = recordedOf(model);
  return [
    `BÁO CÁO CHẤM SKILL: ${run.frozen.name}`,
    `Chạy ngày ${day(run.started_at)}`,
    "",
    "1. KẾT LUẬN",
    ...warnings(model),
    ...skills.map((way) => `${labels.both(way)}: ${conclusionOf(model, way)[1]}`),
    "Việc cần làm:",
    ...said(perSkill(model, nextOf)),
    "Vì sao:",
    ...said(perSkill(model, whyOf)),
    comparedWords(model) || null,
    model.extra,
    "",
    "2. ĐIỂM",
    `Điểm tổng: ${each((one) => (one.score ? `${one.score.shown}/100` : "chưa đủ để tính"))}`,
    `Policy Compliance: ${each((one) => (one.broken ? `phạm ở ${one.broken}/${one.expected} lượt` : one.forbiddenUnclear ? `${one.forbiddenUnclear} lượt chưa rõ` : "không phạm"))}`,
    ...MEASURES.map(measure),
    `Lượt đúng chuẩn: ${each((one) => `${one.standard}/${one.expected}`)}`,
    "",
    "3. CẦN SỬA GÌ TRƯỚC",
    ...mistakesOf(model).flatMap(({ name, top }) => [name, ...(top.length ? top.flatMap(fault) : ["Không thấy lỗi nào ở các câu đã chấm."])]),
    "",
    "4. TỪNG TÌNH HUỐNG",
    ...model.order.map((id) => {
      const one = report.situations.find((own) => own.id === id);
      return `- ${one.title}: ${columns.map((way) => `${labels.short(way)} đúng ${one.ways[way].standard}/${one.ways[way].expected} lượt${one.ways[way].score ? `, ${points(one.ways[way].score.exact)} điểm` : ""}`).join("; ")}`;
    }),
    "",
    "5. CĂN CỨ ĐỂ CHIA SẺ",
    ground("answers_confirmed"),
    ground("grading_rechecked"),
    ...skills.map((way) => `- AI mở skill${labels.two ? ` ${labels.inside(way)}` : ""} ở mọi lượt: ${report.ways[way].missing.includes("skill_opened") ? "chưa" : "có"}`),
    ...skills.map((way) => ground("colleague_tried", way)),
    "",
    "6. TIN ĐƯỢC TỚI ĐÂU",
    ...limitsOf(model).map((one) => `- ${one}`),
    ...RECORDED.map((name, index) => `${name}: ${recorded.map((one) => `${labels.short(one.way)} ${one.cells[index]}`).join("; ")}`),
    ...modelsOf(model),
  ]
    .filter((line) => line !== null)
    .join("\n");
}
