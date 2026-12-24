import { empty, field } from "../frame.js";

export default {
  started: (project) => project.situations.length > 0,
  missing: ({ project }) => (project.situations.length ? [] : ["tình huống"]),
  draw(ctx) {
    if (!ctx.project.situations.length) return empty("Chưa có tình huống nào.");
    return each(ctx.project.situations, (one) => {
      const path = `situations.${one.id}`;
      return `<div class="block">${field(ctx, `${path}.title`, "Tên tình huống", { single: true })}${field(ctx, `${path}.prompt`, "Người dùng hỏi", { rows: 2 })}${field(ctx, `${path}.answer`, "Đáp án", { rows: 2 })}</div>`;
    });
  },
};
