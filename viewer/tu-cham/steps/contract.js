import { askJson } from "../ask.js";
import { field } from "../frame.js";
import { draftByAi, nextId, removeItem, touchedByMentor } from "../project.js";
import { OLD_UNKNOWNS, UNKNOWN, contractPrompt } from "./contract-prompt.js";

const SECTIONS = {
  goal: "Mục tiêu",
  input: "Đầu vào",
  output: "Kết quả",
  exceptions: "Ngoại lệ",
  duties: "Trách nhiệm và quyền",
  evidence: "Bằng chứng",
};
const BEFORE = ["goal", "input", "output"];
const AFTER = ["exceptions", "duties", "evidence"];
const QUESTIONS = {
  job: "Công việc này là gì? Tả trong một câu.",
  good: "Thế nào là một câu trả lời tốt?",
  mistakes: "Việc này hay bị làm sai ở đâu?",
  never: "Điều gì tuyệt đối không được xảy ra?",
};
const KIND = {
  forbidden: ["Điều cấm", "phạm một lần là phải sửa skill"],
  required: ["Bắt buộc", "phải làm đúng, thiếu thì mất điểm"],
  flexible: ["Linh hoạt", "không bị chấm"],
};

const drafted = ({ contract }) =>
  contract.requirements.length > 0 || Object.keys(SECTIONS).some((key) => contract[key].trim());
const answered = (project) => Object.keys(QUESTIONS).every((key) => project.interview[key].trim());
const open = (text) => {
  if (!text.trim()) return true;
  const said = plain(text).toLowerCase();
  return [UNKNOWN, ...OLD_UNKNOWNS].some((phrase) => said.includes(phrase.toLowerCase()));
};

async function mayOverwrite(ctx, path) {
  if (!touchedByMentor(ctx.project, path)) return false;
  return ctx.confirm({
    title: "Ghi đè chỗ bạn đã sửa?",
    text: "AI soạn lại có thể thay cả những chỗ bạn đã viết.",
    yes: "Ghi đè",
    no: "Giữ chỗ tôi sửa",
  });
}

function merge(project, made, overwrite) {
  const kept = (path) => !overwrite && touchedByMentor(project, path);
  for (const key of Object.keys(SECTIONS)) {
    if (!kept(`contract.${key}`)) draftByAi(project, `contract.${key}`, made[key].trim() || UNKNOWN);
  }
  const list = project.contract.requirements;
  for (const one of [...list]) {
    if (!kept(`contract.requirements.${one.id}`)) removeItem(project, "contract.requirements", one.id);
  }
  const has = new Set(list.map((one) => plain(one.text)));
  for (const one of made.requirements) {
    if (!one.text.trim() || has.has(plain(one.text))) continue;
    const id = nextId(list, "Y");
    list.push({ id, text: "", kind: one.kind });
    draftByAi(project, `contract.requirements.${id}.text`, one.text.trim());
  }
}

async function draft(ctx) {
  const overwrite = await mayOverwrite(ctx, "contract");
  const made = await ctx.task("contract", "AI đang soạn đặc tả", (signal) => {
    const { prompt, schema } = contractPrompt(ctx.project.interview);
    return askJson(prompt, schema, { signal, retryInvalid: true });
  });
  if (made === undefined) return;
  await ctx.change("contract", (project) => merge(project, made, overwrite));
}

const questions = (ctx) =>
  each(Object.entries(QUESTIONS), ([key, label]) => field(ctx, `interview.${key}`, label, { rows: 2 }));

function draftButton(ctx, label, kind) {
  const off = !ctx.canAsk || !answered(ctx.project) || ctx.running("contract") ? " disabled" : "";
  return `<div class="row"><button type="button" class="${kind}" data-act="draft" data-ai${off}>${label}</button></div>`;
}

const section = (ctx, key) => field(ctx, `contract.${key}`, SECTIONS[key], { rows: 1 });

function requirement(ctx, one, index) {
  const option = ([kind, [name]]) => `<option value="${kind}"${kind === one.kind ? " selected" : ""}>${name}</option>`;
  const number = index + 1;
  return `<li class="contract-need"><select id="contract-kind-${esc(one.id)}" data-v="${esc(one.id)}" data-kind="${one.kind}" aria-label="Nhóm của yêu cầu ${number}">${each(Object.entries(KIND), option)}</select>
    ${field(ctx, `contract.requirements.${one.id}.text`, `Yêu cầu ${number}`, { rows: 1 })}
    <button type="button" class="quiet" data-act="remove" data-v="${esc(one.id)}" aria-label="Bỏ yêu cầu ${number}">Bỏ</button></li>`;
}

function requirements(ctx) {
  const list = ctx.project.contract.requirements;
  const meaning = each(Object.values(KIND), ([name, what]) => `<li>${name}: ${what}.</li>`);
  return `<div class="contract-needs"><h2>Yêu cầu nghiệp vụ</h2><ul class="contract-kinds hint">${meaning}</ul>
    <ul class="contract-list">${list.map((one, index) => requirement(ctx, one, index)).join("")}</ul>
    <button type="button" class="quiet" data-act="add">Thêm yêu cầu</button></div>`;
}

const flag = (box) => box.closest(".field").classList.toggle("contract-open", open(box.value));

export default {
  started: drafted,
  missing({ project }) {
    if (!drafted(project)) return ["đặc tả nghiệp vụ"];
    const empty = Object.keys(SECTIONS).filter((key) => open(project.contract[key]));
    const needs = project.contract.requirements;
    return [
      ...empty.map((key) => `mục ${SECTIONS[key]}`),
      ...(needs.length ? [] : ["yêu cầu nghiệp vụ"]),
      ...needs.flatMap((one, index) => (open(one.text) ? [`yêu cầu ${index + 1}`] : [])),
    ];
  },
  draw(ctx) {
    if (!drafted(ctx.project)) {
      return `<div class="contract-ask"><p class="lead">Trả lời bốn câu dưới đây. AI soạn đặc tả từ đó, không đọc skill của bạn.</p>
        ${questions(ctx)}${ctx.status("contract")}${draftButton(ctx, "AI soạn đặc tả", "run")}</div>`;
    }
    const todo = ctx.project.approved.contract
      ? ""
      : '<p class="lead">AI đã soạn từ câu trả lời của bạn. Bấm vào chỗ nào sai để sửa, rồi duyệt.</p>';
    return `${todo}${ctx.status("contract")}<div class="contract-paper paper">${each(BEFORE, (key) => section(ctx, key))}${requirements(ctx)}${each(AFTER, (key) => section(ctx, key))}</div>
      <details class="fold contract-asked" id="contract-asked"><summary><b>Câu trả lời của bạn</b><span>Sửa hoặc nhờ AI soạn lại</span></summary>
      <div class="inside contract-ask">${questions(ctx)}${draftButton(ctx, "AI soạn lại", "btn")}</div></details>`;
  },
  drawn(ctx, root) {
    if (!drafted(ctx.project)) return;
    root.querySelectorAll('textarea[data-field^="contract."]').forEach(flag);
    if (!ctx.view.focus) return;
    const box = root.querySelector(`[data-field="contract.requirements.${ctx.view.focus}.text"]`);
    queueMicrotask(() => box?.focus());
    delete ctx.view.focus;
  },
  input(ctx, element) {
    const path = element.dataset.field;
    if (path?.startsWith("contract.")) flag(element);
    else if (path?.startsWith("interview.")) {
      const button = element.closest("[data-step]").querySelector('[data-act="draft"]');
      button.disabled = !ctx.canAsk || !answered(ctx.project) || ctx.running("contract");
    }
  },
  async change(ctx, element) {
    if (!element.id.startsWith("contract-kind-")) return;
    const { v: id } = element.dataset;
    const kind = element.value;
    const done = await ctx.change("contract", (project) => {
      project.contract.requirements.find((one) => one.id === id).kind = kind;
      const path = `contract.requirements.${id}.text`;
      if (project.written[path] === "ai") project.written[path] = "ai_edited";
    });
    if (!done) ctx.redraw();
  },
  actions: {
    draft,
    async add(ctx) {
      await ctx.change("contract", (project) => {
        const id = nextId(project.contract.requirements, "Y");
        project.contract.requirements.push({ id, text: "", kind: "required" });
        ctx.view.focus = id;
      });
    },
    async remove(ctx, id) {
      const one = ctx.project.contract.requirements.find((other) => other.id === id);
      if (one.text.trim() && !(await ctx.confirm({ title: "Bỏ yêu cầu này?", text: one.text, yes: "Bỏ" }))) return;
      await ctx.change("contract", (project) => removeItem(project, "contract.requirements", id));
    },
  },
  async beforeApprove(ctx) {
    if (ctx.project.contract.requirements.some((one) => one.kind === "forbidden")) return true;
    return ctx.confirm({
      title: "Không có điều cấm nào?",
      text: "Khi đó không câu trả lời nào bị coi là phạm điều cấm. Bạn chắc chứ?",
      yes: "Vẫn duyệt",
      no: "Để tôi thêm",
    });
  },
};
