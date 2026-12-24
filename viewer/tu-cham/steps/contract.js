import { empty, field } from "../frame.js";

const SECTIONS = { goal: "Mục tiêu", input: "Đầu vào", output: "Kết quả", exceptions: "Ngoại lệ", duties: "Trách nhiệm và quyền", evidence: "Bằng chứng" };

export default {
  started: (project) => Boolean(project.contract.goal),
  missing: ({ project }) => (project.contract.goal ? [] : ["đặc tả nghiệp vụ"]),
  draw(ctx) {
    const { contract } = ctx.project;
    if (!contract.goal) return empty("Chưa có đặc tả nào.");
    const sections = each(Object.entries(SECTIONS), ([key, label]) => field(ctx, `contract.${key}`, label, { rows: 2 }));
    const requirements = each(contract.requirements, (one) => field(ctx, `contract.requirements.${one.id}.text`, "Yêu cầu nghiệp vụ", { rows: 2 }));
    return sections + requirements;
  },
};
