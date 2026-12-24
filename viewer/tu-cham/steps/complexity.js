import { askJson } from "../ask.js";
import { field } from "../frame.js";
import { draftByAi, touchedByMentor } from "../project.js";
import { DIMENSION, LEVEL, complexityPrompt } from "./complexity-prompt.js";
import { mayOverwrite } from "./contract.js";

function merge(project, made, overwrite) {
  for (const id of Object.keys(DIMENSION)) {
    let one = project.dimensions.find((other) => other.id === id);
    if (!one) project.dimensions.push((one = { id, levels: { easy: "", medium: "", hard: "" } }));
    for (const level of Object.keys(LEVEL)) {
      const path = `dimensions.${id}.levels.${level}`;
      if (overwrite || !touchedByMentor(project, path)) draftByAi(project, path, made[id][level].trim());
    }
  }
}

function button(ctx, label, kind) {
  const off = !ctx.canAsk || !ctx.project.approved.contract || ctx.running("complexity") ? " disabled" : "";
  return `${ctx.status("complexity")}<div class="row complexity-row"><button type="button" class="${kind}" data-act="draft" data-ai${off}>${label}</button></div>`;
}

const waiting = 'Cần <a href="#tu-cham-buoc-1">duyệt đặc tả</a> trước khi AI soạn.';

function dimension(ctx, one) {
  const level = ([key, name]) => field(ctx, `dimensions.${one.id}.levels.${key}`, name, { rows: 3 });
  return `<div class="block"><h2>${DIMENSION[one.id]}</h2><div class="complexity-levels">${each(Object.entries(LEVEL), level)}</div></div>`;
}

export default {
  started: (project) => project.dimensions.length > 0,
  missing: ({ project }) => (project.dimensions.length ? [] : ["năm chiều phức tạp"]),
  draw(ctx) {
    const { dimensions, approved } = ctx.project;
    if (!dimensions.length) {
      return approved.contract ? button(ctx, "AI xếp độ phức tạp", "run") : `<p class="empty">${waiting}</p>`;
    }
    const note = approved.contract ? "Xem, sửa nếu thấy sai. Bước này không cần duyệt." : waiting;
    return `<p class="complexity-say">${note}</p>${button(ctx, "AI soạn lại", "btn")}${each(dimensions, (one) => dimension(ctx, one))}`;
  },
  actions: {
    async draft(ctx) {
      if (!ctx.project.approved.contract) return;
      const overwrite = await mayOverwrite(ctx, "dimensions");
      const made = await ctx.task("complexity", "AI đang xếp độ phức tạp", (signal) => {
        const { prompt, schema } = complexityPrompt(ctx.project.contract);
        return askJson(prompt, schema, { signal, retryInvalid: true });
      });
      if (made === undefined) return;
      await ctx.change(null, (project) => merge(project, made, overwrite));
    },
  },
};
