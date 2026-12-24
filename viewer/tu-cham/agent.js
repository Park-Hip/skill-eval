import { askText } from "./ask.js";

export const FILE_LIMITS = { count: 20, size: 100_000 };

const ROLE = "Bạn là trợ lý. Hãy làm việc người dùng nhờ dưới đây.";
const NOTHING = { type: "object", properties: {}, additionalProperties: false };

const texts = (...names) => ({
  type: "object",
  properties: Object.fromEntries(names.map((name) => [name, { type: "string" }])),
  required: names,
  additionalProperties: false,
});

const offered = (skill) => `Bạn có một skill dùng được, mới biết tên và mô tả của nó.
Muốn đọc nội dung thì gọi công cụ open_skill.
Bạn tự quyết định có mở hay không.

Tên skill: ${skill.name}
Mô tả: ${skill.description}`;

function messagesFor(situation, skill) {
  const data = situation.data?.trim();
  return [
    { role: "user", content: skill ? `${ROLE}\n\n${offered(skill)}` : ROLE },
    { role: "user", content: data ? `${situation.prompt}\n\nDữ liệu đi kèm:\n${data}` : situation.prompt },
  ];
}

function safePath(given) {
  const path = String(given ?? "")
    .trim()
    .replaceAll("\\", "/");
  if (!path || path.length > 200 || path.startsWith("/") || /^[a-z]:/i.test(path)) return null;
  const parts = path.split("/").filter((part) => part && part !== ".");
  return parts.length && !parts.includes("..") ? parts.join("/") : null;
}

function writeFile(files, input) {
  const path = safePath(input?.path);
  if (!path) return { error: "Đường dẫn không dùng được. Hãy dùng đường dẫn tương đối, không có '..'." };
  if (typeof input.content !== "string") return { error: "Thiếu nội dung của tệp." };
  if (input.content.length > FILE_LIMITS.size) return { error: `Tệp dài quá ${FILE_LIMITS.size} ký tự.` };
  if (!files.has(path) && files.size >= FILE_LIMITS.count) return { error: `Chỉ được tạo ${FILE_LIMITS.count} tệp.` };
  files.set(path, input.content);
  return { saved: path };
}

function skillTools(skill, record) {
  const files = skill.files ?? [];
  const paths = files.map((file) => file.path);
  const open = {
    name: "open_skill",
    description: `Đọc nội dung của skill ${skill.name}.`,
    inputSchema: NOTHING,
    execute: () => {
      record.opened = true;
      return { content: skill.body, files: paths };
    },
  };
  if (!files.length) return [open];
  const read = {
    name: "read_skill_file",
    description: `Đọc một tệp đi kèm skill ${skill.name}.`,
    inputSchema: texts("path"),
    execute: (input) => {
      const file = files.find((one) => one.path === input?.path);
      if (!file) return { error: "Không có tệp này.", files: paths };
      record.opened = true;
      return { content: file.text };
    },
  };
  return [open, read];
}

const writer = (record) => ({
  name: "write_file",
  description: "Tạo một tệp chữ để giao cho người dùng. Ghi lại cùng đường dẫn thì bản sau thay bản trước.",
  inputSchema: texts("path", "content"),
  execute: (input) => writeFile(record.files, input),
});

export async function answerTrial(project, situation, way, { signal } = {}) {
  const skill = way === "none" ? null : project.skills.find((one) => one.id === way);
  if (skill === undefined) throw new Error(`no skill for way ${way}`);
  let record;
  let calls = 0;
  const tools = () => {
    const own = { opened: skill ? false : null, files: new Map(), started: performance.now() };
    record = own;
    calls++;
    return [...(skill ? skillTools(skill, own) : []), ...(project.makes_files ? [writer(own)] : [])];
  };
  const result = (answer, cut_short, model) => ({
    answer,
    files: [...record.files].map(([path, text]) => ({ path, text })),
    cut_short,
    opened: record.opened,
    model,
    ms: Math.round(performance.now() - record.started),
    calls,
  });
  try {
    const reply = await askText(messagesFor(situation, skill), { model: project.model, tools, signal });
    return result(reply.text, reply.truncated, reply.modelApplied);
  } catch (error) {
    if (error?.code === "empty_completion") return result(error.text ?? "", false, null);
    throw error?.code ? { ...error, calls } : error;
  }
}
