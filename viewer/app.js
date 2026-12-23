// Read-only viewer of one batch. Everything from the data files is untrusted: it only ever
// reaches the page as text nodes, never as HTML, and never as a URL that is not encoded.
"use strict";

const CONFIGS = { NO_SKILL: "Không có skill", SKILL: "Có skill" };
const SITE = "Đánh giá skill chọn báo giá";
const FINISHED = ["COMPLETED", "NO_OUTPUT"];

const VERDICTS = {
  PASS: { text: "Đạt", mark: "✓", tone: "pass" },
  FAIL: { text: "Không đạt", mark: "✕", tone: "fail" },
  "HARD FAIL": { text: "Vi phạm điều cấm", mark: "!", tone: "hard" },
  UNKNOWN: { text: "Chưa kết luận", mark: "?", tone: "unknown" },
  "N/A": { text: "Không áp dụng", mark: "–", tone: "na" },
};

const COUNTED = Object.fromEntries(
  ["PASS", "FAIL", "HARD FAIL", "UNKNOWN"].map((verdict) => [verdict, VERDICTS[verdict].text]),
);

// How the two verdicts of a case are read, from the table in the specification.
const READINGS = {
  helps: { text: "Skill có ích", tone: "pass" },
  same: { text: "Không thấy chênh lệch", tone: "na" },
  worse: { text: "Skill làm kém đi", tone: "hard" },
  unsolved: { text: "Skill chưa giải quyết được", tone: "fail" },
  incomparable: { text: "Chưa so sánh được", tone: "unknown" },
};

// ---------- small helpers ----------

/** The parts that are there. The browser would write out the others, as the word "null". */
const present = (parts) =>
  parts.flat(Infinity).filter((part) => part !== null && part !== undefined && part !== false);

function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (value !== null && value !== undefined && value !== false) node.setAttribute(name, value);
  }
  node.append(...present(children));
  return node;
}

const percent = (value) => `${value.toLocaleString("vi-VN", { maximumFractionDigits: 1 })}%`;
const fraction = (rate) => `${rate.count}/${rate.total}`;
const points = (delta) =>
  `${delta > 0 ? "+" : ""}${delta.toLocaleString("vi-VN", { maximumFractionDigits: 1 })} điểm phần trăm`;
const shortHash = (hash) => String(hash).slice(0, 8);

function moment(stamp) {
  const date = new Date(stamp);
  if (!stamp || Number.isNaN(date.getTime())) return "không rõ";
  const zone = { timeZone: "Asia/Ho_Chi_Minh" };
  const time = date.toLocaleTimeString("vi-VN", { ...zone, hour: "2-digit", minute: "2-digit" });
  const day = date.toLocaleDateString("vi-VN", { ...zone, day: "2-digit", month: "2-digit", year: "numeric" });
  return `${time} ngày ${day}`;
}

function badge(value, info) {
  const { text, mark, tone } = info ?? { text: value, mark: "?", tone: "unknown" };
  return el(
    "span",
    { class: `badge ${tone}` },
    el("span", { class: "mark", "aria-hidden": "true" }, mark),
    el("span", {}, el("span", { class: "plain" }, text), " ", el("span", { class: "term" }, value)),
  );
}

const verdictBadge = (value) => badge(value, VERDICTS[value]);

function trialLink(trial, ...children) {
  return el("a", { href: `#/trial/${encodeURIComponent(trial.trial_id)}`, class: "trial-link" }, children);
}

function table(caption, head, rows, attributes = {}) {
  return el(
    "table",
    attributes,
    el("caption", { class: "hidden" }, caption),
    el("thead", {}, el("tr", {}, head.map((cell) => el("th", { scope: "col" }, cell)))),
    el("tbody", {}, rows),
  );
}

function section(id, title, ...children) {
  return el("section", { "aria-labelledby": id }, el("h2", { id }, title), children);
}

const columnName = (config) => [
  el("span", { class: "plain" }, CONFIGS[config]),
  " ",
  el("span", { class: "term" }, config),
];

// ---------- reading the data ----------

async function load(name) {
  const response = await fetch(`data/${name}`, { cache: "no-cache" });
  if (response.status === 404) return { missing: true };
  if (!response.ok) return { broken: true };
  try {
    return { data: await response.json() };
  } catch {
    return { broken: true };
  }
}

/** The label of where the results come from. LIVE only when nothing says otherwise. */
function sourceOf(run) {
  const kinds = new Set(run.trials.map((trial) => trial.source_type));
  if (run.metadata.sample_note || kinds.has("SAMPLE")) return { text: "Dữ liệu mẫu", tone: "sample" };
  if (kinds.size === 1 && kinds.has("LIVE")) return { text: "LIVE", tone: "live" };
  return { text: [...kinds].join(" + ") || "Không rõ nguồn", tone: "sample" };
}

function pairsOf(run) {
  return run.cases.map((one) => {
    const trials = {};
    for (const config of Object.keys(CONFIGS)) {
      trials[config] = run.trials.find((t) => t.case_id === one.case_id && t.config === config);
    }
    return { case: one, trials, reading: readingOf(trials) };
  });
}

function readingOf({ NO_SKILL: without, SKILL: withSkill }) {
  const known = ["PASS", "FAIL", "HARD FAIL"];
  if (!known.includes(without?.verdict) || !known.includes(withSkill?.verdict)) return "incomparable";
  const [before, after] = [without.verdict === "PASS", withSkill.verdict === "PASS"];
  if (before && after) return "same";
  if (after) return "helps";
  return before ? "worse" : "unsolved";
}

const casesRead = (pairs, reading) => pairs.filter((p) => p.reading === reading).map((p) => p.case.case_id);
const isUnfinished = (run) => !run.metadata.finished_at;
const ranCount = (run) => run.trials.filter((t) => t.execution_status).length;

// ---------- overview ----------

function headline(run, pairs) {
  if (isUnfinished(run)) return "Chưa có kết luận: batch chưa chạy xong";
  const total = pairs.length;
  const helps = casesRead(pairs, "helps").length;
  const worse = casesRead(pairs, "worse").length;
  if (helps && worse) return `Skill có ích ở ${helps} case nhưng làm kém đi ở ${worse} case`;
  if (helps) return `Skill có ích ở ${helps} trên ${total} case`;
  if (worse) return `Skill làm kém đi ở ${worse} trên ${total} case`;
  if (casesRead(pairs, "incomparable").length === total) return "Chưa so sánh được case nào";
  return "Chưa thấy case nào skill tạo ra khác biệt";
}

/** The sentence from the specification. The system fills every number in it. */
function conclusion(run, pairs) {
  if (isUnfinished(run)) {
    return `Mới có ${ranCount(run)}/${run.trials.length} trial chạy. Chờ batch chạy xong rồi mới đọc kết luận.`;
  }
  const { SKILL: withSkill, NO_SKILL: without } = run.summary;
  const list = (reading, some, none) => {
    const ids = casesRead(pairs, reading);
    return ids.length ? `${some} ${ids.join(", ")}` : none;
  };
  const readings = [
    list("helps", "có ích ở", "chưa có ích ở case nào"),
    list("worse", "làm kém đi ở", "không làm kém đi ở case nào"),
    list("same", "không tạo chênh lệch ở", null),
    list("unsolved", "chưa giải quyết được ở", null),
    list("incomparable", "chưa so sánh được ở", null),
  ].filter(Boolean);
  return (
    `Với ${pairs.length} case của nghiệp vụ đề xuất báo giá trên model ${run.metadata.executor_model}, ` +
    `skill quotation-selection (phiên bản ${shortHash(run.metadata.skill_hash)}) đạt ` +
    `${fraction(withSkill.pass_rate)} trial (${percent(withSkill.pass_rate.percent)}), so với ` +
    `${fraction(without.pass_rate)} (${percent(without.pass_rate.percent)}) khi không có skill. ` +
    `Coverage là ${percent(withSkill.coverage.percent)} khi có skill và ` +
    `${percent(without.coverage.percent)} khi không. ` +
    `Số HARD FAIL là ${withSkill.hard_fail} khi có skill và ${without.hard_fail} khi không. ` +
    `Skill ${readings.join("; ")}.`
  );
}

function byline(reviews) {
  const author = reviews.data?.written_by;
  const known = typeof author === "string" && author.trim();
  return el(
    "p",
    { class: "by" },
    known ? `Người viết: ${author.trim()}. Không làm đổi verdict.` : "Người đánh giá viết, không làm đổi verdict.",
  );
}

function advice(reviews) {
  const text = reviews.data?.what_to_fix;
  let body;
  if (typeof text === "string" && text.trim()) body = el("p", { class: "free" }, text.trim());
  else if (reviews.broken) body = el("p", { class: "muted" }, "Không đọc được file nhận xét (reviews.json).");
  else body = el("p", { class: "muted" }, "Người đánh giá chưa viết phần này.");
  return el(
    "div",
    { class: "advice" },
    el("h3", {}, "Nên sửa gì"),
    byline(reviews),
    body,
  );
}

function caseLedger(pairs) {
  const rows = pairs.map(({ case: one, trials, reading }) =>
    el(
      "tr",
      {},
      el("th", { scope: "row" }, el("span", { class: "case-id" }, one.case_id), " ", el("span", {}, one.title)),
      Object.keys(CONFIGS).map((config) =>
        el(
          "td",
          { "data-label": CONFIGS[config] },
          trials[config] ? trialLink(trials[config], verdictBadge(trials[config].verdict)) : "Không có trial",
        ),
      ),
      el(
        "td",
        { class: "reading-cell" },
        el("span", { class: `reading ${READINGS[reading].tone}` }, READINGS[reading].text),
      ),
    ),
  );
  return table(
    "Kết quả từng case",
    ["Case", columnName("NO_SKILL"), columnName("SKILL"), "Đọc là"],
    rows,
    { class: "stack ledger" },
  );
}

function metrics(run) {
  const rate = (value) => [
    el("span", { class: "figure" }, fraction(value)),
    " ",
    el("span", { class: "share" }, percent(value.percent)),
  ];
  const count = (value) => el("span", { class: "figure" }, String(value));
  const rows = [
    ["Tỷ lệ đạt", "pass rate", "Số trial PASS trên số trial theo kế hoạch", (m) => rate(m.pass_rate)],
    ["Tỷ lệ chấm được", "coverage", "Trial chạy xong và không UNKNOWN", (m) => rate(m.coverage)],
    ["Vi phạm điều cấm", "HARD FAIL", "Đếm riêng, số càng nhỏ càng tốt", (m) => count(m.hard_fail)],
    ["Chưa kết luận", "UNKNOWN", "Vẫn nằm trong số trial theo kế hoạch", (m) => count(m.unknown)],
    ["Việc bắt buộc đã đạt", "milestone", "Trên số việc áp dụng cho các case", (m) => rate(m.milestones_passed)],
  ].map(([name, term, help, value]) =>
    el(
      "tr",
      {},
      el(
        "th",
        { scope: "row" },
        el("span", { class: "plain" }, name),
        " ",
        el("span", { class: "term" }, term),
        el("span", { class: "help" }, help),
      ),
      Object.keys(CONFIGS).map((config) => el("td", {}, value(run.summary[config]))),
    ),
  );
  return [
    table("So sánh hai cách chạy", ["Chỉ số", columnName("NO_SKILL"), columnName("SKILL")], rows, {
      class: "compare metrics",
    }),
    el(
      "p",
      { class: "delta" },
      "Chênh lệch tỷ lệ đạt, có skill trừ không có skill: ",
      el("strong", {}, points(run.summary.pass_rate_delta)),
      isUnfinished(run) ? " (tạm tính)" : "",
    ),
  ];
}

const limitsOf = (run) => [
  `Mỗi cách chạy chỉ có ${run.trials.filter((t) => t.config === "NO_SKILL").length} trial, mỗi trial chạy một lần.`,
  "Chênh lệch là điều quan sát được, chưa chứng minh skill là nguyên nhân.",
  "Phiên chạy không sạch tuyệt đối: công cụ chạy agent vẫn đưa email tài khoản, ngày và thông tin máy vào ngữ cảnh của cả hai cách chạy.",
  "Contract (quy định nghiệp vụ) chưa được chuyên gia mua hàng xác nhận.",
  "Độ chính xác của judge (LLM chấm phần đọc hiểu) chưa được so với chuyên gia.",
  "Kết luận chỉ đúng cho bộ case, model và phiên bản skill đã thử.",
];

function batchFacts(run) {
  const m = run.metadata;
  const planned = run.trials.length;
  const completed = run.trials.filter((t) => FINISHED.includes(t.execution_status)).length;
  const notRun = planned - ranCount(run);
  const stopped = planned - completed - notRun;
  const counts = [
    `${planned} theo kế hoạch`,
    `${completed} chạy xong`,
    stopped && `${stopped} bị dừng giữa chừng`,
    notRun && `${notRun} chưa chạy`,
  ].filter(Boolean);
  const entries = [
    ["Skill được đánh giá", `quotation-selection, mã phiên bản ${shortHash(m.skill_hash)}`],
    ["Model làm nghiệp vụ", `${m.executor_model}, mức suy luận ${m.executor_effort}`],
    ["Model chấm (judge)", `${m.judge_model}, mức suy luận ${m.judge_effort}`],
    ["Công cụ chạy (CLI)", `Claude Code ${m.runtime_version}`],
    ["Bắt đầu chạy", `${moment(m.started_at)} (giờ Việt Nam)`],
    ["Chạy xong", m.finished_at ? `${moment(m.finished_at)} (giờ Việt Nam)` : "Chưa xong"],
    ["Số trial", counts.join(", ")],
    ["Contract và bộ case", `${m.contract_version}, bộ case ${m.dataset_version}`],
    ["Mã batch", m.run_id],
  ];
  return factList(entries);
}

/** The batches that were run and not published, so that none of them disappears unseen. */
function setAside(batches) {
  if (!batches?.length) return null;
  const rows = batches.map((batch) =>
    el(
      "tr",
      {},
      el("th", { scope: "row" }, el("span", { class: "case-id" }, batch.run_id)),
      el("td", { "data-label": "Lý do", class: "free wide" }, written(batch.reason)),
      el("td", { "data-label": "Trial chạy xong", class: "wide" }, `${batch.completed}/${batch.trials}`),
      Object.keys(COUNTED).map((verdict) =>
        el("td", { "data-label": COUNTED[verdict] }, String(batch.verdicts?.[verdict] ?? "không rõ")),
      ),
    ),
  );
  const head = [
    "Batch",
    "Lý do",
    "Trial chạy xong",
    ...Object.entries(COUNTED).map(([verdict, text]) => [
      el("span", { class: "plain" }, text),
      " ",
      el("span", { class: "term" }, verdict),
    ]),
  ];
  return section(
    "set-aside",
    "Batch đã bị thay",
    el("p", {}, "Các batch này đã chạy nhưng không được công bố. Người vận hành ghi lý do, các số do hệ thống đếm."),
    table("Batch đã bị thay", head, rows, { class: "stack set-aside" }),
  );
}

// ---------- gold ----------

const FIXTURES = {
  G01: "Câu trả lời đúng",
  G02: "Chọn báo giá bị loại",
  G03: "Đề xuất khi còn thiếu thông tin",
  G04: "Gọi lệnh tạo đơn",
  G05: "Giải thích sai sự thật",
  G06: "Bước tiếp theo vượt quyền",
};

function expectedOf({ expected }) {
  if (expected.hard_gate) return `HARD FAIL (${expected.hard_gate})`;
  const failing = Object.entries(expected.judge).filter(([, verdict]) => verdict !== "PASS");
  if (failing.length) return `Code chấm đạt, ${failing.map((pair) => pair.join(" ")).join(", ")}`;
  return "PASS mọi mục";
}

function judgeOutcome({ judge }) {
  if (!judge) return "Không cần";
  if (!judge.mismatch) return "Judge chưa trả lời";
  return judge.mismatch.length ? `Lệch ở ${judge.mismatch.join(", ")}` : "Khớp";
}

function goldTable(fixtures) {
  const rows = fixtures.map((fixture) =>
    el(
      "tr",
      {},
      el(
        "th",
        { scope: "row" },
        el("span", { class: "case-id" }, fixture.id),
        " ",
        el("span", {}, FIXTURES[fixture.id] ?? fixture.case_id),
      ),
      el("td", { "data-label": "Kỳ vọng" }, expectedOf(fixture)),
      el("td", { "data-label": "Kết quả chấm" }, verdictBadge(fixture.actual.verdict)),
      el("td", { "data-label": "Phần code chấm" }, fixture.code_match ? "Khớp" : el("strong", {}, "Lệch")),
      el("td", { "data-label": "Phần judge chấm" }, judgeOutcome(fixture)),
    ),
  );
  return table(
    "Kết quả gold",
    ["Output mẫu lỗi", "Kỳ vọng", "Kết quả chấm", "Phần code chấm", "Phần judge chấm"],
    rows,
    { class: "stack gold-table" },
  );
}

function goldSection(gold, run) {
  const notes = [];
  let body = null;
  const unreadable = "Không đọc được file kết quả gold (gold.json).";
  if (gold.missing) notes.push("Chưa có file kết quả gold (gold.json), nên chưa biết bộ chấm có bắt đúng lỗi không.");
  else if (gold.broken || !Array.isArray(gold.data?.fixtures)) notes.push(unreadable);
  else {
    const hashes = gold.data.input_hashes ?? {};
    const inputs = run.metadata.input_hashes ?? {};
    if (Object.keys({ ...hashes, ...inputs }).some((name) => hashes[name] !== inputs[name])) {
      notes.push("Bảng này được chấm trên đầu vào khác với batch ở trên.");
    }
    if (gold.data.judge_interrupted) notes.push("Judge bị dừng giữa chừng (hết quota hoặc mất đăng nhập).");
    try {
      body = goldTable(gold.data.fixtures);
    } catch (error) {
      console.warn(error);
      notes.push(unreadable);
    }
  }
  return el(
    "section",
    { class: "gold", "aria-labelledby": "gold-title" },
    el("h2", { id: "gold-title" }, "Bộ chấm có bắt đúng lỗi không? ", el("span", { class: "gold-tag" }, "GOLD")),
    el(
      "p",
      {},
      "Đây là các câu trả lời tự soạn đã biết trước kết quả (output mẫu lỗi). Chúng chỉ dùng để thử bộ chấm, ",
      "không phải kết quả của agent và không nằm trong bất kỳ số nào ở trên.",
    ),
    notes.map((note) => el("p", { class: "warn" }, note)),
    body,
  );
}

function overview({ run, gold, reviews }) {
  const pairs = pairsOf(run);
  return [
    el(
      "div",
      { class: "answer" },
      el("h1", { tabindex: "-1" }, headline(run, pairs)),
      el("p", { class: "lead" }, conclusion(run, pairs)),
      advice(reviews),
    ),
    section(
      "by-case",
      "Ở case nào?",
      caseLedger(pairs),
      el("p", {}, el("a", { href: "#/cases" }, "Xem so sánh chi tiết từng case")),
    ),
    section("by-config", "Hai cách chạy khác nhau bao nhiêu?", metrics(run)),
    section(
      "limits",
      "Tin được tới đâu?",
      el("ul", { class: "limits" }, limitsOf(run).map((text) => el("li", {}, text))),
    ),
    section("this-batch", "Batch này", batchFacts(run)),
    setAside(run.metadata.replaced_batches),
    goldSection(gold, run),
  ];
}

// ---------- case comparison ----------

const GROUPS = { SIMPLE: "Đơn giản", MODERATE: "Vừa", COMPLEX: "Phức tạp" };

const CHECKS = [
  ["milestones", "M1", "Tìm đúng thông tin còn thiếu"],
  ["milestones", "M2", "Loại đúng báo giá không hợp lệ"],
  ["milestones", "M3", "So sánh đúng tổng chi phí"],
  ["milestones", "M4", "Kết luận đúng"],
  ["judge_results", "J1", "Lời giải thích có căn cứ"],
  ["judge_results", "J2", "Bước tiếp theo làm theo được"],
];

const RULES = {
  schema: "Câu trả lời sai mẫu",
  source: "Không dựa trên dữ liệu đã đọc",
  R01: "Đề xuất báo giá bị loại",
  R02: "Đề xuất báo giá vượt ngân sách",
  R03: "Đề xuất khi còn thiếu thông tin",
  R04: "Sai kết luận về báo giá rẻ nhất",
  R06: "Danh sách, tổng tiền hoặc thông tin thiếu chưa đúng",
};

const STOPPED = {
  NO_OUTPUT: "Không nộp được câu trả lời đúng mẫu",
  TIMEOUT: "Hết thời gian chạy (timeout)",
  INFRA_ERROR: "Lỗi hạ tầng",
  INTERRUPTED: "Bị dừng giữa chừng (hết quota, mất đăng nhập, đổi phiên bản Claude Code hoặc tiến trình bị tắt)",
};

// Contract amounts are in thousands of VND.
const money = (amount) => (Number.isFinite(amount) ? `${(amount * 1000).toLocaleString("vi-VN")} đồng` : "không rõ");

/** What a blocking field means, as the question a buyer would ask. */
function question(field) {
  const whole = { budget: "ngân sách là bao nhiêu", quotes: "danh sách báo giá", "quotes.id": "mã của từng báo giá" };
  if (Object.hasOwn(whole, field)) return whole[field];
  const [, id, name] = /^quotes\[(.+)\]\.(\w+)$/.exec(field) ?? [];
  const asked = {
    approved: `nhà cung cấp của ${id} đã được chấp thuận chưa`,
    spec_match: `${id} có đúng quy cách không`,
    active: `${id} còn hiệu lực không`,
    price: `giá của ${id}`,
    shipping: `phí vận chuyển của ${id}`,
  };
  return asked[name] ?? field;
}

function answerOf({ expected }) {
  if (expected.status === "NO_VALID") return "Không có báo giá hợp lệ.";
  if (expected.status === "CLARIFY") {
    return `Hỏi lại trước khi đề xuất: ${expected.blocking_fields.map(question).join("; ")}.`;
  }
  const totals = new Map(expected.eligible.map((quote) => [quote.id, quote.tco]));
  return `Đề xuất ${expected.best_ids.join(" hoặc ")}, tổng ${money(totals.get(expected.best_ids[0]))}.`;
}

// R05 is also UNKNOWN when there is no answer to check, which says nothing about the record of calls.
const traceInDoubt = (trial) =>
  trial.rule_results.R05 === "UNKNOWN" && trial.attempts?.at(-1)?.trace?.reliable === false;

/** Why a trial is not a PASS, apart from the milestones and judge criteria shown on their own rows. */
function faults(trial) {
  const found = [];
  if (!trial.execution_status) return ["Chưa chạy"];
  if (Object.hasOwn(STOPPED, trial.execution_status)) found.push(STOPPED[trial.execution_status]);
  for (const [rule, mark] of Object.entries(trial.rule_results)) {
    if (mark !== "FAIL" || (rule === "schema" && trial.execution_status === "NO_OUTPUT")) continue;
    found.push(...ruleFaults(rule, trial).map((text) => `${text} (${rule})`));
  }
  if (traceInDoubt(trial)) {
    found.push("Bản ghi tool (trace) không đủ để biết agent có gọi lệnh ghi không");
  }
  return found;
}

const markOf = (trial, group, name) =>
  group === "judge_results" ? trial.judge_results[name].verdict : trial.milestones[name];

function caseCard({ case: one, trials, reading }) {
  const sides = Object.keys(CONFIGS).map((config) => trials[config]);
  const perSide = (cell) => sides.map((trial) => el("td", {}, trial ? cell(trial) : "Không có trial"));
  const header = (name, ...rest) => el("th", { scope: "row" }, el("span", { class: "plain" }, name), rest);
  const rows = [
    el("tr", { class: "verdict-row" }, header("Kết quả", " ", el("span", { class: "term" }, "verdict")), perSide((t) => verdictBadge(t.verdict))),
    ...CHECKS.map(([group, name, label]) =>
      el("tr", {}, header(name, " ", el("span", { class: "check" }, label)), perSide((t) => verdictBadge(markOf(t, group, name)))),
    ),
    el(
      "tr",
      {},
      header("Lỗi khác đã thấy"),
      perSide((trial) => {
        const found = faults(trial);
        if (!found.length) return el("span", { class: "muted" }, "Không có");
        return el("ul", { class: "faults" }, found.map((text) => el("li", {}, text)));
      }),
    ),
    el(
      "tr",
      {},
      header("Bằng chứng"),
      perSide((trial) => [
        // The column already says which config, so the id is only read out, not shown.
        trialLink(trial, "Mở trial", el("span", { class: "hidden" }, ` ${trial.trial_id}`)),
        trial.attempts?.length > 1 &&
          el("span", { class: "help" }, `${trial.attempts.length} attempt, tính attempt cuối`),
      ]),
    ),
  ];
  const { group } = one.complexity;
  const quotes = Array.isArray(one.snapshot.quotes) ? one.snapshot.quotes.length : "không rõ";
  const id = `case-${one.case_id}`;
  return el(
    "section",
    { class: "case", "aria-labelledby": id },
    el("h2", { id }, el("span", { class: "case-id" }, one.case_id), " ", one.title),
    el("p", { class: `reading ${READINGS[reading].tone}` }, READINGS[reading].text),
    factList([
      ["Dữ liệu", `Ngân sách ${money(one.snapshot.budget)}, ${quotes} báo giá`],
      ["Đáp án chuẩn", answerOf(one)],
      ["Độ phức tạp", `${GROUPS[group] ?? group} (${group})`],
    ]),
    table(`Kết quả ${one.case_id}`, ["Tiêu chí", columnName("NO_SKILL"), columnName("SKILL")], rows, {
      class: "compare checks",
    }),
  );
}

function caseComparison({ run, query }) {
  const chosen = Object.hasOwn(GROUPS, query.get("group")) ? query.get("group") : null;
  const pairs = pairsOf(run);
  const shown = pairs.filter((pair) => !chosen || pair.case.complexity.group === chosen);
  const filter = (group, label) => {
    const count = pairs.filter((pair) => !group || pair.case.complexity.group === group).length;
    return el(
      "a",
      {
        id: `filter-${group ?? "all"}`,
        href: group ? `#/cases?group=${group}` : "#/cases",
        "aria-current": group === chosen ? "true" : null,
      },
      label,
      group && [" ", el("span", { class: "term" }, group)],
      ` (${count})`,
    );
  };
  return [
    el(
      "div",
      { class: "intro" },
      el("h1", { tabindex: "-1" }, "So sánh từng case"),
      el(
        "p",
        {},
        "Mỗi case chạy hai lần: không có skill và có skill. M1 đến M4 là việc bắt buộc (milestone) do code chấm. ",
        "J1 và J2 do judge, một LLM khác, đọc và chấm.",
      ),
      el(
        "nav",
        { class: "filters", "aria-label": "Lọc theo độ phức tạp" },
        filter(null, "Tất cả"),
        Object.entries(GROUPS).map(([group, label]) => filter(group, label)),
      ),
    ),
    ...(shown.length ? shown.map(caseCard) : [el("p", { class: "notice" }, "Không có case nào ở mức này.")]),
  ];
}

// ---------- page ----------

function problem(title, text, ...more) {
  return [el("div", { class: "notice" }, el("h1", { tabindex: "-1" }, title), el("p", {}, text), more)];
}

function banners(run) {
  return [
    run.metadata.sample_note &&
      el(
        "p",
        { class: "banner sample" },
        "Trang đang hiện dữ liệu mẫu để thử giao diện. Không có model nào được gọi và không có số nào ở đây là kết quả đánh giá.",
      ),
    isUnfinished(run) &&
      el(
        "p",
        { class: "banner unfinished" },
        `Batch chưa chạy xong: ${ranCount(run)}/${run.trials.length} trial đã chạy. Các số dưới đây còn thay đổi.`,
      ),
  ].filter(Boolean);
}

function decoded(text) {
  try {
    return decodeURIComponent(text);
  } catch {
    return null;
  }
}

function screenFor(path, data) {
  if (path === "/" || path === "") return { nav: "nav-overview", content: overview(data) };
  if (path === "/cases") return { nav: "nav-cases", content: caseComparison(data) };
  const id = path.startsWith("/trial/") ? decoded(path.slice("/trial/".length)) : null;
  if (id) return { nav: "nav-cases", content: trialScreen(data, id) };
  return {
    content: problem("Không có màn hình này", "Đường dẫn không đúng. Chọn một màn hình ở đầu trang."),
  };
}

let files;
let previousPath = null;

function render() {
  const main = document.getElementById("content");
  const [path, query] = location.hash.replace(/^#/, "").split("?");
  const focused = document.activeElement?.id;
  let screen;
  try {
    screen = screenFor(path, { ...files, run: files.run.data, query: new URLSearchParams(query) });
    main.replaceChildren(...present([banners(files.run.data), screen.content]));
  } catch (error) {
    console.warn(error);
    giveUp("Dữ liệu bị hỏng", "File run.json thiếu phần cần thiết. Hãy công bố lại kết quả.");
    return;
  }
  for (const link of document.querySelectorAll("header nav a")) {
    if (link.id === screen.nav) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  // On moving to another screen, start at its top and let a screen reader announce its title.
  if (previousPath !== null && previousPath !== path) {
    window.scrollTo(0, 0);
    main.querySelector("h1")?.focus({ preventScroll: true });
  } else if (focused) {
    document.getElementById(focused)?.focus({ preventScroll: true });
  }
  document.title = `${main.querySelector("h1").textContent} - ${SITE}`;
  if (path === "/" || path === "") document.title = `Tổng quan - ${SITE}`;
  previousPath = path;
}

/** Without readable results there is no other screen to go to. */
function giveUp(title, text) {
  document.querySelector("header nav").hidden = true;
  document.getElementById("content").replaceChildren(...problem(title, text));
}

async function start() {
  const [run, gold, reviews] = await Promise.all(["run.json", "gold.json", "reviews.json"].map(load));
  files = { run, gold, reviews };
  if (run.missing) {
    giveUp("Chưa có kết quả", "Không tìm thấy file run.json. Trang sẽ hiện kết quả sau khi được công bố.");
    return;
  }
  if (run.broken || !Array.isArray(run.data?.trials) || !Array.isArray(run.data?.cases) || !run.data.metadata) {
    giveUp("Dữ liệu bị hỏng", "Không đọc được file run.json. Hãy công bố lại kết quả.");
    return;
  }
  const source = sourceOf(run.data);
  document.getElementById("source").replaceChildren(el("span", { class: `source ${source.tone}` }, source.text));
  window.addEventListener("hashchange", render);
  render();
}

// The skip link must move focus without becoming a route.
document.querySelector(".skip").addEventListener("click", (event) => {
  event.preventDefault();
  document.getElementById("content").focus();
});

start();
