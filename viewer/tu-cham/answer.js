import { appliesTo } from "./score.js";

const ROUTE = "tu-cham-buoc-6";
const RESULT = {
  passed: ["p", "Đạt"],
  failed: ["f", "Không đạt"],
  broken: ["h", "Phạm điều cấm"],
  unclear: ["u", "Chưa rõ"],
  error: ["n", "Bị lỗi, chưa có câu trả lời"],
  pending: ["n", "Chưa chấm xong"],
};
const MARK = { pass: ["p", "Đạt"], partial: ["m", "Một phần"], fail: ["f", "Không đạt"], unclear: ["u", "Chưa rõ"] };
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
  const both = (way) => (short(way) === full(way) || way === "none" ? short(way) : `${short(way)} · ${full(way)}`);
  const inside = (way) => (names?.[way] || way === "none" ? short(way).charAt(0).toLowerCase() + short(way).slice(1) : short(way));
  return { two, short, full, both, inside };
}

export const resultIcon = (result) => icon(RESULT[result][0]);
export const resultWord = (result) => RESULT[result][1];

export function answerChip({ id, result }, label, href, here) {
  const current = here ? ' aria-current="true"' : "";
  return `<a class="bc-chip" href="${href}" data-trial="${esc(id)}" aria-label="${esc(label)}: ${resultWord(result)}"${current}>${resultIcon(result)}<span>${esc(label)}</span></a>`;
}

const lostMarks = (scored) => Object.entries(scored.marks).filter(([, one]) => LOST.includes(one.mark));

function criterionLine(criterion, found) {
  const [shape, word] = criterion.kind === "forbidden" && found.mark === "fail" ? ["h", "Phạm điều cấm"] : MARK[found.mark];
  const quote = found.quote ? `<p class="small">Câu được chép: ${quoted(found.quote)}</p>` : "";
  const said = found.said ? `<p class="small soft">${esc(found.said)}</p>` : "";
  return `<li class="bc-mark ${shape}">${icon(shape)}<div><p><b>${esc(criterion.name)}</b></p><p class="small"><b class="bc-word">${word}</b> · ${KIND[criterion.kind]}</p>${said}${quote}</div></li>`;
}

const block = (title, body) => (body ? `<section class="bc-block"><h3>${title}</h3>${body}</section>` : "");

function openedWords(raw, way) {
  if (way === "none") return "Lượt này chạy không có skill.";
  if (raw.opened === true) return "Có, trợ lý đã mở skill.";
  return raw.opened === false ? "Không, trợ lý trả lời mà không mở skill." : "Lần chạy này không ghi lại.";
}

export function drawAnswer({ run, trials, report, labels, at }) {
  const back = `<p class="back"><a href="${reportHref({ at: at.at, run: run.id })}">Về báo cáo</a></p>`;
  const scored = report.trials[at.trial];
  if (!scored) return `<div class="bc-answer">${back}<p class="empty">Không tìm thấy câu trả lời này.</p></div>`;
  const raw = trials.find((one) => one.id === scored.id);
  const situation = run.frozen.situations.find((one) => one.id === scored.situation);
  const ending = run.frozen.endings.find((one) => one.id === situation.ending);
  const criteria = run.frozen.criteria.filter((one) => scored.marks[one.id] && appliesTo(one, situation.ending));
  const order = (one) => (LOST.includes(scored.marks[one.id].mark) ? 0 : scored.marks[one.id].mark === "unclear" ? 1 : 2);
  const sorted = [...criteria].sort((a, b) => order(a) - order(b));
  const row = report.situations.find((one) => one.id === scored.situation);
  const others = report.order
    .map((way) => {
      const chips = row.ways[way].trials.map((id) =>
        answerChip(report.trials[id], `Lượt ${report.trials[id].repeat}`, reportHref({ trial: id, at: at.at, run: run.id }), id === scored.id),
      );
      return `<li><span class="small">${esc(labels.short(way))}</span><span class="bc-chips">${chips.join("")}</span></li>`;
    })
    .join("");
  const lost = lostMarks(scored).map(([id]) => run.frozen.criteria.find((one) => one.id === id).name);
  const score = scored.score ? ` · ${scored.score.shown} điểm` : "";
  const files = (raw.files ?? []).map((file) => `<div class="bc-file"><p class="small soft">${esc(file.path)}</p><pre>${esc(file.text)}</pre></div>`).join("");
  const text = raw.answer?.trim() ? markdown(raw.answer) : `<p class="soft">${files ? "Trợ lý không trả lời bằng chữ." : "Không có câu trả lời."}</p>`;
  const cut = raw.cut_short ? '<p class="flag">Câu trả lời bị cắt giữa chừng vì quá dài.</p>' : "";
  return `<div class="bc-answer">${back}
    <h2>${esc(situation.title)}</h2>
    <p>${esc(labels.both(scored.way))} · lượt ${scored.repeat}</p>
    <p class="bc-verdict ${RESULT[scored.result][0]}">${resultIcon(scored.result)}<b>${resultWord(scored.result)}${score}</b>${lost.length ? `<span>Mất điểm ở: ${esc(lost.join("; "))}</span>` : ""}</p>
    <ul class="bc-others" aria-label="Câu trả lời khác của tình huống này">${others}</ul>
    ${block("Người dùng hỏi", `<p class="bc-pre">${esc(situation.prompt)}</p>`)}
    ${situation.data?.trim() ? `<details class="fold bc-data" id="bc-data"><summary><b>Dữ liệu đi kèm</b></summary><div class="inside bc-pre">${esc(situation.data)}</div></details>` : ""}
    ${block("AI trả lời", `${cut}<div class="bc-text" data-answer>${text}</div>`)}
    ${block("Tệp trợ lý tạo", files && `<div data-answer>${files}</div>`)}
    ${block("Từng tiêu chí", `<ul class="bc-marks">${sorted.map((one) => criterionLine(one, scored.marks[one.id])).join("")}</ul>`)}
    ${block("Đáp án đúng", `<p class="bc-pre">${esc(situation.answer)}</p>`)}
    ${block("Cách kết thúc đúng", ending ? `<p>${esc(ending.name)}</p>` : "")}
    ${block("Skill có được mở không", `<p>${openedWords(raw, scored.way)}</p>`)}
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
