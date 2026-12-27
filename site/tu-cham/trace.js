const number = (value) => {
  if (typeof value === "number") return value.toLocaleString("vi-VN", { maximumFractionDigits: 20 });
  return /^-?\d+$/.test(value) ? BigInt(value).toLocaleString("vi-VN") : esc(value ?? "");
};

const pre = (text) => (text?.trim() ? `<pre>${esc(text)}</pre>` : '<p class="soft">Nội dung trống.</p>');
const partOf = ({ part, parts } = {}) => (parts ? `, phần ${part}/${parts}` : "");
const named = (what, path) => `${what} <b>${esc(path)}</b>`;

function sumOf({ items = [] }, { total }) {
  const terms = items.map((one) => `${esc(one.name)} ${number(one.value)}`).join(" + ");
  return `<p class="tr-sum">${terms} = <b>${number(total)}</b></p>`;
}

const STEP = {
  open_file: ({ path }, output) => ({ line: named("Mở file", path) + partOf(output), more: pre(output.content), failed: named("Không mở được file", path) }),
  open_skill: (_, output) => ({ line: `Mở skill${partOf(output)}`, more: pre(output.content), failed: "Không mở được skill" }),
  read_skill_file: ({ path }, output) => ({ line: named("Đọc file kèm theo skill", path) + partOf(output), more: pre(output.content), failed: named("Không đọc được file kèm theo skill", path) }),
  write_file: ({ path }) => ({ line: named("Tạo file", path), failed: named("Không tạo được file", path) }),
  add_up: (input, output) => ({ line: named("Cộng", input.label), said: sumOf(input, output), failed: "Phép cộng bị lỗi" }),
  note: ({ item, status, reason }) => ({ line: `Ghi chú <b>${esc(item)}</b>: ${esc(status)}`, said: `<p>${esc(reason)}</p>`, failed: "Ghi chú bị lỗi" }),
};

function stepOf(entry, index) {
  const output = entry.output ?? {};
  const make = STEP[entry.tool];
  const words = make?.(entry.input ?? {}, output) ?? { line: named("Gọi công cụ", entry.tool), failed: named("Công cụ bị lỗi", entry.tool) };
  if (output.error) return `<li class="tr-failed"><div><p>${words.failed}</p><p class="tr-why">${esc(String(output.error).replaceAll("tệp", "file"))}</p></div></li>`;
  const line = words.more ? `<details class="peek" id="tr-${index}"><summary>${words.line}</summary>${words.more}</details>` : `<p>${words.line}</p>`;
  return `<li><div>${line}${words.said ?? ""}</div></li>`;
}

export function readWhole(trace, path) {
  const reads = trace
    .filter((one) => one.tool === "open_file" && one.input?.path === path && one.output && !one.output.error)
    .map((one) => one.output);
  if (reads.some((one) => !one.parts)) return true;
  return reads.length > 0 && new Set(reads.map((one) => one.part)).size === reads[0].parts;
}

export function drawTrace(trace, needs = []) {
  if (!Array.isArray(trace)) return '<p class="soft">Lượt này không ghi lại từng bước, nên chưa đo được Process Adherence.</p>';
  const unread = needs.filter((path) => !readWhole(trace, path));
  const missing = unread.length ? `<p class="tr-missing">Chưa đọc đủ file cần mở: ${esc(unread.join(", "))}</p>` : "";
  if (!trace.length) return `<p>AI trả lời luôn, không mở file và không dùng công cụ nào.</p>${missing}`;
  return `<ol class="tr" data-answer>${trace.map(stepOf).join("")}</ol>${missing}`;
}
