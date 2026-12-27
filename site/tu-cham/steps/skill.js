import { askJson } from "../ask.js";
import { errorLine } from "../frame.js";
import { MODELS, RUN } from "../project.js";
import { kindPrompt } from "./skill-prompt.js";

const MAX_SKILL_BYTES = 200 * 1024;

const SCRIPT_FILE =
  /\.(py|pyc|sh|bash|zsh|fish|js|mjs|cjs|jsx|ts|tsx|ps1|psm1|bat|cmd|rb|pl|php|lua|go|rs|java|jar|cs|c|cpp|swift|kt|r|vbs|exe|dll|so|bin|ipynb)$/i;
const SCRIPT_FOLDER = /(^|\/)scripts\//i;
export const REFUSED = {
  script: "Skill này cần chạy chương trình. Trang chỉ chấm được skill làm việc bằng chữ.",
  external: "Skill này cần gọi một hệ thống khác. Trang không gọi được hệ thống nào.",
  multi_turn: "Skill này cần trò chuyện nhiều lượt. Trang chỉ chạy một câu hỏi và một câu trả lời.",
};
const MADE = { text: "Trả lời bằng chữ", text_files: "Tạo file chữ" };
const ASKED = { name: "tên", description: "mô tả" };
const FRONT = /^\s*---[ \t]*\n([\s\S]*?)(?:^|\n)(?:---|\.\.\.)[ \t]*(?:\n|$)/;

const normalise = (text) => String(text).replace(/^\uFEFF/, "").replace(/\r\n?/g, "\n");
const size = (text) => new TextEncoder().encode(text).length;
const kilobytes = (bytes) => `${Math.ceil(bytes / 1024)} KB`;

function folded(lines) {
  let out = "";
  for (const line of lines) {
    if (!line) out += "\n";
    else out += out && !out.endsWith("\n") ? ` ${line}` : line;
  }
  return out;
}

function scalar(rest, following) {
  const block = /^([|>])[0-9+-]*(\s+#.*)?$/.exec(rest);
  if (block) {
    const indents = following.filter((line) => line.trim()).map((line) => line.length - line.trimStart().length);
    const cut = following.map((line) => line.slice(Math.min(...indents, Infinity)).trimEnd());
    return (block[1] === "|" ? cut.join("\n") : folded(cut)).trim();
  }
  const lines = [rest, ...following.map((line) => line.trim())];
  const joined = folded(lines).trim();
  const double = /^"((?:\\[\s\S]|[^"\\])*)"/.exec(joined);
  if (double) return double[1].replace(/\\(.)/g, (all, one) => ({ n: "\n", t: "\t" })[one] ?? one).trim();
  const single = /^'((?:''|[^'])*)'/.exec(joined);
  if (single) return single[1].replaceAll("''", "'").trim();
  return folded(lines.map((line) => line.replace(/(^|\s)#.*$/, "").trim())).trim();
}

export function parseSkill(text) {
  const clean = normalise(text);
  const front = FRONT.exec(clean);
  const found = { name: "", description: "", body: clean.slice(front?.[0].length ?? 0).trim() };
  const lines = front?.[1].split("\n") ?? [];
  lines.forEach((line, at) => {
    const key = /^(name|description)[ \t]*:(.*)$/.exec(line);
    if (!key) return;
    let end = at + 1;
    while (end < lines.length && (!lines[end].trim() || /^\s/.test(lines[end]))) end++;
    found[key[1]] = scalar(key[2].trim(), lines.slice(at + 1, end));
  });
  return found;
}

const scriptsIn = (paths) => paths.filter((path) => SCRIPT_FILE.test(path) || SCRIPT_FOLDER.test(path));

const shortList = (names) =>
  names.length > 6 ? `${names.slice(0, 6).join(", ")} và ${names.length - 6} file khác` : names.join(", ");

export function checkSkill(skill, paths = skill.files.map((file) => file.path)) {
  const scripts = scriptsIn([...paths].sort());
  if (scripts.length)
    return {
      code: "scripts",
      files: scripts,
      text: `Skill có file chạy được: ${shortList(scripts)}. Trang chỉ chấm được skill làm việc bằng chữ.`,
    };
  const total = [skill.name, skill.description, skill.body, ...skill.files.flatMap((file) => [file.path, file.text])]
    .map(size)
    .reduce((sum, one) => sum + one, 0);
  if (total > MAX_SKILL_BYTES) return tooLarge(total);
  const fields = Object.keys(ASKED).filter((name) => !skill[name]?.trim());
  if (fields.length)
    return {
      code: "missing",
      fields,
      text: `Thiếu ${fields.map((name) => `${ASKED[name]} (dòng ${name}:)`).join(" và ")}. Claude chỉ nhìn tên và mô tả để quyết định có mở skill hay không. Hãy điền vào đầu ô bên dưới.`,
    };
  if (!skill.body?.trim()) return { code: "empty", text: "Skill chưa có hướng dẫn nào dưới phần tên và mô tả." };
  return null;
}

function tooLarge(total) {
  return {
    code: "large",
    text: `Skill nặng ${kilobytes(total)}, quá giới hạn ${kilobytes(MAX_SKILL_BYTES)}. Hãy bỏ bớt file hoặc rút gọn.`,
  };
}

function clashOf(skill, other) {
  if (!other) return null;
  const whole = (one) => JSON.stringify([one.body, one.files.map((file) => [file.path, file.text]).sort()]);
  if (whole(skill) === whole(other)) return "Hai skill giống hệt nhau. Hãy đưa một skill khác để so.";
  const name = (one) => plain(one.name).toLowerCase();
  return name(skill) === name(other) ? "Hai skill trùng tên. Hãy đổi dòng name của một skill." : null;
}

export async function classifySkill(skill, { signal } = {}) {
  const all = plain([skill.description, skill.body, ...skill.files.map((file) => file.text)].join("\n"));
  const { prompt, schema } = kindPrompt(skill);
  let answer;
  for (let attempt = 0; attempt < 2; attempt++) {
    const input = attempt
      ? `${prompt}\n\nLần trước câu bạn chép không có trong skill. Hãy chép đúng nguyên văn.`
      : prompt;
    const value = await askJson(input, schema, { signal, retryInvalid: true });
    const quote = value.quote.trim();
    answer = {
      kind: value.kind,
      quote,
      reason: value.reason,
      refused: Object.hasOwn(REFUSED, value.kind),
      proven: Boolean(plain(quote)) && all.includes(plain(quote)),
    };
    if (!answer.refused || answer.proven) break;
  }
  return answer;
}

export const refusalLine = (answer) => `${REFUSED[answer.kind]} Câu trong skill: "${plain(answer.quote)}"`;

const slotOf = ({ project, view }) => (project.skills.length ? (view.open ?? null) : "a");

function forget({ view, project, save }) {
  for (const key of ["draft", "files", "left", "problem", "doubt"]) delete view[key];
  if (!project.pasting) return;
  delete project.pasting;
  save();
}

function hold(ctx) {
  const { view, project } = ctx;
  project.pasting = { slot: slotOf(ctx), text: view.draft ?? "", files: view.files ?? [] };
  ctx.save();
}

function recall({ view, project }) {
  if (view.draft !== undefined || !project.pasting) return;
  view.draft = project.pasting.text;
  view.files = project.pasting.files;
  view.open = project.pasting.slot;
}

async function apply(ctx, slot, skill, kind) {
  const left = ctx.view.left ?? [];
  const done = await ctx.change(RUN, (project) => {
    const one = { id: slot, ...skill, kind };
    const at = project.skills.findIndex((other) => other.id === slot);
    if (at < 0) project.skills.push(one);
    else project.skills[at] = one;
    project.makes_files = project.skills.some((other) => other.kind === "text_files");
  });
  if (!done) return;
  forget(ctx);
  ctx.view.open = null;
  ctx.view.skipped = { ...ctx.view.skipped, [slot]: left };
  ctx.redraw();
}

function refuse(ctx, problem) {
  ctx.view.problem = problem;
  ctx.redraw();
}

async function submit(ctx) {
  const { view, project } = ctx;
  const slot = slotOf(ctx);
  delete view.doubt;
  delete view.problem;
  const skill = { ...parseSkill(view.draft ?? ""), files: view.files ?? [] };
  const wrong = checkSkill(skill);
  if (wrong) {
    if (wrong.code === "missing") view.draft = withBlanks(view.draft ?? "", wrong.fields);
    return refuse(ctx, wrong.text);
  }
  const clash = clashOf(
    skill,
    project.skills.find((one) => one.id !== slot),
  );
  if (clash) return refuse(ctx, clash);
  const answer = await ctx.task("read", "AI đang đọc skill", (signal) => classifySkill(skill, { signal }));
  if (answer === undefined) return;
  if (!answer.refused) return apply(ctx, slot, skill, answer.kind);
  if (answer.proven) return refuse(ctx, refusalLine(answer));
  view.doubt = { skill, kind: answer.kind };
  ctx.redraw();
}

export function withBlanks(text, fields) {
  const clean = normalise(text);
  const front = FRONT.exec(clean);
  const blank = (name) => `${name}: `;
  if (!front) return `---\n${Object.keys(ASKED).map(blank).join("\n")}\n---\n\n${clean}`;
  const kept = front[1].split("\n").filter((line) => !fields.some((name) => line.trim() === `${name}:`));
  const lines = [...fields.map(blank), ...kept].join("\n").trimEnd();
  return `---\n${lines}\n---\n${clean.slice(front[0].length)}`;
}

async function textOf(file) {
  const head = new Uint8Array(await file.slice(0, 8192).arrayBuffer());
  if (head.includes(0)) return { why: "không phải file chữ" };
  if (file.size > MAX_SKILL_BYTES) return { large: file.size };
  try {
    const text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
    return text.includes("\0") ? { why: "không phải file chữ" } : { text: normalise(text) };
  } catch {
    return { why: "không phải chữ UTF-8" };
  }
}

const depth = (path) => path.split("/").length;

export async function readSkillFiles(chosen) {
  const all = chosen.map((file) => ({ file, path: file.webkitRelativePath || file.name }));
  const named = all.filter((one) => /(^|\/)skill\.md$/i.test(one.path)).sort((a, b) => depth(a.path) - depth(b.path));
  const main = named[0] ?? (all.length === 1 && /\.(md|txt)$/i.test(all[0].path) ? all[0] : null);
  if (!main) return { problem: "Không thấy file SKILL.md. Hãy chọn thư mục hoặc các file có SKILL.md." };
  if (named[1] && depth(named[1].path) === depth(main.path))
    return { problem: "Có nhiều file SKILL.md. Hãy chọn thư mục của một skill." };
  const root = main.path.slice(0, main.path.lastIndexOf("/") + 1);
  const left = [];
  const inside = [];
  for (const one of all) {
    if (one === main) continue;
    if (!one.path.startsWith(root)) left.push({ path: one.path, why: "ngoài thư mục của skill" });
    else if (/(^|\/)\./.test(one.path.slice(root.length))) left.push({ path: one.path.slice(root.length), why: "file ẩn" });
    else inside.push({ file: one.file, path: one.path.slice(root.length) });
  }
  const scripts = scriptsIn(inside.map((one) => one.path));
  if (scripts.length) return { problem: checkSkill({ files: [] }, scripts).text };
  const head = await textOf(main.file);
  if (head.large) return { problem: tooLarge(head.large).text };
  if (head.why) return { problem: `SKILL.md ${head.why}. Hãy lưu file dạng UTF-8 rồi chọn lại.` };
  const files = [];
  for (const one of inside.sort((a, b) => a.path.localeCompare(b.path))) {
    const read = await textOf(one.file);
    if (read.large) return { problem: tooLarge(read.large).text };
    if (read.why) left.push({ path: one.path, why: read.why });
    else files.push({ path: one.path, text: read.text });
  }
  return { text: head.text, files, left };
}

async function picked(ctx, chosen) {
  const { view } = ctx;
  forget(ctx);
  const found = await readSkillFiles(chosen);
  if (found.problem) return refuse(ctx, found.problem);
  view.draft = found.text;
  view.files = found.files;
  view.left = found.left;
  hold(ctx);
  ctx.redraw();
  await submit(ctx);
}

export function skippedLine(left = []) {
  if (!left.length) return "";
  const reasons = new Map();
  for (const one of left) reasons.set(one.why, [...(reasons.get(one.why) ?? []), one]);
  const parts = [...reasons].map(([why, list]) => `${shortList(list.map((one) => one.path))} (${why})`);
  return `<p class="hint skill-skipped">Đã bỏ qua: ${esc(parts.join("; "))}</p>`;
}

function intake(ctx, slot) {
  const { view, project } = ctx;
  const busy = ctx.running("read");
  const off = busy || !ctx.canAsk ? " disabled" : "";
  const second = slot === "b";
  const title = project.skills.some((one) => one.id === slot) ? "Thay skill" : second ? "Skill thứ hai" : "";
  const files = view.files?.length
    ? `<p class="hint">Kèm ${view.files.length} file: ${esc(shortList(view.files.map((file) => file.path)))}</p>`
    : "";
  const doubt = view.doubt
    ? `<div class="skill-doubt" role="alert"><p>${esc(REFUSED[view.doubt.kind])} AI không chỉ ra được câu nào trong skill nói vậy, nên bạn quyết định.</p>
      <div class="row"><button type="button" class="btn" data-act="keep" data-v="text">Vẫn dùng, skill trả lời bằng chữ</button><button type="button" class="btn" data-act="keep" data-v="text_files">Vẫn dùng, skill tạo file chữ</button><button type="button" class="btn" data-act="drop">Không dùng</button></div></div>`
    : "";
  const picker = (id, label, extra) =>
    `<label class="btn skill-pick"${off ? " aria-disabled=\"true\"" : ""}>${label}<input type="file" id="${id}" data-ai ${extra}${off}></label>`;
  return `<div class="skill-intake">${title ? `<h2>${title}</h2>` : ""}
    ${second ? '<p class="soft">Hai skill phải khác tên và cùng làm một việc.</p>' : ""}
    <label for="skill-text">Dán nội dung file SKILL.md</label>
    <p class="hint">Bỏ tên thật và dữ liệu khách hàng trước. Skill được lưu trong trình duyệt này và gửi tới Claude bằng tài khoản của bạn.</p>
    <textarea id="skill-text" rows="10" spellcheck="false">\n${esc(view.draft ?? "")}</textarea>${files}
    ${view.problem ? errorLine(view.problem) : ""}${doubt}${ctx.status("read")}
    <div class="row"><button type="button" class="run" data-act="use" data-ai${off || !view.draft?.trim() ? " disabled" : ""}>Dùng nội dung này</button>
      <span class="soft">hoặc</span>${picker("skill-files", "Chọn file", "multiple")}${picker("skill-folder", "Chọn cả thư mục", "webkitdirectory")}
      ${project.skills.length ? `<button type="button" class="quiet skill-cancel" data-act="cancel"${busy ? " disabled" : ""}>Thôi</button>` : ""}</div></div>`;
}

function card(ctx, skill) {
  const two = ctx.project.skills.length > 1;
  const count = skill.files.length;
  const made = MADE[skill.kind] ? `${MADE[skill.kind]}. ` : "";
  const files = count ? `${count} file kèm theo` : "Không có file kèm theo";
  const attached = each(skill.files, (file) => `<p class="skill-file">${esc(file.path)}</p><pre>${esc(file.text)}</pre>`);
  const remove = skill.id === "b" ? '<button type="button" class="quiet" data-act="remove">Bỏ skill này</button>' : "";
  return `<div class="skill-card line-up"><p class="name">Skill${two ? ` ${skill.id.toUpperCase()}` : ""}</p><div>
    <h2>${esc(skill.name)}</h2><p>${esc(skill.description)}</p>
    <p class="hint">${made}${files}.</p>${skippedLine(ctx.view.skipped?.[skill.id])}
    <details class="peek" id="skill-body-${skill.id}"><summary>Xem nội dung skill</summary><div class="inside"><pre>${esc(skill.body)}</pre>${attached}</div></details></div>
    <div class="acts"><button type="button" class="quiet" data-act="replace" data-v="${skill.id}">Thay skill</button>${remove}</div></div>`;
}

function modelChoice(project) {
  const option = ([id, name]) => `<option value="${id}"${id === project.model ? " selected" : ""}>${name}</option>`;
  return `<div class="skill-model line-up"><label class="name" for="skill-model">Model chạy skill</label>
    <div><select id="skill-model">${each(Object.entries(MODELS), option)}</select><p class="hint">Chọn model mà người dùng skill sẽ dùng.</p></div></div>`;
}

export default {
  started: (project) => project.skills.length > 0,
  missing: ({ project }) => (project.skills.length ? [] : ["skill"]),
  draw(ctx) {
    recall(ctx);
    const { skills } = ctx.project;
    const slot = slotOf(ctx);
    if (!skills.length) return intake(ctx, "a");
    const cards = each(skills, (skill) => (slot === skill.id ? intake(ctx, slot) : card(ctx, skill)));
    const second =
      skills.length > 1
        ? ""
        : slot === "b"
          ? intake(ctx, "b")
          : slot
            ? ""
            : '<div class="line-up"><p class="name">Skill thứ hai</p><div><button type="button" class="quiet skill-more" data-act="second">Thêm skill thứ hai để so sánh</button></div></div>';
    return cards + second + modelChoice(ctx.project);
  },
  input(ctx, element) {
    if (element.id !== "skill-text") return;
    ctx.view.draft = element.value;
    hold(ctx);
    const button = element.closest(".skill-intake").querySelector('[data-act="use"]');
    button.disabled = !element.value.trim() || !ctx.canAsk || ctx.running("read");
  },
  async change(ctx, element) {
    if (element.type === "file" && element.files.length) await picked(ctx, [...element.files]);
    else if (element.id === "skill-model") {
      const model = element.value;
      if (!(await ctx.change(RUN, (project) => (project.model = model)))) ctx.redraw();
    }
  },
  actions: {
    use: (ctx) => submit(ctx),
    keep: (ctx, kind) => apply(ctx, slotOf(ctx), ctx.view.doubt.skill, kind),
    drop(ctx) {
      delete ctx.view.doubt;
      ctx.redraw();
    },
    replace(ctx, id) {
      forget(ctx);
      ctx.view.open = id;
      ctx.redraw();
    },
    second(ctx) {
      forget(ctx);
      ctx.view.open = "b";
      ctx.redraw();
    },
    cancel(ctx) {
      forget(ctx);
      ctx.view.open = null;
      ctx.redraw();
    },
    async remove(ctx) {
      const sure = await ctx.confirm({ title: "Bỏ skill thứ hai?", yes: "Bỏ" });
      if (!sure) return;
      await ctx.change(RUN, (project) => {
        project.skills = project.skills.filter((one) => one.id !== "b");
        project.makes_files = project.skills.some((one) => one.kind === "text_files");
      });
    },
  },
};
