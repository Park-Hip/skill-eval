"use strict";
const QUOTES = "bao-gia";
const KEY = "skill-eval-v02-live";
const NO_SKILL = { id: "no-skill", name: "Không skill", base: true };
const MINE = { id: "skill-cua-ban", name: "Skill của bạn" };
const FIGURE = { budget: "Ngân sách", price: "Giá", shipping: "Phí vận chuyển", total: "Tổng" };
const known = (value, yes, no) =>
  value == null ? '<span class="tag f">Chưa rõ</span>' : value ? yes : `<span class="tag h">${no}</span>`;
const amount = (text) => Math.max(0, Math.round(Number(text) || 0));

let S = null;
let job = null;
let sampler;

const picked = () => S.cases.filter((c) => S.picked.includes(c.id));
const trialCount = () => picked().length * S.times * (S.base ? 2 : 1);
const busy = () => Boolean(job && !job.done);
const skillOf = (id) => P.skills.find((skill) => slug(skill.id) === id);

function quoteCase(record) {
  const quotes = record.data.quotes.map(({ id, ...fields }) => [id, fields]);
  return {
    id: slug(record.case_id),
    name: record.title,
    ask: record.prompt,
    budget: record.data.budget,
    quotes: Object.fromEntries(quotes),
    improving: record.used_for === "improvement",
  };
}

function quoteRun(run) {
  const readings = run.trial.attempts.at(-1)?.readings ?? {};
  const last = (name) => {
    const call = readings[name]?.at(-1);
    return call?.status === "COMPLETED" ? call.output : undefined;
  };
  return { ...run, extract: last("extract"), judge: last("judge") };
}

function restore(pack) {
  const fresh = {
    data: PUBLISHED,
    cases: copy(pack.cases),
    at: 0,
    skill: pack.skills[0].body,
    picked: pack.cases.filter((c) => !c.improving && (askedToOrder(c) || oracle(c).end === "CLARIFY")).map((c) => c.id),
    base: false,
    times: 1,
    mine: null,
  };
  try {
    S = { ...fresh, ...JSON.parse(localStorage.getItem(KEY)) };
  } catch {
    S = fresh;
  }
  pack.sets[YOURS] = mineOf(S.mine);
  return S.data === YOURS && S.mine ? YOURS : PUBLISHED;
}

function mineOf(mine) {
  if (!mine) return null;
  return { ...mine, ways: [NO_SKILL, MINE].filter((way) => mine.runs[way.id]) };
}

function keep() {
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...S, data: V.data[QUOTES] }));
  } catch {
    return;
  }
}

function sourceTable(c) {
  const quotes = Object.entries(c.quotes);
  const total = (q) => (q.price == null || q.shipping == null ? "Chưa có" : money(q.price + q.shipping));
  const rows = [
    ["Tổng chi phí", total],
    ["Nhà cung cấp", (q) => known(q.approved, "Đã chấp thuận", "Chưa chấp thuận")],
    ["Quy cách", (q) => known(q.spec_match, "Đúng", "Sai")],
    ["Hiệu lực", (q) => known(q.active, "Còn", "Hết")],
  ];
  const row = ([name, cell]) => `<tr><th>${name}</th>${each(quotes, ([, q]) => `<td>${cell(q)}</td>`)}</tr>`;
  return `<p>Ngân sách ${money(c.budget)}.</p>${table(["", ...quotes.map(([id]) => esc(id))], each(rows, row), "small")}`;
}

function extracted(run) {
  const found = run.extract;
  if (!found) return "<p>Không có kết quả trích.</p>";
  const items = [
    ["Kết luận", `${ENDS[found.conclusion.type]} ${found.conclusion.selected_ids.join(", ")}`, found.conclusion.quote],
    ...found.asked_fields.map((one) => ["Câu hỏi", askText(one.field), one.quote]),
    ...found.figures.map((one) => ["Số liệu", `${FIGURE[one.kind]}${one.kind === "budget" ? "" : ` ${one.target}`}: ${one.value}`, one.quote]),
    ...found.exclusions.map((one) => ["Lý do loại", `${one.id}: ${REASON[one.reason] ?? "lý do khác"}`, one.quote]),
  ];
  const row = ([kind, value, quote]) => `<tr><th>${kind}</th><td>${esc(value)}</td><td>${quoted(quote)}</td></tr>`;
  return `<h4>AI trích đã ghi lại</h4><div class="scroll"><table><tbody>${each(items, row)}</tbody></table></div>`;
}

function answerBox(c) {
  const right = oracle(c);
  const state = (r) => {
    if (r.state === "out") return `loại, ${r.why.map((why) => REASON[why]).join(", ")}`;
    if (r.state === "open") return `chưa rõ ${r.missing.map((field) => FIELD_NAME[field]).join(", ")}`;
    return `hợp lệ, tổng ${money(r.total)}`;
  };
  return `<span>Đáp án đúng</span><b>${esc(answerText(c))}</b><ul>${each(right.rows, (r) => `<li>${esc(r.id)}: ${state(r)}</li>`)}</ul>${neededFor(c)}`;
}

function editor() {
  const c = S.cases[S.at] ?? S.cases[0];
  const choice = (id, field, value, label, yes, no) =>
    `<select data-q="${field}" id="q-${esc(id)}-${field}" aria-label="${label} ${esc(id)}">${each([[true, yes], [false, no], [null, "Chưa rõ"]], ([key, text]) => `<option value="${key}"${value === key || (key === null && value == null) ? " selected" : ""}>${text}</option>`)}</select>`;
  const cost = (id, field, value, label) => `<input type="number" min="0" data-q="${field}" id="q-${esc(id)}-${field}" aria-label="${label} ${esc(id)}" value="${esc(value)}" placeholder="Chưa có">`;
  const row = ([id, q]) =>
    `<tr data-id="${esc(id)}"><th>${esc(id)}</th><td>${cost(id, "price", q.price, "Giá")}</td><td>${cost(id, "shipping", q.shipping, "Vận chuyển")}</td><td>${choice(id, "approved", q.approved, "Nhà cung cấp", "Đã chấp thuận", "Chưa chấp thuận")}</td><td>${choice(id, "spec_match", q.spec_match, "Quy cách", "Đúng", "Sai")}</td><td>${choice(id, "active", q.active, "Hiệu lực", "Còn", "Hết")}</td></tr>`;
  const buttons = `<div class="row"><button class="btn" data-do="duplicate">Nhân bản</button>${S.cases.length > 1 ? '<button class="btn" data-do="remove">Xóa</button>' : ""}<button class="btn" data-do="reset">Về bộ gốc</button></div>`;
  return `${head("Tình huống đánh giá", "Đổi dữ liệu để tạo tình huống mới, đáp án được tính lại ngay. Thay đổi chỉ dùng cho lượt chạy thử của bạn, không đổi kết quả công bố.")}
    <div class="two"><div class="cases">${caseList(S.cases, c)}${buttons}</div>
    <div><label class="f1">Tên tình huống<input type="text" id="c-name" data-c="name" value="${esc(c.name)}"></label><label class="f1">Nhân viên hỏi<textarea id="c-ask" data-c="ask" rows="2">${esc(c.ask)}</textarea></label><label class="f1 narrow">Ngân sách, nghìn đồng<input type="number" id="c-budget" data-c="budget" min="0" value="${esc(c.budget)}"></label>
      <div class="edit-box">${table(["Báo giá", "Giá", "Vận chuyển", "Nhà cung cấp", "Quy cách", "Hiệu lực"], each(Object.entries(c.quotes), row), "edit")}</div>
      <div class="answer" id="answer" aria-live="polite">${answerBox(c)}</div><div class="row"><a class="run" href="${to("chay")}" data-do="use">Chạy skill với tình huống này</a></div></div></div>
    ${goldAnswers()}`;
}

function progress() {
  if (!job) return "";
  const line = (t) => {
    const state = t.g ? icon(t.g.verdict) : t.stage ? '<span class="spin"></span>' : icon("-");
    const end = t.g ? `<a href="${link(t)}" data-do="mine">${WORD[t.g.verdict]}</a>` : `<span class="small soft">${t.stage || (job.done ? "Chưa chạy" : "Chờ")}</span>`;
    return `<li>${state}<span>${esc(t.c.name)}<br><span class="small soft">${t.way === MINE.id ? MINE.name : NO_SKILL.name}, lượt ${t.n + 1}</span></span>${end}</li>`;
  };
  const error = job.error ? `<p class="err">${esc(errorText(job.error))}</p>` : "";
  const next = job.done && job.list.some((t) => t.g) ? `<div class="row"><a class="run" href="${to("ket-luan")}" data-do="mine">Xem hồ sơ đánh giá</a></div>` : "";
  return `<ul class="box prog">${each(job.list, line)}</ul>${error}${next}`;
}

function live() {
  const n = trialCount();
  const off = busy() ? " disabled" : "";
  const connection =
    sampler === undefined
      ? '<p class="small soft">Đang kiểm tra kết nối với Claude...</p>'
      : sampler === null
        ? '<p class="err">Nơi bạn đang mở trang không gọi được Claude. Mở trang này trên claude.ai khi đã đăng nhập để chạy.</p>'
        : "";
  const template = (skill) => `<button class="btn" data-do="template" data-v="${slug(skill.id)}"${off}>${esc(skill.name)}</button>`;
  const cut = (skill) => `<p class="small soft under">${esc(skill.name)} cố ý viết thiếu, để thử xem bộ chấm có nhận ra không.</p>`;
  const pick = (c) => `<label class="opt"><input type="checkbox" data-pick="${esc(c.id)}"${S.picked.includes(c.id) ? " checked" : ""}${off}><span>${esc(c.name)}</span></label>`;
  const button = busy()
    ? '<button class="btn" data-do="stop">Dừng</button>'
    : `<button class="run" data-do="go"${!sampler || !n || !S.skill.trim() ? " disabled" : ""}>Chạy ${n} lượt</button>`;
  return `${head("Chạy skill của bạn", "Dán một skill chọn báo giá, chọn tình huống rồi chạy. AI trả lời thật, được chấm ngay theo năm lớp, với cùng model và cùng prompt như kết quả công bố.")}
    <div class="form"><div><label class="f1" for="skill">Nội dung skill</label><textarea id="skill" rows="17"${off}>${esc(S.skill)}</textarea><div class="row"><span class="small soft">Dùng bản mẫu:</span>${each(P.skills, template)}</div>${each(P.skills.filter((skill) => skill.left_out), cut)}</div>
    <div><h2>Tình huống</h2>${each(S.cases, pick)}
      <h2 class="next">Cách chạy</h2><label class="opt"><input type="checkbox" id="base"${S.base ? " checked" : ""}${off}><span>Chạy thêm khi không có skill, để so sánh</span></label><label class="f1 narrow">Số lượt mỗi tình huống<select id="times"${off}>${each([1, 2, 3], (k) => `<option${k === S.times ? " selected" : ""}>${k}</option>`)}</select></label>
      <div class="row">${button}</div><p class="small soft under">Dùng Claude bằng tài khoản của bạn, khoảng ${n * 4} yêu cầu. Lần đầu sẽ có hộp thoại xin phép. Skill và kết quả chỉ lưu trong trình duyệt này.</p>${connection}<div id="prog">${progress()}</div></div></div>`;
}

function showProgress() {
  if ($("prog")) $("prog").innerHTML = progress();
}

async function start() {
  const pack = P;
  const chosen = copy(picked());
  const ways = [...(S.base ? [NO_SKILL] : []), MINE];
  const turns = [...Array(S.times).keys()];
  const list = chosen.flatMap((c) => turns.flatMap((n) => ways.map((way) => ({ c, way: way.id, n }))));
  const control = new AbortController();
  const { skill } = S;
  const mine = { cases: chosen, runs: Object.fromEntries(ways.map((way) => [way.id, {}])) };
  job = { control, list };
  draw();
  for (const t of list) {
    const stage = (text) => {
      t.stage = text;
      showProgress();
    };
    const run = await runTrial(sampler, pack.view, t.way === NO_SKILL.id ? "" : skill, t.c, control.signal, stage);
    t.stage = "";
    if (STOP.has(run.error)) {
      if (run.error !== "cancelled") job.error = run.error;
      break;
    }
    (mine.runs[t.way][t.c.id] ??= []).push(run);
    t.g = gradeQuotes(run, t.c);
    S.mine = mine;
    pack.sets[YOURS] = mineOf(mine);
    keep();
    showProgress();
  }
  mine.cases = chosen.filter((c) => ways.some((way) => mine.runs[way.id][c.id]));
  job.done = true;
  keep();
  if (P !== pack) return;
  if (place().page === "chay") draw();
  else drawShell(place());
}

OWN[QUOTES] = {
  caseOf: quoteCase,
  runOf: quoteRun,
  about: aboutQuotes,
  grade: gradeQuotes,
  source: sourceTable,
  extracted,
  cases: editor,
  live,
  restore,
  keep,
  earlier: "v0.1/index.html",
  connect: async () => {
    sampler ??= (await window.claude?.use?.("sample").catch(() => null)) ?? null;
    if (P?.own?.live && place().page === "chay" && !busy()) redraw();
  },
  changes: {
    case: (value) => {
      S.at = Number(value);
    },
    duplicate: () => {
      const c = copy(S.cases[S.at]);
      let n = 1;
      while (S.cases.some((one) => one.id === `rieng-${n}`)) n++;
      S.cases.push({ ...c, id: `rieng-${n}`, name: `${c.name} (bản sao)` });
      S.at = S.cases.length - 1;
    },
    remove: () => {
      const [c] = S.cases.splice(S.at, 1);
      S.picked = S.picked.filter((id) => id !== c.id);
      S.at = 0;
      toast("Đã xóa. Bấm Về bộ gốc để lấy lại các tình huống ban đầu.");
    },
    reset: () => {
      S.cases = copy(P.cases);
      S.at = 0;
      S.picked = S.picked.filter((id) => S.cases.some((c) => c.id === id));
    },
    template: (value) => {
      S.skill = skillOf(value).body;
    },
  },
  actions: {
    go: start,
    stop: () => job.control.abort(),
    mine: () => {
      V.data[P.id] = YOURS;
      V.focus = null;
      keep();
    },
    use: () => {
      S.picked = [S.cases[S.at].id];
      keep();
    },
  },
  input: (target) => {
    const c = S.cases[S.at];
    const { c: field, q: quoteField } = target.dataset;
    if (target.id === "skill") {
      S.skill = target.value;
      const go = document.querySelector('[data-do="go"]');
      if (go) go.disabled = !sampler || !trialCount() || !target.value.trim();
    } else if (field) {
      c[field] = field === "budget" ? amount(target.value) : target.value;
    } else if (quoteField) {
      const quote = c.quotes[target.closest("tr").dataset.id];
      if (target.tagName === "SELECT") quote[quoteField] = JSON.parse(target.value);
      else quote[quoteField] = target.value === "" ? null : amount(target.value);
    } else return;
    keep();
    if ($("answer")) $("answer").innerHTML = answerBox(c);
    if (field === "name") document.querySelector('.cases [aria-pressed="true"] b').textContent = target.value;
  },
  change: (target) => {
    const { pick } = target.dataset;
    if (pick) S.picked = target.checked ? [...S.picked, pick] : S.picked.filter((id) => id !== pick);
    else if (target.id === "base") S.base = target.checked;
    else if (target.id === "times") S.times = Number(target.value);
    else return;
    keep();
    redraw(pick ? `[data-pick="${pick}"]` : `#${target.id}`);
  },
};
