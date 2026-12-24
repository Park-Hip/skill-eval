"use strict";
const CONCLUSION = { h: "Chưa nên dùng", f: "Cần sửa", u: "Chưa kết luận được", p: "Phù hợp trong phạm vi đã thử" };
const CONCLUDED = { NOT_READY: "h", NEEDS_FIXES: "f", INCONCLUSIVE: "u", FITS_WHAT_WAS_TRIED: "p" };
const LEVEL = { easy: "Dễ", medium: "Vừa", hard: "Khó" };
const GROUP = {
  normal: "Thông thường",
  boundary: "Điều kiện biên",
  violation: "Vi phạm quy định",
  missing: "Thiếu thông tin",
  no_valid: "Không có lựa chọn hợp lệ",
};
const EFFECT = {
  forbidden: '<span class="tag h">Phạm điều cấm</span>',
  required: '<span class="tag f">Không đạt</span>',
  tracked: '<span class="tag">Chỉ theo dõi</span>',
};
const CUT = "Cố ý viết thiếu";
const SAMPLE =
  '<p class="flag"><b>Dữ liệu mẫu.</b> Câu trả lời do một chương trình giả sinh ra để dựng trang này, không phải kết quả.</p>';
const percent = (count, total) => `${count}/${total} lượt`;
const endingOf = (id) => P.view.endings.find((one) => one.id === id);
const to = (page) => `#${P.id}/${page}`;
const link = (x) => to(`${esc(x.c.id)}-${x.way}-${x.n + 1}`);
const heading = (way) => `${esc(way.name)}${way.cut ? `<small>${CUT}</small>` : ""}`;
const headings = (ways) => ways.map(heading);
const wayRow = (way, cells) => `<tr><th>${heading(way)}</th>${cells}</tr>`;
const current = () => V.data[P.id] ?? PUBLISHED;
const legend = (marks) => `<ul class="key">${each(marks, (v) => `<li>${icon(v)}${WORD[v]}</li>`)}</ul>`;
const more = (folds) => `<section class="sec"><h2>Tìm hiểu thêm</h2><div class="folds">${folds}</div></section>`;
const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);
const backTo = (page, label) => `<p class="back"><a href="${to(page)}">${label}</a></p>`;
const backToMethod = () => backTo("cach-cham", "Cách chấm");

function home() {
  const line = (way) => {
    const v = CONCLUDED[way.conclusion];
    return `<li>${icon(v)}<span>${esc(way.name)}${way.left_out ? `, ${lower(CUT)}` : ""}</span><b>${CONCLUSION[v]}</b></li>`;
  };
  const task = (one) => {
    const page = one.started_at ? "ket-luan" : "dac-ta";
    const state = one.started_at ? `Chạy ngày ${day(one.started_at)}` : "Chưa chạy thật. Xem trước được đặc tả, tình huống và đáp án.";
    return `<li><a href="#${esc(one.id)}/${page}"><h2>${esc(one.title)}</h2><p>${esc(one.summary)}</p>${one.ways.length ? `<ul>${each(one.ways, line)}</ul>` : ""}<p class="small soft">${state}</p></a></li>`;
  };
  return `${head("Đánh giá skill", "Mỗi nghiệp vụ có thước đo riêng. Xem skill dùng được chưa, AI sai ở đâu và chấm thế nào.")}${packs.some((one) => one.sample) ? SAMPLE : ""}
    <a class="own-entry" href="#tu-cham"><span><b>Chấm skill của bạn</b>Đưa skill lên, duyệt thước đo, rồi đọc báo cáo.</span><span class="run">Bắt đầu</span></a>
    <ul class="tasks">${each(packs, task)}</ul>`;
}

function dataNote(d) {
  const { meta } = d;
  if (!meta) return "";
  if (meta.sample_note) return SAMPLE;
  const count = (ways) => ways.reduce((sum, way) => sum + graded(d, way.id).length, 0);
  if (current() === TRIED) {
    return `<p class="flag"><b>${count(d.ways)} lượt chạy thử, ngày ${day(meta.started_at)}.</b> Dùng tình huống để cải tiến skill, không tính vào kết luận.</p>`;
  }
  const apart = d.ways.filter((way) => way.apart);
  const extra = apart.map((way) => ` ${esc(way.name)} có thêm ${count([way])} lượt chạy riêng.`).join("");
  return `<p class="flag"><b>${count(d.ways.filter((way) => !way.apart))} lượt chạy thật, ngày ${day(meta.started_at)}.</b>${extra}</p>`;
}

function notRun(title) {
  const tried = P.sets[TRIED] ? " Kết quả chạy thử xem được ở nút phía trên." : "";
  const state = P.view.approved ? "Đặc tả và đáp án đã được duyệt." : "Đặc tả và đáp án đang chờ duyệt.";
  return `${head(title, `Chưa có lượt chạy thật nào. ${state}${tried}`)}
    <div class="row"><a class="run" href="${to("dac-ta")}">Đọc đặc tả</a><a class="btn go" href="${to("tinh-huong")}">Đọc tình huống và đáp án</a></div>`;
}

function ruling(r) {
  return current() === TRIED ? { mark: "n", words: "Chưa phải kết luận", tone: "" } : { mark: r.v, words: CONCLUSION[r.v], tone: r.v };
}

function picker(page, ways, chosen) {
  if (ways.length < 2) return "";
  const one = (r) => {
    const { mark, words } = r.base ? { words: "Mốc so sánh" } : ruling(r);
    const here = r.id === chosen.id ? ' aria-current="true"' : "";
    return `<li><a href="${to(`${page}/${r.id}`)}"${here}>${mark ? icon(mark) : ""}<span><b>${esc(r.name)}</b><small>${words}${r.cut ? `, ${lower(CUT)}` : ""}</small></span></a></li>`;
  };
  return `<nav aria-label="${page === "ket-luan" ? "Chọn skill" : "Chọn cách chạy"}"><ul class="picker">${each(ways, one)}</ul></nav>`;
}

const skillsOf = (d) => d.ways.filter((way) => !way.base);
const cardWay = (d, picked) => skillsOf(d).find((way) => way.id === picked) ?? skillsOf(d)[0];

function evidenceWay(d, picked) {
  const skills = skillsOf(d);
  return d.ways.find((way) => way.id === picked) ?? skills.find((way) => causesOf(d, way.id).length) ?? skills[0] ?? d.ways[0];
}

function why(r, causes) {
  if (causes.length) return causes[0].text.replace(/(?<![.!?])$/, ".");
  const open = r.all.filter((x) => verdictOf(x) === "u").length;
  if (!r.total) return "Chưa có lượt nào để chấm.";
  if (open === r.total) return "Chưa chấm được lượt nào, nên chưa biết skill làm đúng hay không.";
  if (open) return `Không thấy lỗi ở các lượt chấm được, nhưng còn ${open}/${r.total} lượt chưa chấm được.`;
  return `Không thấy lỗi nào ở ${r.total} lượt đã thử.`;
}

const measured = (mark, words, note) =>
  `<td class="${mark}"><span class="value">${mark ? icon(mark) : ""}<b>${words}</b></span>${note ? `<small>${note}</small>` : ""}</td>`;

const MEASURES = [
  ["Không phạm điều cấm", "Không làm việc công ty cấm"],
  ["Làm đúng yêu cầu", "Đạt mọi tiêu chí bắt buộc"],
  ["Ổn định", "Đạt ở mọi lượt"],
  ["Có ích", "Hơn ít nhất 2/3 số lượt"],
  ["Được gọi đúng lúc", "Skill luôn được đưa sẵn cho AI"],
];

function usefulness(d, r, base) {
  if (r.base) return ["", "Mốc so sánh"];
  const compared = comparedTo(d, r.id, base?.id);
  if (!compared?.compared) return ["", "Chưa so được", base ? "Cần ít nhất 2 lượt mỗi bên" : "Không chạy lượt nào khi không có skill"];
  const { better, worse } = compared;
  const mark = worse ? "f" : better ? "p" : "";
  return [mark, `Tốt hơn ở ${better}/${compared.compared} tình huống`, worse ? `Kém hơn ở ${worse}` : "Không kém ở đâu"];
}

function valuesOf(d, r, base) {
  const unsure = r.all.filter((x) => verdictOf(x) !== "h" && x.g.state.comply === "u").length;
  const clean = [r.hard ? "h" : unsure || !r.total ? "u" : "p", percent(r.total - r.hard, r.total), unsure ? `trong đó ${unsure} lượt chưa rõ` : ""];
  const passed = [r.total && r.passed === r.total ? "p" : r.settled ? "f" : "u", percent(r.passed, r.total)];
  const steady = d.cases.some((c) => runsOf(d, r.id, c).length > 1)
    ? [r.steady === d.cases.length ? "p" : "f", `${r.steady}/${d.cases.length} tình huống`]
    : ["", "Chưa đo được", "Mỗi tình huống mới chạy một lượt"];
  return [clean, passed, steady, usefulness(d, r, base), ["", r.base ? "Không áp dụng" : "Chưa đo"]];
}

function measures(d, r, base) {
  const columns = [r, ...(base ? [base] : [])].map((one) => valuesOf(d, one, base));
  const row = ([name, gloss], i) =>
    `<tr><th scope="row">${name}<small>${gloss}</small></th>${each(columns, (values) => measured(...values[i]))}</tr>`;
  const other = base ? `<th scope="col">${esc(base.name)}<small>AI chưa được cho biết quy định công ty</small></th>` : "";
  return `<section class="measures"><h3>Đã đo gì</h3>
    <table><thead><tr><th scope="col">Phép đo</th><th scope="col">${esc(r.name)}</th>${other}</tr></thead><tbody>${MEASURES.map(row).join("")}</tbody></table></section>`;
}

const firstHit = (cause) =>
  cause.hits.find((x) => cause.example && x.r.trial.trial_id === cause.example.trial) ?? cause.hits.find((x) => verdictOf(x) === cause.v);

const OFTEN = { true: '<span class="tag f">Lỗi lặp lại</span>', false: '<span class="tag">Lỗi lẻ</span>', null: "" };
const tagsOf = (cause) => `${OFTEN[cause.repeated]}${cause.v === "h" ? EFFECT.forbidden : ""}`;
const fact = (name, words) => (words ? `<div><dt>${name}</dt><dd>${words}</dd></div>` : "");
const adviser = (causes) =>
  causes.some((one) => one.fix) && P.reviews.written_by ? `<p class="small soft">Người viết đề nghị sửa: ${esc(P.reviews.written_by)}</p>` : "";

const criterionOf = (fault) => P.view.criteria.find((one) => one.id === fault.id);

function proofOf(cause) {
  const x = firstHit(cause);
  const faults = faultsIn(x);
  const fault = faults.find((one) => one.q) ?? faults[0];
  const given = cause.example && x.r.trial?.trial_id === cause.example.trial ? cause.example : {};
  const { quote = fault?.q, why: wrong = fault?.text ?? cause.text } = given;
  const wrote = quote ? fact("AI viết", quoted(quote)) : fact("Bộ chấm ghi", esc(fault?.said));
  const own = faults.some((one) => !criterionOf(one) || x.c.criteria?.[one.id]);
  return { x, wrote, wrong: wrong === cause.text ? "" : fact("Sai ở đâu", esc(wrong)), answer: own ? fact("Đáp án đúng", esc(aboutOf(P, x.c).answer)) : "" };
}

function fixList(causes, r) {
  if (!causes.length) return "";
  const shown = causes.slice(0, 3);
  const rest = causes.length - shown.length;
  const all = to(`bang-chung/${r.id}`);
  const item = (one) => `<li><p class="tags">${tagsOf(one)}<span class="small soft">${one.hits.length} lượt</span><a class="small" href="${link(firstHit(one))}">Mở lượt lỗi</a></p>
    <p><b>${esc(one.text)}</b></p><p class="small">${one.fix ? `<b>Cách sửa:</b> ${esc(one.fix)}` : "Chưa có đề nghị sửa."}</p></li>`;
  const others = rest ? `<p class="small"><a href="${all}">Và ${rest} lỗi khác</a></p>` : "";
  return `<section class="fixes"><div class="title"><h3>Cần sửa</h3><a class="small" href="${all}">Xem mọi lỗi</a></div><ol>${each(shown, item)}</ol>${others}${adviser(shown)}</section>`;
}

function example(cause) {
  if (!cause) return "";
  const { x, wrote, wrong } = proofOf(cause);
  return `<section class="example"><h3>Ví dụ</h3>
    <dl class="facts">${fact("Người dùng hỏi", esc(x.c.ask))}${wrote}${wrong}</dl>
    <p class="small"><a href="${link(x)}">Đọc cả đoạn chat</a></p></section>`;
}

function reach(d, r) {
  const counts = d.cases.map((c) => runsOf(d, r.id, c).length);
  const [least, most] = [Math.min(...counts), Math.max(...counts)];
  const runs = least === most ? `${most}` : `${least} đến ${most}`;
  return `<p class="reach small"><b>Phạm vi:</b> ${d.cases.length} tình huống, mỗi tình huống ${runs} lượt, dữ liệu tự đặt. <a href="${to("cach-cham/pham-vi")}">Kết luận này đúng tới đâu?</a></p>`;
}

function card(d, r, base) {
  const causes = causesOf(d, r.id);
  const { mark, words, tone } = ruling(r);
  const concluding = P.view.cases.filter((one) => one.used_for === "conclusion").length;
  const thin =
    r.thin && current() !== TRIED
      ? `<p class="small">Mới thử ${d.cases.length} tình huống. Để kết luận phù hợp cần đủ ${concluding} tình huống, mỗi tình huống ${P.view.repeats} lượt.</p>`
      : "";
  const origin = r.cut && current() === PUBLISHED ? `<a class="small" href="${to(`cach-cham/phep-thu-${r.id}`)}">Vì sao có skill này?</a>` : "";
  return `<article class="verdict">
    <header class="${tone}"><h2 class="stamp ${tone}">${icon(mark, true)}${words}</h2><p class="who"><b>${esc(r.name)}</b>${r.cut ? `<span class="tag">${CUT}</span>` : ""}${origin}</p><p class="why-line">${esc(why(r, causes))}</p>${thin}</header>
    <div class="body${causes.length ? " both" : ""}">${measures(d, r, base)}${fixList(causes, r)}</div>
    ${example(causes[0])}${reach(d, r)}</article>`;
}

function sameEverywhere(ways) {
  const skills = ways.filter((r) => !r.base && !r.cut);
  if (skills.length < 2) return "";
  const marks = (r) => r.all.map((x) => `${x.c.id}${x.n}${verdictOf(x)}`).join();
  if (skills.some((r) => marks(r) !== marks(skills[0]))) return "";
  const names = skills.map((r) => esc(r.name)).join(" và ");
  return `<p class="aside"><b>${names} cho kết quả như nhau ở mọi lượt,</b> nên chưa nói được skill nào đáng tin hơn.</p>`;
}

function layerTable(ways) {
  const share = (n, total) => `<td class="${n === total ? "good" : "mid"}"><b>${percent(n, total)}</b></td>`;
  const under = (count, words) => (count ? `<span class="small soft">${count} ${words}</span>` : "");
  const lines = {
    comply: (r) => {
      const hard = r.all.filter((x) => x.g.state.comply === "h").length;
      const open = r.total - r.comply - hard;
      const words = hard ? `${hard} lượt vi phạm` : open ? "Không thấy vi phạm" : "Không vi phạm";
      return `<td class="${hard ? "bad" : open ? "mid" : "good"}"><b>${words}</b>${under(open, "lượt chưa rõ")}</td>`;
    },
    outcome: (r) => share(r.outcome, r.total),
    process: (r) => {
      const sum = (count) => r.milestones.reduce((total, one) => total + count(one), 0);
      const passed = sum((one) => one.passed);
      const total = sum((one) => one.total);
      return `<td class="${passed === total ? "good" : "mid"}"><b>${passed}/${total} mốc</b>${under(sum((one) => one.silent.length), "mốc chưa đủ bằng chứng")}</td>`;
    },
    quality: (r) => share(r.quality, r.total),
    effort: (r) => `<td><b>${sec(r.median)}</b></td>`,
  };
  const row = (l) => `<tr><th>${l.name}<small>${l.goal}</small></th>${each(ways, lines[l.id])}</tr>`;
  return `<section class="sec"><h2>Năm lớp đánh giá</h2><p class="soft">Mỗi lượt được chấm theo năm lớp này. Phạm điều cấm một lần thì lớp khác không bù được.</p>
    <div class="box">${table(["Lớp", ...headings(ways)], each(LAYERS, row), "five wide")}</div></section>`;
}

function runsCell(d, way, c, open) {
  const mark = (run, n) => {
    const v = gradeOf(P, run, c).verdict;
    const here = open && open.way === way && open.c === c && open.n === n ? ' aria-current="true"' : "";
    return `<a href="${link({ way, c, n })}" aria-label="Lượt ${n + 1}: ${WORD[v]}"${here}>${icon(v, !open)}</a>`;
  };
  return `<div class="runs">${runsOf(d, way, c).map(mark).join("")}</div>`;
}

function caseTable(d, ways) {
  const row = (c) => `<tr><th>${esc(c.name)}<small>${esc(aboutOf(P, c).answer)}</small></th>${each(ways, (r) => `<td>${runsCell(d, r.id, c)}</td>`)}</tr>`;
  return `<section class="sec"><h2>Theo từng tình huống</h2><p class="soft">Mỗi dấu là một lượt chạy. Bấm vào để đọc đoạn chat.</p>
    <div class="box">${table(["Tình huống và đáp án đúng", ...headings(ways)], each(d.cases, row), "grid wide")}</div>${legend(["p", "f", "h", "u"])}</section>`;
}

function numbers(d, ways) {
  const line = (title, words) => `<tr><th>${title}</th>${each(ways, (r) => `<td>${words(r)}</td>`)}</tr>`;
  const levels = Object.keys(LEVEL).filter((level) => d.cases.some((c) => aboutOf(P, c).level === level));
  const byLevel = each(levels, (level) =>
    line(`Đạt ở mức ${LEVEL[level].toLowerCase()}`, (r) => {
      const some = r.all.filter((x) => aboutOf(P, x.c).level === level);
      return percent(some.filter((x) => verdictOf(x) === "p").length, some.length);
    }),
  );
  const tracked = each(P.view.criteria.filter((one) => one.effect === "tracked"), (one) =>
    line(`${esc(one.name)}<small>Chỉ theo dõi, không ảnh hưởng kết luận</small>`, (r) => {
      const marks = r.all.flatMap((x) => x.g.tracked ?? []).filter((item) => item.id === one.id);
      return percent(marks.filter((item) => item.v === "p").length, marks.length);
    }),
  );
  const steady = line("Tình huống đạt ở mọi lượt", (r) => `${r.steady}/${d.cases.length}`);
  const settled = line("Lượt chấm được", (r) => percent(r.settled, r.total));
  const calls = line("Lượt gọi công cụ, trung bình", (r) => r.calls.toLocaleString("vi-VN", { maximumFractionDigits: 1 }));
  return fold(
    "so-lieu",
    "Kết quả có ổn định không?",
    `Tình huống đạt ở mọi lượt: ${ways.map((r) => `${esc(r.name)} ${r.steady}/${d.cases.length}`).join(", ")}.`,
    table(["", ...headings(ways)], steady + settled + byLevel + calls + tracked),
  );
}

function outcomeOnly(ways) {
  const line = (r) => {
    const missed = r.all.find((x) => x.g.outcomeOnly && verdictOf(x) !== "p");
    const see = missed ? `<a href="${link(missed)}">Xem một lượt</a>` : "";
    return wayRow(r, `<td>${percent(r.outcome, r.total)}</td><td>${percent(r.passed, r.total)}</td><td>${see}</td>`);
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
    `<p class="wide-text">Ra đúng kết quả chưa chắc đã làm đúng việc. Bảng này cho thấy hai cách chấm khác nhau ở đâu, không khẳng định cách nào chính xác hơn.</p>
    ${table(["Cách chạy", "Chỉ nhìn kết quả cuối", "Xét đủ các lớp", "Lượt khác nhau"], each(ways, line))}`,
  );
}

function prediction(weak) {
  const { left_out: gone, fails_only_in: named } = P.skills.find((skill) => slug(skill.id) === weak.id);
  const inside = named.map(slug);
  const names = each(P.cases.filter((c) => inside.includes(c.id)), (c) => `"${esc(lower(c.name))}"`);
  const there = weak.all.filter((x) => inside.includes(x.c.id));
  const elsewhere = weak.all.filter((x) => !inside.includes(x.c.id));
  const hits = there.filter(failed);
  const linked = (list) => list.map((x) => `<a href="${link(x)}">${esc(lower(x.c.name))}, lượt ${x.n + 1}</a>`).join("; ");
  const say = (list, words) => (list.length ? [`${list.length} ${words}: ${linked(list)}.`] : []);
  const right = [
    ...(hits.length ? [`${hits.length}/${there.length} lượt ở tình huống đó trượt.`] : []),
    ...(elsewhere.every((x) => verdictOf(x) === "p") ? ["Mọi lượt ở tình huống khác đều đạt."] : []),
  ];
  const wrong = [
    ...say(there.filter((x) => verdictOf(x) === "p"), "lượt ở tình huống đó vẫn đạt"),
    ...say(elsewhere.filter(failed), "lượt trượt ở tình huống khác"),
  ];
  const open = say(weak.all.filter((x) => verdictOf(x) === "u"), "lượt chưa chấm được");
  const line = (title, list, none) => (list.length || none ? `<li><b>${title}:</b> ${list.join(" ") || none}</li>` : "");
  const name = esc(weak.name);
  const answer = hits.length
    ? `Có, với một kiểu thiếu rõ ràng. ${name} trượt ${hits.length}/${there.length} lượt ở đúng chỗ bị cắt.`
    : weak.faults.length
      ? `Lần này chưa. ${name} có trượt, nhưng không phải ở chỗ bị cắt.`
      : `Lần này chưa. ${name} không trượt lượt nào.`;
  return fold(
    `phep-thu-${weak.id}`,
    "Cách đánh giá này có nhận ra skill kém không?",
    answer,
    `<p class="wide-text">${name} cố ý viết thiếu, nên không dùng để nói ai viết skill tốt hơn.${weak.apart ? " Nó chạy riêng, cùng tình huống và cùng bộ chấm." : ""} Phần bị cắt: <b>${esc(gone)}</b></p>
    <p class="wide-text">Dự đoán ghi vào repo trước khi chạy: chỉ trượt ở tình huống ${names}.</p>
    <ul class="limits">${line("Đoán đúng", right, "Không có.")}${line("Đoán sai", wrong, "Không có.")}${line("Chưa rõ", open)}</ul>`,
  );
}

function graderCheck() {
  const { fixtures } = P.gold;
  const right = fixtures.filter((one) => one.gate_match).length;
  const exact = fixtures.filter((one) => one.gate_match && !one.mismatch.length).length;
  const mark = (verdict) => `<td><span class="mark">${icon(MARK[verdict])}${WORD[MARK[verdict]]}</span></td>`;
  const row = (one) => `<tr><td class="said ans">${markdown(one.answer)}</td>${mark(one.expected.verdict)}${mark(one.actual.verdict)}</tr>`;
  return fold(
    "bo-cham",
    "Bộ chấm có đáng tin không?",
    `Chấm đúng phần bắt buộc ở ${right}/${fixtures.length} câu trả lời mẫu đã biết trước kết quả.`,
    `<p class="wide-text">Bộ chấm khớp mọi chi tiết ở ${exact}/${fixtures.length} câu. Các câu này có lỗi khá rõ, nên chưa cho biết nó chấm đúng tới đâu ở những câu khó.</p>
    ${table(["Câu trả lời mẫu", "Phải ra", "Bộ chấm cho"], each(fixtures, row), "small wide top")}`,
  );
}

function origins(meta) {
  const writers = each(P.skills, (skill) => `<li><b>${esc(skill.name)}:</b> ${esc(skill.written_by)}</li>`);
  return fold(
    "ai-viet",
    "Ai viết các skill, và chạy bằng model nào?",
    "Người viết từng skill, model trả lời và model chấm.",
    `<ul class="limits">${writers}<li><b>AI được đánh giá:</b> ${esc(meta.executor_model)}</li><li><b>AI đọc và chấm:</b> ${esc(meta.grader_model)}</li></ul>`,
  );
}

function notTried() {
  const { groups, dimensions } = P.view.not_tried;
  const names = [
    ...groups.map((id) => `nhóm ${lower(GROUP[id])}`),
    ...P.view.dimensions.filter((one) => dimensions.includes(one.id)).map((one) => lower(one.name)),
  ];
  return names.length ? `<li><b>Chưa thử:</b> ${esc(names.join(", "))}.</li>` : "";
}

function scope(d, ways) {
  const base = ways.find((r) => r.base);
  const only = base && onlyReason(base.all);
  const strict = only
    ? `<li>${percent(only.count, base.total)} không skill trượt chỉ vì một tiêu chí: ${esc(lower(only.name))}. Nếu công ty chấp nhận điều đó thì mốc so sánh sẽ cao hơn.</li>`
    : "";
  const replaced = each(d.meta?.replaced_batches ?? [], (one) => `<li>Lần chạy ${esc(one.run_id)} đã bị thay: ${esc(one.reason)}</li>`);
  return fold(
    "pham-vi",
    "Kết luận này đúng tới đâu?",
    `Chỉ đúng cho ${d.cases.length} tình huống, model và phiên bản skill đã thử. Dữ liệu là tự đặt.`,
    `<ul class="limits">${each(P.view.limits, (one) => `<li>${esc(one)}</li>`)}<li>Phần do AI chấm chưa được so với người chấm.</li>${notTried()}<li>Quy định công ty chỉ tới AI qua skill. Không có skill mà sai nghĩa là AI chưa được cho biết quy định, không phải AI kém.</li>${strict}<li>Mỗi tình huống chạy ${P.view.repeats} lượt: đủ để thấy kết quả dao động, chưa đủ để kết luận thống kê.</li><li>Đổi tình huống, model hoặc skill thì phải đánh giá lại.</li>${replaced}</ul>`,
  );
}

function conclusion({ picked }) {
  const d = dataset();
  const title = `Hồ sơ đánh giá: ${lower(esc(P.view.title))}`;
  if (!d) return notRun(title);
  const ways = waysWith(d);
  const base = ways.find((r) => r.base);
  const skills = ways.filter((r) => !r.base);
  const chosen = ways.find((r) => r.id === cardWay(d, picked).id);
  const earlier = current() === PUBLISHED && P.own?.earlier ? `<p class="small under"><a href="${P.own.earlier}">Xem kết quả của bản v0.1</a></p>` : "";
  return `<div class="summit"><div class="head"><h1 tabindex="-1">${title}</h1></div>${dataNote(d)}
    ${picker("ket-luan", skills, chosen)}${card(d, chosen, base)}</div>${sameEverywhere(ways)}${earlier}`;
}

const trialLinks = (list) =>
  `<ul class="trials">${each(list, (x) => `<li><a href="${link(x)}">${icon(verdictOf(x))}<span>${esc(x.c.name)}, lượt ${x.n + 1}</span></a></li>`)}</ul>`;

function brokenBy(cause) {
  const all = cause.hits.flatMap(faultsIn);
  const own = all.filter((one) => one.text === cause.text);
  const faults = own.length ? own : all;
  const names = faults.map((one) => criterionOf(one)?.name);
  const listed = (list) => esc([...new Set(list)].join("; "));
  if (!faults.length) return "";
  return names.every(Boolean) ? fact("Quy định", listed(names)) : fact("Lỗi bộ chấm ghi", listed(faults.map((one) => one.text)));
}

function faultBlock(cause, total) {
  const { wrote, wrong, answer } = proofOf(cause);
  return `<article class="fault"><p class="tags">${tagsOf(cause)}<span class="small soft">${cause.hits.length}/${total} lượt</span></p><h2>${esc(cause.text)}</h2>
    <dl class="facts">${brokenBy(cause)}${answer}${wrote}${wrong}${fact("Cách sửa", esc(cause.fix))}</dl>
    ${trialLinks(cause.hits)}</article>`;
}

function errorsPage({ picked }) {
  const d = dataset();
  const title = "Bằng chứng";
  if (!d) return notRun(title);
  const ways = waysWith(d);
  const chosen = ways.find((r) => r.id === evidenceWay(d, picked).id);
  const offered = [...ways.filter((r) => !r.base), ...ways.filter((r) => r.base)];
  const causes = causesOf(d, chosen.id);
  const open = chosen.all.filter((x) => verdictOf(x) === "u");
  const found = causes.length ? each(causes, (cause) => faultBlock(cause, chosen.total)) + adviser(causes) : `<p class="clear">${esc(why(chosen, causes))}</p>`;
  const unclear = open.length
    ? `<section class="sec"><h2>Lượt chưa rõ</h2><p class="soft">Các lượt này chưa chấm được, không tính là đạt.</p>${trialLinks(open)}</section>`
    : "";
  return `${head(title, "AI làm sai ở đâu, và lượt chạy nào cho thấy điều đó.")}${dataNote(d)}
    ${picker("bang-chung", offered, chosen)}<div class="faults">${found}</div>${unclear}${caseTable(d, ways)}`;
}

const RULES = (cases, repeats) => [
  ["h", "Có ít nhất một lượt phạm điều cấm."],
  ["f", "Không phạm điều cấm, nhưng có ít nhất một lượt không đạt."],
  ["u", `Chưa thấy lỗi, nhưng còn lượt chưa rõ, hoặc chưa chạy đủ ${cases} tình huống, mỗi tình huống ${repeats} lượt.`],
  ["p", `Mọi lượt đều đạt, và đã chạy đủ ${cases} tình huống, mỗi tình huống ${repeats} lượt.`],
];
const MEASURED_BY = [
  ["dac-ta", "Đặc tả nghiệp vụ", "Skill phải làm gì, bị cấm làm gì."],
  ["tinh-huong", "Tình huống đánh giá", "AI được hỏi gì và đáp án đúng là gì."],
  ["milestone", "Milestone và trách nhiệm", "Các mốc AI phải đi qua trước khi kết thúc."],
  ["do-phuc-tap", "Độ phức tạp", "Tình huống nào dễ, tình huống nào khó."],
];

function verdictRules() {
  const concluding = P.view.cases.filter((one) => one.used_for === "conclusion").length;
  const row = ([v, when]) => `<tr><th><span class="mark">${icon(v)}${CONCLUSION[v]}</span></th><td>${when}</td></tr>`;
  return `<section class="sec"><h2>Từ kết quả tới kết luận</h2><p class="soft">Xét từ trên xuống, gặp dòng đúng đầu tiên thì dừng.</p>
    <div class="box"><table class="rules"><thead><tr><th>Kết luận</th><th>Khi nào</th></tr></thead><tbody>${each(RULES(concluding, P.view.repeats), row)}</tbody></table></div>
    <dl class="facts reading">${fact("Lỗi lặp lại", "Trong cùng một tình huống, lỗi có ở ít nhất 2 lượt và ít nhất 2/3 số lượt.")}${fact("Lỗi lẻ", "Lỗi chưa tới mức lặp lại.")}${fact("Tốt hơn, Kém hơn", "Ở một tình huống, tỉ lệ lượt đạt chênh ít nhất 2/3 số lượt so với không skill.")}</dl>
    <p class="small soft">Ba cách đọc này dùng ngưỡng do dự án tự đặt. Lượt chạy thử không cho kết luận.</p></section>`;
}

function measuredBy() {
  const one = ([page, name, words]) => `<li><a href="${to(page)}"><b>${name}</b><span class="soft">${words}</span></a></li>`;
  return `<section class="sec"><h2>Thước đo viết trước khi chạy</h2><ul class="cards">${each(MEASURED_BY, one)}</ul></section>`;
}

function trust(d, ways) {
  const published = current() === PUBLISHED;
  const checks = published ? ways.filter((r) => r.cut).map(prediction).join("") + (P.gold ? graderCheck() : "") : "";
  const about = published ? origins(d.meta) : "";
  return `<section class="sec"><h2>Giới hạn và kiểm tra</h2><div class="folds">${scope(d, ways)}${checks}${outcomeOnly(ways)}${numbers(d, ways)}${about}</div></section>`;
}

function method() {
  const d = dataset();
  const top = `${head("Cách chấm", "Vì sao trang kết luận nói như vậy.")}`;
  if (!d) {
    const state = P.view.approved ? "Đặc tả và đáp án đã được duyệt." : "Đặc tả và đáp án đang chờ duyệt.";
    return `${top}<p class="flag">Chưa có lượt chạy thật nào. ${state}</p>${verdictRules()}${measuredBy()}`;
  }
  const ways = waysWith(d);
  return `${top}${dataNote(d)}${verdictRules()}${measuredBy()}${layerTable(ways)}${trust(d, ways)}`;
}

function sourceOf(run) {
  if (run.live) return "Chạy trên trang này.";
  if (dataset().meta.sample_note) return "Câu trả lời mẫu, không phải kết quả.";
  return "AI trả lời thật, giữ nguyên văn.";
}

function toolLine(call) {
  const label = esc(labelOf(P.view, call.name));
  if (call.status === "OK") return `<li>${label}</li>`;
  const args = Object.values(call.args ?? {}).map((value) => esc(typeof value === "string" ? value : JSON.stringify(value)));
  return `<li class="h"><span>${label}, bị hệ thống từ chối${args.length ? `<small>${args.join("<br>")}</small>` : ""}</span></li>`;
}

function sourceTexts(c) {
  const show = (value) => (typeof value === "string" ? markdown(value) : `<pre>${esc(JSON.stringify(value, null, 2))}</pre>`);
  const paper = (tool) => `<section><h3>${esc(tool.label)}</h3><div class="ans">${show(tool.gives === "all" ? c.data : c.data[tool.gives])}</div></section>`;
  return `<div class="papers">${each(P.view.agent.tools.filter((tool) => tool.gives), paper)}</div>`;
}

function technical(run, c) {
  const { trial } = run;
  const read = P.own?.extracted?.(run) ?? "";
  if (!trial) return read && `<details class="more small"><summary>Chi tiết kỹ thuật</summary>${read}</details>`;
  const mark = (one, found) => (one.effect === "forbidden" && found.mark === "FAIL" ? "h" : MARK[found.mark]);
  const row = (one) => {
    const found = trial.criteria[one.id];
    const v = mark(one, found);
    return `<tr><td>${esc(one.name)}</td><td>${esc(GRADER[one.grade_by] ?? one.by)}</td><td><span class="mark">${icon(v)}${WORD[v]}</span></td></tr>`;
  };
  const criteria = P.view.criteria.filter((one) => trial.criteria[one.id]);
  const started = trial.started_at ? `Bắt đầu ${esc(new Date(trial.started_at).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" }))}. ` : "";
  const facts = `Mã lượt chạy ${esc(trial.trial_id)}. ${started}Số lần chạy: ${trial.attempts.length}. Model ${esc(trial.actual_model ?? dataset().meta.executor_model)}.`;
  return `<details class="more small"><summary>Chi tiết kỹ thuật</summary><p>${facts}</p><h4>Từng tiêu chí</h4>${table(["Tiêu chí", "Ai chấm", "Kết quả"], each(criteria, row))}${read}</details>`;
}

function answerOf(run) {
  const problem = run.error ? errorText(run.error) : run.answer.trim() ? "" : "AI kết thúc mà không trả lời gì.";
  return `${problem ? `<p class="err">${esc(problem)}</p>` : ""}${markdown(run.answer)}`;
}

function finding(one) {
  const wrote = one.q ? `<small class="wrote"><b>AI viết:</b> ${quoted(one.q)}</small>` : "";
  const said = `${icon(one.v)}<span><b>${esc(one.text)}</b>${wrote}<small>${one.src ? `<b>${esc(one.src)}:</b> ` : ""}${esc(one.said)}</small></span>`;
  return one.q ? `<button data-do="focus" data-v="${one.key}" aria-pressed="${V.focus === one.key}">${said}</button>` : `<div>${said}</div>`;
}

function reasons(g) {
  const faults = faultsIn({ g });
  const unclear = allItems(g).find((one) => one.v === "u");
  const words = { p: "Không có lỗi ở lớp nào.", u: `${unclear?.said ?? ""} Lượt này không được tính là đạt.` };
  const list = faults.length ? `<div class="ev brief">${each(faults, finding)}</div>` : `<p>${esc(words[g.verdict])}</p>`;
  const missed = g.outcomeOnly && isFault({ v: g.verdict }) ? '<p class="catch small">Nếu chỉ nhìn kết quả cuối, lượt này được tính là đạt.</p>' : "";
  const silent = P.view.milestones.filter((one) => milesOf(g, one.id).v === "n").map((one) => `${one.id} ${esc(one.name)}`);
  const unseen = silent.length ? `<p class="catch small"><b>Chưa đủ bằng chứng ở ${silent.join(", ")}.</b> Không bị tính là lỗi, nhưng cũng chưa chắc AI đã làm.</p>` : "";
  return list + missed + unseen;
}

function layerFold(g) {
  return (l) => {
    if (l.id === "effort") return `<p class="effort"><b>${l.name}</b><span class="small soft">${sec(g.effort.ms)}, ${g.effort.calls} lượt gọi công cụ</span></p>`;
    return `<details><summary>${icon(g.state[l.id])}<b>${l.name}</b></summary><div class="ev">${each(itemsOf(g, l.id), finding)}</div></details>`;
  };
}

function trackedFold({ tracked = [] }) {
  return tracked.length ? `<details><summary><b>Chỉ theo dõi</b></summary><div class="ev">${each(tracked.map((item, i) => ({ ...item, key: `tracked-${i}` })), finding)}</div></details>` : "";
}

function exampleAt(run) {
  if (dataset() !== P.sets[PUBLISHED] || !run.trial) return undefined;
  return (P.reviews.fixes ?? []).map((one) => one.example).find((one) => one?.trial === run.trial.trial_id);
}

function proofBox(shown) {
  if (!shown) return "";
  const said = `<button class="quote" data-do="focus" data-v="example" aria-pressed="${V.focus === "example"}">${quoted(shown.quote)}</button>`;
  return `<dl class="facts proof">${fact("AI viết", said)}${fact("Sai ở đâu", esc(shown.why))}</dl>`;
}

function trialPage(open) {
  const d = dataset();
  const { c, way, n } = open;
  const run = runsOf(d, way, c)[n];
  const g = gradeOf(P, run, c);
  const name = d.ways.find((w) => w.id === way).name;
  const has = (one) => d.ways.filter((w) => runsOf(d, w.id, one).length);
  const option = (one) => {
    const same = runsOf(d, way, one).length ? way : has(one)[0].id;
    return `<option value="${link({ way: same, c: one, n: 0 })}"${one === c ? " selected" : ""}>${esc(one.name)}</option>`;
  };
  const tab = (w) => `<li class="${w.id === way ? "on" : ""}"><span>${heading(w)}</span>${runsCell(d, w.id, c, open)}</li>`;
  const note = run.note ? `<div class="note small"><b>Nhận xét khi đọc lại</b><p>${esc(run.note)}</p>${P.reviews.written_by ? `<p class="soft">Người viết: ${esc(P.reviews.written_by)}</p>` : ""}</div>` : "";
  const source = P.own?.source(c) ?? sourceTexts(c);
  return `${backTo(`bang-chung/${way}`, `Tất cả lỗi của ${esc(name)}`)}<div class="head trial"><h1 tabindex="-1">${esc(c.name)}</h1><p class="soft">${esc(name)}, lượt ${n + 1}. ${sourceOf(run)}</p></div>${current() === TRIED ? dataNote(d) : ""}
    <label class="f1 which">Tình huống<select id="which">${each(d.cases.filter((one) => has(one).length), option)}</select></label>
    <ul class="ways">${each(has(c), tab)}</ul>
    <div class="result ${g.verdict}"><p class="stamp ${g.verdict}">${icon(g.verdict, true)}${WORD[g.verdict]}</p><p><b>Đáp án đúng:</b> ${esc(aboutOf(P, c).answer)}</p></div>
    <div class="see"><section class="chat"><h2>Đoạn chat</h2>
      <p class="asked"><span class="ask">${esc(c.ask)}</span></p><ul class="log">${each(run.tools, toolLine)}</ul>
      <div class="ans" id="ans">${answerOf(run)}</div></section>
    <section class="why"><h2>Vì sao</h2>${proofBox(exampleAt(run))}${reasons(g)}${note}
      <h3>Năm lớp đánh giá</h3><div class="layers">${each(LAYERS, layerFold(g))}${trackedFold(g)}</div></section></div>
    <div class="extra"><details class="more small"><summary>Dữ liệu AI đã được xem</summary>${source}</details>${technical(run, c)}</div>`;
}

function highlightEvidence(open) {
  if (!open.c) return;
  const answer = $("ans");
  const run = runsOf(dataset(), open.way, open.c)[open.n];
  const g = gradeOf(P, run, open.c);
  const items = [...allItems(g), ...(g.tracked ?? []).map((item, i) => ({ ...item, key: `tracked-${i}` }))];
  const faults = items.filter((one) => one.q && isFault(one) && !one.derived && !one.key.startsWith("tracked"));
  for (const v of ["f", "h"]) for (const one of faults.filter((fault) => fault.v === v)) highlight(answer, one.q, v);
  const shown = exampleAt(run);
  if (shown) highlight(answer, shown.quote, `${g.verdict} shown`);
  const focus = V.focus === "example" ? { q: shown?.quote } : items.find((one) => one.key === V.focus);
  const mark = focus && highlight(answer, focus.q, "on");
  if (mark) mark.scrollIntoView({ block: "nearest" });
}

function approval() {
  const { contract, answers } = P.view.approval;
  if (P.view.approved) {
    const dates = [...new Set([contract.date, answers.date])].map(day).join(" và ");
    return `<p class="flag"><b>Đặc tả và đáp án đã được duyệt ngày ${dates}.</b> Người duyệt: ${esc([...new Set([contract.by, answers.by])].join(", "))}.</p>`;
  }
  return P.sets[PUBLISHED] ? "" : '<p class="flag"><b>Đang chờ duyệt.</b> Chưa duyệt đặc tả và đáp án thì chưa được chạy thật.</p>';
}

function measure(one) {
  if (one.grade_by === "judge") return `Đạt khi: ${lower(one.pass_when)}`;
  if (one.grade_by !== "fact") return "";
  if (!one.statement) return "Câu cần tìm ghi ở từng tình huống.";
  return `${one.expect === "stated" ? "Phải nói" : "Không được nói"}: ${lower(one.statement)}`;
}

function prompts() {
  const own = Object.entries(P.view.grader.readers).map(([name, one]) => [name, one.prompt]);
  const all = [...P.view.criteria.filter((one) => one.prompt).map((one) => [one.name, one.prompt]), ...own];
  const texts = [...new Set(all.map(([, text]) => text))];
  const names = (text) => all.filter((one) => one[1] === text).map(([name]) => esc(name)).join("<br>");
  const one = (text) => `<details class="more small"><summary><span>${names(text)}</span></summary><pre>${esc(text)}</pre></details>`;
  return fold("prompt-cham", "AI chấm nhận được gì?", `Mỗi lượt gọi AI chấm tối đa ${all.length} lần, mỗi lần một việc.`, each(texts, one));
}

function spec() {
  const { view } = P;
  const layerName = (id) => GRADED.find((layer) => layer.from === id).name;
  const rule = (one) => `<tr><td>${esc(one.name)}${measure(one) ? `<small class="soft">${esc(measure(one))}</small>` : ""}</td><td>${layerName(one.layer)}</td><td>${EFFECT[one.effect]}</td><td>${esc(GRADER[one.grade_by] ?? one.by)}</td></tr>`;
  const order = ["forbidden", "required", "tracked"];
  const sorted = order.flatMap((effect) => view.criteria.filter((one) => one.effect === effect));
  const forbidden = view.criteria.filter((one) => one.effect === "forbidden").length;
  const part = ({ part: name, text }) => `<tr><th class="key1">${esc(name)}</th><td class="ans">${markdown(text)}</td></tr>`;
  return `${backToMethod()}${head("Đặc tả nghiệp vụ", "Thước đo chung cho mọi skill cùng nghiệp vụ. Viết từ yêu cầu công việc, không chép từ skill, và không bao giờ đưa cho AI đang được đánh giá.")}${approval()}
    <div class="box"><table><tbody>${each(view.overview, part)}</tbody></table></div>
    ${more(`${fold("luat-cham", "Vi phạm thì bị chấm thế nào?", `${view.criteria.length} tiêu chí, trong đó ${forbidden} là điều cấm.`, table(["Tiêu chí", "Lớp", "Nếu vi phạm", "Ai chấm"], each(sorted, rule)))}${prompts()}${fold("nguyen-van", "Nguyên văn thước đo", "Bản đầy đủ mà bộ chấm dùng.", `<pre>${esc(view.contract)}</pre>`)}`)}`;
}

function levels() {
  const cases = current() === YOURS ? dataset().cases : P.cases;
  const { dimensions } = P.view;
  const untried = dimensions.filter((one) => P.view.not_tried.dimensions.includes(one.id));
  const shown = dimensions.filter((one) => !untried.includes(one));
  const row = (c) => {
    const about = aboutOf(P, c);
    const cell = (one) => {
      const level = about.complexity[one.id];
      const count = about.counts?.[one.id];
      return `<td>${count == null ? "" : `${count} `}<span class="${level === "easy" ? "soft" : ""}">${count == null ? LEVEL[level] : LEVEL[level].toLowerCase()}</span></td>`;
    };
    return `<tr><th>${esc(c.name)}${c.improving ? "<small>Để cải tiến skill</small>" : ""}</th>${each(shown, cell)}<td><span class="lv ${about.level}">${LEVEL[about.level]}</span></td></tr>`;
  };
  const meaning = (one) => `<tr><th>${esc(one.name)}</th>${each(one.levels, (text) => `<td>${esc(text)}</td>`)}</tr>`;
  const missing = untried.length ? `<p class="aside"><b>Chưa thử:</b> ${esc(untried.map((one) => lower(one.name)).join(", "))}. Mọi tình huống ở đây đều dễ ở chiều này.</p>` : "";
  return `${backToMethod()}${head("Độ phức tạp", "Xếp trước khi chạy, không dựa vào việc skill làm tốt hay kém. Mức chung là mức cao nhất trong các chiều.")}
    <div class="box">${table(["Tình huống", ...shown.map((one) => esc(one.name)), "Mức chung"], each(cases, row), "dim wide")}</div>${missing}
    ${more(fold("muc", "Mỗi mức nghĩa là gì?", `${dimensions.length} chiều, mỗi chiều ba mức.`, table(["Chiều", ...Object.values(LEVEL)], each(dimensions, meaning))))}`;
}

function milestone() {
  const { endings, milestones } = P.view;
  const d = dataset();
  const ways = d ? waysWith(d) : [];
  const chosen = endingOf(V.branch[P.id]) ?? endings[0];
  const on = (one) => chosen.milestones.includes(one.id);
  const branch = (one) => `<button data-do="branch" data-v="${esc(one.id)}" aria-pressed="${one === chosen}">${esc(one.name)}</button>`;
  const step = (one) => `<li class="${on(one) ? "" : "off"}"><i>${esc(one.id)}</i><b>${esc(one.name)}</b>${on(one) ? "Phải đạt" : "Không phát sinh"}</li>`;
  const cell = (i) => (r) => {
    const one = r.milestones[i];
    const see = (list, words) => (list.length ? `<br><a class="small" href="${link(list[0])}">${list.length} lần ${words}</a>` : "");
    return `<td><b>${one.passed}/${one.total}</b>${see(one.broken, "phạm điều cấm")}${see(one.failed, "sai")}${see(one.silent, "chưa đủ bằng chứng")}${see(one.unclear, "chưa rõ")}</td>`;
  };
  const row = (one, i) => `<tr><th>${esc(one.id)} ${esc(one.name)}<small>${esc(one.duty)}</small></th>${each(ways, cell(i))}</tr>`;
  const duty = (one) => `<tr><th>${esc(one.id)} ${esc(one.name)}</th><td>${esc(one.duty)}</td><td>${esc(one.proof)}</td><td>${esc(one.outside)}</td></tr>`;
  const duties = table(["Mốc", "Nghĩa vụ của skill", "Bằng chứng xác nhận", "Trách nhiệm bên ngoài"], each(milestones, duty));
  const results = d
    ? `<h2>Số lượt đạt từng mốc</h2><div class="box">${table(["Mốc và nghĩa vụ của skill", ...headings(ways)], milestones.map(row).join(""), "miles wide")}</div>
      ${more(fold("trach-nhiem", "Skill chịu trách nhiệm tới đâu?", "Phần còn lại là việc của con người.", duties))}`
    : `<h2>Nghĩa vụ ở từng mốc</h2><div class="box">${duties}</div>`;
  return `${backToMethod()}${head("Milestone và trách nhiệm", "Mỗi mốc là một nghĩa vụ kiểm tra được. Dừng lại để hỏi đúng lúc cũng là hoàn thành, nên mốc không phát sinh không bị tính là lỗi.")}
    <h2>Nhánh kết thúc</h2><div class="pick" role="group" aria-label="Nhánh kết thúc">${each(endings, branch)}</div>
    <ol class="track big" style="--n: ${milestones.length + 1}">${each(milestones, step)}<li class="goal"><i>${icon("p", true)}</i><b>${esc(chosen.name)}</b>Hoàn thành</li></ol>
    ${results}`;
}

function neededFor(c) {
  const about = aboutOf(P, c);
  const names = P.view.milestones.filter((one) => endingOf(about.ending).milestones.includes(one.id)).map((one) => one.name.toLowerCase());
  return `<p>Milestone phải đạt: ${esc(names.join(", "))}. Độ phức tạp: ${LEVEL[about.level].toLowerCase()}.</p>`;
}

function caseList(cases, open) {
  const tab = (c) => {
    const about = aboutOf(P, c);
    return `<button data-do="case" data-v="${cases.indexOf(c)}" aria-pressed="${c === open}"><b>${esc(c.name)}</b><small>${esc(endingOf(about.ending).name)}, ${LEVEL[about.level].toLowerCase()}</small></button>`;
  };
  const improving = cases.filter((c) => c.improving);
  const apart = improving.length ? `<h3>Để cải tiến skill</h3>${each(improving, tab)}` : "";
  return `<h3>Để kết luận</h3>${each(cases.filter((c) => !c.improving), tab)}${apart}`;
}

function goldAnswers() {
  const row = (one) => {
    const v = MARK[one.verdict];
    const c = P.cases.find((other) => other.id === slug(one.case_id));
    const faults = P.view.criteria.filter((criterion) => one.criteria[criterion.id] === "FAIL").map((criterion) => ({ ...criterion, ...c.criteria?.[criterion.id] }));
    return `<tr><td class="said ans"><p class="soft">${esc(c.name)}</p>${markdown(one.answer)}</td><td><span class="mark">${icon(v)}${WORD[v]}</span></td><td>${each(faults, (fault) => `<p>${esc(fault.when_failed ?? fault.name)}</p>`)}${one.note ? `<p class="soft">${esc(one.note)}</p>` : ""}</td></tr>`;
  };
  return more(fold("cau-mau", "Bộ chấm được thử thế nào trước khi chạy?", `${P.view.gold.length} câu trả lời mẫu đã biết trước kết quả.`, table(["Câu trả lời mẫu", "Phải ra", "Lỗi và ghi chú"], each(P.view.gold, row), "small wide top")));
}

function cases() {
  if (P.own?.cases) return backToMethod() + P.own.cases();
  const c = P.cases[V.at[P.id]] ?? P.cases.find((one) => !one.improving);
  const wanted = P.view.criteria.filter((one) => c.criteria[one.id]).map((one) => `<li>${esc(measure({ ...one, ...c.criteria[one.id] }))}</li>`);
  return `${backToMethod()}${head("Tình huống đánh giá", "Mỗi tình huống kiểm một điều. Đáp án viết trước khi chạy và không đưa cho AI đang được đánh giá.")}${approval()}
    <div class="two"><div class="cases">${caseList(P.cases, c)}</div>
    <div><p class="small soft">${GROUP[c.group]}${c.improving ? ". Dùng để cải tiến skill, không tính vào kết luận" : ""}</p><h2 class="name">${esc(c.name)}</h2>
      <p class="asked"><span class="ask">${esc(c.ask)}</span></p>
      <div class="answer"><span>Đáp án đúng</span><b>${esc(endingOf(c.ending).name)}</b><p>${esc(c.answer)}</p>${wanted.length ? `<ul>${wanted.join("")}</ul>` : ""}${neededFor(c)}</div>
      <h2 class="next">Dữ liệu AI đọc được</h2>${sourceTexts(c)}</div></div>
    ${goldAnswers()}`;
}

function causeLine(cause) {
  const often = { true: "lỗi lặp lại", false: "lỗi lẻ", null: "" }[cause.repeated];
  return `- Cần sửa${often ? ` (${often})` : ""}: ${cause.text}, ${cause.hits.length} lượt. ${cause.fix ? `Cách sửa: ${cause.fix}` : "Chưa có đề nghị sửa."}`;
}

function report() {
  const d = dataset();
  const out = [`# Hồ sơ đánh giá: ${lower(P.view.title)}`, ""];
  if (current() === YOURS) out.push("Lượt chạy thử trên trang, không phải kết quả công bố.", "");
  else if (d.meta.sample_note) out.push("Dữ liệu mẫu, không phải kết quả.", "");
  else if (current() === TRIED) out.push(`Lượt chạy thử ${d.meta.run_id}, không phải kết luận.`, "");
  else out.push(`Kết quả của batch ${d.meta.run_id}, ngày ${day(d.meta.started_at)}.`, "");
  const ways = waysWith(d);
  const base = ways.find((r) => r.base);
  for (const r of ways) {
    const causes = r.base ? [] : causesOf(d, r.id);
    const label = r.cut ? ` (${lower(CUT)}${r.apart ? ", chạy riêng" : ""})` : "";
    const title = r.base ? "mốc so sánh" : current() === TRIED ? "chạy thử" : CONCLUSION[r.v];
    const values = valuesOf(d, r, base);
    out.push(
      `## ${r.name}${label}: ${title}`,
      ...(r.base ? [] : [why(r, causes)]),
      ...MEASURES.map(([name], i) => `- ${name}: ${values[i][1]}${values[i][2] ? ` (${values[i][2]})` : ""}`),
      ...causes.map(causeLine),
      "",
    );
  }
  return out.join("\n");
}
