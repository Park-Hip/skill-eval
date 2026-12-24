import { empty, field } from "../frame.js";

export default {
  started: (project) => project.milestones.length > 0,
  missing: ({ project }) => (project.milestones.length ? [] : ["milestone"]),
  draw: (ctx) =>
    ctx.project.milestones.length
      ? each(ctx.project.milestones, (one) => field(ctx, `milestones.${one.id}.name`, "Milestone", { single: true }))
      : empty("Chưa có milestone nào."),
};
