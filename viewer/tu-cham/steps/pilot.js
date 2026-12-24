import { empty } from "../frame.js";

export default {
  started: (project) => Boolean(project.pilot),
  missing: ({ project }) => (project.pilot ? [] : ["chấm thử"]),
  draw: ({ project }) => (project.pilot ? "" : empty("Chưa chấm thử.")),
};
