import { field } from "../frame.js";
import { LEVELS, anchored, markChanged, needsCheck, nextId, openAllByDefault, partOf, removeAt, removeItem } from "../project.js";
import { checklist, short, touch } from "./criteria.js";
import { filled, flat, tooLong } from "./situation-text.js";
import { schemaForV4, situationsPromptV4 } from "./v4-situations-prompt.js";

const PART = partOf("situations");
const GIVEN_FILE = "du-lieu.txt";
const FIGURE = { name: "", value: null, path: "", quote: "" };
const listOf = (value) => (Array.isArray(value) ? value : []);
const text = (value) => (typeof value === "string" ? value : "");
const find = (project, id) => project.situations.find((one) => one.id === id);
const paths = (one) => one.files.map((file) => file.path);

const written = (value) => (Number.isFinite(value) ? String(value).replace(".", ",") : (value ?? ""));

function numberIn(typed) {
  const bare = typed.replace(/\s/g, "");
  if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(bare)) return Number(bare.replaceAll(".", "").replace(",", "."));
  if (/^-?\d+([.,]\d+)?$/.test(bare)) return Number(bare.replace(",", "."));
  return typed.trim() ? typed : null;
}

function figureLacks(item, one) {
  if (!filled(item.name)) return "Số này là gì?";
  if (!Number.isFinite(item.value)) return "Ghi một con số, ví dụ 9.500 hoặc 1,5.";
  if (!paths(one).includes(item.path)) return "Chọn file chứa số này.";
  if (!filled(item.quote)) return "Chép đoạn có số này trong file.";
  return anchored(item, one) ? "" : "Không thấy đoạn này trong file. Chép lại cho đúng từng chữ.";
}

function fileLacks(one) {
  if (!one.files.length) return ["ít nhất một file dữ liệu"];
  const names = paths(one);
  const found = [];
  if (!names.every(filled)) found.push("tên file");
  else if (new Set(names).size < names.length) found.push("tên file không trùng nhau");
  if (!one.files.every((file) => filled(file.text))) found.push("nội dung file");
  if (one.files.some((file) => tooLong(file.text))) found.push("file ngắn hơn");
  return found;
}

function sumLacks(one) {
  if (!one.sums?.length) return ["phép cộng đúng"];
  const good = one.sums.every((sum) => filled(sum.name) && sum.items.length && !sum.items.some((item) => figureLacks(item, one)));
  return good ? [] : ["các số của phép cộng"];
}

function lacks(project, one) {
  const found = [];
  if (!filled(one.title)) found.push("tên");
  if (!filled(one.prompt)) found.push("câu người dùng hỏi");
  found.push(...fileLacks(one));
  if (!project.endings.some((ending) => ending.id === one.decision?.ending)) found.push("cách kết thúc đúng");
  if (!one.must_have.length || !one.must_have.every((idea) => filled(idea.text))) found.push("ý phải có");
  if (needsCheck(project, one, "opened_all") && !(one.needs.length && one.needs.every((path) => paths(one).includes(path))))
    found.push("file phải mở");
  if (needsCheck(project, one, "sums")) found.push(...sumLacks(one));
  if (!Object.hasOwn(LEVELS, one.level)) found.push("mức khó");
  return found;
}

const lackLine = (project, one) => {
  const found = lacks(project, one);
  return found.length ? `Còn thiếu: ${found.join(", ")}.` : "";
};

const drop = (what, at, label, off = false) =>
  `<button type="button" class="quiet" data-act="${what}" data-v="${at}" aria-label="${label}"${off ? " disabled" : ""}>Bỏ</button>`;

const add = (what, at, label) => `<button type="button" class="quiet" data-act="${what}" data-v="${at}">${label}</button>`;

const block = (label, id, body, hint = "") =>
  `<div class="pick parts-of" role="group" aria-labelledby="${id}"><span class="parts-name" id="${id}">${label}${hint ? `<small>${hint}</small>` : ""}</span><div>${body}</div></div>`;

function files(ctx, one) {
  const base = `situations.${one.id}.files`;
  const row = (file, index) => `<li class="part-file">
      <div class="part-top">${field(ctx, `${base}.${index}.path`, `Tên file ${index + 1}`, { single: true })}${drop("drop-file", `${one.id}.${index}`, `Bỏ file ${index + 1}`, one.files.length < 2)}</div>
      ${field(ctx, `${base}.${index}.text`, `Nội dung file ${index + 1}`, { rows: 2 })}
      <p class="situations-long" data-long="${index}">${tooLong(file.text)}</p></li>`;
  return block("File dữ liệu", `files-of-${one.id}`, `<ul>${one.files.map(row).join("")}</ul>${add("add-file", one.id, "Thêm file")}`, "AI chỉ thấy tên file, phải tự mở để đọc.");
}

function ideas(ctx, one) {
  const row = (idea, index) =>
    `<li class="part-top">${field(ctx, `situations.${one.id}.must_have.${idea.id}.text`, `Ý phải có ${index + 1}`, { rows: 1 })}${drop("drop-idea", `${one.id}.${idea.id}`, `Bỏ ý phải có ${index + 1}`)}${idea.check ? '<p class="hint">Trang tự kiểm ý này.</p>' : ""}</li>`;
  return block("Ý phải có", `ideas-of-${one.id}`, `<ul>${one.must_have.map(row).join("")}</ul>${add("add-idea", one.id, "Thêm ý")}`, "Thiếu một ý là trượt câu Đủ ý.");
}

function total(sum) {
  const values = sum.items.map((item) => item.value);
  if (!values.length || !values.every(Number.isFinite)) return "";
  const places = Math.max(0, ...values.map((value) => String(value).split(".")[1]?.length ?? 0));
  const all = values.reduce((found, value) => found + value, 0);
  return `Tổng: ${all.toLocaleString("vi-VN", { maximumFractionDigits: Math.min(places, 20) })}`;
}

function figure(one, at, item, index) {
  const id = `${at}.${index}`;
  const key = `figure-${id.replaceAll(".", "-")}`;
  const input = (name, label, value) =>
    `<div class="figure-${name}"><label for="${key}-${name}">${label}</label><input type="text" autocomplete="off"${name === "value" ? ' inputmode="decimal"' : ""} id="${key}-${name}" data-figure="${id}" data-name="${name}" value="${esc(value)}"></div>`;
  const known = paths(one).includes(item.path);
  const choices = [...(known ? [] : [["", "Chọn file"]]), ...paths(one).map((path) => [path, path])];
  const option = ([value, label]) => `<option value="${esc(value)}"${value === (known ? item.path : "") ? " selected" : ""}>${esc(label)}</option>`;
  return `<li class="figure">${input("name", "Số này là gì", item.name)}${input("value", "Giá trị", written(item.value))}
    <div class="figure-path"><label for="${key}-path">Trong file</label><select id="${key}-path" data-figure="${id}" data-name="path">${choices.map(option).join("")}</select></div>
    ${input("quote", "Đoạn có số này, chép nguyên văn", item.quote)}
    ${drop("drop-figure", id, `Bỏ số ${index + 1}`)}<p class="criteria-need" data-lack="${id}">${figureLacks(item, one)}</p></li>`;
}

function sums(one) {
  const row = (sum, index) => {
    const at = `${one.id}.${index}`;
    return `<li class="part-sum"><div class="part-top"><div><label class="unseen" for="sum-${one.id}-${index}">Tên phép cộng ${index + 1}</label><input type="text" autocomplete="off" id="sum-${one.id}-${index}" placeholder="Tên phép cộng, ví dụ Chi phí của A" data-sum="${at}" value="${esc(sum.name)}"></div>${drop("drop-sum", at, `Bỏ phép cộng ${index + 1}`)}</div>
      <ul>${sum.items.map((item, order) => figure(one, at, item, order)).join("")}</ul>
      <div class="part-foot">${add("add-figure", at, "Thêm số")}<p data-total="${at}">${total(sum)}</p></div></li>`;
  };
  return block("Phép cộng đúng", `sums-of-${one.id}`, `<ul>${(one.sums ?? []).map(row).join("")}</ul>${add("add-sum", one.id, "Thêm phép cộng")}`, "Trang so với phép cộng AI đã làm.");
}

const needed = (one) =>
  `<div data-needs>${checklist(`needs-${one.id}`, "File phải mở", "needs", paths(one).filter(filled).map((path) => [path, path]), one.needs)}</div>`;

const kept = (project, one) => ({
  prompt: one.prompt,
  ...(one.files.some((file, index) => project.written[`situations.${one.id}.files.${index}.text`] === "mentor") ? { files: one.files } : {}),
});

function draftedFiles(item) {
  const found = listOf(item.files).map((file) => ({ path: text(file?.path).trim(), text: text(file?.text) }));
  const names = found.map((file) => file.path);
  const good = found.length && found.every((file) => filled(file.path) && filled(file.text) && !tooLong(file.text));
  return good && new Set(names).size === names.length ? found : null;
}

function draftedSums(project, one, item) {
  if (!needsCheck(project, one, "sums")) return null;
  const items = (sum) =>
    listOf(sum.items).map((own) => ({
      name: text(own?.name),
      value: Number.isFinite(own?.value) ? own.value : null,
      path: text(own?.path),
      quote: text(own?.quote),
    }));
  const found = listOf(item.sums).map((sum) => ({ name: text(sum?.name), items: items(sum ?? {}) }));
  return found.length ? found : null;
}

function content(project, item, given) {
  const own = given?.files ?? draftedFiles(item);
  const wanted = listOf(item.must_have).filter(filled);
  if (!own || !wanted.length) return null;
  const one = {
    prompt: given?.prompt ?? text(item.prompt),
    files: structuredClone(own),
    decision: { ending: item.ending, choice: text(item.choice).trim() },
    must_have: wanted.map((idea, index) => ({ id: `Y${index + 1}`, text: idea.trim(), check: null })),
  };
  const asked = paths(one).filter((path) => listOf(item.needs).includes(path));
  one.needs = needsCheck(project, one, "opened_all") ? (asked.length ? asked : paths(one)) : [];
  one.sums = draftedSums(project, one, item);
  return one;
}

function showNotes(ctx, card, one) {
  card.querySelector("[data-lacking]").textContent = lackLine(ctx.project, one);
  for (const note of card.querySelectorAll("[data-lack]")) {
    const [, sum, index] = note.dataset.lack.split(".");
    note.textContent = figureLacks(one.sums[sum].items[index], one);
  }
  for (const note of card.querySelectorAll("[data-total]")) note.textContent = total(one.sums[note.dataset.total.split(".")[1]]);
}

async function edit(ctx, id, element, before, write) {
  const { project } = ctx;
  const change = () => {
    write(find(project, id));
    touch(project, `situations.${id}.title`);
  };
  if (project.locked) {
    if (await ctx.change(PART, change)) return;
    element.value = before;
    ctx.redraw();
    return;
  }
  const was = Boolean(project.approved[PART]);
  change();
  markChanged(project, PART);
  ctx.save();
  if (was) ctx.redraw();
}

function keptIn(one, sum, index, name) {
  if (!name) return one.sums[sum].name;
  const kept = one.sums[sum].items[index][name];
  return name === "value" ? written(kept) : kept;
}

function writeFigure(one, sum, index, name, value) {
  one.sums[sum].items[index][name] = name === "value" ? numberIn(value) : value;
}

function rename(ctx, element) {
  const [, id, at] = /^situations\.(\w+)\.files\.(\d+)\.path$/.exec(element.dataset.field);
  const { project, view } = ctx;
  const one = find(project, id);
  const from = view.naming?.at === `${id}.${at}` ? view.naming.from : element.defaultValue;
  const to = one.files[at].path;
  const clean = to.trim();
  if (!clean || paths(one).filter((path) => path.trim() === clean).length > 1) return;
  delete view.naming;
  one.files[at].path = clean;
  one.needs = one.needs.map((path) => (path === from ? clean : path));
  for (const item of (one.sums ?? []).flatMap((sum) => sum.items)) if (item.path === from) item.path = clean;
  ctx.save();
  ctx.redraw();
}

const act = (mutate, focus) => async (ctx, at) => {
  const [id, ...rest] = at.split(".");
  await ctx.change(PART, (project) => {
    const one = find(project, id);
    mutate(project, one, rest);
    if (focus) ctx.view.focus = focus(one, rest);
  });
};

const freeName = (one) => {
  const taken = new Set(paths(one));
  let number = 1;
  while (taken.has(`file-${number}.txt`)) number++;
  return `file-${number}.txt`;
};

const actions = {
  "add-file": act(
    (project, one) => one.files.push({ path: freeName(one), text: "" }),
    (one) => `#field-situations-${one.id}-files-${one.files.length - 1}-path`,
  ),
  async "drop-file"(ctx, at) {
    const [id, index] = at.split(".");
    const file = find(ctx.project, id).files[index];
    const sure = !filled(file.text) || (await ctx.confirm({ title: "Bỏ file này?", text: file.path, yes: "Bỏ" }));
    if (!sure) return;
    await ctx.change(PART, (project) => {
      const one = find(project, id);
      removeAt(project, `situations.${id}.files`, Number(index));
      one.needs = one.needs.filter((path) => paths(one).includes(path));
      openAllByDefault(project);
    });
  },
  "add-idea": act(
    (project, one) => one.must_have.push({ id: nextId(one.must_have, "Y"), text: "", check: null }),
    (one) => `#field-situations-${one.id}-must_have-${one.must_have.at(-1).id}-text`,
  ),
  "drop-idea": act((project, one, [idea]) => removeItem(project, `situations.${one.id}.must_have`, idea)),
  "add-sum": act(
    (project, one) => (one.sums = [...(one.sums ?? []), { name: "", items: [{ ...FIGURE }] }]),
    (one) => `#sum-${one.id}-${one.sums.length - 1}`,
  ),
  "drop-sum": act((project, one, [sum]) => {
    one.sums.splice(sum, 1);
    if (!one.sums.length) one.sums = null;
  }),
  "add-figure": act(
    (project, one, [sum]) => one.sums[sum].items.push({ ...FIGURE }),
    (one, [sum]) => `#figure-${one.id}-${sum}-${one.sums[sum].items.length - 1}-name`,
  ),
  "drop-figure": act((project, one, [sum, index]) => one.sums[sum].items.splice(index, 1)),
};

export default {
  dataLabel: "Dữ liệu đi kèm (để trống thì AI soạn dữ liệu giả)",
  prompt: situationsPromptV4,
  schema: schemaForV4,
  lacks,
  missing: (project, nameOf) =>
    short(
      project.situations.flatMap((one) => {
        const found = lacks(project, one);
        return found.length ? [`${found.join(", ")} của tình huống ${nameOf(one)}`] : [];
      }),
      2,
    ),
  given: ({ prompt, data }) => ({ prompt, ...(filled(data) ? { files: [{ path: GIVEN_FILE, text: data }] } : {}) }),
  kept,
  key: ({ prompt, files: own }) => `${flat(prompt)}\n${flat((own ?? []).map((file) => file.text).join("\n"))}`,
  content,
  texts: (one) => [
    "title",
    "prompt",
    ...one.files.flatMap((file, index) => [`files.${index}.path`, `files.${index}.text`]),
    "decision.choice",
    ...one.must_have.map((idea) => `must_have.${idea.id}.text`),
    "level_why",
  ],
  own: (given) => ["prompt", ...(given.files ?? []).flatMap((file, index) => [`files.${index}.path`, `files.${index}.text`])],
  ending: (one) => one.decision?.ending,
  setEnding(project, one, value) {
    one.decision = { choice: "", ...one.decision, ending: value };
    openAllByDefault(project);
  },
  body(ctx, one, { because, ending }) {
    const { project } = ctx;
    const path = `situations.${one.id}`;
    return `<p class="criteria-need" data-lacking>${lackLine(project, one)}</p>
      ${field(ctx, `${path}.title`, "Tên tình huống", { single: true })}
      ${field(ctx, `${path}.prompt`, "Người dùng hỏi", { rows: 1 })}
      ${files(ctx, one)}${ending}
      ${field(ctx, `${path}.decision.choice`, "Lựa chọn đúng (có thể để trống)", { rows: 1 })}
      ${ideas(ctx, one)}${because}
      ${needsCheck(project, one, "opened_all") ? needed(one) : ""}
      ${needsCheck(project, one, "sums") ? sums(one) : ""}`;
  },
  shown: showNotes,
  drawn(ctx, section) {
    const { focus } = ctx.view;
    if (!focus) return;
    delete ctx.view.focus;
    queueMicrotask(() => section.querySelector(focus)?.focus());
  },
  typed(element, one, key) {
    const [, at] = /^files\.(\d+)\.text$/.exec(key) ?? [];
    if (at) element.closest(".part-file").querySelector("[data-long]").textContent = tooLong(one.files[at].text);
  },
  input(ctx, element) {
    const { figure: at, sum, name, field: path } = element.dataset;
    const renamed = /^situations\.(\w+)\.files\.(\d+)\.path$/.exec(path ?? "");
    if (renamed) ctx.view.naming ??= { at: `${renamed[1]}.${renamed[2]}`, from: element.defaultValue };
    if (!at && !sum) return false;
    const [id, ...rest] = (at ?? sum).split(".");
    const { value } = element;
    const before = keptIn(find(ctx.project, id), ...rest, ...(at ? [name] : []));
    edit(ctx, id, element, before, (one) => (at ? writeFigure(one, ...rest, name, value) : (one.sums[rest[0]].name = value)));
    return true;
  },
  async change(ctx, element) {
    const { choice, field: path } = element.dataset;
    if (/\.files\.\d+\.path$/.test(path ?? "")) {
      rename(ctx, element);
      return true;
    }
    if (element.dataset.figure || element.dataset.sum) return true;
    if (choice !== "needs") return false;
    const id = element.closest("[data-situation]").dataset.situation;
    const { value, checked } = element;
    const done = await ctx.change(PART, (project) => {
      const one = find(project, id);
      one.needs = paths(one).filter((name) => (name === value ? checked : one.needs.includes(name)));
      touch(project, `situations.${id}.title`);
    });
    if (!done) ctx.redraw();
    return true;
  },
  remember(box, one) {
    box.prompt = one.prompt;
    if (filled(box.data)) box.data = one.files[0]?.text ?? "";
  },
  actions,
};
