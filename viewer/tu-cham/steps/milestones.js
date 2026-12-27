import { askJson } from "../ask.js";
import { field } from "../frame.js";
import { DEFAULT_CHECK, MILESTONE_CHECKS, isLegacyEditing, nextId, openAllByDefault, removeItem, touchedByMentor } from "../project.js";
import { applyBans } from "./bans.js";
import {
  askKeep,
  busy,
  checklist,
  draftButton,
  draftCriteria,
  fixedLine,
  folded,
  listOf,
  named,
  none as nothing,
  relink,
  resolve,
  select,
  short,
  statusBox,
  touch,
  words,
} from "./criteria.js";
import { framePrompt } from "./milestones-prompt.js";
import { renewal, renew } from "./renewal.js";
import { framePromptV4 } from "./v4-milestones-prompt.js";

const PART = "milestones";
const FIELDS = {
  duty: "Skill phải làm được gì",
  proof: "Bằng chứng cho thấy đã làm",
  outside: "Phần việc của con người",
};
const TEXTS = ["name", ...Object.keys(FIELDS)];
const NEEDS = { name: "tên", duty: "việc phải làm", proof: "bằng chứng", outside: "phần việc của con người" };
const CHECKED = {
  judge: "AI đọc các bước đã làm",
  opened_all: "Trang kiểm việc mở đủ file",
  sums: "Trang kiểm phép cộng",
};
const HOW = {
  judge: "AI chấm đọc các bước và câu trả lời, rồi cho biết đã đạt hay chưa.",
  opened_all: "Trang xem AI đã đọc hết các file phải mở chưa. Lúc đầu là mọi file, bạn bớt được ở bước 3.",
  sums: "Trang so phép cộng của AI với các số đúng. Bạn nhập các số đó ở bước 3.",
};
const criteriaOf = (project) => project.criteria ?? [];
const measured = (milestone) => MILESTONE_CHECKS.includes(milestone.check?.name);
const blank = (text) => !String(text ?? "").trim();

const provedBy = (project, milestone) =>
  criteriaOf(project).filter(
    (one) => one.milestones.includes(milestone.id) && one.endings.some((id) => milestone.endings.includes(id)),
  );

function problems(project, milestone) {
  const old = isLegacyEditing(project);
  const wanted = TEXTS.filter((name) => old || name !== "outside");
  const found = wanted.filter((name) => blank(milestone[name])).map((name) => NEEDS[name]);
  if (!milestone.endings.length) found.push("cách kết thúc");
  if (!old && !measured(milestone)) found.push("cách kiểm");
  return found;
}

function merged(project, list, prefix, drafted, keep) {
  const before = [...project[list]];
  const kept = keep ? before.filter((one) => touchedByMentor(project, `${list}.${one.id}`)) : [];
  for (const one of before.filter((own) => !kept.includes(own))) removeItem(project, list, one.id);
  const used = [...before];
  const made = [];
  const ids = drafted.map((raw) => {
    const name = folded(raw.name);
    const same = [...kept, ...made].find((one) => folded(one.name) === name);
    if (same) return same.id;
    const old = before.find((one) => folded(one.name) === name && !made.some((own) => own.id === one.id));
    const id = old?.id ?? nextId(used, prefix);
    used.push({ id });
    made.push({ id, name: raw.name });
    return id;
  });
  const fresh = made.map(({ id }) => ({ id, raw: drafted[ids.indexOf(id)] }));
  return { kept, fresh, ids };
}

function applyFrame(project, answer, keep) {
  const read = (list) => listOf(list).filter((one) => words(one?.name)).map((one) => ({ ...one, name: words(one.name) }));
  const beforeEndings = project.endings.map((one) => one.id);
  const beforeLinked = new Set(criteriaOf(project).filter((one) => one.milestones.length).map((one) => one.id));
  const draftedEndings = read(answer.endings);
  const endings = merged(project, "endings", "K", draftedEndings, keep);
  for (const { id, raw } of endings.fresh) {
    project.endings.push({ id, name: raw.name });
    project.written[`endings.${id}.name`] = "ai";
  }
  const endingIds = project.endings.map((one) => one.id);
  const drafted = read(answer.milestones);
  const milestones = merged(project, "milestones", "M", drafted, keep);
  relink(project, beforeEndings, [...milestones.kept, ...criteriaOf(project)]);
  let lost = 0;
  for (const { id, raw } of milestones.fresh) {
    const found = resolve(
      raw.endings,
      draftedEndings.map((one) => one.name),
      endings.ids,
    );
    lost += found.lost;
    const own = endingIds.filter((one) => found.ids.includes(one));
    project.milestones.push({
      id,
      name: raw.name,
      duty: words(raw.duty),
      proof: words(raw.proof),
      outside: words(raw.outside),
      endings: own.length ? own : [...endingIds],
      ...(isLegacyEditing(project) ? {} : { check: { name: MILESTONE_CHECKS.includes(raw.check) ? raw.check : DEFAULT_CHECK } }),
    });
    for (const name of TEXTS) project.written[`milestones.${id}.${name}`] = "ai";
  }
  const present = new Set(project.milestones.map((one) => one.id));
  for (const one of criteriaOf(project)) one.milestones = one.milestones.filter((id) => present.has(id));
  if (!isLegacyEditing(project)) {
    applyBans(project, answer, keep);
    openAllByDefault(project);
  }
  const loose = criteriaOf(project).filter((one) => beforeLinked.has(one.id) && !one.milestones.length).length;
  return [
    lost ? `bỏ ${lost} liên kết tới cách kết thúc không có` : "",
    loose ? `${loose} tiêu chí không còn gắn milestone nào` : "",
  ].filter(Boolean);
}

async function draftFrame(ctx, keep, signal) {
  const { project } = ctx;
  const kept = Object.fromEntries(
    ["endings", "milestones"].map((list) => [
      list,
      keep ? project[list].filter((one) => touchedByMentor(project, `${list}.${one.id}`)).map((one) => one.name) : [],
    ]),
  );
  const { prompt, schema, accept } = (isLegacyEditing(project) ? framePrompt : framePromptV4)(project, kept);
  const answer = await askJson(prompt, schema, { accept, signal, retryInvalid: true });
  const has = (list) => answer[list].some((one) => words(one.name)) || kept[list].length;
  if (!has("endings") || !has("milestones")) throw { say: "AI chưa soạn được milestone. Thử lại nhé." };
  if (signal.aborted) return null;
  let notes = [];
  const done = await ctx.change(PART, (live) => {
    notes = applyFrame(live, answer, keep);
  });
  return done ? notes : null;
}

function item(ctx, milestone) {
  const { project, view } = ctx;
  const { id } = milestone;
  const old = isLegacyEditing(project);
  const proofs = provedBy(project, milestone).length;
  const found = problems(project, milestone);
  const count = !old
    ? `<span>${CHECKED[milestone.check?.name] ?? ""}</span>`
    : proofs
      ? `<span>${proofs} tiêu chí chấm</span>`
      : "<em>Chưa có tiêu chí chấm</em>";
  const how = old
    ? ""
    : `${select(`milestones-${id}-check`, "Cách kiểm", "check", { ...(measured(milestone) ? {} : { "": "Chọn cách kiểm" }), ...CHECKED }, milestone.check?.name ?? "")}<p class="hint milestones-how">${HOW[milestone.check?.name] ?? ""}</p>`;
  return `<li class="milestones-item"><details id="milestones-item-${id}"${view.open === id ? " open" : ""}><summary><b data-live="milestones.${id}.name">${esc(named(milestone, "Milestone chưa có tên"))}</b><span class="side">${count}${found.length ? "<em>Còn thiếu</em>" : ""}</span><span class="more-of" data-live="milestones.${id}.duty">${esc(milestone.duty)}</span></summary>
    <div class="paper rows-inside" data-milestone="${id}">
      ${proofs || !old ? "" : '<p class="criteria-need">Chưa có tiêu chí nào chấm milestone này. Thêm tiêu chí hoặc gắn một tiêu chí bên dưới vào nó.</p>'}
      ${field(ctx, `milestones.${id}.name`, "Tên milestone", { single: true })}
      ${each(Object.entries(FIELDS), ([name, label]) => field(ctx, `milestones.${id}.${name}`, `${label}${!old && name === "outside" ? " (có thể để trống)" : ""}`, { rows: 1 }))}
      ${checklist(`milestones-${id}`, "Cần đạt khi kết thúc bằng", "ending", project.endings.map((one) => [one.id, named(one, "Cách chưa có tên")]), milestone.endings)}
      ${how}
      <button type="button" class="quiet" data-act="drop-milestone" data-v="${id}">Bỏ milestone này</button>
    </div></details></li>`;
}

function endingRows(ctx) {
  const { endings } = ctx.project;
  const row = (one) =>
    `<li>${field(ctx, `endings.${one.id}.name`, `Cách kết thúc ${endings.indexOf(one) + 1}`, { single: true })}<button type="button" class="quiet" data-act="drop-ending" data-v="${one.id}" aria-label="Bỏ cách kết thúc ${esc(one.name)}"${endings.length > 1 ? "" : " disabled"}>Bỏ</button></li>`;
  return endings.length ? `<ul class="milestones-endings paper">${each(endings, row)}</ul>` : nothing("Chưa có cách kết thúc nào.");
}

export default {
  started: (project) => project.milestones.length > 0,
  missing({ project }) {
    if (!project.milestones.length) return ["milestone"];
    const found = project.endings.flatMap((one) => (blank(one.name) ? ["tên cách kết thúc"] : []));
    for (const one of project.milestones) {
      const name = `milestone "${named(one, "chưa có tên")}"`;
      if (isLegacyEditing(project) && !provedBy(project, one).length) found.push(`tiêu chí cho ${name}`);
      const own = problems(project, one);
      if (own.length) found.push(`${own.join(", ")} của ${name}`);
    }
    return short([...new Set(found)]);
  },
  draw(ctx) {
    const { project, view } = ctx;
    const old = isLegacyEditing(project);
    const none = !project.milestones.length && !criteriaOf(project).length;
    const why = !project.approved.contract
      ? '<p class="criteria-hint">Duyệt đặc tả nghiệp vụ ở bước 1 rồi AI mới soạn được.</p>'
      : "";
    const first = none
      ? `<div class="milestones-first"><p>AI soạn cách kết thúc, milestone và ${old ? "tiêu chí chấm" : "điều cấm"} từ đặc tả đã duyệt. Bạn đọc, sửa rồi duyệt.</p>${draftButton(ctx, "draft", "AI soạn bản nháp", true)}${why}</div>`
      : why;
    const endings = `${endingRows(ctx)}<div class="criteria-acts"><button type="button" class="quiet" data-act="add-ending">Thêm cách kết thúc</button></div>`;
    const list = project.milestones.length ? `<ul class="rows">${each(project.milestones, (one) => item(ctx, one))}</ul>` : nothing("Chưa có milestone nào.");
    const milestones = `${list}<div class="criteria-acts"><button type="button" class="quiet" data-act="add-milestone">Thêm milestone</button>${none ? "" : draftButton(ctx, "redraft", "AI soạn lại milestone")}</div>`;
    return `${renewal(ctx)}${first}${statusBox(ctx, "draft")}${fixedLine(view.notes)}
      ${group("Cách kết thúc hợp lệ", endings, "Dừng lại hỏi đúng lúc cũng là hoàn thành.")}
      ${group("Milestone", milestones, old ? "Việc bắt buộc phải đạt. Milestone nào cũng cần ít nhất một tiêu chí chấm." : "Việc phải làm được trong lúc làm, tính vào Process Adherence.")}`;
  },
  input(ctx, element) {
    const path = element.dataset.field;
    if (!path) return;
    const section = element.closest("[data-step]");
    for (const one of section.querySelectorAll(`[data-live="${CSS.escape(path)}"]`)) one.textContent = element.value;
  },
  async change(ctx, element) {
    const root = element.closest("[data-milestone]");
    const { choice } = element.dataset;
    if (!root || !["ending", "check"].includes(choice)) return;
    const milestone = ctx.project.milestones.find((one) => one.id === root.dataset.milestone);
    if (choice === "check") {
      if (!element.value) return;
      const kept = await ctx.change(PART, (project) => {
        milestone.check = { name: element.value };
        openAllByDefault(project);
        touch(project, `milestones.${milestone.id}.name`);
      });
      if (!kept) ctx.redraw();
      return;
    }
    const { value, checked } = element;
    if (!checked && milestone.endings.length <= 1) {
      toast("Milestone phải cần ở ít nhất một cách kết thúc.");
      ctx.redraw();
      return;
    }
    const done = await ctx.change(PART, (project) => {
      milestone.endings = project.endings
        .map((one) => one.id)
        .filter((id) => (id === value ? checked : milestone.endings.includes(id)));
      if (!isLegacyEditing(project)) openAllByDefault(project);
      touch(project, `milestones.${milestone.id}.name`);
    });
    if (!done) ctx.redraw();
  },
  actions: {
    renew,
    async draft(ctx) {
      if (busy(ctx)) return;
      const old = isLegacyEditing(ctx.project);
      const keep = await askKeep(ctx, ["endings", "milestones", old ? "criteria" : "forbidden"]);
      ctx.view.notes = [];
      await ctx.task("draft", "AI đang soạn cách kết thúc và milestone", async (signal, say) => {
        const frame = await draftFrame(ctx, keep, signal);
        if (!frame) return;
        ctx.view.notes = frame;
        if (!old) return;
        say("AI đang soạn tiêu chí chấm");
        const rest = await draftCriteria(ctx, keep, signal);
        if (rest) ctx.view.notes = [...frame, ...rest];
      });
    },
    async redraft(ctx) {
      const keep = await askKeep(ctx, isLegacyEditing(ctx.project) ? ["endings", "milestones"] : ["endings", "milestones", "forbidden"]);
      ctx.view.notes = [];
      await ctx.task("draft", "AI đang soạn cách kết thúc và milestone", async (signal) => {
        ctx.view.notes = (await draftFrame(ctx, keep, signal)) ?? [];
      });
    },
    async "add-ending"(ctx) {
      await ctx.change(PART, (project) => {
        const before = project.endings.map((one) => one.id);
        project.endings.push({ id: nextId(project.endings, "K"), name: "" });
        relink(project, before, [...project.milestones, ...criteriaOf(project)]);
      });
    },
    async "drop-ending"(ctx, id) {
      const ending = ctx.project.endings.find((one) => one.id === id);
      const sure = await ctx.confirm({
        title: "Bỏ cách kết thúc này?",
        text: `${named(ending, "Cách chưa có tên")}. Milestone${isLegacyEditing(ctx.project) ? " và tiêu chí" : ""} chỉ dùng cách này sẽ chuyển sang mọi cách còn lại.`,
        yes: "Bỏ",
      });
      if (!sure) return;
      await ctx.change(PART, (project) => {
        const before = project.endings.map((one) => one.id);
        removeItem(project, "endings", id);
        const items = [...project.milestones, ...criteriaOf(project)];
        for (const one of items) one.endings = one.endings.filter((own) => own !== id);
        relink(
          project,
          before.filter((own) => own !== id),
          items,
        );
      });
    },
    async "add-milestone"(ctx) {
      await ctx.change(PART, (project) => {
        const id = nextId(project.milestones, "M");
        const endings = project.endings.map((one) => one.id);
        const check = isLegacyEditing(project) ? {} : { check: { name: DEFAULT_CHECK } };
        project.milestones.push({ id, name: "", duty: "", proof: "", outside: "", endings, ...check });
        ctx.view.open = id;
      });
    },
    async "drop-milestone"(ctx, id) {
      const milestone = ctx.project.milestones.find((one) => one.id === id);
      const sure = await ctx.confirm({ title: "Bỏ milestone này?", text: named(milestone, "Milestone chưa có tên"), yes: "Bỏ" });
      if (!sure) return;
      await ctx.change(PART, (project) => {
        removeItem(project, "milestones", id);
        for (const one of criteriaOf(project)) one.milestones = one.milestones.filter((own) => own !== id);
      });
    },
  },
};
