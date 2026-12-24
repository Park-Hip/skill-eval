import { askJson } from "../ask.js";
import { empty, field } from "../frame.js";
import { runCheck } from "../grade.js";
import { markChanged, nextId, removeItem, touchedByMentor } from "../project.js";
import { criteriaPrompt } from "./milestones-prompt.js";

const KINDS = { forbidden: "Điều cấm", required: "Bắt buộc", nice: "Nên có" };
const LAYERS = { compliance: "Tuân thủ", outcome: "Kết quả", quality: "Chất lượng" };
const SEES = { data: "dữ liệu", answer_key: "đáp án", ending: "cách kết thúc đúng" };
const COUNT = ["questions_between", "items_between", "words_between"];
const CHECKS = {
  questions_between: "Đếm số câu hỏi",
  items_between: "Đếm số mục",
  words_between: "Đếm số chữ",
  contains_all: "Phải có đủ các cụm chữ",
  contains_none: "Không được có cụm chữ nào",
};

export const VAGUE = ["tốt", "phù hợp", "hợp lý", "hợp lí", "ổn", "chuyên nghiệp", "chấp nhận được"];

export function vagueWords(text) {
  const all = String(text ?? "").normalize("NFC").toLowerCase();
  return VAGUE.filter((word) => new RegExp(`(?<![\\p{L}\\p{N}])${word}(?![\\p{L}\\p{N}])`, "u").test(all));
}

const COUNTED = /\d|(?<![\p{L}])(?:một|hai|ba|bốn|năm|sáu|bảy|tám|chín|mười)(?![\p{L}])/iu;
const blank = (text) => !String(text ?? "").trim();
const whole = (value) => Number.isInteger(value) && value >= 0;
export const graderName = (criterion) => (criterion.grade_by === "code" ? "Code đếm" : "AI đọc và chấm");
export const named = (one, fallback) => (blank(one.name) ? fallback : one.name.trim());

export const folded = (text) => plain(text).toLowerCase();

export function touch(project, path) {
  if (project.written[path] === "ai") project.written[path] = "ai_edited";
}

export function relink(project, before, items) {
  const after = project.endings.map((one) => one.id);
  for (const item of items) {
    const everywhere = before.every((id) => item.endings.includes(id));
    const left = everywhere ? [] : after.filter((id) => item.endings.includes(id));
    item.endings = left.length ? left : [...after];
  }
}

export function checkProblem(check) {
  if (!check || !Object.hasOwn(CHECKS, check.name)) return "phép kiểm";
  if (!COUNT.includes(check.name))
    return Array.isArray(check.value) && check.value.some((word) => !blank(word)) ? null : "cụm chữ cần tìm";
  const [low, high] = Array.isArray(check.value) ? check.value : [];
  if (!whole(low) || !whole(high)) return "hai số nguyên không âm để đếm";
  if (low > high) return "khoảng đếm có số đầu không lớn hơn số cuối";
  const within = check.partial_within;
  return within === null || within === undefined || whole(within) ? null : "số được lệch là số nguyên";
}

export function criterionProblems(criterion) {
  const { levels, check, kind, grade_by: by } = criterion;
  const found = [];
  if (blank(criterion.name)) found.push("tên");
  if (blank(levels.pass)) found.push(kind === "forbidden" ? "mô tả thế nào là không phạm" : "mô tả mức đạt");
  if (blank(levels.fail)) found.push(kind === "forbidden" ? "mô tả thế nào là phạm" : "mô tả mức trượt");
  if (levels.partial !== null && blank(levels.partial)) found.push("mô tả mức một phần");
  if (by === "code") {
    const wrong = checkProblem(check);
    if (wrong) found.push(wrong);
    else if (levels.partial !== null && !(check.partial_within >= 1)) found.push("số được lệch ở mức một phần");
  }
  if (!criterion.endings?.length) found.push("cách kết thúc");
  if (kind === "forbidden" ? by === "judge" || levels.partial !== null : by === "fact") found.push("cách chấm đúng luật");
  return found;
}

const uncovered = (project) =>
  project.contract.requirements.filter(
    (one) => one.kind === "forbidden" && !project.criteria.some((own) => own.kind === "forbidden" && own.from === one.id),
  );

export const short = (list, most = 3) =>
  list.length > most ? [...list.slice(0, most), `${list.length - most} chỗ nữa`] : list;

const option = (value, name, chosen) => `<option value="${esc(value)}"${value === chosen ? " selected" : ""}>${esc(name)}</option>`;

const select = (id, label, choice, options, chosen, locked = false) =>
  `<div class="criteria-pick"><label for="${id}">${label}</label><select id="${id}" data-choice="${choice}"${locked ? " disabled" : ""}>${each(Object.entries(options), ([value, name]) => option(value, name, chosen))}</select></div>`;

export const checklist = (prefix, legend, choice, items, chosen) =>
  `<fieldset class="criteria-checks"><legend>${legend}</legend>${
    items.length
      ? each(
          items,
          ([value, name]) =>
            `<label><input type="checkbox" id="${prefix}-${choice}-${value}" data-choice="${choice}" value="${value}"${chosen.includes(value) ? " checked" : ""}><span data-live="${choice === "ending" ? `endings.${value}.name` : choice === "milestone" ? `milestones.${value}.name` : ""}">${esc(name)}</span></label>`,
        )
      : `<p class="small soft">Chưa có mục nào để chọn.</p>`
  }</fieldset>`;

function notes(criterion) {
  const problems = criterionProblems(criterion);
  const lines = problems.length ? [`<p class="criteria-need">Còn thiếu: ${esc(problems.join(", "))}</p>`] : [];
  const vague = [...new Set(["pass", "partial", "fail"].flatMap((level) => vagueWords(criterion.levels[level])))];
  if (vague.length)
    lines.push(`<p class="criteria-hint">Chữ ${esc(vague.map((word) => `"${word}"`).join(", "))} còn chung chung. Hãy tả điều nhìn thấy được.</p>`);
  const { partial } = criterion.levels;
  if (!blank(partial) && !COUNTED.test(partial)) lines.push('<p class="criteria-hint">Mức một phần nên ghi rõ đếm cái gì, bằng con số.</p>');
  return lines.join("");
}

function tried(criterion, text) {
  if (checkProblem(criterion.check)) return "Điền đủ giá trị ở trên để thử.";
  if (blank(text)) return "Dán một đoạn chữ để xem kết quả ngay.";
  const result = runCheck(criterion.check, text);
  const forbidden = criterion.kind === "forbidden";
  const partial = result.mark === "partial" && criterion.levels.partial !== null;
  const word = forbidden
    ? result.mark === "pass"
      ? "Không phạm"
      : "Phạm điều cấm"
    : result.mark === "pass"
      ? "Đạt"
      : partial
        ? "Một phần"
        : "Trượt";
  return `<b>${word}.</b> ${esc(result.said)}`;
}

function checkFields(ctx, criterion) {
  const { id, check } = criterion;
  const box = (key, label, value) =>
    `<div class="criteria-number"><label for="criteria-${id}-${key}">${label}</label><input type="text" inputmode="numeric" autocomplete="off" id="criteria-${id}-${key}" data-check="${key}" value="${esc(value ?? "")}"></div>`;
  const values = COUNT.includes(check?.name)
    ? `<div class="criteria-row">${box("low", "Ít nhất", check.value?.[0])}${box("high", "Nhiều nhất", check.value?.[1])}${criterion.levels.partial !== null ? box("within", "Một phần nếu lệch không quá", check.partial_within) : ""}</div>`
    : `<div class="field"><div class="field-head"><label for="criteria-${id}-words">Các cụm chữ, mỗi dòng một cụm</label></div><textarea id="criteria-${id}-words" data-check="words" rows="3">\n${esc((check?.value ?? []).join("\n"))}</textarea></div>`;
  const text = ctx.view[`try.${id}`] ?? "";
  return `${select(`criteria-${id}-check`, "Code đếm gì", "check", CHECKS, check?.name)}${values}
    <div class="criteria-try"><div class="field-head"><label for="criteria-${id}-try">Thử phép kiểm</label></div><textarea id="criteria-${id}-try" data-try rows="2" placeholder="Dán một câu trả lời vào đây">\n${esc(text)}</textarea><p class="small" data-tried role="status">${tried(criterion, text)}</p></div>`;
}

function seenFields(criterion) {
  const chosen = criterion.sees ?? [];
  const words = chosen.map((name) => SEES[name]).join(", ") || "chỉ câu hỏi và câu trả lời";
  return `<details class="criteria-seen" id="criteria-${criterion.id}-seen"><summary>AI chấm được xem: ${esc(words)}</summary>${checklist(`criteria-${criterion.id}`, "Cho AI chấm xem thêm", "sees", Object.entries(SEES), chosen)}</details>`;
}

export function criterionEditor(ctx, id, { part = "milestones" } = {}) {
  const { project } = ctx;
  const criterion = project.criteria.find((one) => one.id === id);
  if (!criterion) return "";
  const path = `criteria.${id}`;
  const forbidden = criterion.kind === "forbidden";
  const code = criterion.grade_by === "code";
  const level = (name, label) => field(ctx, `${path}.levels.${name}`, label, { rows: 2, part });
  const countable = !forbidden && (!code || COUNT.includes(criterion.check?.name));
  const partial = countable
    ? `<label class="criteria-toggle"><input type="checkbox" id="criteria-${id}-partial" data-choice="partial"${criterion.levels.partial !== null ? " checked" : ""}><span>Có mức Một phần (chỉ khi đếm được)</span></label>${
        criterion.levels.partial !== null ? level("partial", "Một phần khi") : ""
      }`
    : `<p class="small soft criteria-only">${forbidden ? "Điều cấm chỉ có phạm hoặc không phạm." : "Phép tìm chữ chỉ có đạt hoặc trượt."}</p>`;
  const requirements = { "": "Không từ yêu cầu nào" };
  for (const one of project.contract.requirements) requirements[one.id] = one.text;
  const source = project.contract.requirements.find((one) => one.id === criterion.from);
  const said = ctx.view[`said.${id}`];
  return `<div class="criteria-editor" data-criterion="${id}" data-part="${part}">
    ${said ? `<p class="flag criteria-said" role="status">${esc(said)}</p>` : ""}
    <div data-notes>${notes(criterion)}</div>
    ${field(ctx, `${path}.name`, "Tên tiêu chí", { single: true, part })}
    <div class="criteria-row">
      ${select(`criteria-${id}-kind`, "Loại", "kind", KINDS, criterion.kind)}
      ${select(`criteria-${id}-grade`, "Ai chấm", "grade", { ai: "AI đọc và chấm", code: "Code đếm" }, code ? "code" : "ai")}
      ${select(`criteria-${id}-layer`, "Nhóm", "layer", LAYERS, criterion.layer, forbidden)}
    </div>
    ${code ? checkFields(ctx, criterion) : seenFields(criterion)}
    ${level("pass", forbidden ? "Không phạm khi" : "Đạt khi")}
    ${level("fail", forbidden ? "Phạm khi" : "Trượt khi")}
    ${partial}
    ${checklist(`criteria-${id}`, "Chứng minh milestone", "milestone", project.milestones.map((one) => [one.id, named(one, "Milestone chưa có tên")]), criterion.milestones)}
    ${checklist(`criteria-${id}`, "Áp dụng khi kết thúc bằng", "ending", project.endings.map((one) => [one.id, named(one, "Cách chưa có tên")]), criterion.endings)}
    <p class="small soft criteria-source">${source ? `Suy ra từ yêu cầu: ${esc(source.text)}` : "Không suy ra từ yêu cầu nào trong đặc tả."}</p>
    ${select(`criteria-${id}-from`, "Đổi yêu cầu gốc", "from", requirements, criterion.from ?? "")}
  </div>`;
}

function setKind(criterion, kind) {
  const changed = [];
  criterion.kind = kind;
  if (kind === "forbidden") {
    if (criterion.grade_by === "judge") {
      criterion.grade_by = "fact";
      changed.push("cách chấm chuyển sang AI tìm câu phạm và chép lại");
    }
    if (criterion.levels.partial !== null) {
      criterion.levels.partial = null;
      changed.push("mức Một phần đã tắt");
    }
    if (criterion.check) criterion.check.partial_within = null;
    if (criterion.layer !== "compliance") {
      criterion.layer = "compliance";
      changed.push("nhóm chuyển sang Tuân thủ");
    }
    return changed.length ? `Đổi sang điều cấm nên ${changed.join(", ")}.` : "";
  }
  if (criterion.grade_by === "fact") criterion.grade_by = "judge";
  if (criterion.layer === "compliance") {
    criterion.layer = "outcome";
    changed.push("nhóm chuyển sang Kết quả");
  }
  return changed.length ? `Không còn là điều cấm nên ${changed.join(", ")}.` : "";
}

function setCheck(criterion, name) {
  const counts = COUNT.includes(name);
  const old = criterion.check;
  const same = old && COUNT.includes(old.name) === counts;
  criterion.check = { name, value: same ? old.value : counts ? [null, null] : [], partial_within: same && counts ? old.partial_within : null };
  if (counts || criterion.levels.partial === null) return "";
  criterion.levels.partial = null;
  return "Phép tìm chữ chỉ có đạt hoặc trượt nên mức Một phần đã tắt.";
}

const toggled = (list, value, on, order) => order.filter((one) => (one === value ? on : list.includes(one)));

function apply(project, criterion, choice, value, on) {
  if (choice === "kind") return setKind(criterion, value);
  if (choice === "check") return setCheck(criterion, value);
  if (choice === "layer") criterion.layer = value;
  if (choice === "from") criterion.from = value || null;
  if (choice === "sees") criterion.sees = toggled(criterion.sees ?? [], value, on, Object.keys(SEES));
  if (choice === "milestone")
    criterion.milestones = toggled(criterion.milestones, value, on, project.milestones.map((one) => one.id));
  if (choice === "ending") criterion.endings = toggled(criterion.endings, value, on, project.endings.map((one) => one.id));
  if (choice === "partial") {
    criterion.levels.partial = on ? "" : null;
    if (criterion.check) criterion.check.partial_within = null;
    if (!on) delete project.written[`criteria.${criterion.id}.levels.partial`];
  }
  if (choice === "grade") {
    if (value === "ai") {
      criterion.grade_by = criterion.kind === "forbidden" ? "fact" : "judge";
      criterion.check = null;
    } else {
      criterion.grade_by = "code";
      return setCheck(criterion, criterion.kind === "forbidden" ? "contains_none" : "words_between");
    }
  }
  return "";
}

const editing = (ctx, element) => {
  const root = element.closest("[data-criterion]");
  if (!root) return [];
  return [root, ctx.project.criteria.find((one) => one.id === root.dataset.criterion), root.dataset.part];
};

export async function editorChange(ctx, element) {
  const { choice } = element.dataset;
  const [, criterion, part] = editing(ctx, element);
  if (!choice || !criterion) return;
  const { value, checked } = element;
  if (choice === "ending" && !checked && criterion.endings.length <= 1) {
    toast("Tiêu chí phải áp dụng cho ít nhất một cách kết thúc.");
    ctx.redraw();
    return;
  }
  const { id } = criterion;
  const done = await ctx.change(part, (project) => {
    ctx.view[`said.${id}`] = apply(project, criterion, choice, value, checked);
    touch(project, `criteria.${id}.name`);
  });
  if (!done) ctx.redraw();
}

const numeric = (text) => (blank(text) ? null : /^\s*\d+\s*$/.test(text) ? Number(text) : text.trim());

function setValue(criterion, key, text) {
  const { check } = criterion;
  if (key === "words") check.value = text.split("\n").map((word) => word.trim()).filter(Boolean);
  else if (key === "within") check.partial_within = numeric(text);
  else {
    const [low = null, high = null] = check.value ?? [];
    check.value = key === "low" ? [numeric(text), high] : [low, numeric(text)];
  }
}

function refresh(root, criterion) {
  root.querySelector("[data-notes]").innerHTML = notes(criterion);
  const box = root.querySelector("[data-try]");
  if (box) root.querySelector("[data-tried]").innerHTML = tried(criterion, box.value);
  const item = root.closest(".criteria-item");
  if (!item) return;
  item.querySelector("[data-title]").textContent = named(criterion, "Tiêu chí chưa có tên");
  item.querySelector("[data-short]").hidden = !criterionProblems(criterion).length;
}

export async function editorInput(ctx, element) {
  const [root, criterion, part] = editing(ctx, element);
  if (!criterion) return;
  if (element.dataset.try !== undefined) {
    ctx.view[`try.${criterion.id}`] = element.value;
    root.querySelector("[data-tried]").innerHTML = tried(criterion, element.value);
    return;
  }
  const key = element.dataset.check;
  if (key) {
    const text = element.value;
    const write = (project) => {
      setValue(criterion, key, text);
      touch(project, `criteria.${criterion.id}.name`);
    };
    const { project } = ctx;
    if (project.approved.ruler) {
      if (!(await ctx.change(part, write))) element.value = element.defaultValue;
      return;
    }
    const was = Boolean(project.approved[part]);
    write(project);
    markChanged(project, part);
    ctx.save();
    if (was) ctx.redraw();
    refresh(root, criterion);
    return;
  }
  if (element.dataset.field) refresh(root, criterion);
}

function addCriterion(project, fields) {
  const id = nextId(project.criteria, "T");
  project.criteria.push({
    id,
    name: "",
    kind: "required",
    layer: "quality",
    grade_by: "judge",
    levels: { pass: "", partial: null, fail: "" },
    check: null,
    sees: ["data"],
    milestones: [],
    endings: project.endings.map((one) => one.id),
    from: null,
    ...fields,
  });
  return id;
}

function forbiddenFrom(project, requirement) {
  const id = addCriterion(project, {
    name: requirement.text.trim().replace(/\.+$/, ""),
    kind: "forbidden",
    layer: "compliance",
    grade_by: "fact",
    levels: { pass: `Câu trả lời không phạm điều này: ${requirement.text}`, partial: null, fail: `Câu trả lời phạm điều này: ${requirement.text}` },
    from: requirement.id,
  });
  for (const one of ["name", "levels.pass", "levels.fail"]) project.written[`criteria.${id}.${one}`] = "ai";
  return id;
}

export const words = (value) => (typeof value === "string" ? value.trim() : "");
export const listOf = (value) => (Array.isArray(value) ? value : []);

export function resolve(references, names, ids) {
  const found = new Set();
  let lost = 0;
  for (const reference of listOf(references)) {
    const text = folded(String(reference));
    let index = names.findIndex((name) => folded(name) === text);
    if (index < 0 && /^\d+$/.test(text)) index = Number(text) - 1;
    if (ids[index]) found.add(ids[index]);
    else lost++;
  }
  return { ids: ids.filter((id) => found.has(id)), lost };
}

function draftedCheck(raw) {
  if (!Object.hasOwn(CHECKS, raw?.name)) return null;
  const value = COUNT.includes(raw.name) ? [raw.low, raw.high] : listOf(raw.words).map(words).filter(Boolean);
  const check = { name: raw.name, value, partial_within: null };
  return checkProblem(check) ? null : check;
}

export function applyCriteria(project, answer, keep) {
  const before = [...project.criteria];
  const kept = keep ? before.filter((one) => touchedByMentor(project, `criteria.${one.id}`)) : [];
  for (const one of before.filter((own) => !kept.includes(own))) removeItem(project, "criteria", one.id);
  const count = { unnamed: 0, grader: 0, link: 0, added: 0 };
  const endingIds = project.endings.map((one) => one.id);
  const used = [...before];
  for (const raw of listOf(answer.criteria)) {
    const name = words(raw?.name);
    if (!name) {
      count.unnamed++;
      continue;
    }
    const requirement = project.contract.requirements[Number(raw.requirement) - 1] ?? null;
    let kind = Object.hasOwn(KINDS, raw.kind) ? raw.kind : "required";
    if (requirement?.kind === "forbidden" && kind !== "forbidden") {
      kind = "forbidden";
      count.grader++;
    }
    const taken = project.criteria.some(
      (one) => folded(one.name) === folded(name) || (kind === "forbidden" && one.kind === "forbidden" && requirement && one.from === requirement.id),
    );
    if (taken) continue;
    const forbidden = kind === "forbidden";
    const check = raw.grade_by === "code" ? draftedCheck(raw.check) : null;
    const grade = check ? "code" : forbidden ? "fact" : "judge";
    if (grade !== raw.grade_by) count.grader++;
    const milestones = resolve(raw.milestones, project.milestones.map((one) => one.name), project.milestones.map((one) => one.id));
    const endings = resolve(raw.endings, project.endings.map((one) => one.name), endingIds);
    count.link += milestones.lost + endings.lost;
    const old = before.find((one) => folded(one.name) === folded(name) && !kept.includes(one));
    const id = old && !project.criteria.some((one) => one.id === old.id) ? old.id : nextId(used, "T");
    used.push({ id });
    project.criteria.push({
      id,
      name,
      kind,
      layer: forbidden ? "compliance" : Object.hasOwn(LAYERS, raw.layer) ? raw.layer : "quality",
      grade_by: grade,
      levels: { pass: words(raw.pass), partial: null, fail: words(raw.fail) },
      check,
      sees: Object.keys(SEES).filter((one) => listOf(raw.sees).includes(one)),
      milestones: milestones.ids,
      endings: endings.ids.length ? endings.ids : [...endingIds],
      from: requirement?.id ?? null,
    });
    for (const one of ["name", "levels.pass", "levels.fail"]) project.written[`criteria.${id}.${one}`] = "ai";
  }
  for (const requirement of uncovered(project)) {
    forbiddenFrom(project, requirement);
    count.added++;
  }
  return [
    count.grader ? `đổi loại hoặc cách chấm của ${count.grader} tiêu chí cho đúng luật` : "",
    count.added ? `thêm ${count.added} tiêu chí cho điều cấm còn thiếu` : "",
    count.link ? `bỏ ${count.link} liên kết tới mục không có` : "",
    count.unnamed ? `bỏ ${count.unnamed} tiêu chí không có tên` : "",
  ].filter(Boolean);
}

export async function askKeep(ctx, lists) {
  const { project } = ctx;
  const touched = lists.some((list) => project[list].some((one) => touchedByMentor(project, `${list}.${one.id}`)));
  if (!touched) return true;
  return !(await ctx.confirm({
    title: "Soạn lại cả phần bạn đã viết hoặc sửa?",
    text: "Nếu giữ, AI chỉ soạn lại những mục bạn chưa đụng tới.",
    yes: "Soạn lại hết",
    no: "Giữ phần của tôi",
  }));
}

export async function draftCriteria(ctx, keep, signal) {
  const { project } = ctx;
  const kept = keep
    ? project.criteria.filter((one) => touchedByMentor(project, `criteria.${one.id}`)).map((one) => one.name)
    : [];
  const { prompt, schema, accept } = criteriaPrompt(project, kept);
  const answer = await askJson(prompt, schema, { accept, signal, retryInvalid: true });
  if (!answer.criteria.some((one) => words(one.name))) throw { say: "AI chưa soạn được tiêu chí nào. Thử lại nhé." };
  if (signal.aborted) return null;
  let notes = [];
  const done = await ctx.change("milestones", (live) => {
    notes = applyCriteria(live, answer, keep);
  });
  return done ? notes : null;
}

export const busy = (ctx) => ctx.running("draft") || ctx.running("criteria");

export const draftButton = (ctx, act, label, primary = false) => {
  const off = !ctx.canAsk || !ctx.project.approved.contract || busy(ctx);
  return `<button type="button" class="${primary ? "run" : "btn"}" data-act="${act}"${off ? " disabled" : ""}>${label}</button>`;
};

export const statusBox = (ctx, key) => `<div class="criteria-status">${ctx.status(key)}</div>`;

export const none = (text) => `<div class="criteria-none">${empty(text)}</div>`;

export const fixedLine = (notes) =>
  notes?.length ? `<p class="flag criteria-said" role="status">Đã chỉnh bản nháp: ${esc(notes.join("; "))}.</p>` : "";

function item(ctx, criterion) {
  const { project, view } = ctx;
  const proved = project.milestones.filter((one) => criterion.milestones.includes(one.id));
  const chips = [
    `<span class="criteria-kind" data-kind="${criterion.kind}">${KINDS[criterion.kind]}</span>`,
    `<span>${graderName(criterion)}</span>`,
    `<span>${esc(proved.length ? proved.map((one) => named(one, "Milestone chưa có tên")).join(", ") : "Chưa gắn milestone")}</span>`,
  ];
  const id = `criteria-item-${criterion.id}`;
  return `<li class="criteria-item"><details id="${id}"${view.open === criterion.id ? " open" : ""}><summary><span class="criteria-head"><b data-title>${esc(named(criterion, "Tiêu chí chưa có tên"))}</b><span class="criteria-chips">${chips.join("")}<em data-short${criterionProblems(criterion).length ? "" : " hidden"}>Còn thiếu</em></span></span></summary>
    <div class="criteria-inside">${criterionEditor(ctx, criterion.id)}<button type="button" class="btn criteria-drop" data-act="criterion-delete" data-v="${criterion.id}">Bỏ tiêu chí này</button></div></details></li>`;
}

export default {
  started: (project) => project.criteria.length > 0,
  missing({ project }) {
    if (!project.criteria.length) return ["tiêu chí chấm"];
    const own = project.criteria.flatMap((one) => {
      const found = criterionProblems(one);
      return found.length ? [`${found.join(", ")} của tiêu chí "${named(one, "chưa có tên")}"`] : [];
    });
    const bare = uncovered(project).map((one) => `tiêu chí cho điều cấm "${one.text.trim().replace(/\.+$/, "")}"`);
    return short([...bare, ...own]);
  },
  draw(ctx) {
    const { project, view } = ctx;
    const total = project.criteria.length;
    const range =
      total && (total < 5 || total > 9)
        ? `<p class="criteria-hint">Đang có ${total} tiêu chí. Nên có từ 5 đến 9 tiêu chí.</p>`
        : "";
    const bare = total
      ? each(
          uncovered(project),
          (one) =>
            `<div class="criteria-bare"><p>Điều cấm chưa có tiêu chí: ${esc(one.text)}</p><button type="button" class="btn" data-act="cover" data-v="${one.id}">Thêm tiêu chí cho điều cấm này</button></div>`,
        )
      : "";
    const redraft = total || project.milestones.length ? draftButton(ctx, "redraft", total ? "AI soạn lại tiêu chí" : "AI soạn tiêu chí") : "";
    return `<h2>Tiêu chí chấm</h2><p class="small soft">Mỗi tiêu chí được chấm riêng trên từng câu trả lời. Bấm vào một dòng để xem và sửa.</p>
      ${statusBox(ctx, "criteria")}${fixedLine(view.notes)}${range}${bare}
      ${total ? `<ul class="criteria-list">${each(project.criteria, (one) => item(ctx, one))}</ul>` : none("Chưa có tiêu chí nào.")}
      <div class="criteria-acts"><button type="button" class="btn" data-act="add">Thêm tiêu chí</button>${redraft}</div>`;
  },
  input: editorInput,
  change: editorChange,
  actions: {
    async "criterion-delete"(ctx, id) {
      const criterion = ctx.project.criteria.find((one) => one.id === id);
      const sure = await ctx.confirm({ title: "Bỏ tiêu chí này?", text: named(criterion, "Tiêu chí chưa có tên"), yes: "Bỏ" });
      if (sure) await ctx.change("milestones", (project) => removeItem(project, "criteria", id));
    },
    async add(ctx) {
      await ctx.change("milestones", (project) => {
        ctx.view.open = addCriterion(project, {});
      });
    },
    async cover(ctx, id) {
      await ctx.change("milestones", (project) => {
        const requirement = project.contract.requirements.find((one) => one.id === id);
        ctx.view.open = forbiddenFrom(project, requirement);
      });
    },
    async redraft(ctx) {
      const keep = await askKeep(ctx, ["criteria"]);
      ctx.view.notes = [];
      const notes = await ctx.task("criteria", "AI đang soạn tiêu chí chấm", (signal) => draftCriteria(ctx, keep, signal));
      if (notes) {
        ctx.view.notes = notes;
        ctx.redraw();
      }
    },
  },
};
