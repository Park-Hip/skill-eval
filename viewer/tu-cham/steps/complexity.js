import { empty } from "../frame.js";

const DIMENSION = { steps: "Số bước", branches: "Nhánh và phụ thuộc", missing: "Thông tin thiếu", systems: "Số hệ thống", changes: "Biến động trạng thái" };
const LEVEL_WORD = { easy: "Dễ", medium: "Vừa", hard: "Khó" };

export default {
  started: (project) => project.dimensions.length > 0,
  missing: ({ project }) => (project.dimensions.length ? [] : ["năm chiều phức tạp"]),
  draw({ project }) {
    if (!project.dimensions.length) return empty("Chưa xếp độ phức tạp.");
    const levels = (one) => each(Object.entries(LEVEL_WORD), ([level, name]) => `<p><b>${name}:</b> ${esc(one.levels[level])}</p>`);
    return `<ul class="plain">${each(project.dimensions, (one) => `<li><h2>${DIMENSION[one.id]}</h2>${levels(one)}</li>`)}</ul>`;
  },
};
