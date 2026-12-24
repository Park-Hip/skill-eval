import { empty } from "../frame.js";

export default {
  started: (project) => project.criteria.length > 0,
  missing: ({ project }) => (project.criteria.length ? [] : ["tiêu chí chấm"]),
  draw: ({ project }) =>
    project.criteria.length
      ? `<h2>Tiêu chí chấm</h2><ul class="plain">${each(project.criteria, (one) => `<li>${esc(one.name)}</li>`)}</ul>`
      : empty("Chưa có tiêu chí nào."),
};
