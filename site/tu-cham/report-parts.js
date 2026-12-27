import { ASKING_MODEL } from "./ask.js";
import { answerChip, reportHref } from "./answer.js";
import { MODELS, isLegacyRun } from "./project.js";
import { sameModel } from "./run.js";

const TOP = 3;
const PART_OF_PLACE = { loi: 2, luoi: 2, tinh: 3, moc: 4, lop: 5, tin: 6 };

export function mistakesOf(model) {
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

export const modelLabel = (id) => (MODELS[id] ? `Claude ${MODELS[id]}` : id);
export const graderOf = (run) => run.grader ?? ASKING_MODEL;
export const answeredBy = (trials) => [...new Set(trials.map((one) => one.model).filter(Boolean))];

export function selfGraded({ run, trials }) {
  const grader = graderOf(run);
  const used = answeredBy(trials);
  const answering = used.length ? used : [run.frozen.model].filter(Boolean);
  const same = answering.some((one) => sameModel(one, grader) || sameModel(grader, one));
  return same ? `AI chấm và AI trả lời cùng là ${modelLabel(grader)}, nên AI chấm có thể dễ dãi với câu trả lời của chính nó.` : null;
}

export const href = (model, trial, place) => reportHref({ trial, at: place, run: model.run.id });

export const linked = (model, text, trial, place, label) =>
  trial && text !== "-"
    ? `<a class="bc-num" href="${href(model, trial, place)}" data-trial="${esc(trial)}" aria-label="${esc(label)}: ${esc(text)}. Mở câu trả lời">${esc(text)}</a>`
    : `<span>${esc(text)}</span>`;

function mistake(model, way, error) {
  const place = `loi-${way}-${error.criterion}`;
  const { fault, suggestion } = error;
  const tags = `${error.group && !error.forbidden ? `<span class="soft">${esc(error.group)}</span>` : ""}${error.forbidden ? '<span class="tag h">Phạm điều cấm</span>' : ""}${error.repeated ? '<span class="tag f">Lỗi lặp lại</span>' : '<span class="tag">Lỗi lẻ</span>'}`;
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
    const chip = (trial) => answerChip({ ...trial, result: error.result ?? trial.result }, `Lượt ${trial.repeat}`, href(model, trial.id, place), { title });
    return `<div class="bc-where"><span>${esc(title)}</span><div class="bc-chips">${own(id).map(chip).join("")}</div></div>`;
  };
  const rest = situations.slice(TOP);
  const more = rest.reduce((sum, id) => sum + own(id).length, 0);
  const answers = `${situations.slice(0, TOP).map(line).join("")}${more ? `<details class="peek" id="bc-them-${way}-${error.criterion}"><summary>Thêm ${more} câu trả lời</summary>${rest.map(line).join("")}</details>` : ""}`;
  const lost = ({ name, trials: own }) => `<li><b>${esc(name)}</b>${own[0].said ? `<p class="soft">${esc(own[0].said)}</p>` : ""}</li>`;
  const also = error.also?.length
    ? `<details class="peek bc-also" id="bc-cung-${way}-${error.criterion}"><summary>${trials.length > 1 ? "Các lượt này" : "Lượt này"} còn trượt ${error.also.length} câu khác</summary><ul>${error.also.map(lost).join("")}</ul></details>`
    : "";
  return `<li class="bc-mistake${error.forbidden ? " bad" : ""}" id="bc-${place}"><div class="bc-what"><h4>${esc(error.name)}</h4><p class="tags">${tags}<span class="soft">${error.count} lượt</span></p></div>${wrote}${why}${hint}${answers}${also}</li>`;
}

export function part(number, title, summary, body, at) {
  const open = PART_OF_PLACE[at?.split("-")[0]] === number ? " open" : "";
  return `<details class="fold bc-part" id="bc-p${number}"${open}><summary><b>${title}</b>${summary}</summary><div class="inside">${body}</div></details>`;
}

export const wanted = (model) =>
  mistakesOf(model).flatMap(({ way, top }) => top.filter((error) => !error.suggestion).map((error) => ({ way, error })));

export function fixesPart(ctx, model, all = "") {
  const skills = mistakesOf(model);
  const calls = wanted(model).length;
  const button =
    calls && ctx.canAsk && !ctx.running("suggest")
      ? `<button type="button" class="btn" data-act="suggest">Nhờ AI gợi ý cách sửa (${calls} lần gọi Claude)</button>`
      : "";
  const list = ({ way, name, top, more }) =>
    `<div class="bc-skill${model.skills.length > 1 ? " named" : ""}">${model.skills.length > 1 ? `<h3>${esc(name)}</h3>` : ""}<div>${
      top.length
        ? `<ol>${top.map((error) => mistake(model, way, error)).join("")}</ol>${more ? `<p class="soft">Còn ${more} lỗi nữa trong ${isLegacyRun(model.run) ? "bảng" : "từng tình huống"} dưới.</p>` : ""}`
        : '<p class="soft">Không thấy lỗi nào ở các câu đã chấm.</p>'
    }</div></div>`;
  return `<section class="bc-fixes" id="bc-p2"><div class="bc-title"><h2>Cần sửa gì trước</h2>${button}</div>${ctx.status("suggest")}${skills.map(list).join("")}${all}</section>`;
}
