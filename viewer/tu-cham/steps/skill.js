import { empty } from "../frame.js";

export default {
  started: (project) => project.skills.length > 0,
  missing: ({ project }) => (project.skills.length ? [] : ["skill"]),
  draw: ({ project }) =>
    project.skills.length
      ? `<ul class="plain">${each(project.skills, (skill) => `<li><h2>${esc(skill.name)}</h2><p>${esc(skill.description)}</p></li>`)}</ul>`
      : empty("Chưa có skill nào."),
};
