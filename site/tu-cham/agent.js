import { askText } from "./ask.js";
import { isLegacyRun } from "./project.js";

const FILE_LIMITS = { count: 20, size: 100_000 };

const ROLE = "Bạn là trợ lý. Hãy làm việc người dùng nhờ dưới đây.";
const RESULT_BYTES = 30_000;
const PARTS_SAID =
  "Nội dung dài được chia thành nhiều phần: khi kết quả có parts, gọi lại với part từ 2 đến parts để đọc đủ, có thể gọi nhiều phần cùng lúc.";

const TRACED_TOOLS = "Bạn có công cụ để mở tệp dữ liệu (open_file), cộng số (add_up) và ghi một ghi chú ngắn (note). Khi cần cộng các số, hãy dùng add_up. Khi giữ lại hoặc loại một mục, hãy ghi một note kèm lý do. Người dùng chỉ đọc câu trả lời, không thấy các ghi chú.";

const shape = (properties, required = Object.keys(properties)) => ({
  type: "object",
  properties,
  required,
  additionalProperties: false,
});

const NOTHING = { type: "object", properties: {}, additionalProperties: false };
const text = (description) => ({ type: "string", ...(description ? { description } : {}) });
const texts = (...names) => shape(Object.fromEntries(names.map((name) => [name, text()])));

const ADDENDS = shape({
  label: text("Tên của phép cộng."),
  items: {
    type: "array",
    description: "Các số cần cộng.",
    items: shape(
      {
        name: text("Số này là gì."),
        value: { type: "number", description: "Giá trị của số." },
        source: text("Đường dẫn tệp chứa số này, nếu số lấy từ tệp."),
      },
      ["name", "value"],
    ),
  },
});

const PART = { type: "integer", description: "Số thứ tự phần cần đọc, bắt đầu từ 1. Bỏ trống thì đọc phần 1." };
const OPENING = shape({ path: text(), part: PART }, ["path"]);
const SKILL_OPENING = shape({ part: PART }, []);

const NOTE = shape({
  item: text("Mục được ghi chú."),
  status: text("Tình trạng của mục đó."),
  reason: text("Lý do, viết ngắn gọn."),
});

const offered = (skill) => `Bạn có một skill dùng được, mới biết tên và mô tả của nó.
Muốn đọc nội dung thì gọi công cụ open_skill.
Bạn tự quyết định có mở hay không.

Tên skill: ${skill.name}
Mô tả: ${skill.description}`;

function attached(situation, traced) {
  if (traced) {
    const paths = situation.files.map((file) => `- ${file.path}`);
    return paths.length ? `Tệp dữ liệu đi kèm:\n${paths.join("\n")}` : "";
  }
  const data = situation.data?.trim();
  return data ? `Dữ liệu đi kèm:\n${data}` : "";
}

function messagesFor(situation, skill, traced) {
  const role = [ROLE, traced && TRACED_TOOLS, skill && offered(skill)];
  return [
    { role: "user", content: role.filter(Boolean).join("\n\n") },
    { role: "user", content: [situation.prompt, attached(situation, traced)].filter(Boolean).join("\n\n") },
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

const weight = (value) => new TextEncoder().encode(JSON.stringify(value)).length;

function partsOf(content, files) {
  const whole = files ? { content, files } : { content };
  if (weight(whole) <= RESULT_BYTES) return [whole];
  const empty = () => ({ content: "", ...(files ? { files: [] } : {}) });
  const frame = weight({ ...empty(), part: 1_000_000, parts: 1_000_000 });
  const pages = [empty()];
  let used = frame;
  const place = (cost) => {
    if (used + cost > RESULT_BYTES) {
      pages.push(empty());
      used = frame;
    }
    used += cost;
    return pages.at(-1);
  };
  for (const character of content) place(weight(character) - 2).content += character;
  for (const path of files ?? []) place(weight(path) + 1).files.push(path);
  return pages.map((page, index) => ({ ...page, part: index + 1, parts: pages.length }));
}

function partOf(pages, part = 1) {
  if (Number.isInteger(part) && part >= 1 && part <= pages.length) return pages[part - 1];
  return { error: `Không có phần này. part phải là số nguyên từ 1 đến ${pages.length}.`, parts: pages.length };
}

function missingFile(files) {
  const listed = { error: "Không có tệp này.", files };
  return weight(listed) <= RESULT_BYTES ? listed : { error: listed.error };
}

function pagedSkillTools(skill, record) {
  const files = skill.files ?? [];
  const paths = files.map((file) => file.path);
  const opening = (pages, part) => {
    const found = partOf(pages, part);
    if (!found.error) record.opened = true;
    return found;
  };
  const open = {
    name: "open_skill",
    description: `Đọc nội dung của skill ${skill.name}. ${PARTS_SAID}`,
    inputSchema: SKILL_OPENING,
    execute: (input) => opening(partsOf(skill.body, paths), input?.part),
  };
  if (!files.length) return [open];
  const read = {
    name: "read_skill_file",
    description: `Đọc một tệp đi kèm skill ${skill.name}. ${PARTS_SAID}`,
    inputSchema: OPENING,
    execute: (input) => {
      const file = files.find((one) => one.path === input?.path);
      return file ? opening(partsOf(file.text), input.part) : missingFile(paths);
    },
  };
  return [open, read];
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

function fileOpener(situation) {
  const paths = situation.files.map((file) => file.path);
  return {
    name: "open_file",
    description: `Mở một tệp dữ liệu đi kèm công việc và đọc nội dung của tệp. ${PARTS_SAID}`,
    inputSchema: OPENING,
    execute: (input) => {
      const file = situation.files.find((one) => one.path === input?.path);
      return file ? partOf(partsOf(file.text), input.part) : missingFile(paths);
    },
  };
}

const filled = (value) => typeof value === "string" && value.trim() !== "";

function decimal(value) {
  const [, whole, fraction = "", exponent = "0"] = /^(-?\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(String(value));
  return { digits: BigInt(whole + fraction), places: fraction.length - Number(exponent) };
}

function written(digits, places) {
  const sign = digits < 0n ? "-" : "";
  const all = String(digits < 0n ? -digits : digits).padStart(places + 1, "0");
  const whole = all.slice(0, all.length - places);
  const fraction = all.slice(all.length - places).replace(/0+$/, "");
  return `${sign}${whole}${fraction ? `.${fraction}` : ""}`;
}

function exactSum(values) {
  const terms = values.map(decimal);
  const places = Math.max(0, ...terms.map((one) => one.places));
  const digits = terms.reduce((sum, one) => sum + one.digits * 10n ** BigInt(places - one.places), 0n);
  return written(digits, places);
}

function asNumber(exact) {
  const near = Number(exact);
  return Number.isFinite(near) && exactSum([near]) === exact ? near : exact;
}

function addUp(input) {
  const items = input?.items;
  if (!filled(input?.label)) return { error: "Thiếu tên của phép cộng." };
  if (!Array.isArray(items) || !items.length) return { error: "Thiếu danh sách các số cần cộng." };
  const wrong = items.findIndex(
    (one) => !filled(one?.name) || !Number.isFinite(one.value) || (one.source !== undefined && typeof one.source !== "string"),
  );
  if (wrong >= 0) return { error: `Mục thứ ${wrong + 1} phải có name là chữ, value là số và source (nếu ghi) là chữ.` };
  return { total: asNumber(exactSum(items.map((one) => one.value))) };
}

const ADDER = { name: "add_up", description: "Cộng các số và trả về tổng.", inputSchema: ADDENDS, execute: addUp };

const NOTER = {
  name: "note",
  description: "Ghi lại một ghi chú ngắn về một mục trong công việc.",
  inputSchema: NOTE,
  execute: (input) =>
    ["item", "status", "reason"].every((name) => filled(input?.[name]))
      ? { saved: true }
      : { error: "Ghi chú phải có đủ item, status và reason." },
};

const copied = (value) => (value === undefined ? null : structuredClone(value));

const traceInto = (trace) => (tool) => ({
  ...tool,
  execute: (input) => {
    const entry = { n: trace.length + 1, tool: tool.name, input: null, output: null, ms: 0 };
    trace.push(entry);
    const began = performance.now();
    try {
      entry.input = copied(input);
      const output = tool.execute(input);
      entry.output = copied(output);
      return output;
    } catch (error) {
      entry.output = { error: String(error?.message ?? error) };
      throw error;
    } finally {
      entry.ms = Math.round(performance.now() - began);
    }
  },
});

export async function answerTrial(project, situation, way, { signal } = {}) {
  const skill = way === "none" ? null : project.skills.find((one) => one.id === way);
  if (skill === undefined) throw new Error(`no skill for way ${way}`);
  const traced = !isLegacyRun({ frozen: project });
  let record;
  let calls = 0;
  const tools = () => {
    const own = { opened: skill ? false : null, files: new Map(), trace: [], started: performance.now() };
    record = own;
    calls++;
    const reading = skill ? (traced ? pagedSkillTools : skillTools)(skill, own) : [];
    const writing = project.makes_files ? [writer(own)] : [];
    if (!traced) return [...reading, ...writing];
    return [fileOpener(situation), ADDER, NOTER, ...writing, ...reading].map(traceInto(own.trace));
  };
  const result = (answer, cut_short, model) => ({
    answer,
    files: [...record.files].map(([path, text]) => ({ path, text })),
    cut_short,
    opened: record.opened,
    ...(traced ? { trace: structuredClone(record.trace) } : {}),
    model,
    ms: Math.round(performance.now() - record.started),
    calls,
  });
  try {
    const reply = await askText(messagesFor(situation, skill, traced), { model: project.model, tools, signal });
    return result(reply.text, reply.truncated, reply.modelApplied);
  } catch (error) {
    if (error?.code === "empty_completion") return result(error.text ?? "", false, null);
    throw error?.code ? { ...error, calls } : error;
  }
}
