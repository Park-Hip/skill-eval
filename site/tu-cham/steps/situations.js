import { askJson } from "../ask.js";
import { empty, field } from "../frame.js";
import { LEVELS, draftByAi, partOf } from "../project.js";
import { ACCEPT, DATA_LIMIT, GROUPS, schemaFor, situationsPrompt } from "./situations-prompt.js";

const TOTAL = 6;
const PART = partOf("situations");
const TEXTS = ["title", "prompt", "data", "answer", "level_why"];

const size = (value) => [...String(value ?? "")].length;
const count = (value) => value.toLocaleString("vi-VN");
const tooLong = (data) =>
  size(data) > DATA_LIMIT
    ? `Dữ liệu dài ${count(size(data))} ký tự, tối đa ${count(DATA_LIMIT)}. Hãy rút gọn, trang không tự cắt.`
    : "";
const flat = (value) => plain(value).toLowerCase();
const filled = (value) => typeof value === "string" && value.trim() !== "";

const isReal = (project, one) => project.written[`situations.${one.id}.prompt`] === "mentor";
const seen = (project) => new Set(project.seen ?? []);
const nameOf = (project, one) => (filled(one.title) ? `"${one.title}"` : `số ${project.situations.indexOf(one) + 1}`);
const lacking = (names, situations, key) =>
  Object.keys(names).filter((name) => !situations.some((one) => one[key] === name));
const boxesOf = (ctx) => {
  const kept = ctx.project.requests ?? [];
  const length = Math.max(2, kept.length, ctx.view.third ? 3 : 0);
  return Array.from({ length }, (_, i) => kept[i] ?? { prompt: "", data: "" });
};

function problemsOf(project, one) {
  const found = [];
  const name = nameOf(project, one);
  if (!filled(one.title)) found.push(`tên của tình huống ${name}`);
  if (!filled(one.prompt)) found.push(`câu người dùng hỏi của tình huống ${name}`);
  if (!project.endings.some((ending) => ending.id === one.ending))
    found.push(`cách kết thúc đúng của tình huống ${name}`);
  if (!filled(one.answer)) found.push(`đáp án của tình huống ${name}`);
  if (!Object.hasOwn(LEVELS, one.level)) found.push(`mức khó của tình huống ${name}`);
  if (tooLong(one.data)) found.push(`dữ liệu ngắn hơn cho tình huống ${name}`);
  return found;
}

function requestsOf(boxes) {
  const used = boxes.map((box, at) => ({ ...box, at })).filter((box) => filled(box.prompt) || filled(box.data));
  if (used.some((box) => !filled(box.prompt) || tooLong(box.data)) || used.length < 2) return null;
  return used.map((box, i) => ({ number: i + 1, at: box.at, prompt: box.prompt, data: box.data }));
}

function validated(project, item, group, level) {
  const good =
    filled(item.title) &&
    filled(item.answer) &&
    filled(item.because) &&
    project.endings.some((one) => one.id === item.ending) &&
    Object.hasOwn(GROUPS, item.group) &&
    (!group || item.group === group) &&
    filled(item.level_why) &&
    Object.hasOwn(LEVELS, item.level) &&
    (!level || item.level === level);
  if (!good) return null;
  return {
    title: item.title,
    ending: item.ending,
    answer: item.answer,
    because: item.because,
    group: item.group,
    level: item.level,
    level_why: item.level_why,
  };
}

async function drafted(project, { requests, fresh, group = null, level = null, taken = [], signal }) {
  const real = new Map();
  const made = [];
  const asked = new Set(requests.map((one) => flat(one.prompt)));
  const known = new Set(taken.map((one) => `${flat(one.prompt)}\n${flat(one.data)}`));
  for (let turn = 0; turn < 2; turn++) {
    const wanted = requests.filter((one) => !real.has(one.number));
    const have = [...real.values(), ...made];
    const levels = lacking(LEVELS, have, "level");
    const short = fresh - made.length;
    const missing = Math.max(0, short, turn && fresh && !level ? levels.length : 0);
    if (!wanted.length && !missing) break;
    const prompt = situationsPrompt(project, {
      requests: wanted,
      fresh: missing,
      groups: lacking(GROUPS, have, "group"),
      group,
      levels,
      level,
      taken: [...taken, ...made, ...requests.filter((one) => real.has(one.number))],
    });
    let reply;
    try {
      reply = await askJson(prompt, schemaFor(project), { signal, retryInvalid: true, accept: ACCEPT });
    } catch (error) {
      if (wanted.length || short > 0 || signal.aborted) throw error;
      break;
    }
    for (const item of reply.situations) {
      const found = item.request ? validated(project, item) : validated(project, item, group, level);
      if (!found) continue;
      const request = wanted.find((one) => one.number === item.request);
      if (request) {
        if (!real.has(request.number))
          real.set(request.number, { ...found, prompt: request.prompt, data: request.data, at: request.at });
        continue;
      }
      const data = typeof item.data === "string" ? item.data : "";
      const key = `${flat(item.prompt)}\n${flat(data)}`;
      if (item.request || !filled(item.prompt) || tooLong(data) || asked.has(flat(item.prompt)) || known.has(key))
        continue;
      known.add(key);
      made.push({ ...found, prompt: item.prompt, data });
    }
  }
  if (real.size < requests.length || made.length < fresh)
    throw { say: "AI soạn thiếu hoặc sai tình huống. Bấm soạn lại nhé." };
  return { real: requests.map((one) => real.get(one.number)), made };
}

function picked(real, made, wanted) {
  const chosen = [];
  const rest = [...made];
  const adds = (one) => {
    const have = [...real, ...chosen];
    const fresh = (key) => Number(!have.some((other) => other[key] === one[key]));
    return 2 * fresh("level") + fresh("group");
  };
  while (chosen.length < wanted) {
    const best = rest.reduce((first, one) => (adds(one) > adds(first) ? one : first));
    chosen.push(...rest.splice(rest.indexOf(best), 1));
  }
  return chosen;
}

function place(project, id, { at, prompt, data, title, answer, level_why, ...rest }, real) {
  const index = project.situations.findIndex((one) => one.id === id);
  const one = { id, title: "", group: rest.group, prompt: "", data: "", answer: "", ...rest };
  if (index < 0) project.situations.push(one);
  else project.situations[index] = one;
  for (const [name, value] of Object.entries({ title, prompt, data, answer, level_why })) {
    draftByAi(project, `situations.${id}.${name}`, value);
    if (real && (name === "prompt" || name === "data")) project.written[`situations.${id}.${name}`] = "mentor";
  }
}

function fold(section, id) {
  for (const one of section.querySelectorAll(`[data-situation="${id}"], [data-situation="${id}"] details`))
    one.open = false;
}

const touched = (project, one) =>
  TEXTS.some((name) => {
    const by = project.written[`situations.${one.id}.${name}`];
    return by && by !== "ai" && !(isReal(project, one) && (name === "prompt" || name === "data"));
  });

async function draftAll(ctx) {
  const { project } = ctx;
  const requests = requestsOf(boxesOf(ctx));
  if (!requests) return;
  if (project.situations.length) {
    const sure = await ctx.confirm({
      title: "Soạn lại cả sáu tình huống?",
      text: "Sáu tình huống đang có, gồm cả chỗ bạn đã sửa, sẽ được thay bằng bản mới.",
      yes: "Soạn lại",
    });
    if (!sure) return;
  }
  const fresh = TOTAL - requests.length;
  const made = await ctx.task("draft", "AI đang soạn tình huống", (signal) =>
    drafted(project, { requests, fresh, signal }),
  );
  if (!made) return;
  const items = [...made.real, ...picked(made.real, made.made, fresh)];
  await ctx.change(PART, () => {
    project.situations = [];
    for (const key of Object.keys(project.written)) if (key.startsWith("situations.")) delete project.written[key];
    project.seen = [];
    project.requests = boxesOf(ctx).map(({ prompt, data }) => ({ prompt, data }));
    items.forEach((one, i) => {
      const id = `S${i + 1}`;
      const real = one.at !== undefined;
      if (real) project.requests[one.at].situation = id;
      place(project, id, one, real);
    });
    if (ctx.view.section) for (const one of project.situations) fold(ctx.view.section, one.id);
  });
}

async function redraft(ctx, id) {
  const { project } = ctx;
  const current = () => project.situations.find((one) => one.id === id);
  const ask = () =>
    ctx.confirm({
      title: "Soạn lại tình huống này?",
      text: "Chỗ bạn đã sửa trong tình huống này sẽ được thay bằng bản mới.",
      yes: "Soạn lại",
    });
  const one = current();
  const real = isReal(project, one);
  if (touched(project, one) && !(await ask())) return;
  const before = JSON.stringify(one);
  const others = project.situations.filter((other) => other.id !== id);
  const [absent] = lacking(LEVELS, project.situations, "level");
  const level = absent && others.some((other) => other.level === one.level) ? absent : one.level;
  const made = await ctx.task(`redo-${id}`, "AI đang soạn lại tình huống này", (signal) =>
    drafted(project, {
      requests: real ? [{ number: 1, prompt: one.prompt, data: one.data }] : [],
      fresh: real ? 0 : 1,
      group: real ? null : one.group,
      level: real ? null : level,
      taken: real ? others : project.situations,
      signal,
    }),
  );
  if (!made) return;
  if (JSON.stringify(current()) !== before && !(await ask())) return;
  const next = real ? made.real[0] : made.made[0];
  const done = await ctx.change(PART, () => {
    const now = current();
    const kept = real ? { prompt: now.prompt, data: now.data } : {};
    place(project, id, { ...next, ...kept }, real);
    project.seen = [...seen(project)].filter((other) => other !== id);
    fold(ctx.view.section, id);
  });
  if (done) toast("Đã soạn lại. Mở ra để đọc.");
}

const options = (entries, chosen) =>
  each(entries, ([value, label]) => `<option value="${esc(value)}"${value === chosen ? " selected" : ""}>${esc(label)}</option>`);

function select(id, label, data, entries, chosen) {
  return `<div class="field"><div class="field-head"><label for="${id}">${label}</label></div><select id="${id}" ${data}>${options(entries, chosen)}</select></div>`;
}

function requestBoxes(ctx) {
  const boxes = boxesOf(ctx);
  const box = (one, i) => {
    const area = (name, label, rows) =>
      `<div class="field"><div class="field-head"><label for="situations-request-${i}-${name}">${label}</label></div><textarea id="situations-request-${i}-${name}" data-request="${i}" data-name="${name}" rows="${rows}">\n${esc(one[name])}</textarea></div>`;
    return `<fieldset class="situations-request"><legend>Yêu cầu thật ${i + 1}</legend>${area("prompt", "Người dùng đã hỏi gì", 2)}${area("data", "Dữ liệu đi kèm (có thể để trống)", 2)}<p class="situations-long" id="situations-long-${i}">${tooLong(one.data)}</p></fieldset>`;
  };
  const running = ctx.running("draft");
  const ready = requestsOf(boxes) && ctx.canAsk && !running;
  const more = boxes.length < 3 ? '<button type="button" class="btn" data-act="third">Thêm yêu cầu thứ ba</button>' : "";
  const label = ctx.project.situations.length ? "Soạn lại cả sáu tình huống" : "Soạn sáu tình huống";
  return `${boxes.map(box).join("")}<div class="situations-go">${more}<button type="button" class="run" data-act="draft" data-ai${ready ? "" : " disabled"}>${label}</button></div>
    <p class="small soft situations-hint">Cần ít nhất hai yêu cầu. Hãy bỏ tên thật và dữ liệu khách hàng trước khi dán.</p>${ctx.status("draft")}`;
}

function item(ctx, one) {
  const { project } = ctx;
  const { id } = one;
  const path = `situations.${id}`;
  const real = isReal(project, one);
  const read = seen(project).has(id);
  const broken = problemsOf(project, one).length > 0;
  const known = project.endings.some((ending) => ending.id === one.ending);
  const endings = [...(known ? [] : [["", "Chọn cách kết thúc"]]), ...project.endings.map((e) => [e.id, e.name])];
  const levels = [...(LEVELS[one.level] ? [] : [["", "Chọn mức khó"]]), ...Object.entries(LEVELS)];
  const tags = [
    `<span>${GROUPS[one.group] ?? ""}</span>`,
    LEVELS[one.level] ? `<span>Mức ${LEVELS[one.level].toLowerCase()}</span>` : "",
    real ? '<span class="situations-real">Yêu cầu thật của bạn</span>' : "",
  ].join("");
  const state = broken ? ["situations-broken", "Cần sửa"] : read ? ["situations-read", "Đã mở"] : ["situations-unread", "Chưa mở"];
  const busy = ctx.running(`redo-${id}`) || ctx.running("draft");
  return `<details class="situations-item" id="situations-${id}" data-situation="${id}">
    <summary id="situations-${id}-head"><b>${esc(one.title || "Chưa có tên")}</b><span class="situations-tags">${tags}</span><span class="situations-state ${state[0]}">${state[1]}</span></summary>
    <div class="situations-inside">
      ${field(ctx, `${path}.title`, "Tên tình huống", { single: true })}
      ${field(ctx, `${path}.prompt`, "Người dùng hỏi", { rows: 2 })}
      ${field(ctx, `${path}.data`, "Dữ liệu đi kèm (có thể để trống)", { rows: 2 })}
      <p class="situations-long" id="situations-long-${id}">${tooLong(one.data)}</p>
      ${select(`situations-${id}-ending`, "Cách kết thúc đúng", `data-ending="${id}"`, endings, known ? one.ending : "")}
      ${field(ctx, `${path}.answer`, "Đáp án", { rows: 2 })}
      ${one.because ? `<p class="small soft situations-because">AI dựa vào: ${esc(one.because)}</p>` : ""}
      <div class="situations-pair">${select(`situations-${id}-group`, "Nhóm", `data-group="${id}"`, Object.entries(GROUPS), one.group)}${select(`situations-${id}-level`, "Mức khó", `data-level="${id}"`, levels, one.level)}</div>
      ${field(ctx, `${path}.level_why`, "Vì sao ở mức này", { single: true })}
      <div class="situations-go"><button type="button" class="btn" data-act="redraft" data-ai data-v="${id}"${ctx.canAsk && !busy ? "" : " disabled"}>Soạn lại tình huống này</button></div>
      ${ctx.status(`redo-${id}`)}
    </div></details>`;
}

function list(ctx) {
  const { situations } = ctx.project;
  const absent = (names, key) => lacking(names, situations, key).map((name) => names[name].toLowerCase()).join(", ");
  const groups = absent(GROUPS, "group");
  const levels = absent(LEVELS, "level");
  const gaps = [
    levels && `Chưa có tình huống mức ${levels}. Muốn có thì mở một tình huống do AI soạn và bấm "Soạn lại tình huống này".`,
    groups && `Chưa có tình huống thuộc nhóm: ${groups}.`,
  ].filter(Boolean);
  const flag = gaps.length
    ? `<p class="flag">${gaps.join(" ")} Bạn vẫn duyệt được, báo cáo sẽ ghi điều này.</p>`
    : "";
  return `<p class="situations-why">Mở từng tình huống, đọc và sửa nếu sai. Đáp án ở đây là căn cứ để chấm, nên đáp án sai thì kết luận cũng sai.</p>${flag}<div class="situations-list">${each(situations, (one) => item(ctx, one))}</div>`;
}

export default {
  started: (project) => project.situations.length > 0 || (project.requests ?? []).some((one) => filled(one.prompt)),
  missing({ project }) {
    const { situations } = project;
    if (!situations.length) return ["sáu tình huống"];
    const found = situations.flatMap((one) => problemsOf(project, one));
    if (situations.length !== TOTAL) found.unshift("đủ sáu tình huống");
    const read = seen(project);
    const left = situations.filter((one) => !read.has(one.id)).length;
    if (left) found.push(`mở xem thêm ${left} tình huống`);
    return found;
  },
  draw(ctx) {
    if (ctx.project.situations.length) {
      return `${list(ctx)}<details class="situations-again" id="situations-requests"><summary id="situations-requests-head">Yêu cầu thật của bạn và soạn lại cả bộ</summary><div>${requestBoxes(ctx)}</div></details>`;
    }
    if (!ctx.project.contract.goal || !ctx.project.endings.length)
      return empty("Cần có đặc tả nghiệp vụ và các cách kết thúc ở bước 1 và bước 2 trước.");
    return `<p class="situations-why">Ghi hai hoặc ba yêu cầu bạn từng nhận. Chữ của bạn được giữ nguyên, AI soạn thêm cho đủ sáu tình huống kèm đáp án.</p>${requestBoxes(ctx)}`;
  },
  drawn(ctx, section) {
    ctx.view.section = section;
    for (const one of section.querySelectorAll("[data-situation]")) {
      one.addEventListener("toggle", () => {
        const id = one.dataset.situation;
        if (!one.open || !one.isConnected || seen(ctx.project).has(id)) return;
        ctx.project.seen = [...seen(ctx.project), id];
        ctx.save();
        ctx.redraw();
      });
    }
  },
  input(ctx, element) {
    const { project } = ctx;
    const { request, name, field: path } = element.dataset;
    if (request !== undefined) {
      const boxes = boxesOf(ctx).map((one) => ({ ...one }));
      boxes[request][name] = element.value;
      project.requests = boxes;
      ctx.save();
      const section = element.closest("[data-step]");
      section.querySelector(`#situations-long-${request}`).textContent = tooLong(boxes[request].data);
      section.querySelector('[data-act="draft"]').disabled = !(requestsOf(boxes) && ctx.canAsk && !ctx.running("draft"));
      return;
    }
    const [, id, key] = /^situations\.(\w+)\.(\w+)$/.exec(path ?? "") ?? [];
    if (!id || project.locked) return;
    const one = project.situations.find((other) => other.id === id);
    if (key === "data") element.closest("[data-situation]").querySelector(".situations-long").textContent = tooLong(one.data);
    const kept = project.requests?.find((other) => other.situation === id);
    if (kept && (key === "prompt" || key === "data")) kept[key] = one[key];
  },
  async change(ctx, element) {
    const { project } = ctx;
    const { ending, group, level } = element.dataset;
    const target = ending ?? group ?? level;
    if (!target || !element.value) return;
    const { value } = element;
    const done = await ctx.change(PART, () => {
      const one = project.situations.find((other) => other.id === target);
      if (ending) one.ending = value;
      else if (group) one.group = value;
      else one.level = value;
      const title = `situations.${target}.title`;
      if (project.written[title] === "ai") project.written[title] = "ai_edited";
    });
    if (!done) ctx.redraw();
  },
  actions: {
    draft: draftAll,
    redraft,
    third(ctx) {
      ctx.view.third = true;
      ctx.redraw();
    },
  },
};
