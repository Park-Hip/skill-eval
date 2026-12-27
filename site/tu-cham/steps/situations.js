import { askJson } from "../ask.js";
import { empty, field } from "../frame.js";
import { LEVELS, partOf } from "../project.js";
import { ACCEPT, GROUPS } from "./situations-prompt.js";
import { filled, flat, tooLong } from "./situation-text.js";

const TOTAL = 6;
const NAMELESS = "Chưa có tên";
const PART = partOf("situations");
const ASKED = /^(prompt|data|files\..+)$/;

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

function requestsOf(form, boxes) {
  const used = boxes.map((box, at) => ({ ...box, at })).filter((box) => filled(box.prompt) || filled(box.data));
  if (used.some((box) => !filled(box.prompt) || tooLong(box.data)) || used.length < 2) return null;
  return used.map((box, i) => ({ number: i + 1, at: box.at, given: form.given(box) }));
}

function validated(project, item, group, level) {
  const good =
    filled(item.title) &&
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
    because: item.because,
    group: item.group,
    level: item.level,
    level_why: item.level_why,
  };
}

async function drafted(form, project, { requests, fresh, group = null, level = null, taken = [], signal }) {
  const real = new Map();
  const made = [];
  const asked = new Set(requests.map((one) => flat(one.given.prompt)));
  const known = new Set(taken.map(form.key));
  for (let turn = 0; turn < 2; turn++) {
    const wanted = requests.filter((one) => !real.has(one.number));
    const have = [...real.values(), ...made];
    const levels = lacking(LEVELS, have, "level");
    const short = fresh - made.length;
    const missing = Math.max(0, short, turn && fresh && !level ? levels.length : 0);
    if (!wanted.length && !missing) break;
    const prompt = form.prompt(project, {
      requests: wanted,
      fresh: missing,
      groups: lacking(GROUPS, have, "group"),
      group,
      levels,
      level,
      taken: [...taken, ...made, ...requests.filter((one) => real.has(one.number)).map((one) => one.given)],
    });
    let reply;
    try {
      reply = await askJson(prompt, form.schema(project), { signal, retryInvalid: true, accept: ACCEPT });
    } catch (error) {
      if (wanted.length || short > 0 || signal.aborted) throw error;
      break;
    }
    for (const item of reply.situations) {
      const frame = item.request ? validated(project, item) : validated(project, item, group, level);
      if (!frame) continue;
      const request = wanted.find((one) => one.number === item.request);
      const content = form.content(project, item, request?.given);
      if (!content) continue;
      const found = { ...frame, ...content };
      if (request) {
        if (!real.has(request.number)) real.set(request.number, { ...found, at: request.at, given: request.given });
        continue;
      }
      const key = form.key(found);
      if (item.request || !filled(found.prompt) || asked.has(flat(found.prompt)) || known.has(key)) continue;
      known.add(key);
      made.push(found);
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

function place(form, project, id, { at, given, ...content }) {
  const index = project.situations.findIndex((one) => one.id === id);
  const one = { id, ...content };
  if (index < 0) project.situations.push(one);
  else project.situations[index] = one;
  for (const key of Object.keys(project.written)) if (key.startsWith(`situations.${id}.`)) delete project.written[key];
  const own = given ? form.own(given) : [];
  for (const path of form.texts(one)) project.written[`situations.${id}.${path}`] = own.includes(path) ? "mentor" : "ai";
}

function fold(section, id) {
  for (const one of section.querySelectorAll(`[data-situation="${id}"], [data-situation="${id}"] details`))
    one.open = false;
}

const touched = (form, project, one) =>
  form.texts(one).some((path) => {
    const by = project.written[`situations.${one.id}.${path}`];
    return by && by !== "ai" && !(isReal(project, one) && ASKED.test(path));
  });

async function draftAll(form, ctx) {
  const { project } = ctx;
  const requests = requestsOf(form, boxesOf(ctx));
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
    drafted(form, project, { requests, fresh, signal }),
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
      if (one.given) project.requests[one.at].situation = id;
      place(form, project, id, one);
    });
    if (ctx.view.section) for (const one of project.situations) fold(ctx.view.section, one.id);
  });
}

async function redraft(form, ctx, id) {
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
  if (touched(form, project, one) && !(await ask())) return;
  const before = JSON.stringify(one);
  const others = project.situations.filter((other) => other.id !== id);
  const [absent] = lacking(LEVELS, project.situations, "level");
  const level = absent && others.some((other) => other.level === one.level) ? absent : one.level;
  const made = await ctx.task(`redo-${id}`, "AI đang soạn lại tình huống này", (signal) =>
    drafted(form, project, {
      requests: real ? [{ number: 1, given: form.kept(project, one) }] : [],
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
    const given = real ? form.kept(project, current()) : null;
    place(form, project, id, { ...next, ...given, given });
    project.seen = [...seen(project)].filter((other) => other !== id);
    fold(ctx.view.section, id);
  });
  if (done) toast("Đã soạn lại. Mở ra để đọc.");
}

const options = (entries, chosen) =>
  each(entries, ([value, label]) => `<option value="${esc(value)}"${value === chosen ? " selected" : ""}>${esc(label)}</option>`);

function select(id, label, data, entries, chosen) {
  return `<div class="pick"><label for="${id}">${label}</label><div><select id="${id}" ${data}>${options(entries, chosen)}</select></div></div>`;
}

function requestBoxes(form, ctx) {
  const boxes = boxesOf(ctx);
  const box = (one, i) => {
    const area = (name, label, rows) =>
      `<div class="field"><div class="field-head"><label for="situations-request-${i}-${name}">${label}</label></div><textarea id="situations-request-${i}-${name}" data-request="${i}" data-name="${name}" rows="${rows}">\n${esc(one[name])}</textarea></div>`;
    return `<div class="situations-request" role="group" aria-labelledby="situations-request-${i}"><h2 id="situations-request-${i}">Yêu cầu thật ${i + 1}</h2><div>${area("prompt", "Người dùng đã hỏi gì", 2)}${area("data", form.dataLabel, 2)}<p class="situations-long" id="situations-long-${i}">${tooLong(one.data)}</p></div></div>`;
  };
  const running = ctx.running("draft");
  const ready = requestsOf(form, boxes) && ctx.canAsk && !running;
  const more = boxes.length < 3 ? '<button type="button" class="quiet" data-act="third">Thêm yêu cầu thứ ba</button>' : "";
  const label = ctx.project.situations.length ? "Soạn lại cả sáu tình huống" : "Soạn sáu tình huống";
  return `${boxes.map(box).join("")}<div class="situations-go">${more}<div class="row"><button type="button" class="run" data-act="draft" data-ai${ready ? "" : " disabled"}>${label}</button><p class="hint">Cần ít nhất hai yêu cầu.</p></div>${ctx.status("draft")}</div>`;
}

const STATES = {
  broken: ["situations-broken", "Cần sửa"],
  read: ["situations-read", "Đã mở"],
  unread: ["situations-unread", "Chưa mở"],
};

const stateOf = (form, project, one) =>
  STATES[form.lacks(project, one).length ? "broken" : seen(project).has(one.id) ? "read" : "unread"];

function item(form, ctx, one) {
  const { project } = ctx;
  const { id } = one;
  const path = `situations.${id}`;
  const real = isReal(project, one);
  const ending = form.ending(one);
  const known = project.endings.some((other) => other.id === ending);
  const endings = [...(known ? [] : [["", "Chọn cách kết thúc"]]), ...project.endings.map((e) => [e.id, e.name])];
  const levels = [...(LEVELS[one.level] ? [] : [["", "Chọn mức khó"]]), ...Object.entries(LEVELS)];
  const tags = [
    `<span>${GROUPS[one.group] ?? ""}</span>`,
    LEVELS[one.level] ? `<span${one.level === "hard" ? ' class="lv hard"' : ""}>Mức ${LEVELS[one.level].toLowerCase()}</span>` : "",
    real ? '<span class="situations-real">Yêu cầu thật của bạn</span>' : "",
  ].join("");
  const state = stateOf(form, project, one);
  const busy = ctx.running(`redo-${id}`) || ctx.running("draft");
  return `<details class="situations-item" id="situations-${id}" data-situation="${id}">
    <summary id="situations-${id}-head"><b>${esc(one.title || NAMELESS)}</b><span class="side situations-state ${state[0]}">${state[1]}</span><span class="more-of situations-tags">${tags}</span></summary>
    <div class="paper rows-inside">
      ${form.body(ctx, one, {
        because: one.because ? `<p class="hint situations-because">AI dựa vào: ${esc(one.because)}</p>` : "",
        ending: select(`situations-${id}-ending`, "Cách kết thúc đúng", `data-ending="${id}"`, endings, known ? ending : ""),
      })}
      ${select(`situations-${id}-group`, "Nhóm", `data-group="${id}"`, Object.entries(GROUPS), one.group)}
      ${select(`situations-${id}-level`, "Mức khó", `data-level="${id}"`, levels, one.level)}
      ${field(ctx, `${path}.level_why`, "Vì sao ở mức này", { rows: 1 })}
      <button type="button" class="quiet" data-act="redraft" data-ai data-v="${id}"${ctx.canAsk && !busy ? "" : " disabled"}>Soạn lại tình huống này</button>
      ${ctx.status(`redo-${id}`)}
    </div></details>`;
}

function list(form, ctx) {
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
  return `<p class="lead">Mở từng tình huống, đọc và sửa nếu sai. Đáp án sai thì kết luận cũng sai.</p>${flag}<div class="rows situations-list">${each(situations, (one) => item(form, ctx, one))}</div>`;
}

function showState(form, ctx, element) {
  const card = element.closest("[data-situation]");
  const one = ctx.project.situations.find((other) => other.id === card?.dataset.situation);
  if (!one) return;
  const [name, text] = stateOf(form, ctx.project, one);
  card.querySelector("summary b").textContent = one.title || NAMELESS;
  const state = card.querySelector(".situations-state");
  state.className = `side situations-state ${name}`;
  state.textContent = text;
  form.shown?.(ctx, card, one);
}

export const situationsStep = (form) => ({
  started: (project) => project.situations.length > 0 || (project.requests ?? []).some((one) => filled(one.prompt)),
  missing({ project }) {
    const { situations } = project;
    if (!situations.length) return ["sáu tình huống"];
    const found = form.missing(project, (one) => nameOf(project, one));
    if (situations.length !== TOTAL) found.unshift("đủ sáu tình huống");
    return found;
  },
  draw(ctx) {
    if (ctx.project.situations.length) {
      return `${list(form, ctx)}<details class="fold situations-again" id="situations-requests"><summary id="situations-requests-head"><b>Yêu cầu thật của bạn</b><span>Sửa hoặc nhờ AI soạn lại cả bộ</span></summary><div class="inside">${requestBoxes(form, ctx)}</div></details>`;
    }
    if (!ctx.project.contract.goal || !ctx.project.endings.length)
      return empty("Cần có đặc tả nghiệp vụ và các cách kết thúc ở bước 1 và bước 2 trước.");
    return `<p class="lead">Ghi hai hoặc ba yêu cầu bạn từng nhận, bỏ tên thật và dữ liệu khách hàng. AI giữ nguyên chữ của bạn rồi soạn thêm cho đủ sáu tình huống kèm đáp án.</p>${requestBoxes(form, ctx)}`;
  },
  drawn(ctx, section) {
    ctx.view.section = section;
    form.drawn?.(ctx, section);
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
      section.querySelector('[data-act="draft"]').disabled = !(requestsOf(form, boxes) && ctx.canAsk && !ctx.running("draft"));
      return;
    }
    if (form.input?.(ctx, element)) {
      if (!project.locked) showState(form, ctx, element);
      return;
    }
    const [, id, key] = /^situations\.(\w+)\.(.+)$/.exec(path ?? "") ?? [];
    if (!id || project.locked) return;
    const one = project.situations.find((other) => other.id === id);
    form.typed(element, one, key);
    const kept = project.requests?.find((other) => other.situation === id);
    if (kept && ASKED.test(key)) form.remember(kept, one);
    showState(form, ctx, element);
  },
  async change(ctx, element) {
    const { project } = ctx;
    const { ending, group, level } = element.dataset;
    if (await form.change?.(ctx, element)) return;
    const target = ending ?? group ?? level;
    if (!target || !element.value) return;
    const { value } = element;
    const done = await ctx.change(PART, () => {
      const one = project.situations.find((other) => other.id === target);
      if (ending) form.setEnding(project, one, value);
      else if (group) one.group = value;
      else one.level = value;
      const title = `situations.${target}.title`;
      if (project.written[title] === "ai") project.written[title] = "ai_edited";
    });
    if (!done) ctx.redraw();
  },
  actions: {
    draft: (ctx) => draftAll(form, ctx),
    redraft: (ctx, id) => redraft(form, ctx, id),
    ...form.actions,
    third(ctx) {
      ctx.view.third = true;
      ctx.redraw();
    },
  },
});
