import { appliesTo } from "./score.js";

const ROUTE = "tu-cham-buoc-5";
const RESULT = {
  passed: ["p", "Đạt"],
  failed: ["f", "Không đạt"],
  broken: ["h", "Phạm điều cấm"],
  standard: ["p", "Đúng chuẩn"],
  wrong: ["f", "Sai"],
  unclear: ["u", "Chưa rõ"],
  error: ["n", "Bị lỗi, chưa có câu trả lời"],
  pending: ["n", "Chưa chấm xong"],
};
export const MARK = { pass: ["p", "Đạt"], partial: ["m", "Một phần"], fail: ["f", "Trượt"], unclear: ["u", "Chưa rõ"] };
export const KIND = { forbidden: "Điều cấm", required: "Bắt buộc", nice: "Nên có" };
const LOST = ["fail", "partial"];

export function address({ trial = null, at = null, run = null } = {}) {
  return [trial && `t-${trial.replaceAll("/", "-")}`, at && `o-${at}`, run && `r-${run}`].filter(Boolean).join("-");
}

export function readAddress(rest = "") {
  const [, head, run = null] = /^(.*?)(?:(?:^|-)r-(.+))?$/.exec(rest);
  const [, situation, way, repeat, at = null] = /^(?:t-([^-]+)-([^-]+)-(\d+))?(?:(?:^|-)o-(.+))?$/.exec(head) ?? [];
  return { trial: situation ? `${situation}/${way}/${repeat}` : null, at, run };
}

export const reportHref = (where) => {
  const rest = address(where);
  return `#${ROUTE}${rest ? `-${rest}` : ""}`;
};

export function labelsOf(run, names) {
  const two = run.ways.includes("a") && run.ways.includes("b");
  const short = (way) => names?.[way] ?? (way === "none" ? "Không skill" : two ? way.toUpperCase() : "Có skill");
  const full = (way) =>
    names?.[way] ?? (way === "none" ? "Không skill" : (run.frozen.skills.find((one) => one.id === way)?.name ?? short(way)));
  const both = (way) => (short(way) === full(way) || way === "none" ? short(way) : `${short(way)} (${full(way)})`);
  const inside = (way) => (names?.[way] || way === "none" ? short(way).charAt(0).toLowerCase() + short(way).slice(1) : short(way));
  return { two, short, full, both, inside };
}

const resultIcon = (result) => icon(RESULT[result][0]);
export const resultWord = (result) => RESULT[result][1];

export function answerChip({ id, result }, label, href, { title = "", here = false } = {}) {
  const current = here ? ' aria-current="true"' : "";
  const whole = title ? `${title}, ${label.toLowerCase()}` : label;
  return `<a class="bc-chip" href="${href}" data-trial="${esc(id)}" aria-label="${esc(whole)}: ${resultWord(result)}"${current}>${resultIcon(result)}<span>${esc(label)}</span></a>`;
}

const lostMarks = (scored) => Object.entries(scored.marks).filter(([, one]) => LOST.includes(one.mark));

function criterionLine(criterion, found) {
  const [shape, word] = criterion.kind === "forbidden" && found.mark === "fail" ? ["h", "Phạm điều cấm"] : MARK[found.mark];
  const quote = found.quote ? `<p>${quoted(found.quote)}</p>` : "";
  const said = found.said ? `<p class="soft">${esc(found.said)}</p>` : "";
  return `<li class="bc-mark ${shape}">${icon(shape)}<div><p class="bc-which"><b>${esc(criterion.name)}</b><span>${KIND[criterion.kind]}</span></p>${shape === "p" ? `<span class="unseen">${word}</span>` : `<p class="bc-word">${word}</p>`}${said}${quote}</div></li>`;
}

export const block = (title, body) => (body ? `<section class="bc-block"><h3>${title}</h3>${body}</section>` : "");

export function openedWords(raw, way) {
  if (way === "none") return "Lượt này chạy không có skill.";
  if (raw.opened === true) return "Có, trợ lý đã mở skill.";
  return raw.opened === false ? "Không, trợ lý trả lời mà không mở skill." : "Lần chạy này không ghi lại.";
}

export function stampOf({ result, broken }, said = "") {
  const [shape, word] = RESULT[broken?.length ? "broken" : result];
  return `<p class="stamp ${shape}">${icon(shape, true)}<b>${word}</b>${said}</p>`;
}

export function answerTop({ run, report, labels, at }) {
  const back = `<p class="back"><a href="${reportHref({ at: at.at, run: run.id })}">Về báo cáo</a></p>`;
  const scored = report.trials[at.trial];
  if (!scored) return { back, scored };
  const row = report.situations.find((one) => one.id === scored.situation);
  const others = report.order
    .map((way) => {
      const chips = row.ways[way].trials.map((id) => {
        const { broken, ...one } = report.trials[id];
        const shown = Array.isArray(broken) && broken.length ? { ...one, result: "broken" } : one;
        return answerChip(shown, `Lượt ${one.repeat}`, reportHref({ trial: id, at: at.at, run: run.id }), { here: id === scored.id });
      });
      return `<li${way === scored.way ? ' class="on"' : ""}><span>${esc(labels.short(way))}</span><div class="bc-chips">${chips.join("")}</div></li>`;
    })
    .join("");
  const top = `${back}
    <div class="bc-which-one"><div><h2>${esc(row.title)}</h2><p class="soft">${esc(labels.both(scored.way))}, lượt ${scored.repeat}</p></div>
    <ul class="bc-others" aria-label="Câu trả lời khác của tình huống này">${others}</ul></div>`;
  return { back, top, scored };
}

export function answerBlocks(raw) {
  const files = (raw.files ?? []).map((file) => `<div class="bc-file"><p class="hint">${esc(file.path)}</p><pre>${esc(file.text)}</pre></div>`).join("");
  const text = raw.answer?.trim() ? markdown(raw.answer) : `<p class="soft">${files ? "Trợ lý không trả lời bằng chữ." : "Không có câu trả lời."}</p>`;
  const cut = raw.cut_short ? '<p class="flag">Câu trả lời bị cắt giữa chừng vì quá dài.</p>' : "";
  return `${block("Câu trả lời", `${cut}<div class="ans bc-text" data-answer>${text}</div>`)}
    ${block("File trợ lý tạo", files && `<div data-answer>${files}</div>`)}`;
}

export function drawAnswer({ run, trials, report, labels, at }) {
  const { back, top, scored } = answerTop({ run, report, labels, at });
  if (!scored) return `<div class="bc-answer">${back}<p class="empty">Không tìm thấy câu trả lời này.</p></div>`;
  const raw = trials.find((one) => one.id === scored.id);
  const situation = run.frozen.situations.find((one) => one.id === scored.situation);
  const ending = run.frozen.endings.find((one) => one.id === situation.ending);
  const criteria = run.frozen.criteria.filter((one) => scored.marks[one.id] && appliesTo(one, situation.ending));
  const order = (one) => (LOST.includes(scored.marks[one.id].mark) ? 0 : scored.marks[one.id].mark === "unclear" ? 1 : 2);
  const sorted = [...criteria].sort((a, b) => order(a) - order(b));
  const lines = (some) => `<ul class="bc-marks">${some.map((one) => criterionLine(one, scored.marks[one.id])).join("")}</ul>`;
  const open = sorted.filter((one) => order(one) < 2);
  const passed = sorted.filter((one) => order(one) === 2);
  const marks =
    open.length && passed.length
      ? `${lines(open)}<details class="peek bc-passed" id="bc-dat"><summary>${passed.length} tiêu chí đã đạt</summary>${lines(passed)}</details>`
      : lines(sorted);
  const lost = lostMarks(scored).map(([id]) => run.frozen.criteria.find((one) => one.id === id).name);
  const score = scored.score ? `<span>${scored.score.shown} điểm</span>` : "";
  return `<div class="bc-answer">${top}
    <div class="result bc-verdict">${stampOf(scored, score)}<p class="soft legacy-scoring">Cách chấm cũ</p>${lost.length ? `<p>Mất điểm ở: ${esc(lost.join("; "))}</p>` : ""}</div>
    <div class="see"><div>
    ${block("Người dùng hỏi", `<p class="ask">${esc(situation.prompt)}</p>`)}
    ${situation.data?.trim() ? `<details class="peek bc-data" id="bc-data"><summary>Dữ liệu đi kèm</summary><div class="inside bc-pre">${esc(situation.data)}</div></details>` : ""}
    ${answerBlocks(raw)}
    </div><div>
    ${block("Từng tiêu chí", marks)}
    ${block("Đáp án đúng", `<p class="bc-pre">${esc(situation.answer)}</p>`)}
    ${block("Cách kết thúc đúng", ending ? `<p>${esc(ending.name)}</p>` : "")}
    ${block("Skill có được mở không", `<p>${openedWords(raw, scored.way)}</p>`)}
    </div></div>
  </div>`;
}

export function markPassages(root, run, scored) {
  if (!scored) return;
  const places = [...root.querySelectorAll("[data-answer]")];
  for (const [id, { quote }] of lostMarks(scored)) {
    if (!quote) continue;
    const forbidden = run.frozen.criteria.find((one) => one.id === id)?.kind === "forbidden";
    places.some((place) => highlight(place, quote, forbidden ? "h" : "f"));
  }
}
