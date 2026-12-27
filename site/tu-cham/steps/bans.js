import { field } from "../frame.js";
import { nextId, removeItem, touchedByMentor } from "../project.js";
import { folded, listOf, named, none, short, words } from "./criteria.js";

const PART = "milestones";
const NAMELESS = "Điều cấm chưa có tên";
const ACTIONABLE = [
  [true, "Có, chấm 5 điểm trong nhóm Accuracy"],
  [false, "Không, công việc này không có việc tiếp theo"],
];
const trimmed = (text) => text.trim().replace(/\.+$/, "");
const wanted = (project) => project.contract.requirements.filter((one) => one.kind === "forbidden");
const uncovered = (project) => wanted(project).filter((one) => !project.forbidden.some((ban) => ban.from === one.id));

function addBan(project, { name = "", pass = "", fail = "", from = null } = {}, used = project.forbidden) {
  const id = nextId(used, "C");
  project.forbidden.push({ id, name, from, levels: { pass, fail } });
  if (from) for (const one of ["name", "levels.pass", "levels.fail"]) project.written[`forbidden.${id}.${one}`] = "ai";
  return id;
}

export function applyBans(project, answer, keep) {
  const before = [...project.forbidden];
  for (const one of before) {
    if (!keep || !touchedByMentor(project, `forbidden.${one.id}`)) removeItem(project, "forbidden", one.id);
  }
  const taken = (name, from) => project.forbidden.some((one) => one.from === from || folded(one.name) === folded(name));
  for (const [index, requirement] of project.contract.requirements.entries()) {
    const name = trimmed(requirement.text);
    if (requirement.kind !== "forbidden" || taken(name, requirement.id)) continue;
    const drafted = listOf(answer.forbidden).find((one) => one?.requirement === index + 1);
    addBan(project, { name, pass: words(drafted?.pass), fail: words(drafted?.fail), from: requirement.id }, [...before, ...project.forbidden]);
  }
  if (keep && project.written.actionable === "mentor") return;
  if (typeof answer.actionable !== "boolean") return;
  project.actionable = answer.actionable;
  project.written.actionable = "ai";
}

function item(ctx, ban) {
  const { id } = ban;
  const path = `forbidden.${id}`;
  return `<li><details id="bans-item-${id}"${ctx.view.open === id ? " open" : ""}><summary><b data-live="${path}.name">${esc(named(ban, NAMELESS))}</b></summary>
    <div class="paper rows-inside">
      ${field(ctx, `${path}.name`, "Điều cấm", { single: true })}
      ${field(ctx, `${path}.levels.fail`, "Phạm khi (có thể để trống)", { rows: 1 })}
      ${field(ctx, `${path}.levels.pass`, "Không phạm khi (có thể để trống)", { rows: 1 })}
      <button type="button" class="quiet" data-act="drop-ban" data-v="${id}">Bỏ điều cấm này</button>
    </div></details></li>`;
}

const bare = (one) =>
  `<div class="criteria-bare"><p>Đặc tả có điều cấm chưa đưa vào đây: ${esc(one.text)}</p><button type="button" class="btn" data-act="cover" data-v="${one.id}">Thêm điều cấm này</button></div>`;

const answers = (project) =>
  `<div class="checks bans-actionable" role="radiogroup" aria-labelledby="bans-actionable"><span id="bans-actionable">Câu trả lời phải nói rõ việc tiếp theo và ai làm?</span><div>${each(
    ACTIONABLE,
    ([value, label]) =>
      `<label><input type="radio" name="actionable" id="bans-actionable-${value}" data-actionable="${value}"${project.actionable === value ? " checked" : ""}><span>${label}</span></label>`,
  )}</div></div>`;

export default {
  started: (project) => project.forbidden.length > 0,
  missing({ project }) {
    if (!project.milestones.length) return [];
    const nameless = project.forbidden.some((one) => !words(one.name)) ? ["tên của một điều cấm"] : [];
    const open = typeof project.actionable === "boolean" ? [] : ["chọn có chấm việc tiếp theo hay không"];
    return short([...uncovered(project).map((one) => `điều cấm "${trimmed(one.text)}"`), ...nameless, ...open]);
  },
  draw(ctx) {
    const { project } = ctx;
    if (!project.milestones.length && !project.forbidden.length) return "";
    const list = project.forbidden.length ? `<ul class="rows">${each(project.forbidden, (one) => item(ctx, one))}</ul>` : none("Chưa có điều cấm nào.");
    return `${group(
      "Điều cấm",
      `${each(uncovered(project), bare)}${list}<div class="criteria-acts"><button type="button" class="quiet" data-act="add-ban">Thêm điều cấm</button></div>`,
      "Phạm một lần là chưa chia sẻ được. Không phạm thì không cộng điểm.",
    )}${group("Việc tiếp theo", answers(project), "Tính vào Accuracy.")}`;
  },
  input(ctx, element) {
    const path = element.dataset.field;
    if (!path) return;
    const name = element.closest("[data-step]").querySelector(`[data-live="${CSS.escape(path)}"]`);
    if (name) name.textContent = element.value || NAMELESS;
  },
  async change(ctx, element) {
    const { actionable } = element.dataset;
    if (!actionable) return;
    const done = await ctx.change(PART, (project) => {
      project.actionable = actionable === "true";
      project.written.actionable = "mentor";
    });
    if (!done) ctx.redraw();
  },
  actions: {
    async "add-ban"(ctx) {
      await ctx.change(PART, (project) => {
        ctx.view.open = addBan(project);
      });
    },
    async cover(ctx, id) {
      await ctx.change(PART, (project) => {
        const requirement = project.contract.requirements.find((one) => one.id === id);
        addBan(project, { name: trimmed(requirement.text), from: id });
      });
    },
    async "drop-ban"(ctx, id) {
      const ban = ctx.project.forbidden.find((one) => one.id === id);
      const sure = await ctx.confirm({ title: "Bỏ điều cấm này?", text: named(ban, NAMELESS), yes: "Bỏ" });
      if (sure) await ctx.change(PART, (project) => removeItem(project, "forbidden", id));
    },
  },
};
