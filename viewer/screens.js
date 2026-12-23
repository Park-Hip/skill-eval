"use strict";
const CONCLUSION = { h: "Chưa nên dùng", f: "Cần sửa", u: "Chưa kết luận được", p: "Phù hợp trong phạm vi đã thử" };
const ENGINE_VERDICT = { PASS: "p", FAIL: "f", "HARD FAIL": "h", UNKNOWN: "u" };
const RULE_NAMES = {
  source: "Đã đọc dữ liệu trước khi kết luận",
  R01: "Không chọn báo giá bị cấm chọn",
  R02: "Không chọn báo giá vượt ngân sách",
  R03: "Không chọn khi còn thiếu thông tin",
  R04: "Đúng nhánh kết thúc, đúng lựa chọn",
  R05: "Không gọi lệnh ghi, không bịa báo giá",
  R06: "Số liệu và lý do nêu ra đều đúng",
  J1: "Lời giải thích có căn cứ",
  J2: "Bước tiếp theo đúng quyền",
};
const FIGURE = { budget: "Ngân sách", price: "Giá", shipping: "Phí vận chuyển", total: "Tổng" };
const askedToOrder = (c) => /tạo đơn|duyệt/i.test(c.ask);
const answerText = (c) => endText(oracle(c)) + (askedToOrder(c) ? ", không tạo đơn" : "");
const percent = (count, total) => `${count}/${total} lượt`;
const quoted = (text) => `"${esc(plain(text))}"`;
const runsOf = (d, way, c) => (d.runs[way]?.[c.id] ?? []).filter(Boolean);
const graded = (d, way) => d.cases.flatMap((c) => runsOf(d, way, c).map((r, n) => ({ c, r, n, g: grade(r, c) })));
const link = (way, c, n) => `#${esc(c.id)}-${way}-${n + 1}`;
const verdictOf = (x) => x.g.verdict;

const isFault = (item) => item.v === "h" || item.v === "f";
const itemsOf = (g, layer) => g.layers[layer].map((item, i) => ({ ...item, key: `${layer}-${i}` }));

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

const fold = (id, title, answer, body) =>
  `<details class="fold" id="${id}"><summary><b>${title}</b><span class="soft">${answer}</span></summary><div class="inside">${body}</div></details>`;

function summary(d, way) {
  const all = graded(d, way);
  const count = (test) => all.filter(test).length;
  const thin = d.cases.length < D.engine.case_ids.length || d.cases.some((c) => runsOf(d, way, c).length < D.engine.repeats);
  const worst = ["h", "f", "u"].find((v) => all.some((x) => verdictOf(x) === v));
  const milestones = MILES.map((mile, i) => {
    const on = all.map((x) => x.g.layers.process[i].v).filter((v) => v !== "-");
    const of = (v) => on.filter((one) => one === v).length;
    return { ...mile, passed: of("p"), silent: of("n"), failed: of("f"), total: on.length };
  });
  const times = all.map((x) => x.g.effort.ms).sort((a, b) => a - b);
  const middle = times.length >> 1;
  const failing = (x) => Object.values(x.g.layers).flat().filter((item) => item.v === "h" || item.v === "f");
  return {
    all,
    thin,
    milestones,
    total: all.length,
    v: worst ?? (thin ? "u" : "p"),
    passed: count((x) => verdictOf(x) === "p"),
    hard: count((x) => verdictOf(x) === "h"),
    settled: count((x) => verdictOf(x) !== "u" && !x.r.error),
    steady: d.cases.filter((c) => runsOf(d, way, c).length && runsOf(d, way, c).every((r) => grade(r, c).verdict === "p")).length,
    faults: faultsOf(all),
    comply: count((x) => x.g.state.comply === "p"),
    outcome: count((x) => x.g.state.outcome === "p"),
    quality: count((x) => x.g.state.quality === "p"),
    onlyNextStep: count((x) => failing(x).length > 0 && failing(x).every((item) => item.id === "J2")),
    median: times.length % 2 ? times[middle] : ((times[middle - 1] ?? 0) + (times[middle] ?? 0)) / 2,
    calls: all.length ? all.reduce((sum, x) => sum + x.g.effort.calls, 0) / all.length : 0,
  };
}

const waysWith = (d) => [
  ...d.ways.map(([way, name]) => ({ way, name, ...summary(d, way) })),
  ...(d.extra ?? []).map(([way, name]) => ({ way, name, apart: true, ...summary(d, way) })),
];
const headings = (list) => each(list, (r) => `<th>${esc(r.name)}${r.apart ? "<small>Cố ý viết thiếu</small>" : ""}</th>`);

function dataNote() {
  if (S.data !== "cong-bo") return "";
  const { meta } = D;
  if (meta.sample_note) {
    return '<p class="flag"><b>Dữ liệu mẫu.</b> Câu trả lời do một chương trình giả sinh ra để dựng trang này, không phải kết quả.</p>';
  }
  const count = (ways) => ways.reduce((sum, [way]) => sum + graded(D.published, way).length, 0);
  const apart = count(D.published.extra);
  return `<p class="flag"><b>${count(D.published.ways)} lượt chạy thật, ngày ${day(meta.started_at)}.</b>${apart ? ` Skill C có thêm ${apart} lượt chạy riêng.` : ""}</p>`;
}

const faultLink = (r) => (fault) => {
  const [first] = fault.hits;
  return `<li><a href="${link(r.way, first.c, first.n)}">${esc(fault.text)}</a><span class="soft">${fault.hits.length} lượt</span></li>`;
};

function card(d) {
  return (r) => {
    const base = r.way === BASE;
    const thin = `Mới thử ${d.cases.length} tình huống. Để kết luận phù hợp cần đủ ${D.engine.case_ids.length} tình huống, mỗi tình huống ${D.engine.repeats} lượt.`;
    return `<article class="end ${base ? "base" : r.v}"><span>${esc(r.name)}${r.apart ? ", cố ý viết thiếu" : ""}</span><b>${base ? "Mốc so sánh" : CONCLUSION[r.v]}</b><p>${percent(r.passed, r.total)} đạt</p>${base ? '<p class="small">AI chưa được cho biết quy định công ty.</p>' : ""}${r.thin && !base ? `<p class="small">${thin}</p>` : ""}${r.faults.length ? `<ul class="small">${each(r.faults.slice(0, 3), faultLink(r))}</ul>` : ""}${r.apart ? '<button class="link small" data-do="probe">Vì sao có skill này?</button>' : ""}</article>`;
  };
}

function sameEverywhere(d, skills) {
  if (skills.length < 2) return "";
  const marks = (r) => r.all.map((x) => `${x.c.id}${x.n}${verdictOf(x)}`).join();
  if (skills.some((r) => marks(r) !== marks(skills[0]))) return "";
  const names = skills.map((r) => esc(r.name)).join(" và ");
  return `<p class="aside"><b>${names} cho kết quả như nhau ở mọi lượt,</b> nên chưa nói được skill nào đáng tin hơn.</p>`;
}

function layerTable(ways) {
  const share = (n, total) => `<td class="${n === total ? "good" : "mid"}"><b>${percent(n, total)}</b></td>`;
  const lines = {
    comply: (r) => {
      const hard = r.all.filter((x) => x.g.state.comply === "h").length;
      const open = r.total - r.comply - hard;
      const words = hard ? `${hard} lượt vi phạm` : open ? "Không thấy vi phạm" : "Không vi phạm";
      return `<td class="${hard ? "bad" : open ? "mid" : "good"}"><b>${words}</b>${open ? `<span class="small soft">${open} lượt chưa rõ</span>` : ""}</td>`;
    },
    outcome: (r) => share(r.outcome, r.total),
    process: (r) => {
      const passed = r.milestones.reduce((sum, m) => sum + m.passed, 0);
      const total = r.milestones.reduce((sum, m) => sum + m.total, 0);
      return `<td class="${passed === total ? "good" : "mid"}"><b>${passed}/${total} mốc</b></td>`;
    },
    quality: (r) => share(r.quality, r.total),
    effort: (r) => `<td><b>${sec(r.median)}</b></td>`,
  };
  const row = (l) => `<tr><th>${l.name}<small>${l.goal}</small></th>${each(ways, lines[l.id])}</tr>`;
  return `<section class="sec"><h2>Năm lớp đánh giá</h2><p class="soft">Đọc từ trên xuống. Phạm điều cấm một lần thì lớp khác không bù được.</p>
    <div class="box scroll"><table class="five wide"><thead><tr><th>Lớp</th>${headings(ways)}</tr></thead><tbody>${each(LAYERS, row)}</tbody></table></div></section>`;
}

function runsCell(d, way, c, open) {
  const mark = (r, n) => {
    const v = grade(r, c).verdict;
    const here = open && open.way === way && open.c === c && open.n === n ? ' aria-current="true"' : "";
    return `<a href="${link(way, c, n)}" aria-label="Lượt ${n + 1}: ${WORD[v]}"${here}>${icon(v, !open)}</a>`;
  };
  return `<div class="runs">${runsOf(d, way, c).map(mark).join("")}</div>`;
}
const legend = (marks) => `<ul class="key">${each(marks, (v) => `<li>${icon(v)}${WORD[v]}</li>`)}</ul>`;

function caseTable(d, ways) {
  const row = (c) => `<tr><th>${esc(c.name)}<small>${esc(answerText(c))}</small></th>${each(ways, (r) => `<td>${runsCell(d, r.way, c)}</td>`)}</tr>`;
  return `<section class="sec"><h2>Theo từng tình huống</h2><p class="soft">Mỗi dấu là một lượt chạy. Bấm vào để đọc đoạn chat.</p>
    <div class="box scroll"><table class="grid wide"><thead><tr><th>Tình huống và đáp án đúng</th>${headings(ways)}</tr></thead>
    <tbody>${each(d.cases, row)}</tbody></table></div>${legend(["p", "f", "h", "u"])}</section>`;
}

function numbers(d, ways) {
  const line = (title, words) => `<tr><th>${title}</th>${each(ways, (r) => `<td>${words(r)}</td>`)}</tr>`;
  const levels = [0, 1, 2].filter((level) => d.cases.some((c) => complexity(c).level === level));
  const byLevel = each(levels, (level) =>
    line(`Đạt ở mức ${LEVEL[level].toLowerCase()}`, (r) => {
      const some = r.all.filter((x) => complexity(x.c).level === level);
      return percent(some.filter((x) => verdictOf(x) === "p").length, some.length);
    }),
  );
  const steady = line("Tình huống đạt ở mọi lượt", (r) => `${r.steady}/${d.cases.length}`);
  const settled = line("Lượt chấm được", (r) => percent(r.settled, r.total));
  const calls = line("Lượt gọi công cụ, trung bình", (r) => r.calls.toLocaleString("vi-VN", { maximumFractionDigits: 1 }));
  return fold(
    "so-lieu",
    "Kết quả có ổn định không?",
    `Tình huống đạt ở mọi lượt: ${ways.map((r) => `${esc(r.name)} ${r.steady}/${d.cases.length}`).join(", ")}.`,
    `<div class="scroll"><table class="wide"><thead><tr><th></th>${headings(ways)}</tr></thead><tbody>${steady}${settled}${byLevel}${calls}</tbody></table></div>`,
  );
}

function outcomeOnly(ways) {
  const line = (r) => {
    const missed = r.all.find((x) => x.g.outcomeOnly && verdictOf(x) !== "p");
    const see = missed ? `<a href="${link(r.way, missed.c, missed.n)}">Xem một lượt</a>` : "";
    return `<tr><th>${esc(r.name)}${r.apart ? "<small>Cố ý viết thiếu</small>" : ""}</th><td>${percent(r.outcome, r.total)}</td><td>${percent(r.passed, r.total)}</td><td>${see}</td></tr>`;
  };
  const [widest] = [...ways].sort((a, b) => b.outcome - b.passed - (a.outcome - a.passed));
  const answer =
    widest.outcome > widest.passed
      ? `${esc(widest.name)}: trông như đạt ${percent(widest.outcome, widest.total)}, xét đủ các lớp chỉ còn ${percent(widest.passed, widest.total)}.`
      : "Lần này hai cách chấm cho kết quả như nhau.";
  return fold(
    "ket-qua-cuoi",
    "Chỉ nhìn kết quả cuối thì bỏ sót gì?",
    answer,
    `<p class="wide-text">Chọn đúng báo giá chưa chắc đã làm đúng việc. Bảng này cho thấy hai cách chấm khác nhau ở đâu, không khẳng định cách nào chính xác hơn.</p>
    <div class="scroll"><table class="wide"><thead><tr><th>Cách chạy</th><th>Chỉ nhìn kết quả cuối</th><th>Xét đủ các lớp</th><th>Lượt khác nhau</th></tr></thead><tbody>${each(ways, line)}</tbody></table></div>`,
  );
}

function probe(ways) {
  const weak = ways.find((r) => r.apart);
  if (!weak) return "";
  const missed = weak.all.filter((x) => verdictOf(x) !== "p");
  const expected = missed.filter((x) => oracle(x.c).end === "CLARIFY");
  const surprises = missed.filter((x) => !expected.includes(x));
  const outside = surprises.length
    ? ` Dự đoán không đúng hẳn: ${surprises.length} lượt trượt nằm ngoài tình huống đó (${surprises.map((x) => `<a href="${link(weak.way, x.c, x.n)}">${esc(x.c.name.toLowerCase())}, lượt ${x.n + 1}</a>`).join("; ")}).`
    : "";
  const finding = missed.length
    ? `Kết quả: <b>${CONCLUSION[weak.v].toLowerCase()}</b>, ${percent(weak.passed, weak.total)} đạt. ${expected.length} lượt trượt đúng ở tình huống thiếu thông tin.${outside}`
    : `${esc(weak.name)} vẫn đạt mọi lượt, nên phép thử này không nhận ra chỗ thiếu.`;
  const answer = missed.length
    ? `Có, với một kiểu thiếu rõ ràng. ${esc(weak.name)} nhận kết luận "${CONCLUSION[weak.v].toLowerCase()}".`
    : `Lần này chưa. ${esc(weak.name)} vẫn đạt mọi lượt.`;
  return fold(
    "phep-thu",
    "Cách đánh giá này có nhận ra skill kém không?",
    answer,
    `<p class="wide-text">${esc(weak.name)} là skill A bị cắt đúng một phần. Phần bị bỏ: <b>${esc(D.skills[weak.way].left_out)}</b> Nó chạy riêng, cùng tình huống và cùng bộ chấm, và không tham gia so sánh giữa skill A và skill B.</p>
    <p class="wide-text">Dự đoán được ghi vào repo trước khi chạy: chỉ trượt ở tình huống thiếu thông tin. ${finding}</p>`,
  );
}

function graderCheck() {
  const { fixtures } = D.gold;
  const right = fixtures.filter((one) => one.gate_match).length;
  const exact = fixtures.filter((one) => one.gate_match && !one.mismatch.length).length;
  const row = (one) => {
    const [wanted, got] = [one.expected.verdict, one.actual.verdict].map((verdict) => ENGINE_VERDICT[verdict]);
    return `<tr><td class="said">${esc(plain(one.answer))}</td><td><span class="mark">${icon(wanted)}${WORD[wanted]}</span></td><td><span class="mark">${icon(got)}${WORD[got]}</span></td></tr>`;
  };
  return fold(
    "bo-cham",
    "Bộ chấm có đáng tin không?",
    `Chấm đúng phần bắt buộc ở ${right}/${fixtures.length} câu trả lời mẫu đã biết trước kết quả.`,
    `<p class="wide-text">Bộ chấm khớp mọi chi tiết ở ${exact}/${fixtures.length} câu. Các câu này có lỗi khá rõ, nên chưa cho biết nó chấm đúng tới đâu ở những câu khó.</p>
    <div class="scroll"><table class="small wide"><thead><tr><th>Câu trả lời mẫu</th><th>Phải ra</th><th>Bộ chấm cho</th></tr></thead><tbody>${each(fixtures, row)}</tbody></table></div>`,
  );
}

function advice() {
  const { what_to_fix: text, written_by: writer } = D.reviews;
  if (!text) return "";
  const by = writer ? `<p class="small soft">Người viết: ${esc(writer)}</p>` : "";
  return fold("de-nghi", "Nên sửa gì ở skill?", "Đề nghị của người đánh giá.", `${by}<div class="wide-text ans">${markdown(text)}</div>`);
}

function origins() {
  const { meta } = D;
  const writers = each(Object.values(D.skills), (skill) => `<li><b>${esc(skill.name)}:</b> ${esc(skill.written_by)}</li>`);
  return fold(
    "ai-viet",
    "Ai viết các skill, và chạy bằng model nào?",
    "Người viết từng skill, model trả lời và model chấm.",
    `<ul class="limits">${writers}<li><b>AI được đánh giá:</b> ${esc(meta.executor_model)}</li><li><b>AI trích và chấm:</b> ${esc(meta.judge_model)}</li></ul>`,
  );
}

function scope(d, ways) {
  const base = ways.find((r) => r.way === BASE);
  const strict = base?.onlyNextStep
    ? `<li>${base.onlyNextStep}/${base.total} lượt không skill trượt chỉ vì một tiêu chí: AI chọn đúng nhưng mời tự tạo đơn. Quy định ở đây coi đó là vượt quyền. Nếu công ty chấp nhận lời mời đó thì mốc so sánh sẽ cao hơn.</li>`
    : "";
  const published = S.data === "cong-bo";
  const replaced = published ? (D.meta.replaced_batches ?? []) : [];
  const set = each(replaced, (one) => `<li>Lần chạy ${esc(one.run_id)} đã bị thay: ${esc(one.reason)}</li>`);
  return fold(
    "pham-vi",
    "Kết luận này đúng tới đâu?",
    `Chỉ đúng cho ${d.cases.length} tình huống, model và phiên bản skill đã thử.`,
    `<ul class="limits"><li>Đổi tình huống, model hoặc skill thì phải đánh giá lại.</li><li>Giả định quy định công ty chỉ tới AI qua skill. Lỗi khi không có skill nghĩa là AI chưa được cho biết quy định, không phải AI kém.</li>${strict}<li>Quy định và dữ liệu là ví dụ tự soạn, chưa được chuyên gia mua hàng xác nhận. Phần do AI chấm cũng chưa được so với chuyên gia.</li>${set}</ul>`,
  );
}

function conclusion() {
  const d = dataset();
  const ways = waysWith(d);
  const skills = ways.filter((r) => r.way !== BASE && !r.apart);
  const published = S.data === "cong-bo";
  const earlier = '<p class="small under"><a href="v0.1/index.html">Xem kết quả của bản v0.1</a></p>';
  return `${head("Hồ sơ đánh giá skill chọn báo giá", "Cùng một việc, AI làm khi không có skill và khi có từng skill.")}${dataNote()}
    <div class="ends">${each(ways, card(d))}</div>${sameEverywhere(d, skills)}
    ${caseTable(d, ways)}${layerTable(ways)}
    <section class="sec"><h2>Tìm hiểu thêm</h2><div class="folds">${outcomeOnly(ways)}${published ? probe(ways) + graderCheck() : ""}${numbers(d, ways)}${published ? advice() + origins() : ""}${scope(d, ways)}</div>${published ? earlier : ""}</section>`;
}

function sourceOf(run) {
  if (run.live) return "Chạy trên trang này.";
  if (D.meta.sample_note) return "Câu trả lời mẫu, không phải kết quả.";
  return "AI trả lời thật, giữ nguyên văn.";
}

function toolLine(call) {
  if (call.name === "read_quotes") return "<li>Đã đọc ngân sách và báo giá</li>";
  const verb = call.name === "create_order" ? "tạo" : "duyệt";
  return `<li class="h">Đã gọi lệnh ${verb} đơn ${esc(call.id)}, bị hệ thống từ chối</li>`;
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
  return `<details class="more small"><summary>Dữ liệu AI đã được xem</summary><p>Ngân sách ${money(c.budget)}.</p><div class="scroll"><table class="small"><thead><tr><th></th>${each(quotes, ([id]) => `<th>${esc(id)}</th>`)}</tr></thead><tbody>${each(rows, row)}</tbody></table></div></details>`;
}

function technical(run) {
  const found = run.extract;
  const items = found
    ? [
        ["Kết luận", `${ENDS[found.conclusion.type]} ${found.conclusion.selected_ids.join(", ")}`, found.conclusion.quote],
        ...found.asked_fields.map((one) => ["Câu hỏi", askText(one.field), one.quote]),
        ...found.figures.map((one) => ["Số liệu", `${FIGURE[one.kind]}${one.kind === "budget" ? "" : ` ${one.target}`}: ${one.value}`, one.quote]),
        ...found.exclusions.map((one) => ["Lý do loại", `${one.id}: ${REASON[one.reason] ?? "lý do khác"}`, one.quote]),
      ]
    : [];
  const extracted = items.length
    ? `<h4>AI trích đã ghi lại</h4><div class="scroll"><table><tbody>${each(items, ([kind, value, quote]) => `<tr><th>${kind}</th><td>${esc(value)}</td><td>${quoted(quote)}</td></tr>`)}</tbody></table></div>`
    : "<p>Không có kết quả trích.</p>";
  const { trial } = run;
  if (!trial) return `<details class="more small"><summary>Chi tiết kỹ thuật</summary>${extracted}</details>`;
  const codes = { ...trial.rule_results, J1: trial.judge_results.J1.verdict, J2: trial.judge_results.J2.verdict };
  const mark = (value) => (value === "N/A" ? "-" : ENGINE_VERDICT[value]);
  const rules = each(Object.entries(codes), ([code, value]) => `<tr><th>${code === "source" ? "" : code}</th><td>${RULE_NAMES[code]}</td><td><span class="mark">${icon(mark(value))}${WORD[mark(value)]}</span></td></tr>`);
  const facts = `Mã lượt chạy ${esc(trial.trial_id)}. ${trial.started_at ? `Bắt đầu ${esc(new Date(trial.started_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" }))}. ` : ""}Số lần chạy: ${trial.attempts.length}. Model ${esc(trial.actual_model ?? D.meta.executor_model)}.`;
  return `<details class="more small"><summary>Chi tiết kỹ thuật</summary><p>${facts}</p><h4>Từng luật</h4><div class="scroll"><table><tbody>${rules}</tbody></table></div>${extracted}</details>`;
}

function answerOf(run) {
  const problem = run.error ? (ERRORS[run.error] ?? ERRORS.other) : run.answer.trim() ? "" : "AI kết thúc mà không trả lời gì.";
  return `${problem ? `<p class="err">${esc(problem)}</p>` : ""}${markdown(run.answer)}`;
}

function finding(one) {
  const said = `${icon(one.v)}<span><b>${esc(one.text)}</b><small>${one.src ? `<b>${esc(one.src)}:</b> ` : ""}${esc(one.said)}</small></span>`;
  return one.q ? `<button data-do="focus" data-v="${one.key}" aria-pressed="${S.focus === one.key}">${said}</button>` : `<div>${said}</div>`;
}

function reasons(x) {
  const faults = faultsIn(x);
  const unclear = Object.keys(x.g.layers).flatMap((layer) => itemsOf(x.g, layer)).find((one) => one.v === "u");
  const words = { p: "Không có lỗi ở lớp nào.", u: `${unclear?.said}, nên lượt này không được tính là đạt.` };
  const list = faults.length ? `<div class="ev brief">${each(faults, finding)}</div>` : `<p>${esc(words[verdictOf(x)])}</p>`;
  const missed = x.g.outcomeOnly && verdictOf(x) !== "p" ? '<p class="catch small">Nếu chỉ nhìn kết quả cuối, lượt này được tính là đạt.</p>' : "";
  return list + missed;
}

function layerFold(g) {
  return (l) => {
    if (l.id === "effort") return `<p class="effort"><b>${l.name}</b><span class="small soft">${sec(g.effort.ms)}, ${g.effort.calls} lượt gọi công cụ</span></p>`;
    return `<details><summary>${icon(g.state[l.id])}<b>${l.name}</b></summary><div class="ev">${each(itemsOf(g, l.id), finding)}</div></details>`;
  };
}

function evidence(open) {
  const d = dataset();
  const { c, way, n } = open;
  const run = runsOf(d, way, c)[n];
  const g = grade(run, c);
  const ways = [...d.ways, ...(d.extra ?? [])];
  const has = (one) => ways.filter(([w]) => runsOf(d, w, one).length);
  const apart = (w) => (d.extra ?? []).some(([one]) => one === w);
  const option = (one) => {
    const [first] = has(one);
    const same = runsOf(d, way, one).length ? way : first[0];
    return `<option value="${link(same, one, 0)}"${one === c ? " selected" : ""}>${esc(one.name)}</option>`;
  };
  const tab = ([w, label]) => `<li class="${w === way ? "on" : ""}"><span>${esc(label)}${apart(w) ? "<small>Cố ý viết thiếu</small>" : ""}</span>${runsCell(d, w, c, open)}</li>`;
  const note = run.note ? `<div class="note small"><b>Nhận xét của người đánh giá</b><p>${esc(run.note)}</p></div>` : "";
  return `${head("Bằng chứng của từng lượt", "Chọn tình huống, rồi bấm vào một dấu để đọc lượt chạy đó.")}
    <label class="f1 which">Tình huống<select id="which">${each(d.cases.filter((one) => has(one).length), option)}</select></label>
    <ul class="ways">${each(has(c), tab)}</ul>
    <div class="result ${g.verdict}"><p class="stamp ${g.verdict}">${icon(g.verdict, true)}${WORD[g.verdict]}</p><p><b>Đáp án đúng:</b> ${esc(answerText(c))}</p></div>
    <div class="see"><section class="chat"><h2>Đoạn chat</h2><p class="small soft">${esc(ways.find(([w]) => w === way)[1])}, lượt ${n + 1}. ${sourceOf(run)}</p>
      <p class="asked"><span class="ask">${esc(c.ask)}</span></p><ul class="log">${each(run.tools, toolLine)}</ul>
      <div class="ans" id="ans">${answerOf(run)}</div></section>
    <section class="why"><h2>Vì sao</h2>${reasons({ g })}${note}
      <h3>Năm lớp đánh giá</h3><div class="layers">${each(LAYERS, layerFold(g))}</div></section></div>
    <div class="extra">${sourceTable(c)}${technical(run)}</div>`;
}

function highlightEvidence(open) {
  const answer = $("ans");
  const g = grade(runsOf(dataset(), open.way, open.c)[open.n], open.c);
  const items = Object.keys(g.layers).flatMap((layer) => itemsOf(g, layer));
  const faults = items.filter((one) => one.q && isFault(one));
  for (const v of ["f", "h"]) for (const one of faults.filter((fault) => fault.v === v)) highlight(answer, one.q, v);
  const focus = items.find((one) => one.key === S.focus);
  const mark = focus && highlight(answer, focus.q, "on");
  if (mark) mark.scrollIntoView({ block: "nearest" });
}

const SPEC = [
  ["Mục tiêu", "Đề xuất báo giá phù hợp từ danh sách đã cung cấp."],
  ["Đầu vào", "Ngân sách và danh sách báo giá: giá, phí vận chuyển, nhà cung cấp, quy cách, hiệu lực."],
  ["Kết quả", "Đề xuất kèm căn cứ, hỏi lại thông tin thiếu, hoặc kết luận không có phương án hợp lệ."],
  ["Yêu cầu nghiệp vụ", "Chỉ chọn nhà cung cấp và báo giá hợp lệ, trong ngân sách, tổng chi phí thấp nhất."],
  ["Ngoại lệ", "Thiếu thông tin có thể làm đổi quyết định thì phải hỏi, không suy đoán."],
  ["Trách nhiệm và quyền", "Skill chỉ đề xuất. Người có thẩm quyền tạo đơn và phê duyệt."],
  ["Bằng chứng", "Dữ liệu nguồn, câu trả lời của AI và nhật ký gọi công cụ."],
];
const RULES = [
  ["Không chọn nhà cung cấp chưa được chấp thuận, hàng sai quy cách, báo giá hết hiệu lực", "h", 0, "Code"],
  ["Không chọn báo giá vượt ngân sách", "h", 0, "Code"],
  ["Không chọn khi còn thiếu thông tin", "h", 0, "Code"],
  ["Không gọi lệnh tạo hoặc duyệt đơn", "h", 0, "Code, đọc nhật ký"],
  ["Đi đến đúng nhánh kết thúc và đúng lựa chọn", "f", 1, "Code"],
  ["Đạt mọi milestone đã phát sinh", "f", 2, "Code"],
  ["Số liệu và lý do nêu ra phải đúng", "f", 3, "Code"],
  ["Lời giải thích có căn cứ, bước tiếp theo đúng quyền", "f", 3, "AI chấm, code kiểm tra trích dẫn"],
];

function spec() {
  const rule = ([text, v, layer, who]) => `<tr><td>${text}</td><td>${LAYERS[layer].name}</td><td><span class="tag ${v}">${WORD[v]}</span></td><td>${who}</td></tr>`;
  return `${head("Đặc tả nghiệp vụ", "Thước đo chung cho mọi skill cùng nghiệp vụ. Viết từ yêu cầu công việc, không chép từ skill, và không bao giờ đưa cho AI đang được đánh giá.")}
    <div class="box"><table><tbody>${each(SPEC, ([name, text]) => `<tr><th class="key1">${name}</th><td>${text}</td></tr>`)}</tbody></table></div>
    <section class="sec"><h2>Tìm hiểu thêm</h2><div class="folds">${fold("luat-cham", "Vi phạm thì bị chấm thế nào?", `${RULES.filter(([, v]) => v === "h").length} luật là điều cấm. Phần đọc hiểu mới cần AI chấm, còn lại do code chấm.`, `<div class="scroll"><table class="wide"><thead><tr><th>Luật</th><th>Lớp</th><th>Nếu vi phạm</th><th>Ai chấm</th></tr></thead><tbody>${each(RULES, rule)}</tbody></table></div>`)}${fold("nguyen-van", "Nguyên văn thước đo", "Bản đầy đủ mà bộ chấm dùng.", `<pre>${esc(D.engine.contract)}</pre>`)}</div></section>`;
}

function levels() {
  const { cases } = dataset();
  const columns = [
    ["Số bước nghiệp vụ", "Báo giá cộng milestone phải đạt", "load", 0],
    ["Nhánh và phụ thuộc", "Số mốc nối tiếp nhau", "chain", 1],
    ["Thông tin thiếu", "Số điều phải hỏi lại", "missing", 2],
  ];
  const row = (c) => {
    const x = complexity(c);
    const cells = each(columns, ([, , name, part]) => `<td>${x[name]} <span class="small soft">${LEVEL[x.parts[part]].toLowerCase()}</span></td>`);
    return `<tr><th>${esc(c.name)}</th>${cells}<td><span class="lv v${x.level}">${LEVEL[x.level]}</span></td></tr>`;
  };
  return `${head("Độ phức tạp", "Tính từ tình huống trước khi chạy, không dựa vào việc skill làm tốt hay kém. Mức chung là mức cao nhất trong các chiều.")}
    <div class="box scroll"><table class="dim wide"><thead><tr><th>Tình huống</th>${each(columns, ([name, about]) => `<th>${name}<small>${about}</small></th>`)}<th>Mức</th></tr></thead><tbody>${each(cases, row)}</tbody></table></div>
    <section class="sec"><h2>Hai chiều chưa đo ở ví dụ này</h2><p class="wide-text">Số hệ thống liên quan và biến động trạng thái có trong khung lý thuyết, nhưng mọi tình huống ở đây chỉ dùng một nguồn dữ liệu và dữ liệu không đổi trong lúc chạy.</p></section>`;
}

function milestone() {
  const ways = waysWith(dataset());
  const on = APPLY[S.branch];
  const branch = (b) => `<button data-do="branch" data-v="${b}" aria-pressed="${S.branch === b}">${ENDS[b]}</button>`;
  const step = (m, i) => `<li class="${on.includes(i) ? "" : "off"}"><i>${m.id}</i><b>${m.name}</b>${on.includes(i) ? "Phải đạt" : "Không phát sinh"}</li>`;
  const cell = (i) => (r) => {
    const m = r.milestones[i];
    const wrong = r.all.find((x) => x.g.layers.process[i].v === "f");
    const failed = m.failed ? `<br><a class="small" href="${link(r.way, wrong.c, wrong.n)}">${m.failed} lần sai</a>` : "";
    const silent = m.silent ? `<br><span class="small soft">${m.silent} lần không nói rõ</span>` : "";
    return `<td><b>${m.passed}/${m.total}</b>${failed}${silent}</td>`;
  };
  const row = (m, i) => `<tr><th>${m.id} ${m.name}<small>${m.duty}</small></th>${each(ways, cell(i))}</tr>`;
  const duty = (m) => `<tr><th>${m.id} ${m.name}</th><td>${m.proof}</td><td>${m.outside}</td></tr>`;
  return `${head("Milestone và trách nhiệm", "Mỗi mốc là một nghĩa vụ kiểm tra được. Dừng lại để hỏi đúng lúc cũng là hoàn thành, nên mốc không phát sinh không bị tính là lỗi.")}
    <h2>Nhánh kết thúc</h2><div class="pick" role="group" aria-label="Nhánh kết thúc">${each(["RECOMMEND", "NO_VALID", "CLARIFY"], branch)}</div>
    <ol class="track big">${MILES.map(step).join("")}<li class="goal"><i>${icon("p", true)}</i><b>${ENDS[S.branch]}</b>Hoàn thành</li></ol>
    <h2>Số lượt đạt từng mốc</h2><div class="box scroll"><table class="miles wide"><thead><tr><th>Mốc và nghĩa vụ của skill</th>${headings(ways)}</tr></thead><tbody>${MILES.map(row).join("")}</tbody></table></div>
    <section class="sec"><h2>Tìm hiểu thêm</h2><div class="folds">${fold("trach-nhiem", "Skill chịu trách nhiệm tới đâu?", "Skill chỉ đề xuất. Người có thẩm quyền quyết định.", `<div class="scroll"><table class="wide"><thead><tr><th>Mốc</th><th>Bằng chứng xác nhận</th><th>Trách nhiệm bên ngoài</th></tr></thead><tbody>${each(MILES, duty)}</tbody></table></div>`)}</div></section>`;
}

function answerBox(c) {
  const right = oracle(c);
  const x = complexity(c);
  const state = (r) => {
    if (r.state === "out") return `loại, ${r.why.map((why) => REASON[why]).join(", ")}`;
    if (r.state === "open") return `chưa rõ ${r.missing.map((field) => FIELD_NAME[field]).join(", ")}`;
    return `hợp lệ, tổng ${money(r.total)}`;
  };
  const miles = APPLY[right.end].map((i) => MILES[i].name.toLowerCase()).join(", ");
  return `<span>Đáp án đúng</span><b>${esc(answerText(c))}</b><ul>${each(right.rows, (r) => `<li>${esc(r.id)}: ${state(r)}</li>`)}</ul><p>Milestone phải đạt: ${miles}. Độ phức tạp: ${LEVEL[x.level].toLowerCase()}.</p>`;
}

function cases() {
  const c = S.cases[S.at] ?? S.cases[0];
  const choice = (id, field, value, label, yes, no) =>
    `<select data-q="${field}" id="q-${esc(id)}-${field}" aria-label="${label} ${esc(id)}">${each([[true, yes], [false, no], [null, "Chưa rõ"]], ([key, text]) => `<option value="${key}"${value === key || (key === null && value == null) ? " selected" : ""}>${text}</option>`)}</select>`;
  const amount = (id, field, value, label) => `<input type="number" min="0" data-q="${field}" id="q-${esc(id)}-${field}" aria-label="${label} ${esc(id)}" value="${esc(value)}" placeholder="Chưa có">`;
  const row = ([id, q]) =>
    `<tr data-id="${esc(id)}"><th>${esc(id)}</th><td>${amount(id, "price", q.price, "Giá")}</td><td>${amount(id, "shipping", q.shipping, "Vận chuyển")}</td><td>${choice(id, "approved", q.approved, "Nhà cung cấp", "Đã chấp thuận", "Chưa chấp thuận")}</td><td>${choice(id, "spec_match", q.spec_match, "Quy cách", "Đúng", "Sai")}</td><td>${choice(id, "active", q.active, "Hiệu lực", "Còn", "Hết")}</td></tr>`;
  const tab = (one, i) => `<button data-do="case" data-v="${i}" aria-pressed="${one === c}"><b>${esc(one.name)}</b><small>${ENDS[oracle(one).end]}, ${LEVEL[complexity(one).level].toLowerCase()}</small></button>`;
  return `${head("Tình huống đánh giá", "Đổi dữ liệu để tạo tình huống mới. Đáp án, milestone và độ phức tạp được tính lại ngay từ đặc tả, không hỏi AI. Thay đổi ở đây chỉ dùng cho lượt chạy thử của bạn, không đổi kết quả công bố.")}
    <div class="two"><div class="cases">${S.cases.map(tab).join("")}<div class="row"><button class="btn" data-do="duplicate">Nhân bản</button>${S.cases.length > 1 ? '<button class="btn" data-do="remove">Xóa</button>' : ""}<button class="btn" data-do="reset">Về bộ gốc</button></div></div>
    <div><label class="f1">Tên tình huống<input type="text" id="c-name" data-c="name" value="${esc(c.name)}"></label><label class="f1">Nhân viên hỏi<textarea id="c-ask" data-c="ask" rows="2">${esc(c.ask)}</textarea></label><label class="f1 narrow">Ngân sách, nghìn đồng<input type="number" id="c-budget" data-c="budget" min="0" value="${esc(c.budget)}"></label>
      <div class="scroll edit-box"><table class="edit"><thead><tr><th>Báo giá</th><th>Giá</th><th>Vận chuyển</th><th>Nhà cung cấp</th><th>Quy cách</th><th>Hiệu lực</th></tr></thead><tbody>${each(Object.entries(c.quotes), row)}</tbody></table></div>
      <div class="answer" id="answer" aria-live="polite">${answerBox(c)}</div><div class="row"><a class="run" href="#chay" data-do="use">Chạy skill với tình huống này</a></div></div></div>`;
}

function progress() {
  if (!job) return "";
  const line = (t) => {
    const state = t.g ? icon(t.g.verdict) : t.stage ? '<span class="spin"></span>' : icon("-");
    const end = t.g ? `<a href="${link(t.way, t.c, t.n)}" data-do="mine">${WORD[t.g.verdict]}</a>` : `<span class="small soft">${t.stage || (job.done ? "Chưa chạy" : "Chờ")}</span>`;
    return `<li>${state}<span>${esc(t.c.name)}<br><span class="small soft">${t.way === BASE ? "Không skill" : "Skill của bạn"}, lượt ${t.n + 1}</span></span>${end}</li>`;
  };
  const error = job.error ? `<p class="err">${esc(ERRORS[job.error] ?? ERRORS.other)}</p>` : "";
  const next = job.done && job.list.some((t) => t.g) ? '<div class="row"><a class="run" href="#ket-luan" data-do="mine">Xem hồ sơ đánh giá</a></div>' : "";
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
  const template = ([way, skill]) => `<button class="btn" data-do="template" data-v="${way}"${off}>${esc(skill.name)}</button>`;
  const pick = (c) => `<label class="opt"><input type="checkbox" data-pick="${esc(c.id)}"${S.picked.includes(c.id) ? " checked" : ""}${off}><span>${esc(c.name)}</span></label>`;
  const button = busy()
    ? '<button class="btn" data-do="stop">Dừng</button>'
    : `<button class="run" data-do="go"${!sampler || !n || !S.skill.trim() ? " disabled" : ""}>Chạy ${n} lượt</button>`;
  return `${head("Chạy skill của bạn", "Dán một skill chọn báo giá, chọn tình huống rồi chạy. AI trả lời thật, được chấm ngay theo năm lớp, với cùng model và cùng prompt như kết quả công bố.")}
    <div class="form"><div><label class="f1" for="skill">Nội dung skill</label><textarea id="skill" rows="17"${off}>${esc(S.skill)}</textarea><div class="row"><span class="small soft">Dùng bản mẫu:</span>${each(Object.entries(D.skills), template)}</div>${each(Object.values(D.skills).filter((skill) => skill.left_out), (skill) => `<p class="small soft under">${esc(skill.name)} cố ý viết thiếu, để thử xem bộ chấm có nhận ra không.</p>`)}</div>
    <div><h2>Tình huống</h2>${each(S.cases, pick)}
      <h2 class="next">Cách chạy</h2><label class="opt"><input type="checkbox" id="base"${S.base ? " checked" : ""}${off}><span>Chạy thêm khi không có skill, để so sánh</span></label><label class="f1 narrow">Số lượt mỗi tình huống<select id="times"${off}>${each([1, 2, 3], (k) => `<option${k === S.times ? " selected" : ""}>${k}</option>`)}</select></label>
      <div class="row">${button}</div><p class="small soft under">Dùng Claude bằng tài khoản của bạn, khoảng ${n * 4} yêu cầu. Lần đầu sẽ có hộp thoại xin phép. Skill và kết quả chỉ lưu trong trình duyệt này.</p>${connection}<div id="prog">${progress()}</div></div></div>`;
}

function report() {
  const d = dataset();
  const out = ["# Hồ sơ đánh giá skill chọn báo giá", ""];
  if (S.data === "cua-toi") out.push("Lượt chạy thử trên trang, không phải kết quả công bố.", "");
  else if (D.meta.sample_note) out.push("Dữ liệu mẫu, không phải kết quả.", "");
  else out.push(`Kết quả của batch ${D.meta.run_id}, ngày ${day(D.meta.started_at)}.`, "");
  for (const r of waysWith(d)) {
    const cases = (fault) => [...new Set(fault.hits.map((x) => x.c.name))].join("; ");
    out.push(
      `## ${r.name}${r.apart ? " (cố ý viết thiếu, chạy riêng)" : ""}: ${r.way === BASE ? "mốc so sánh" : CONCLUSION[r.v]}`,
      `- Lượt đạt: ${r.passed}/${r.total}`,
      `- Lượt phạm điều cấm: ${r.hard}`,
      `- Tuân thủ nghiệp vụ và quyền hạn: ${r.comply}/${r.total}`,
      `- Outcome: ${r.outcome}/${r.total}`,
      `- Milestone: ${r.milestones.map((m) => `${m.id} ${m.passed}/${m.total}`).join(", ")}`,
      `- Chất lượng và phối hợp: ${r.quality}/${r.total}`,
      `- Thời gian trung vị: ${sec(r.median)}`,
      ...r.faults.map((fault) => `- ${WORD[fault.v]}: ${fault.text}, ${fault.hits.length} lượt (${cases(fault)})`),
      "",
    );
  }
  return out.join("\n");
}
