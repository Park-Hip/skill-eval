import { MARK, answerBlocks, answerTop, block, openedWords, stampOf } from "./answer.js";
import { lostIn } from "./faults.js";
import { WEIGHTS } from "./score.js";
import { drawTrace } from "./trace.js";
import { lower } from "./words.js";

const QUESTIONS = {
  goal: "Ra đúng quyết định và lựa chọn",
  complete: "Đủ các ý phải có",
  factual: "Đúng thông tin và lý do",
  actionable: "Nói rõ việc tiếp theo và ai làm",
};

const EXCUSED = "Tổng sai đã trừ ở Goal Completion nên không trừ thêm ở đây.";

const points = (value) => value.toLocaleString("vi-VN", { maximumFractionDigits: 1 });

function markLine(name, found, side, forbidden = false) {
  const [shape, word] = forbidden && found.mark === "fail" ? ["h", "Phạm điều cấm"] : MARK[found.mark];
  const quote = found.mark !== "pass" && found.quote ? `<p>${quoted(found.quote)}</p>` : "";
  const said = found.mark !== "pass" && found.said ? `<p class="soft">${esc(found.said)}</p>` : "";
  const result = shape === "p" ? `<span class="unseen">${word}</span>` : `<p class="bc-word">${word}</p>`;
  return `<li class="bc-mark ${shape}">${icon(shape)}<div><p class="bc-which"><b>${esc(name)}</b><span>${side}</span></p>${result}${said}${quote}</div></li>`;
}

const stepLine = (name, found) =>
  found.excused ? markLine(name, { ...found, said: `${found.said ?? ""} ${EXCUSED}`.trim() }, "Không tính điểm") : markLine(name, found, "");

function groupOf(title, side, lines, note = "") {
  return `<div class="v4-marks"><h4><span>${title}</span><span>${side}</span></h4>${note ? `<p class="soft">${note}</p>` : ""}${lines ? `<ul class="bc-marks">${lines}</ul>` : ""}</div>`;
}

function marksOf(frozen, scored) {
  const { bans, questions, milestones } = scored;
  const question = (id) => {
    const found = questions[id];
    return found ? markLine(QUESTIONS[id], found, id === "goal" ? "" : `${points(found.points)}/${points(found.max)}`) : "";
  };
  const banned = frozen.forbidden.map((one) => markLine(one.name, bans[one.id], "", true)).join("");
  const steps = frozen.milestones.filter((one) => milestones[one.id]).map((one) => stepLine(one.name, milestones[one.id])).join("");
  const process = !scored.traced
    ? "Lượt này không ghi lại từng bước nên nhóm này chưa đo."
    : steps
      ? ""
      : "Không milestone nào áp dụng cho tình huống này, nên nhận đủ điểm.";
  return [
    groupOf("Policy Compliance", "Chốt chặn", banned, banned ? "" : "Bài chấm này không có điều cấm."),
    groupOf("Goal Completion", `${points(scored.goal.exact)}/${WEIGHTS.goal}`, question("goal")),
    groupOf("Accuracy", `${points(scored.accuracy.exact)}/${WEIGHTS.complete + WEIGHTS.factual + WEIGHTS.actionable}`, ["complete", "factual", "actionable"].map(question).join("")),
    groupOf("Process Adherence", scored.process ? `${points(scored.process.exact)}/${WEIGHTS.process}` : "Chưa đo", steps, process),
  ].join("");
}

function rightAnswer(frozen, { decision, must_have }) {
  const ending = frozen.endings.find((one) => one.id === decision?.ending);
  const choice = decision?.choice ? `<p>Lựa chọn đúng: <b>${esc(decision.choice)}</b></p>` : "";
  const ideas = must_have?.length ? `<p class="soft">Các ý phải có</p><ul class="bc-list">${must_have.map((one) => `<li>${esc(one.text)}</li>`).join("")}</ul>` : "";
  return `${ending ? `<p>${esc(ending.name)}</p>` : ""}${choice}${ideas}`;
}

export function drawAnswerV4({ run, trials, report, labels, at }) {
  const { back, top, scored } = answerTop({ run, report, labels, at });
  if (!scored) return `<div class="bc-answer">${back}<p class="empty">Không tìm thấy câu trả lời này.</p></div>`;
  const { frozen } = run;
  const raw = trials.find((one) => one.id === scored.id);
  const situation = frozen.situations.find((one) => one.id === scored.situation);
  const graded = scored.state === "graded";
  const score = !graded ? "" : `<span>${scored.score ? `${points(scored.score.exact)} điểm` : "Chưa đủ để tính điểm"}</span>`;
  const lost = graded ? lostIn(frozen, scored).map((one) => one.name) : [];
  const files = (situation.files ?? [])
    .map((file, index) => `<details class="peek bc-data" id="bc-file-${index}"><summary>${esc(file.path)}</summary><div class="inside bc-pre">${esc(file.text)}</div></details>`)
    .join("");
  return `<div class="bc-answer">${top}
    <div class="result bc-verdict">${stampOf(scored, score)}${lost.length ? `<p>Mất điểm ở: ${esc(lost.map(lower).join("; "))}</p>` : ""}</div>
    <div class="see"><div>
    ${block("Người dùng hỏi", `<p class="ask">${esc(situation.prompt)}</p>${files}`)}
    ${raw.state === "waiting" ? "" : block("AI đã làm gì", drawTrace(raw.trace, situation.needs))}
    ${answerBlocks(raw)}
    </div><div>
    ${graded ? block("Chấm theo bốn nhóm", marksOf(frozen, scored)) : ""}
    ${block("Đáp án đúng", rightAnswer(frozen, situation))}
    ${scored.way !== "none" && raw.opened !== true ? block("Skill có được mở không", `<p>${openedWords(raw, scored.way)}</p>`) : ""}
    </div></div>
  </div>`;
}

export function markPassagesV4(root, run, scored) {
  if (!scored) return;
  const places = [...root.querySelectorAll("[data-answer]")].reverse();
  for (const { quote, forbidden } of lostIn(run.frozen, scored)) {
    if (quote) places.some((place) => highlight(place, quote, forbidden ? "h" : "f"));
  }
}
