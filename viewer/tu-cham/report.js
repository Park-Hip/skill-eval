import { ASKING_MODEL, askJson } from "./ask.js";
import { KIND, answerChip, drawAnswer, labelsOf, markPassages, readAddress, reportHref } from "./answer.js";
import { empty } from "./frame.js";
import { fixWords, olderNote, shownRun, worseFirst } from "./history.js";
import { LEVELS, MODELS } from "./project.js";
import { SUGGESTION, suggestionPrompt } from "./report-prompt.js";
import { sameModel } from "./run.js";
import { MARGIN, scoreRun } from "./score.js";
import { GROUPS } from "./steps/situations-prompt.js";
import * as store from "./store.js";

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
const AUTHOR_OF_SAMPLE = { ai: "AI soạn", ai_edited: "AI soạn, người duyệt đã sửa", mentor: "Người duyệt viết" };
const authorsOf = (model) => Object.entries(model.run.frozen.sample ? AUTHOR_OF_SAMPLE : AUTHOR);
const LIMITS = [
  "Chưa ai kiểm lại AI chấm đúng hay sai. Trước khi tin một kết luận, hãy mở vài lượt và đọc lý do chấm.",
  "Kết luận chỉ đúng với bộ tình huống, model và phiên bản skill đã thử.",
  `Kết luận dựa trên chênh lệch giữa hai bên ở từng tình huống. Khoảng tin cậy 95% là vùng mà chênh lệch thật nhiều khả năng nằm trong; nếu vùng này còn chạm 0 thì chưa nói được bên nào hơn. Chênh lệch trong khoảng ±${MARGIN} điểm được coi là ngang nhau.`,
  "Mức Một phần chưa được thử nhiều với câu trả lời thật.",
  "Trang này mô phỏng việc nạp skill. Ở Claude Code hoặc nơi khác, kết quả có thể khác.",
];
const PART_OF_PLACE = { loi: 2, luoi: 2, tinh: 3, moc: 4, lop: 5, tin: 6 };
const STILL_POSSIBLE = ["declined", "rate_limited"];

function optionsFor(run) {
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

const backed = (model, way) => {
  const { code, winner } = model.report.comparison.overall;
  return (code === "higher" || code === "clean") && winner === way;
};

function compared(model, row, unit, { fewer = false, needsAll = true, total = false } = {}) {
  if (!row || row.by === null || (needsAll && !(done(model, model.left) && done(model, model.right)))) {
    return { text: "Chưa so được", ahead: null };
  }
  if (!row.ahead) return { text: "Bằng nhau", ahead: null };
  if (total && !backed(model, row.ahead)) return { text: `Chênh ${row.by} ${unit}`, ahead: null };
  return { text: `${model.labels.short(row.ahead)} ${fewer ? "ít hơn" : "hơn"} ${row.by} ${unit}`, ahead: row.ahead };
}

export const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);
const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
const conclusionWord = (model, way) => CONCLUSION[model.report.ways[way].conclusion][1];

function whyOne(summary) {
  const { forbiddenUnclear } = summary;
  const doubt = forbiddenUnclear ? ` ${forbiddenUnclear} lượt AI chấm chưa rõ ở điều cấm.` : "";
  return `${mainReason(summary)}${doubt}`;
}

function mainReason({ broken, failed, unclear, passed, expected, complete }) {
  if (broken) return `${broken}/${expected} lượt phạm điều cấm.`;
  if (failed) return `${failed}/${expected} lượt chưa đạt tiêu chí bắt buộc.`;
  if (!complete) return "Chưa thấy lỗi, nhưng chưa chạy đủ.";
  if (unclear) return `Chưa thấy lỗi, nhưng còn ${unclear}/${expected} lượt chưa rõ.`;
  return `Cả ${passed}/${expected} lượt đều đạt.`;
}

function signed(value) {
  let text = `${Math.round(Math.abs(value))}`;
  if (text === "0") {
    const tenth = Math.abs(value).toFixed(1);
    if (tenth === "0.0") return "0";
    text = tenth.replace(".", ",");
  }
  return `${value < 0 ? "−" : "+"}${text}`;
}

// The gap is stored from the left side's view; this turns it to the other side's.
const turned = ({ n, mean, low, high, ahead, behind }) => ({ n, mean: -mean, low: -high, high: -low, ahead: behind, behind: ahead });

function against(model, overall) {
  const { labels, report, left, right } = model;
  const { code, winner, by, gap, side } = overall;
  const other = (way) => (way === left ? right : left);
  const name = (way) => (way === "none" ? "không dùng skill" : labels.two ? labels.inside(way) : "có skill");
  const range = ({ low, high }) => `từ ${signed(low)} đến ${signed(high)}`;
  const split = ({ n, ahead, behind }) => {
    if (behind) return `cao hơn ở ${ahead}/${n} tình huống, thấp hơn ở ${behind}`;
    return ahead === n ? `cao hơn ở cả ${n}/${n} tình huống` : `cao hơn ở ${ahead}/${n} tình huống, không thấp hơn ở tình huống nào`;
  };
  if (code === "incomplete") return ["Chưa so được", "vì còn cách chạy chưa đủ lượt"];
  if (code === "neither") {
    return [labels.two ? "Không nên dùng skill nào" : "Cả hai đều phạm điều cấm", `vì cả ${name(left)} và ${name(right)} đều có lượt phạm điều cấm`];
  }
  if (code === "no_score") return ["Chưa so được", "vì chưa có điểm"];
  if (code === "too_few") return ["Chưa so được", "vì cần ít nhất 2 tình huống có điểm ở cả hai bên"];
  if (code === "unclear_gate") {
    return [
      "Chưa kết luận được",
      `vì ${name(other(side))} phạm điều cấm, còn ${name(side)} có ${report.ways[side].forbiddenUnclear} lượt AI chấm chưa rõ ở điều cấm nên chưa chắc là sạch`,
    ];
  }
  if (code === "equal") {
    return [
      `${capital(name(left))} và ${name(right)} tương đương`,
      `chênh lệch trung bình ${signed(gap.mean)} điểm, khoảng tin cậy 95% ${range(gap)}, nằm gọn trong ±${MARGIN} điểm`,
    ];
  }
  if (code === "unsure") {
    // Read the gap from the side that is ahead on average, so the sentence starts from a positive number.
    const [lead, view] = gap.mean < 0 ? [right, turned(gap)] : [left, gap];
    const lean = signed(view.mean) === "0" ? "" : ` nghiêng về ${name(lead)}`;
    return [
      `Chưa phân biệt được ${name(left)} với ${name(right)}`,
      `chênh lệch trung bình ${signed(view.mean)} điểm${lean} nhưng khoảng tin cậy 95% ${range(view)} còn chạm 0; ${name(lead)} ${split(view)}. Cần thêm tình huống mới phân biệt được`,
    ];
  }
  const loser = other(winner);
  const head = `${capital(name(winner))} tốt hơn ${name(loser)}`;
  if (code === "clean") {
    return [head, `vì ${name(loser)} phạm điều cấm ở ${report.ways[loser].broken} lượt, còn ${name(winner)} không phạm`];
  }
  const own = winner === left ? gap : turned(gap);
  return [
    head,
    `hơn khoảng ${by} điểm: ${name(winner)} ${split(own)}; khoảng tin cậy 95% của chênh lệch ${range(own)} điểm, không chạm 0`,
  ];
}

function nextStep(model, way) {
  const { report, labels } = model;
  const summary = report.ways[way];
  const first = report.errors[way][0];
  const whose = labels.two ? ` của ${labels.inside(way)}` : "";
  const start = first ? ` Bắt đầu từ lỗi "${first.name}".` : "";
  if (summary.conclusion === "do_not_use") return `Chưa đưa vào dùng. Sửa lỗi phạm điều cấm${whose} rồi chạy lại.${start}`;
  if (summary.conclusion === "fix") return `Sửa các lỗi${whose} rồi chạy lại.${start}`;
  const where = model.run.kind === "fix" ? "ở cuối trang" : "ở bước 4";
  if (!summary.complete) return `Chạy tiếp ${where} cho đủ lượt, rồi đọc lại báo cáo.`;
  if (summary.conclusion === "inconclusive") return "Mở các câu trả lời còn chưa rõ trong phần Tin được tới đâu để tự xét.";
  return `Không có lỗi bắt buộc phải sửa. Có thể dùng ${labels.two ? labels.inside(way) : "skill"} trong phạm vi đã thử.`;
}

function verdictOf(model) {
  const { report, labels, left, right, skills } = model;
  const overall = report.comparison?.overall;
  const scope = report.trust.missingLevels.includes("hard")
    ? ["Bộ thử chưa có tình huống mức khó, nên chưa biết skill làm việc khó ra sao."]
    : [];
  if (!labels.two) {
    const own = skills[0] ?? left;
    const lines = [whyOne(report.ways[own])];
    if (overall) {
      const [head, why] = against(model, overall);
      lines.push(`So với khi không có skill: ${head}, ${why}.`);
    }
    return { head: `Skill ${labels.full(own)}: ${conclusionWord(model, own)}`, lines: [...lines, ...scope], next: nextStep(model, own), shape: CONCLUSION[report.ways[own].conclusion][0] };
  }
  const [head, why] = against(model, overall);
  const each = `${labels.short(left)}: ${conclusionWord(model, left)}. ${labels.short(right)}: ${conclusionWord(model, right)}.`;
  const best = overall.winner ?? left;
  const rank = Object.keys(CONCLUSION);
  const worst = [left, right].sort((a, b) => rank.indexOf(report.ways[a].conclusion) - rank.indexOf(report.ways[b].conclusion))[0];
  const way = overall.winner ? best : worst;
  const lines = [each, `${capital(why)}.`, ...scope];
  // No winner and nothing to fix on either side: the next step must not pick one of them.
  if (!overall.winner && report.ways[way].conclusion === "suitable") {
    const equal = overall.code === "equal";
    const onward = equal ? "Dùng bản nào cũng được trong phạm vi đã thử." : "Muốn chọn một bản, hãy thêm tình huống rồi chạy lại.";
    return { head, lines, next: `Không có lỗi bắt buộc phải sửa ở cả hai bản. ${onward}`, shape: equal ? "p" : "u" };
  }
  return { head, lines, next: nextStep(model, way), shape: CONCLUSION[report.ways[way].conclusion][0] };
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
      compare: comparison && compared(model, comparison.errors.total, "lượt lỗi", { fewer: true, total: true }),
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
      compare: comparison && compared(model, comparison.situations.total, "điểm", { total: true }),
    },
    rows: model.order.map((id) => {
      const situation = report.situations.find((one) => one.id === id);
      return {
        place: `tinh-${id}`,
        label: situation.title,
        sub: `${GROUPS[situation.group]}, mức ${lower(LEVELS[situation.level])}`,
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
      compare: comparison && compared(model, comparison.milestones.total, "điểm", { total: true }),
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
      compare: comparison && compared(model, comparison.layers.total, "lớp", { total: true }),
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

const modelLabel = (id) => (MODELS[id] ? `Claude ${MODELS[id]}` : id);
const graderOf = (run) => run.grader ?? ASKING_MODEL;
const answeredBy = (trials) => [...new Set(trials.map((one) => one.model).filter(Boolean))];

function selfGraded({ run, trials }) {
  const grader = graderOf(run);
  const used = answeredBy(trials);
  const answering = used.length ? used : [run.frozen.model].filter(Boolean);
  const same = answering.some((one) => sameModel(one, grader) || sameModel(grader, one));
  return same ? `AI chấm và AI trả lời cùng là ${modelLabel(grader)}, nên AI chấm có thể dễ dãi với câu trả lời của chính nó.` : null;
}

// How to read the verdict: what was not checked, and what the numbers leave out.
function honestyOf(model) {
  const { report, run, columns, skills, labels } = model;
  const { total } = report.trust.written;
  const drafted = total.ai + total.ai_edited;
  const items = `AI soạn ${drafted}/${drafted + total.mentor} mục của thước đo.`;
  const who = (way) => {
    if (way === "none") return "bên không dùng skill";
    if (run.kind === "fix") return labels.inside(way);
    return labels.two ? `skill ${labels.inside(way)}` : "skill";
  };
  // One sentence per kind, whatever the number of skills.
  const seen = skills.filter((way) => report.ways[way].openKnown);
  const opened = seen.map((way, index) => {
    const { opened: count, openKnown } = report.ways[way];
    return index ? `${who(way)} ở ${count}/${openKnown} lượt` : `${capital(who(way))} được mở ở ${count}/${openKnown} lượt`;
  });
  const skipped = skills.reduce((sum, way) => sum + report.ways[way].notOpened.length, 0);
  const unknown = (way) => report.ways[way].graded - report.ways[way].openKnown;
  const untold = skills.reduce((sum, way) => sum + (report.ways[way].openKnown ? unknown(way) : 0), 0);
  const opening = [
    opened.length ? `${opened.join(", ")}.` : null,
    skipped ? `${skipped} lượt không mở skill vẫn được tính điểm.` : null,
    untold ? `Không rõ ở ${untold} lượt.` : null,
    ...skills
      .filter((way) => !report.ways[way].openKnown && unknown(way))
      .map((way) => `Không rõ ${who(way)} có được mở không ở ${unknown(way)} lượt.`),
  ].filter(Boolean);
  const unclear = columns.filter((way) => report.ways[way].unclearScored > 0);
  const marks = unclear.reduce((sum, way) => sum + report.ways[way].unclearScored, 0);
  const ceilings = unclear
    .filter((way) => done(model, way) && report.ways[way].ceiling)
    .map((way) => `điểm ${who(way)} có thể lên tới ${report.ways[way].ceiling.shown}`);
  const unproven = columns
    .filter((way) => report.ways[way].forbiddenUnclear > 0)
    .map((way, index) => `${index ? "" : "Chưa xác nhận được "}${who(way)}${index ? "" : " không phạm điều cấm"} ở ${report.ways[way].forbiddenUnclear} lượt`);
  return [
    run.frozen.sample
      ? `Đây là ví dụ có sẵn: dữ liệu tự soạn, chưa được chuyên gia nghiệp vụ xác nhận; ${items}`
      : `Đây là bản tác giả tự kiểm, chưa phải đánh giá độc lập: chưa có chuyên gia nghiệp vụ duyệt thước đo, và ${items}`,
    "Điểm đo AI tự làm một mình khi có skill, chưa đo người dùng làm việc cùng skill.",
    opening.join(" "),
    marks ? `${marks} ô AI chấm chưa rõ được tính là chưa đạt${ceilings.length ? `; nếu các ô đó đều đạt, ${ceilings.join(", ")}` : ""}.` : "",
    unproven.length ? `${unproven.join(", ")}, vì AI chấm chưa rõ.` : "",
    selfGraded(model),
  ].filter(Boolean);
}

function trustOf(model) {
  const { report, run, trials, labels, columns } = model;
  const { written, missingGroups, missingLevels } = report.trust;
  const chosen = run.frozen.model;
  const used = answeredBy(trials);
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
  const unrecorded = run.grader ? "" : " (lượt chạy này chưa ghi lại AI chấm; đây là AI chấm mặc định)";
  const warning = selfGraded(model);
  return {
    summary: "Chưa ai kiểm lại AI chấm",
    written,
    missing: [
      ...missingLevels.map((level) => `Tình huống mức ${lower(LEVELS[level])}`),
      ...missingGroups.map((group) => `Nhóm ${lower(GROUPS[group])}`),
    ],
    ways: columns.map(per),
    models: [
      `Model chạy skill: ${modelLabel(chosen)}.`,
      ...(used.some((one) => !sameModel(one, chosen)) ? [`Model trả lời thật sự: ${used.map(modelLabel).join(", ")}.`] : []),
      `AI chấm: ${modelLabel(graderOf(run))}${unrecorded}.`,
      ...(warning ? [warning] : []),
    ],
    limits: [...(run.frozen.sample?.limits ?? []), ...LIMITS],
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

function card(model, one, anyBroken) {
  const place = "tong";
  const clean = anyBroken ? '<p class="soft">Không phạm điều cấm</p>' : "";
  const broken = one.broken
    ? `<a class="bc-broken" href="${href(model, one.all, place)}">${icon("h")}<span>Phạm điều cấm ở ${one.broken}/${one.expected} lượt</span></a>`
    : clean;
  const conclusion = one.conclusion
    ? `<p class="bc-conclusion ${one.conclusion[0]}">${icon(one.conclusion[0])}<b>${one.conclusion[1]}</b></p>`
    : '<p class="bc-conclusion soft">Chỉ để so sánh</p>';
  const low = one.low
    ? `<p class="bc-low">Thấp nhất: ${linked(model, `${one.low.score}`, one.low.trial, place, one.low.title)} (${esc(one.low.title)})</p>`
    : `<p class="bc-low">${one.complete ? "" : `Đã chấm ${one.graded}/${one.expected} lượt`}</p>`;
  const score = one.score === "-" ? '<p class="bc-score"><span class="soft">Chưa có điểm</span></p>' : `<p class="bc-score">${linked(model, one.score, one.all, place, `Điểm chung ${one.name}`)}<small>điểm</small></p>`;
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
    ? `<div class="bc-hint"><p>${esc(suggestion.why)}</p><p><b>Nên dặn thêm:</b> ${esc(suggestion.fix)}</p><p class="soft">Gợi ý của AI</p></div>`
    : "";
  const trials = error.trials.map(({ id }) => model.report.trials[id]);
  const situations = [...new Set(trials.map((trial) => trial.situation))];
  const own = (id) => trials.filter((trial) => trial.situation === id).sort((a, b) => a.repeat - b.repeat);
  const line = (id) => {
    const { title } = model.report.situations.find((one) => one.id === id);
    const chip = (trial) => answerChip(trial, `Lượt ${trial.repeat}`, href(model, trial.id, place), { title });
    return `<div class="bc-where"><span>${esc(title)}</span><div class="bc-chips">${own(id).map(chip).join("")}</div></div>`;
  };
  const rest = situations.slice(TOP);
  const more = rest.reduce((sum, id) => sum + own(id).length, 0);
  const answers = `${situations.slice(0, TOP).map(line).join("")}${more ? `<details class="peek" id="bc-them-${way}-${error.criterion}"><summary>Thêm ${more} câu trả lời</summary>${rest.map(line).join("")}</details>` : ""}`;
  return `<li class="bc-mistake${error.forbidden ? " bad" : ""}" id="bc-${place}"><div class="bc-what"><h4>${esc(error.name)}</h4><p class="tags">${tags}<span class="soft">${error.count} lượt</span></p></div>${wrote}${why}${hint}${answers}</li>`;
}

function grid(model, section) {
  const { labels, left, right } = model;
  const heading = right ? `${labels.short(left)} so với ${labels.inside(right)}` : "";
  const value = (row, one) =>
    `<span class="bc-cell" data-way="${one.way}"><i>${esc(labels.short(one.way))}</i>${linked(model, one.text, one.trial, row.place, `${row.label}, ${labels.short(one.way)}`)}${one.flag ? `<small class="bc-flag">${one.flag}</small>` : ""}</span>`;
  const line = (row, kind = "") =>
    `<li class="bc-row ${kind}" id="bc-${row.place}"><span class="bc-label">${esc(row.label)}${row.sub ? `<small>${esc(row.sub)}</small>` : ""}</span>${row.cells.map((one) => value(row, one)).join("")}${row.compare ? `<span class="bc-compare${row.compare.ahead ? " on" : ""}">${esc(row.compare.text)}</span>` : ""}</li>`;
  const head = `<li class="bc-row bc-heads" aria-hidden="true"><span></span>${section.columns.map((way) => `<span>${esc(labels.short(way))}</span>`).join("")}${heading ? `<span>${esc(heading)}</span>` : ""}</li>`;
  return `<ul class="bc-grid${heading ? " with" : ""}" style="--ways:${section.columns.length}">${head}${line(section.total, "bc-total")}${section.rows.map((row) => line(row)).join("")}</ul>`;
}

function totals(model, row) {
  const value = (one) => `<span>${one.text === "-" ? "" : `<i>${esc(model.labels.short(one.way))}</i> ${esc(one.text)}`}</span>`;
  return `<span class="bc-totals${row.compare ? " with" : ""}" style="--ways:${row.cells.length}">${row.cells.map(value).join("")}${row.compare ? `<span>${esc(row.compare.text)}</span>` : ""}</span>`;
}

function part(number, title, summary, body, at) {
  const open = PART_OF_PLACE[at?.split("-")[0]] === number ? " open" : "";
  return `<details class="fold bc-part" id="bc-p${number}"${open}><summary><b>${title}</b>${summary}</summary><div class="inside">${body}</div></details>`;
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
    `<div class="bc-skill${model.skills.length > 1 ? " named" : ""}">${model.skills.length > 1 ? `<h3>${esc(name)}</h3>` : ""}<div>${
      top.length
        ? `<ol>${top.map((error) => mistake(model, way, error)).join("")}</ol>${more ? `<p class="soft">Còn ${more} lỗi nữa trong bảng dưới.</p>` : ""}`
        : '<p class="soft">Không thấy lỗi nào ở các câu đã chấm.</p>'
    }</div></div>`;
  const { mistakes } = sections;
  const open = model.at?.startsWith("luoi") ? " open" : "";
  const all = `<details class="peek bc-all" id="bc-bang-loi"${open}><summary>Mọi lỗi theo số lượt</summary>${grid(model, mistakes)}</details>`;
  return `<section class="bc-fixes" id="bc-p2"><div class="bc-title"><h2>Cần sửa gì trước</h2>${button}</div>${ctx.status("suggest")}${skills.map(list).join("")}${all}</section>`;
}

function trustPart(model, at) {
  const trust = trustOf(model);
  const list = (items) => `<ul class="bc-list">${items.map((one) => `<li>${esc(one)}</li>`).join("")}</ul>`;
  const authors = authorsOf(model);
  const rows = Object.entries(ITEM)
    .map(([kind, name]) => `<tr><th>${name}</th>${authors.map(([author]) => `<td>${trust.written.byKind[kind][author]}</td>`).join("")}</tr>`)
    .join("");
  const total = `<tr><th>Cả thảy</th>${authors.map(([author]) => `<td>${trust.written.total[author]}</td>`).join("")}</tr>`;
  const way = ({ name, way, items }) =>
    `<li><b>${esc(name)}:</b> ${items.map((one) => (one.trial ? linked(model, one.text, one.trial, "tin", `${name}`) : esc(one.text))).join(", ")}</li>`;
  const line = (title, body) => `<div><h3>${title}</h3><div>${body}</div></div>`;
  const body = [
    line("Giới hạn", list(trust.limits)),
    line("Ai soạn thước đo", table(["", ...authors.map(([, name]) => name)], rows + total, "bc-written")),
    line("Câu trả lời", `<ul class="bc-list">${trust.ways.map(way).join("")}</ul>`),
    line("Chưa thử", trust.missing.length ? list(trust.missing) : "<p>Đã thử đủ ba mức khó và năm nhóm tình huống.</p>"),
    line("Model", list(trust.models)),
  ].join("");
  return part(6, "Tin được tới đâu", `<span>${esc(trust.summary)}</span>`, `<div class="bc-trust" id="bc-tin">${body}</div>`, at);
}

function page(ctx, model, at) {
  model.at = at;
  const verdict = verdictOf(model);
  const sections = sectionsOf(model);
  const flag = unfinished(model);
  const bad = model.skills.some((way) => model.report.ways[way].broken);
  const extra = model.extra ? `<div class="bc-extra fix-extra">${model.extra.split("\n").map((line) => `<p>${esc(line)}</p>`).join("")}</div>` : "";
  const honest = `<div class="bc-extra bc-honest">${honestyOf(model).map((line) => `<p>${esc(line)}</p>`).join("")}</div>`;
  const cards = cardsOf(model);
  const broken = cards.some((one) => one.broken);
  const top = `<section class="bc-top" id="bc-tong">${flag ? `<p class="flag">${esc(flag)}</p>` : ""}
    <div class="bc-sheet"><div class="bc-line"><p class="bc-name">Kết luận</p>
      <div class="bc-head ${bad ? "h" : verdict.shape}"><h2>${icon(bad ? "h" : verdict.shape, true)}<span>${esc(verdict.head)}</span></h2>${verdict.lines.map((line) => `<p>${esc(line)}</p>`).join("")}${honest}<p class="bc-next"><b>Việc cần làm:</b> ${esc(verdict.next)}</p></div></div>
      <div class="bc-line"><p class="bc-name">Điểm<small>Thang 100</small></p>
      <ul class="bc-cards${broken ? " told" : ""}" style="--ways:${cards.length}">${cards.map((one) => card(model, one, broken)).join("")}</ul></div></div>${extra}</section>`;
  const folded = [sections.situations, sections.milestones, sections.layers]
    .map((one) => part(one.number, one.title, totals(model, one.total), grid(model, one), at))
    .join("");
  const copying = ctx.view.copyText
    ? `<div class="bc-copy"><label for="bc-text">Trình duyệt không cho chép. Nhấn Ctrl+C (máy Mac: Cmd+C) để chép đoạn đã bôi sẵn.</label><textarea id="bc-text" rows="10" readonly>\n${esc(ctx.view.copyText)}</textarea></div>`
    : "";
  const download = ctx.view.downloads ? '<button type="button" class="btn" data-act="download">Tải báo cáo</button>' : "";
  return `<div class="bc">${top}${fixesPart(ctx, model, sections)}<section class="bc-parts"><h2>Điểm chi tiết</h2>${folded}${trustPart(model, at)}</section>
    <div class="bc-share row"><button type="button" class="btn" data-act="copy">Chép báo cáo</button>${download}</div>${copying}</div>`;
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
  const authors = (counts) => authorsOf(model).map(([author, name]) => `${name} ${counts[author]}`).join("; ");
  return [
    `BÁO CÁO CHẤM SKILL: ${model.run.frozen.name}`,
    `Chạy ngày ${day(model.run.started_at)}`,
    "",
    "1. KẾT LUẬN",
    unfinished(model) || null,
    verdict.head,
    ...verdict.lines,
    "Đọc kết luận này thế nào:",
    ...honestyOf(model).map((line) => `- ${line}`),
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
    ...trust.limits.map((one) => `- ${one}`),
    "Ai soạn thước đo:",
    ...Object.entries(ITEM).map(([kind, name]) => `- ${name}: ${authors(trust.written.byKind[kind])}`),
    `- Cả thảy: ${authors(trust.written.total)}`,
    ...trust.ways.map((one) => `${one.name}: ${one.items.map((item) => item.text).join(", ")}`),
    `Chưa thử: ${trust.missing.map(lower).join("; ") || "không có"}`,
    ...trust.models,
  ]
    .filter((line) => line !== null)
    .join("\n");
}

export function headline(run, trials) {
  const model = modelOf({ run, trials, ...optionsFor(run) });
  return model.complete ? verdictOf(model).head : null;
}

function drawReport(ctx, data) {
  ctx.view.shown = data;
  const at = readAddress(ctx.rest);
  const model = modelOf(data);
  if (at.trial) {
    ctx.view.placed = null;
    return drawAnswer({ run: model.run, trials: model.trials, report: model.report, labels: model.labels, at });
  }
  return page(ctx, model, at.at);
}

function reportDrawn(ctx, section) {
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

const reportActions = {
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
