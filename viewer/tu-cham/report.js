import { ASKING_MODEL, askJson } from "./ask.js";
import { KIND, address, answerChip, drawAnswer, labelsOf, markPassages, readAddress, reportHref } from "./answer.js";
import { empty } from "./frame.js";
import { fixWords, olderNote, shownRun, worseFirst } from "./history.js";
import { SUGGESTION, suggestionPrompt } from "./report-prompt.js";
import { sameModel } from "./run.js";
import { scoreRun } from "./score.js";
import { GROUPS } from "./steps/situations-prompt.js";
import { MODELS } from "./steps/skill.js";
import * as store from "./store.js";

export { address, readAddress };

const TOP = 3;
const CONCLUSION = {
  do_not_use: ["h", "Chưa nên dùng"],
  fix: ["f", "Cần sửa"],
  inconclusive: ["u", "Chưa kết luận được"],
  suitable: ["p", "Phù hợp trong phạm vi đã thử"],
};
const ITEM = {
  contract: "Mục đặc tả",
  requirement: "Yêu cầu",
  milestone: "Milestone",
  criterion: "Tiêu chí",
  situation: "Tình huống",
};
const AUTHOR = { ai: "AI soạn", ai_edited: "AI soạn, bạn đã sửa", mentor: "Bạn viết" };
const LIMITS = [
  "Kết luận chỉ đúng với bộ tình huống, model và phiên bản skill đã thử.",
  "Ba lượt mỗi tình huống chỉ thấy được chênh lệch lớn. Hơn kém vài điểm có thể chỉ do ngẫu nhiên.",
  "Mức Một phần chưa được thử nhiều với câu trả lời thật.",
  "Trang này mô phỏng việc nạp skill. Ở Claude Code hoặc nơi khác, kết quả có thể khác.",
];
const PART_OF_PLACE = { loi: 2, luoi: 2, tinh: 3, moc: 4, lop: 5, tin: 6 };
const STILL_POSSIBLE = ["declined", "rate_limited"];

export function optionsFor(run) {
  if (run.kind !== "fix") return {};
  return {
    names: { a: "Bản cũ", b: "Bản mới" },
    order: worseFirst,
    extra: fixWords,
  };
}

function modelOf({ run, trials, names, order, extra }) {
  const report = scoreRun(run, trials);
  const labels = labelsOf(run, names);
  const left = report.comparison?.left ?? report.order[0];
  const right = report.comparison?.right ?? null;
  const columns = [...new Set([left, right, ...report.order].filter(Boolean))];
  const skills = columns.filter((way) => way !== "none");
  const words = typeof extra === "function" ? extra(report) : extra;
  const model = { run, trials, report, labels, left, right, columns, skills, extra: words, order: order?.(report) ?? report.weakest };
  model.complete = columns.every((way) => report.ways[way].complete);
  return model;
}

const done = (model, way) => model.report.ways[way].complete;
const scoreWord = (model, way, score) => (done(model, way) && score ? `${score.shown}` : "-");

function compared(model, row, unit, { fewer = false, needsAll = true } = {}) {
  if (!row || row.by === null || (needsAll && !(done(model, model.left) && done(model, model.right)))) {
    return { text: "Chưa so được", ahead: null };
  }
  if (!row.ahead) return { text: "Bằng nhau", ahead: null };
  return { text: `${model.labels.short(row.ahead)} ${fewer ? "ít hơn" : "hơn"} ${row.by} ${unit}`, ahead: row.ahead };
}

const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const conclusionWord = (model, way) => CONCLUSION[model.report.ways[way].conclusion][1];

function whyOne({ broken, failed, unclear, passed, expected, complete }) {
  if (broken) return `${broken}/${expected} lượt phạm điều cấm.`;
  if (failed) return `${failed}/${expected} lượt chưa đạt tiêu chí bắt buộc.`;
  if (!complete) return "Chưa thấy lỗi, nhưng chưa chạy đủ.";
  if (unclear) return `Chưa thấy lỗi, nhưng còn ${unclear}/${expected} lượt chưa rõ.`;
  return `Cả ${passed}/${expected} lượt đều đạt.`;
}

function against(model, overall) {
  const { labels, report, left, right } = model;
  const { code, winner, by } = overall;
  const loser = winner === left ? right : left;
  const name = (way) => (way === "none" ? "không dùng skill" : labels.two ? labels.short(way) : "có skill");
  if (code === "incomplete") return ["Chưa so được", "vì còn cách chạy chưa đủ lượt"];
  if (code === "neither") {
    return [labels.two ? "Không nên dùng skill nào" : "Cả hai đều phạm điều cấm", `vì cả ${name(left)} và ${name(right)} đều có lượt phạm điều cấm`];
  }
  if (code === "no_score") return ["Chưa so được", "vì chưa có điểm"];
  if (code === "equal") return [`${capital(name(left))} và ${name(right)} ngang nhau`, "vì điểm chung bằng nhau"];
  const scores = `${report.ways[winner].score?.shown} so với ${report.ways[loser].score?.shown}`;
  if (code === "clean") {
    return [`${capital(name(winner))} tốt hơn ${name(loser)}`, `vì ${name(loser)} phạm điều cấm ở ${report.ways[loser].broken} lượt, còn ${name(winner)} không phạm`];
  }
  return [`${capital(name(winner))} tốt hơn ${name(loser)}, hơn ${by} điểm`, `vì điểm chung cao hơn (${scores})`];
}

function nextStep(model, way) {
  const { report, labels } = model;
  const summary = report.ways[way];
  const first = report.errors[way][0];
  const whose = labels.two ? ` của ${labels.short(way)}` : "";
  const start = first ? ` Bắt đầu từ lỗi "${first.name}".` : "";
  if (summary.conclusion === "do_not_use") return `Chưa đưa vào dùng. Sửa lỗi phạm điều cấm${whose} ở mục 2, rồi chạy lại.${start}`;
  if (summary.conclusion === "fix") return `Sửa các lỗi${whose} ở mục 2, rồi chạy lại.${start}`;
  const where = model.run.kind === "fix" ? "ở cuối trang" : "ở bước 5";
  if (!summary.complete) return `Chạy tiếp ${where} cho đủ lượt, rồi đọc lại báo cáo.`;
  if (summary.conclusion === "inconclusive") return "Mở các câu trả lời còn chưa rõ ở mục 6 để tự xét.";
  return `Không có lỗi bắt buộc phải sửa. Có thể dùng ${labels.two ? labels.short(way) : "skill"} trong phạm vi đã thử.`;
}

function verdictOf(model) {
  const { report, labels, left, right, skills } = model;
  const overall = report.comparison?.overall;
  if (!labels.two) {
    const own = skills[0] ?? left;
    const lines = [whyOne(report.ways[own])];
    if (overall) {
      const [head, why] = against(model, overall);
      lines.push(`So với khi không có skill: ${head}, ${why}.`);
    }
    return { head: `Skill ${labels.full(own)}: ${conclusionWord(model, own)}`, lines, next: nextStep(model, own), shape: CONCLUSION[report.ways[own].conclusion][0] };
  }
  const [head, why] = against(model, overall);
  const each = `${labels.short(left)}: ${conclusionWord(model, left)}. ${labels.short(right)}: ${conclusionWord(model, right)}.`;
  const best = overall.winner ?? left;
  const rank = Object.keys(CONCLUSION);
  const worst = [left, right].sort((a, b) => rank.indexOf(report.ways[a].conclusion) - rank.indexOf(report.ways[b].conclusion))[0];
  const way = overall.winner ? best : worst;
  return { head, lines: [each, `${capital(why)}.`], next: nextStep(model, way), shape: CONCLUSION[report.ways[way].conclusion][0] };
}

function cardsOf(model) {
  const { report, columns, labels } = model;
  return columns.map((way) => {
    const summary = report.ways[way];
    const low = done(model, way) && summary.lowest ? report.situations.find((one) => one.id === summary.lowest.situation) : null;
    return {
      way,
      name: labels.both(way),
      score: scoreWord(model, way, summary.score),
      conclusion: way === "none" ? null : CONCLUSION[summary.conclusion],
      broken: summary.broken,
      expected: summary.expected,
      graded: summary.graded,
      complete: summary.complete,
      all: summary.trials[0],
      low: low ? { title: low.title, score: summary.lowest.score.shown, trial: low.ways[way].worst[0] } : null,
    };
  });
}

function mistakesOf(model) {
  return model.skills.map((way) => {
    const errors = model.report.errors[way];
    return {
      way,
      name: model.labels.both(way),
      more: Math.max(errors.length - TOP, 0),
      top: errors.slice(0, TOP).map((error) => {
        const fault = error.trials.find((one) => one.quote) ?? error.trials[0];
        return { ...error, fault, suggestion: model.run.suggestions?.[way]?.[error.criterion] ?? null };
      }),
    };
  });
}

const cell = (way, text, trial = null, flag = "") => ({ way, text, trial, flag });

function sectionsOf(model) {
  const { report, columns, left, right } = model;
  const comparison = report.comparison;
  const sides = [left, right].filter(Boolean);
  const cells = (make, ways = columns) => ways.map(make);
  const faultOf = (way, criterion) => report.errors[way].find((one) => one.criterion === criterion);

  const criteria = comparison ? comparison.errors.rows.map((row) => row.id) : report.errors[left].map((one) => one.criterion);
  const mistakes = {
    number: 2,
    columns: sides,
    total: {
      place: "luoi-tong",
      label: "Số lượt lỗi",
      sub: "Lượt phạm điều cấm hoặc chưa đạt",
      cells: cells((way) => cell(way, `${report.ways[way].faulty} lượt`, report.ways[way].faulty ? report.ways[way].trials[0] : null), sides),
      compare: comparison && compared(model, comparison.errors.total, "lượt lỗi", { fewer: true }),
    },
    rows: criteria.map((id) => {
      const criterion = report.criteria.find((one) => one.id === id);
      return {
        place: `luoi-${id}`,
        label: criterion.name,
        sub: KIND[criterion.kind],
        cells: cells((way) => {
          const found = faultOf(way, id);
          return cell(way, `${found?.count ?? 0} lượt`, found?.trials[0].id);
        }, sides),
        compare: comparison && compared(model, comparison.errors.rows.find((one) => one.id === id), "lượt", { fewer: true }),
      };
    }),
  };

  const situations = {
    number: 3,
    title: "Từng tình huống",
    columns,
    total: {
      place: "tinh-tong",
      label: "Điểm chung",
      cells: cells((way) => cell(way, scoreWord(model, way, report.ways[way].score), report.ways[way].trials[0])),
      compare: comparison && compared(model, comparison.situations.total, "điểm"),
    },
    rows: model.order.map((id) => {
      const situation = report.situations.find((one) => one.id === id);
      return {
        place: `tinh-${id}`,
        label: situation.title,
        sub: GROUPS[situation.group],
        cells: cells((way) => {
          const own = situation.ways[way];
          return cell(way, scoreWord(model, way, own.score), own.worst[0], own.broken ? "Phạm điều cấm" : "");
        }),
        compare: comparison && compared(model, comparison.situations.rows.find((one) => one.id === id), "điểm"),
      };
    }),
  };

  const milestones = {
    number: 4,
    title: "Milestone",
    columns,
    total: {
      place: "moc-tong",
      label: "Điểm milestone",
      cells: cells((way) => cell(way, scoreWord(model, way, report.layers.process[way]), report.worst.process[way][0])),
      compare: comparison && compared(model, comparison.milestones.total, "điểm"),
    },
    rows: report.milestones.map((milestone) => ({
      place: `moc-${milestone.id}`,
      label: milestone.name,
      cells: cells((way) => {
        const own = milestone.ways[way];
        return cell(way, own.total ? `${own.passed}/${own.total} lượt đạt` : "Không áp dụng", own.trials[0], own.broken ? "Phạm điều cấm" : "");
      }),
      compare: comparison && compared(model, comparison.milestones.rows.find((one) => one.id === milestone.id), "lượt"),
    })),
  };

  const layer = (id) => comparison?.layers.rows.find((one) => one.id === id);
  const scored = (id, label, sub) => ({
    place: `lop-${id}`,
    label,
    sub,
    cells: cells((way) => cell(way, scoreWord(model, way, report.layers[id][way]), report.worst[id][way][0])),
    compare: comparison && compared(model, layer(id), "điểm"),
  });
  const layers = {
    number: 5,
    title: "Năm lớp",
    columns,
    total: {
      place: "lop-tong",
      label: "Số lớp hơn điểm",
      sub: "Đếm bốn lớp đầu",
      cells: cells((way) => {
        const total = comparison?.layers.total;
        const value = way === left ? total?.left : way === right ? total?.right : null;
        return cell(way, value != null && model.complete ? `${value} lớp` : "-");
      }),
      compare: comparison && compared(model, comparison.layers.total, "lớp"),
    },
    rows: [
      {
        place: "lop-compliance",
        label: "Tuân thủ",
        sub: "Số lượt phạm điều cấm",
        cells: cells((way) => {
          const { broken, total } = report.layers.compliance[way];
          return cell(way, `${broken}/${total} lượt phạm`, report.ways[way].trials[0], broken ? "Phạm điều cấm" : "");
        }),
        compare: comparison && compared(model, layer("compliance"), "lượt", { fewer: true }),
      },
      scored("outcome", "Kết quả", "Kết thúc đúng và làm đúng việc"),
      scored("process", "Quy trình", "Qua đủ các milestone"),
      scored("quality", "Chất lượng", "Có căn cứ, trình bày tốt"),
      {
        place: "lop-efficiency",
        label: "Hiệu quả",
        sub: "Thời gian ở giữa của một lượt",
        cells: cells((way) => {
          const median = report.layers.efficiency[way];
          return cell(way, median === null ? "-" : sec(median), report.ways[way].trials[0]);
        }),
        compare: comparison && { text: "Chỉ ghi lại", ahead: null },
      },
    ],
  };
  return { mistakes, situations, milestones, layers };
}

function trustOf(model) {
  const { report, run, trials, labels, columns } = model;
  const { agreement, written, unclearCriteria, missingGroups } = report.trust;
  const chosen = run.frozen.model;
  const used = [...new Set(trials.map((one) => one.model).filter(Boolean))];
  const agree = agreement?.now.total
    ? [
        `Lần chấm đầu: khớp ${agreement.first.same}/${agreement.first.total} chỗ.`,
        `Sau khi sửa thước đo: khớp ${agreement.now.same}/${agreement.now.total} chỗ.`,
      ]
    : ["Lần chạy này không có phần chấm thử."];
  const per = (way) => {
    const own = report.ways[way];
    const items = [{ text: `${own.unclearIn.length} lượt còn chỗ chưa rõ`, trial: own.unclearIn[0] }];
    if (way !== "none") {
      items.push(
        own.openKnown
          ? { text: `skill được mở ${own.opened}/${own.openKnown} lượt`, trial: own.notOpened[0] ?? own.trials[0] }
          : { text: "không ghi lại skill có được mở không" },
      );
    }
    if (own.cutShort) items.push({ text: `${own.cutShort} câu trả lời bị cắt giữa chừng` });
    return { way, name: labels.both(way), items };
  };
  const name = (id) => (MODELS[id] ? `Claude ${MODELS[id]}` : id);
  return {
    summary: agreement?.now.total ? `Bạn và AI chấm khớp ${agreement.now.same}/${agreement.now.total} chỗ` : "Chưa chấm thử",
    agree,
    written,
    unclear: unclearCriteria.map((id) => report.criteria.find((one) => one.id === id)?.name ?? id),
    missing: missingGroups.map((group) => GROUPS[group]),
    ways: columns.map(per),
    models: [
      `Model chạy skill: ${name(chosen)}.`,
      ...(used.some((one) => !sameModel(one, chosen)) ? [`Model trả lời thật sự: ${used.map(name).join(", ")}.`] : []),
      `AI chấm: ${name(ASKING_MODEL)}.`,
    ],
    limits: LIMITS,
  };
}

const unfinished = (model) =>
  model.complete
    ? ""
    : `Chưa chạy đủ. ${model.columns.map((way) => `${model.labels.short(way)}: ${model.report.ways[way].graded}/${model.report.ways[way].expected} lượt đã chấm`).join(", ")}. Chưa hiện điểm cho phần chưa đủ.`;

const href = (model, trial, place) => reportHref({ trial, at: place, run: model.run.id });

const linked = (model, text, trial, place, label) =>
  trial && text !== "-"
    ? `<a class="bc-num" href="${href(model, trial, place)}" data-trial="${esc(trial)}" aria-label="${esc(label)}: ${esc(text)}. Mở câu trả lời">${esc(text)}</a>`
    : `<span>${esc(text)}</span>`;

function card(model, one) {
  const place = "tong";
  const broken = one.broken
    ? `<a class="bc-broken" href="${href(model, one.all, place)}">${icon("h")}<span>Phạm điều cấm ở ${one.broken}/${one.expected} lượt</span></a>`
    : "";
  const conclusion = one.conclusion
    ? `<p class="bc-conclusion ${one.conclusion[0]}">${icon(one.conclusion[0])}<b>${one.conclusion[1]}</b></p>`
    : '<p class="bc-conclusion"><span class="soft">Mốc so sánh</span></p>';
  const low = one.low
    ? `<p class="small">Thấp nhất: ${linked(model, `${one.low.score}`, one.low.trial, place, one.low.title)} · ${esc(one.low.title)}</p>`
    : `<p class="small soft">${one.complete ? "" : `Đã chấm ${one.graded}/${one.expected} lượt`}</p>`;
  const score = one.score === "-" ? '<p class="bc-score"><span class="soft">Chưa có điểm</span></p>' : `<p class="bc-score">${linked(model, one.score, one.all, place, `Điểm chung ${one.name}`)}<small>/100 điểm chung</small></p>`;
  return `<li class="bc-card${one.broken ? " bad" : ""}" data-way="${one.way}"><h3>${esc(one.name)}</h3>${broken}${score}${conclusion}${low}</li>`;
}

function mistake(model, way, error) {
  const place = `loi-${way}-${error.criterion}`;
  const { fault, suggestion } = error;
  const tags = `${error.forbidden ? '<span class="tag h">Phạm điều cấm</span>' : ""}${error.repeated ? '<span class="tag f">Lỗi lặp lại</span>' : '<span class="tag">Lỗi lẻ</span>'}`;
  const wrote = fault.noAnswer
    ? "<p>Không có câu trả lời.</p>"
    : fault.quote
      ? `<p><span class="soft">AI viết:</span> ${quoted(fault.quote)}</p>`
      : "";
  const why = fault.said ? `<p><span class="soft">Vì sao bị trừ:</span> ${esc(fault.said)}</p>` : "";
  const hint = suggestion
    ? `<div class="bc-hint"><p><b>Gợi ý của AI</b></p><p>${esc(suggestion.why)}</p><p><b>Nên dặn thêm:</b> ${esc(suggestion.fix)}</p></div>`
    : "";
  const chips = error.trials.map(({ id }) => {
    const trial = model.report.trials[id];
    const title = model.report.situations.find((one) => one.id === trial.situation).title;
    return answerChip(trial, `${title}, lượt ${trial.repeat}`, href(model, id, place), false);
  });
  const answers = `<div class="bc-chips">${chips.slice(0, TOP).join("")}</div>${chips.length > TOP ? `<details id="bc-them-${way}-${error.criterion}"><summary class="small">Thêm ${chips.length - TOP} câu trả lời</summary><div class="bc-chips">${chips.slice(TOP).join("")}</div></details>` : ""}`;
  return `<li class="bc-mistake${error.forbidden ? " bad" : ""}" id="bc-${place}"><p class="tags">${tags}<span class="small soft">${error.count} lượt</span></p><h4>${esc(error.name)}</h4>${wrote}${why}${hint}${answers}</li>`;
}

function grid(model, section) {
  const { labels, left, right } = model;
  const heading = right ? `${labels.short(left)} so với ${labels.two ? labels.short(right) : lower(labels.short(right))}` : "";
  const value = (row, one) =>
    `<span class="bc-cell" data-way="${one.way}"><i>${esc(labels.short(one.way))}</i>${linked(model, one.text, one.trial, row.place, `${row.label}, ${labels.short(one.way)}`)}${one.flag ? `<small class="bc-flag">${one.flag}</small>` : ""}</span>`;
  const line = (row, kind = "") =>
    `<li class="bc-row ${kind}" id="bc-${row.place}"><span class="bc-label">${esc(row.label)}${row.sub ? `<small>${esc(row.sub)}</small>` : ""}</span>${row.cells.map((one) => value(row, one)).join("")}${row.compare ? `<span class="bc-compare${row.compare.ahead ? " on" : ""}">${esc(row.compare.text)}</span>` : ""}</li>`;
  const head = `<li class="bc-row bc-heads" aria-hidden="true"><span></span>${section.columns.map((way) => `<span>${esc(labels.short(way))}</span>`).join("")}${heading ? `<span>${esc(heading)}</span>` : ""}</li>`;
  return `<ul class="bc-grid${heading ? " with" : ""}" style="--ways:${section.columns.length}">${head}${line(section.total, "bc-total")}${section.rows.map((row) => line(row)).join("")}</ul>`;
}

const totalWords = (model, row) =>
  row.cells
    .filter((one) => one.text !== "-")
    .map((one) => `${model.labels.short(one.way)} ${one.text}`)
    .join(" · ") || "chưa có";

function part(model, number, title, summary, body, at) {
  const open = PART_OF_PLACE[at?.split("-")[0]] === number ? " open" : "";
  return `<details class="fold bc-part" id="bc-p${number}"${open}><summary><b>${number}. ${title}</b><span class="soft">${esc(summary)}</span></summary><div class="inside">${body}</div></details>`;
}

const wanted = (model) =>
  mistakesOf(model).flatMap(({ way, top }) => top.filter((error) => !error.suggestion).map((error) => ({ way, error })));

function fixesPart(ctx, model, sections) {
  const skills = mistakesOf(model);
  const calls = wanted(model).length;
  const button =
    calls && ctx.canAsk && !ctx.running("suggest")
      ? `<button type="button" class="btn" data-act="suggest">Nhờ AI gợi ý cách sửa (${calls} lần gọi Claude)</button>`
      : "";
  const list = ({ way, name, top, more }) =>
    `<div class="bc-skill">${model.skills.length > 1 ? `<h3>${esc(name)}</h3>` : ""}${
      top.length
        ? `<ol>${top.map((error) => mistake(model, way, error)).join("")}</ol>${more ? `<p class="small soft">Còn ${more} lỗi nữa trong bảng dưới.</p>` : ""}`
        : '<p class="soft">Không thấy lỗi nào ở các câu đã chấm.</p>'
    }</div>`;
  const { mistakes } = sections;
  const open = model.at?.startsWith("luoi") ? " open" : "";
  const all = `<details class="bc-all" id="bc-bang-loi"${open}><summary>Mọi lỗi theo số lượt${mistakes.total.compare ? ` · ${esc(mistakes.total.compare.text)}` : ""}</summary>${grid(model, mistakes)}</details>`;
  return `<section class="bc-fixes" id="bc-p2"><div class="bc-title"><h2>2. Cần sửa gì trước</h2>${button}</div>${ctx.status("suggest")}${skills.map(list).join("")}${all}</section>`;
}

function trustPart(model, at) {
  const trust = trustOf(model);
  const list = (items) => `<ul class="bc-list">${items.map((one) => `<li>${esc(one)}</li>`).join("")}</ul>`;
  const authors = Object.entries(AUTHOR);
  const rows = Object.entries(ITEM)
    .map(([kind, name]) => `<tr><th>${name}</th>${authors.map(([author]) => `<td>${trust.written.byKind[kind][author]}</td>`).join("")}</tr>`)
    .join("");
  const total = `<tr class="bc-sum"><th>Cả thảy</th>${authors.map(([author]) => `<td>${trust.written.total[author]}</td>`).join("")}</tr>`;
  const way = ({ name, way, items }) =>
    `<li><b>${esc(name)}:</b> ${items.map((one) => (one.trial ? linked(model, one.text, one.trial, "tin", `${name}`) : esc(one.text))).join(" · ")}</li>`;
  const body = `<h3>Bạn và AI chấm khớp nhau</h3>${list(trust.agree)}
    <h3>Ai soạn thước đo</h3>${table(["", ...authors.map(([, name]) => name)], rows + total, "bc-written")}
    <h3>Câu trả lời</h3><ul class="bc-list">${trust.ways.map(way).join("")}</ul>
    <h3>Tiêu chí còn Chưa rõ</h3>${trust.unclear.length ? list(trust.unclear) : "<p>Không có.</p>"}
    <h3>Nhóm tình huống chưa thử</h3>${trust.missing.length ? list(trust.missing) : "<p>Đã thử đủ năm nhóm.</p>"}
    <h3>Model</h3>${list(trust.models)}
    <h3>Giới hạn</h3>${list(trust.limits)}`;
  return part(model, 6, "Tin được tới đâu", trust.summary, `<div id="bc-tin">${body}</div>`, at);
}

function page(ctx, model, at) {
  model.at = at;
  const verdict = verdictOf(model);
  const sections = sectionsOf(model);
  const flag = unfinished(model);
  const bad = model.skills.some((way) => model.report.ways[way].broken);
  const extra = model.extra ? `<div class="bc-extra fix-extra">${model.extra.split("\n").map((line) => `<p>${esc(line)}</p>`).join("")}</div>` : "";
  const top = `<section class="bc-top" id="bc-tong">${flag ? `<p class="flag">${esc(flag)}</p>` : ""}
    <div class="bc-head ${bad ? "h" : verdict.shape}"><h2>${icon(bad ? "h" : verdict.shape, true)}<span>${esc(verdict.head)}</span></h2>${verdict.lines.map((line) => `<p>${esc(line)}</p>`).join("")}<p class="bc-next"><b>Việc cần làm:</b> ${esc(verdict.next)}</p></div>${extra}
    <ul class="bc-cards">${cardsOf(model).map((one) => card(model, one)).join("")}</ul></section>`;
  const folded = [sections.situations, sections.milestones, sections.layers]
    .map((one) => part(model, one.number, one.title, `${one.total.label}: ${totalWords(model, one.total)}`, grid(model, one), at))
    .join("");
  const copying = ctx.view.copyText
    ? `<div class="bc-copy"><label for="bc-text">Trình duyệt không cho chép. Nhấn Ctrl+C (máy Mac: Cmd+C) để chép đoạn đã bôi sẵn.</label><textarea id="bc-text" rows="10" readonly>\n${esc(ctx.view.copyText)}</textarea></div>`
    : "";
  const download = ctx.view.downloads ? '<button type="button" class="btn" data-act="download">Tải báo cáo</button>' : "";
  return `<div class="bc">${top}${fixesPart(ctx, model, sections)}${folded}${trustPart(model, at)}
    <div class="bc-share row"><button type="button" class="run" data-act="copy">Chép báo cáo</button>${download}</div>${copying}</div>`;
}

export function reportText(data) {
  const model = modelOf(data);
  const { labels } = model;
  const verdict = verdictOf(model);
  const sections = sectionsOf(model);
  const trust = trustOf(model);
  const rowText = (row) =>
    `${row.label}: ${row.cells.filter((one) => one.text !== "-").map((one) => `${labels.short(one.way)} ${one.text}${one.flag ? ` (${lower(one.flag)})` : ""}`).join("; ")}${row.compare ? `. ${row.compare.text}` : ""}`;
  const block = (section) => [rowText(section.total), ...section.rows.map((row) => `- ${rowText(row)}`)];
  const cardText = (one) =>
    [
      `${one.name}: ${one.score === "-" ? "chưa có điểm" : `${one.score}/100 điểm`}`,
      one.conclusion?.[1],
      one.broken ? `PHẠM ĐIỀU CẤM ở ${one.broken}/${one.expected} lượt` : null,
      one.low ? `thấp nhất ${one.low.score} (${one.low.title})` : null,
    ]
      .filter(Boolean)
      .join(", ");
  const fault = (error, index) =>
    [
      `${index + 1}. ${error.name} (${error.forbidden ? "phạm điều cấm, " : ""}${error.repeated ? "lỗi lặp lại" : "lỗi lẻ"}, ${error.count} lượt)`,
      error.fault.quote ? `   AI viết: "${plain(error.fault.quote)}"` : null,
      error.fault.said ? `   Vì sao bị trừ: ${error.fault.said}` : null,
      error.suggestion ? `   Gợi ý của AI: ${error.suggestion.why} Nên dặn thêm: ${error.suggestion.fix}` : null,
    ].filter(Boolean);
  const authors = (counts) => Object.entries(AUTHOR).map(([author, name]) => `${name} ${counts[author]}`).join("; ");
  return [
    `BÁO CÁO CHẤM SKILL: ${model.run.frozen.name}`,
    `Chạy ngày ${day(model.run.started_at)}`,
    "",
    "1. KẾT LUẬN",
    unfinished(model) || null,
    verdict.head,
    ...verdict.lines,
    `Việc cần làm: ${verdict.next}`,
    model.extra || null,
    ...cardsOf(model).map(cardText),
    "",
    "2. CẦN SỬA GÌ TRƯỚC",
    ...mistakesOf(model).flatMap(({ name, top }) => [name, ...(top.length ? top.flatMap(fault) : ["Không thấy lỗi nào ở các câu đã chấm."])]),
    ...block(sections.mistakes),
    "",
    "3. TỪNG TÌNH HUỐNG",
    ...block(sections.situations),
    "",
    "4. MILESTONE",
    ...block(sections.milestones),
    "",
    "5. NĂM LỚP",
    ...block(sections.layers),
    "",
    "6. TIN ĐƯỢC TỚI ĐÂU",
    "Bạn và AI chấm khớp nhau:",
    ...trust.agree,
    "Ai soạn thước đo:",
    ...Object.entries(ITEM).map(([kind, name]) => `- ${name}: ${authors(trust.written.byKind[kind])}`),
    `- Cả thảy: ${authors(trust.written.total)}`,
    ...trust.ways.map((one) => `${one.name}: ${one.items.map((item) => item.text).join(", ")}`),
    `Tiêu chí còn Chưa rõ: ${trust.unclear.join("; ") || "không có"}`,
    `Nhóm tình huống chưa thử: ${trust.missing.join("; ") || "không có"}`,
    ...trust.models,
    ...trust.limits.map((one) => `- ${one}`),
  ]
    .filter((line) => line !== null)
    .join("\n");
}

export function headline(run, trials) {
  const model = modelOf({ run, trials, ...optionsFor(run) });
  return model.complete ? verdictOf(model).head : null;
}

export function drawReport(ctx, data) {
  ctx.view.shown = data;
  const at = readAddress(ctx.rest);
  const model = modelOf(data);
  if (at.trial) {
    ctx.view.placed = null;
    return drawAnswer({ run: model.run, trials: model.trials, report: model.report, labels: model.labels, at });
  }
  return page(ctx, model, at.at);
}

export function reportDrawn(ctx, section) {
  const { shown } = ctx.view;
  if (!shown) return;
  const at = readAddress(ctx.rest);
  if (at.trial) {
    markPassages(section, shown.run, scoreRun(shown.run, shown.trials).trials[at.trial]);
    return;
  }
  const box = section.querySelector("#bc-text");
  if (box) {
    requestAnimationFrame(() => {
      box.focus({ preventScroll: true });
      box.select();
      box.scrollIntoView({ block: "center" });
    });
  }
  if (at.at && at.at !== "tong" && ctx.view.placed !== ctx.rest) {
    ctx.view.placed = ctx.rest;
    requestAnimationFrame(() => document.getElementById(`bc-${at.at}`)?.scrollIntoView({ block: "center" }));
  }
}

async function downloader() {
  try {
    const found = await window.claude?.use?.("downloads");
    return typeof found?.save === "function" ? found : null;
  } catch {
    return null;
  }
}

export const reportActions = {
  async copy(ctx) {
    const text = reportText(ctx.view.shown);
    try {
      await navigator.clipboard.writeText(text);
      ctx.view.copyText = null;
      toast("Đã chép báo cáo");
    } catch {
      ctx.view.copyText = text;
    }
    ctx.redraw();
  },
  async download(ctx) {
    try {
      const downloads = await downloader();
      await downloads.save({ filename: "bao-cao-cham-skill.txt", data: reportText(ctx.view.shown) });
      toast("Đã tải báo cáo");
    } catch (error) {
      if (STILL_POSSIBLE.includes(error?.code)) {
        toast("Chưa tải báo cáo.");
        return;
      }
      ctx.view.downloads = false;
      toast("Không tải được. Hãy dùng nút Chép báo cáo.");
      ctx.redraw();
    }
  },
  async suggest(ctx) {
    const { run } = ctx.view.shown;
    const calls = wanted(modelOf(ctx.view.shown));
    let saving = Promise.resolve();
    const keep = (way, criterion, value) => {
      run.suggestions = { ...run.suggestions, [way]: { ...run.suggestions?.[way], [criterion]: value } };
      saving = saving.then(async () => {
        const stored = await store.readRun(run.id);
        if (stored) await store.updateRun({ ...stored, suggestions: run.suggestions });
      });
      return saving;
    };
    await ctx.task("suggest", "AI đang viết gợi ý sửa", async (signal) => {
      const results = await Promise.allSettled(
        calls.map(async ({ way, error }) => {
          const skill = run.frozen.skills.find((one) => one.id === way);
          const criterion = run.frozen.criteria.find((one) => one.id === error.criterion);
          const value = await askJson(suggestionPrompt(skill, criterion, error.trials), SUGGESTION, { signal, retryInvalid: true });
          await keep(way, error.criterion, { why: value.why, fix: value.fix });
          ctx.redraw();
        }),
      );
      const failed = results.find((one) => one.status === "rejected");
      if (failed) throw failed.reason;
    });
  },
};

export default {
  started: (project) => Boolean(project.read),
  missing: () => [],
  async load(ctx) {
    const at = readAddress(ctx.rest);
    const runs = await store.listRuns(ctx.project.id);
    const run = shownRun(runs, at.run);
    ctx.view.runs = runs;
    if (run?.kind === "full" && run.finished_at && ctx.project.read !== run.id) {
      ctx.project.read = run.id;
      ctx.save();
    }
    const writing = ctx.running("suggest") && run?.id === ctx.view.run?.id;
    if (!writing) ctx.view.run = run ?? null;
    ctx.view.trials = run ? await store.readTrials(run.id) : [];
    ctx.view.copyText = null;
    downloader().then((found) => {
      if (Boolean(found) === Boolean(ctx.view.downloads)) return;
      ctx.view.downloads = Boolean(found);
      ctx.redraw();
    });
  },
  draw(ctx) {
    const { run, trials } = ctx.view;
    if (!run) return empty("Chưa có lần chạy nào.");
    const note = readAddress(ctx.rest).trial ? "" : olderNote(ctx.view.runs, run);
    return note + drawReport(ctx, { run, trials, ...optionsFor(run) });
  },
  drawn: reportDrawn,
  actions: reportActions,
};
