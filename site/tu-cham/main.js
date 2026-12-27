import { availability, resume } from "./ask.js";
import { STATE, approveBar, closeDialog, confirmBox, errorLine, inputBox, waitingLine, writtenBy } from "./frame.js";
import { PARTS, RUN, approve, editByMentor, emptyProject, isLegacyEditing, markChanged, syncEditingProject, valueAt } from "./project.js";
import report from "./report.js";
import { isBundled, isTouched, placeSample, sampleIn } from "./samples.js";
import * as store from "./store.js";
import bans from "./steps/bans.js";
import contract from "./steps/contract.js";
import criteria from "./steps/criteria.js";
import fix from "./steps/fix.js";
import milestones from "./steps/milestones.js";
import run from "./steps/run.js";
import situationForm from "./steps/situation-form.js";
import { situationsStep } from "./steps/situations.js";
import skill from "./steps/skill.js";
import situationFormV4 from "./steps/v4-situation-form.js";

const PAGES = [
  { route: "tu-cham-skill", name: "Skill của bạn", lines: ["Skill", "của bạn"], intro: "Đưa lên skill bạn muốn chấm.", steps: [skill] },
  { route: "tu-cham-buoc-1", name: "Đặc tả nghiệp vụ", lines: ["Đặc tả", "nghiệp vụ"], intro: "Ghi công việc này đòi hỏi gì, để chấm theo đó.", part: "contract", steps: [contract] },
  { route: "tu-cham-buoc-2", name: "Milestone và trách nhiệm", lines: ["Milestone và", "trách nhiệm"], intro: "Chốt những milestone phải đạt và cách chấm từng milestone.", part: "milestones", steps: [milestones, bans], before: [milestones, criteria] },
  { route: "tu-cham-buoc-3", name: "Độ phức tạp và tình huống", lines: ["Độ phức tạp", "và tình huống"], intro: "Chốt tình huống thử, mức khó và đáp án trước khi chạy.", part: "situations", steps: [situationsStep(situationFormV4)], before: [situationsStep(situationForm)] },
  { route: "tu-cham-buoc-4", name: "Chạy thật và chấm", lines: ["Chạy thật", "và chấm"], intro: "Chạy skill nhiều lượt rồi chấm theo những gì bạn đã duyệt.", lapses: RUN, steps: [run] },
  { route: "tu-cham-buoc-5", name: "Kết luận và cải tiến", lines: ["Kết luận", "và cải tiến"], intro: "Đọc kết quả, sửa skill rồi chạy lại.", steps: [report, fix] },
];
const ADDRESS = /^#tu-cham(?:-(skill|buoc-[1-5])(?:-(.*))?)?$/i;
const PAUSE = 300;
const NO_AI = "Trang này chưa gọi được AI.";
const CHECKING = "Trang đang kiểm tra xem có gọi được AI không.";
const SAY = { rate_limited: "Tài khoản của bạn đang chạm giới hạn sử dụng. Chờ một lúc rồi bấm lại." };
const BROKEN = '<p class="flag" role="alert">Phần này không hiện được. Bài chấm của bạn vẫn còn, không mất gì. Hãy tải lại trang.</p>';
const CURRENT = "skill-eval-tu-cham";

const projects = new Map();
const views = new Map();
const tasks = new Map();
const dirty = new Set();
const deleted = new Set();
let shown = null;
let canAsk = window.claude?.use ? null : false;
let saved = true;
let composing = false;
let turn = 0;
let timer;
let pending;

const stepsOf = (project, page) => (page.before && isLegacyEditing(project) ? page.before : page.steps);
const ours = () => /^#tu-cham(-|$)/i.test(location.hash);

function remembered() {
  for (const kind of ["sessionStorage", "localStorage"]) {
    try {
      const id = window[kind].getItem(CURRENT);
      if (id) return id;
    } catch {}
  }
  return remembered.id;
}

function remember(id) {
  remembered.id = id;
  for (const kind of ["sessionStorage", "localStorage"]) {
    try {
      window[kind].setItem(CURRENT, id);
    } catch {}
  }
}

async function projectFor(id) {
  if (!id || deleted.has(id)) return null;
  if (!projects.has(id)) {
    const found = await store.readEditableProject(id);
    if (!found) return null;
    if (!projects.has(id)) projects.set(id, found);
  }
  return projects.get(id);
}

function flush() {
  clearTimeout(timer);
  for (const project of dirty) {
    store.writeProject(project).catch(() => {
      saved = false;
      toast("Không lưu được. Đóng tab thì chỗ vừa sửa sẽ mất.");
    });
  }
  dirty.clear();
}

function save(project, now) {
  if (deleted.has(project.id)) return;
  project.updated_at = new Date().toISOString();
  dirty.add(project);
  clearTimeout(timer);
  if (now) flush();
  else timer = setTimeout(flush, PAUSE);
}

const mayChange = async (project, part) =>
  !part ||
  !project.locked ||
  confirmBox({ title: "Sửa sau khi đã chạy?", text: "Sửa chỗ này thì phải chạy thật lại từ đầu. Lần chạy cũ vẫn xem được.", yes: "Sửa" });

async function change(project, part, mutate) {
  if (!(await mayChange(project, part))) return false;
  mutate?.(project);
  markChanged(project, part);
  save(project, true);
  redraw();
  return true;
}

const taskName = (project, key) => `${project.id}/${key}`;

async function task(project, key, label, work) {
  const name = taskName(project, key);
  if (tasks.get(name)?.controller) return undefined;
  const controller = new AbortController();
  const entry = { controller, label };
  tasks.set(name, entry);
  resume();
  redraw();
  const say = (text) => {
    entry.label = text;
    const line = document.querySelector(`[data-say="${CSS.escape(key)}"]`);
    if (line && shown?.project === project) line.textContent = text;
  };
  const stopped = new Promise((resolve) => controller.signal.addEventListener("abort", () => resolve(undefined)));
  try {
    const value = await Promise.race([work(controller.signal, say), stopped]);
    if (controller.signal.aborted) return undefined;
    tasks.delete(name);
    return value ?? null;
  } catch (error) {
    if (!controller.signal.aborted) {
      const code = SAY[error?.code] ?? (Object.hasOwn(ERRORS, error?.code) ? ERRORS[error.code] : null);
      tasks.set(name, { error: error?.say ?? code ?? "AI chưa làm được việc này. Thử lại nhé." });
    }
    return undefined;
  } finally {
    redraw();
  }
}

function contextFor(project, page, index, rest) {
  const key = `${project.id}/${page.route}/${index}`;
  if (!views.has(key)) views.set(key, {});
  return {
    project,
    part: page.part ?? null,
    rest,
    view: views.get(key),
    get isShown() {
      return shown?.project === project && shown.page === page;
    },
    get canAsk() {
      return Boolean(canAsk);
    },
    change: (part, mutate) => change(project, part, mutate),
    save: () => save(project, true),
    redraw: () => redraw(),
    go: (route, more) => {
      location.hash = more ? `${route}-${more}` : route;
    },
    task: (name, label, work) => task(project, name, label, work),
    running: (name) => Boolean(tasks.get(taskName(project, name))?.controller),
    status: (name) => {
      const entry = tasks.get(taskName(project, name));
      if (!entry) return "";
      return entry.controller ? waitingLine(entry.label, name) : errorLine(entry.error, name);
    },
    confirm: confirmBox,
  };
}

function orElse(instead, work) {
  try {
    return work();
  } catch (error) {
    reportError(error);
    return instead;
  }
}

async function open(step, context) {
  context.view.closed = false;
  try {
    await step.load?.(context);
  } catch (error) {
    reportError(error);
    context.view.closed = true;
  }
}

const contextsOf = (project, page, rest = "") => stepsOf(project, page).map((step, index) => contextFor(project, page, index, rest));

const missingOf = (page, contexts) =>
  stepsOf(contexts[0].project, page).flatMap((step, index) => orElse(["phần không hiện được"], () => step.missing(contexts[index])));

function stateOf(project, page) {
  const { part } = page;
  if (part && project.approved[part]) return "approved";
  if (project.lapsed?.[part ?? page.lapses]) return "review";
  if (!stepsOf(project, page).some((step) => step.started(project))) return "todo";
  return part || missingOf(page, contextsOf(project, page)).length ? "doing" : "done";
}

const firstOpen = (project) =>
  PAGES.find((page) => !["approved", "done"].includes(stateOf(project, page))) ?? PAGES.at(-1);

function drawNav() {
  const { project, page } = shown;
  nameWork(project.name, "#tu-cham", "Đổi bài chấm");
  const item = (one, index) => {
    const state = stateOf(project, one);
    const here = one === page ? ' aria-current="page"' : "";
    return `<a href="#${one.route}"${here} data-state="${state}"><span class="no">${index || ""}</span><span><b>${one.lines.map((line) => `<span>${line}</span>`).join(" ")}</b><small>${STATE[state]}</small></span></a>`;
  };
  const number = PAGES.indexOf(page);
  const expanded = $("nav").classList.contains("open");
  const html = `<button type="button" class="steps-toggle" data-act="frame:steps" aria-expanded="${expanded}"><span>${number ? `Bước ${number}/${PAGES.length - 1}: ` : ""}${page.name}</span><small>${STATE[stateOf(project, page)]}</small></button>
    <nav aria-label="Các bước">${PAGES.map(item).join("")}</nav>`;
  if (drawNav.last !== html || !$("nav").querySelector("[data-state]")) {
    const focused = $("nav").contains(document.activeElement) ? document.activeElement.getAttribute("href") : null;
    $("nav").innerHTML = html;
    if (focused) $("nav").querySelector(`[href="${CSS.escape(focused)}"]`)?.focus({ preventScroll: true });
  }
  drawNav.last = html;
}

function drawBar() {
  const bar = $("bar");
  if (!bar || !shown?.project) return;
  const { project, page, rest } = shown;
  const next = PAGES[PAGES.indexOf(page) + 1];
  const html = next ? approveBar(project, page.part, missingOf(page, contextsOf(project, page, rest)), next) : "";
  bar.innerHTML = html;
  bar.hidden = !html;
}

function sampleNote({ sample, ran, ...project }) {
  const own = isBundled(sample) && ran && isTouched({ sample, ...project }) ? " Bạn đã sửa hoặc chạy lại ví dụ này. Muốn xem bản gốc thì xóa nó trong danh sách bài chấm rồi mở lại từ trang đầu." : "";
  return `<p class="flag plain"><b>Ví dụ có sẵn.</b> ${esc([...sample.limits, sample.cut].join(" "))}${own}</p>`;
}

function notes(project) {
  const line = (text) => `<p class="flag">${text}</p>`;
  const reading = project?.sample && project.ran;
  return (
    (project?.sample ? sampleNote(project) : "") +
    (saved ? "" : line("Trình duyệt đang chặn lưu. Đóng tab này thì bài chấm sẽ mất.")) +
    (canAsk !== false || reading ? "" : `<p class="flag" id="no-ai">${NO_AI} ${OWN_COPY}</p>`)
  );
}

function listPage() {
  const { list } = shown;
  const row = (project) => {
    const count = PARTS.filter((part) => project.approved[part]).length;
    return `<li><div><a class="open" href="#${firstOpen(project).route}" data-act="frame:open" data-v="${project.id}">${esc(project.name)}</a><p>Sửa ngày ${day(project.updated_at)}, đã duyệt ${count}/${PARTS.length} phần</p></div>
      <div class="acts"><button type="button" class="quiet" data-act="frame:rename" data-v="${project.id}" aria-label="Đổi tên ${esc(project.name)}">Đổi tên</button><button type="button" class="quiet" data-act="frame:delete" data-v="${project.id}" aria-label="Xóa ${esc(project.name)}">Xóa</button></div></li>`;
  };
  return `${head("Chấm skill của bạn", "Mỗi bài chấm giữ skill, thước đo và kết quả của một công việc. Mọi thứ được lưu trong trình duyệt này.")}${notes()}
    <div class="new"><label for="new-name">Tên bài chấm mới</label><div><input type="text" id="new-name" autocomplete="off" value="${esc(shown.draft)}"><button type="button" class="run" data-act="frame:create"${shown.draft.trim() ? "" : " disabled"}>Tạo bài chấm</button></div></div>
    <h2>Bài chấm đã có</h2>${list.length ? `<ul class="projects">${each(list, row)}</ul>` : '<p class="empty">Chưa có bài chấm nào.</p>'}`;
}

function stepPage() {
  const { project, page, rest } = shown;
  const contexts = contextsOf(project, page, rest);
  const sections = stepsOf(project, page).map((step, index) => {
    const html = contexts[index].view.closed ? BROKEN : orElse(BROKEN, () => step.draw(contexts[index]));
    return html ? `<section class="part" data-step="${index}">${html}</section>` : "";
  });
  return `<div class="step">${head(page.name, page.intro)}${notes(project)}${sections.join("")}</div><footer class="bar" id="bar" hidden></footer>`;
}

const KEPT = ["field", "act"];
const FOCUSABLE = "a[href], button, input, select, textarea, summary";
const TYPED = "input, select, textarea";
const GROWS = CSS.supports("field-sizing", "content");

function selectorOf(element) {
  if (!element || element === document.body) return null;
  if (element.id) return `#${CSS.escape(element.id)}`;
  if (element.matches("summary") && element.parentElement.id) return `#${CSS.escape(element.parentElement.id)} > summary`;
  if (element.matches("a[href]")) return `a[href="${CSS.escape(element.getAttribute("href"))}"]`;
  const name = KEPT.find((one) => element.dataset[one] !== undefined);
  if (!name) return null;
  const value = element.dataset.v === undefined ? "" : `[data-v="${CSS.escape(element.dataset.v)}"]`;
  return `[data-${name}="${CSS.escape(element.dataset[name])}"]${value}`;
}

function fit(root) {
  if (GROWS) return;
  for (const box of root.querySelectorAll("textarea[data-field]")) {
    if (!box.getClientRects().length) continue;
    box.style.height = "auto";
    box.style.height = `${box.scrollHeight + box.offsetHeight - box.clientHeight}px`;
  }
}

const folded = (element) => Boolean(element.closest("details:not([open]) > :not(summary)"));

const reachable = (root, also) =>
  [...root.querySelectorAll(FOCUSABLE)].filter(
    (one) => one === also || (!one.disabled && !folded(one) && one.getClientRects().length),
  );

function explain(main) {
  if (canAsk) return;
  const why = canAsk === null ? CHECKING : NO_AI;
  for (const one of main.querySelectorAll("[data-ai]")) {
    const seen = one.closest("label") ?? one;
    seen.title = why;
    one.title = why;
    if (canAsk === false) one.setAttribute("aria-describedby", "no-ai");
  }
}

function paint() {
  if (!shown) return;
  if (composing) {
    composing = "waiting";
    return;
  }
  const main = $("main");
  const focused = main.contains(document.activeElement) ? document.activeElement : null;
  const selector = selectorOf(focused);
  const place = focused ? reachable(main, focused).indexOf(focused) : -1;
  const range = focused && typeof focused.selectionStart === "number" ? [focused.selectionStart, focused.selectionEnd] : null;
  const value = range ? focused.value : null;
  const unfolded = [...main.querySelectorAll("details[id]")].map((one) => [one.id, one.open]);
  const top = scrollY;
  if (shown.project) {
    drawNav();
    main.innerHTML = stepPage();
    drawBar();
    main.querySelectorAll("[data-step]").forEach((section) => {
      const index = Number(section.dataset.step);
      const context = contextsOf(shown.project, shown.page, shown.rest)[index];
      orElse(null, () => stepsOf(shown.project, shown.page)[index].drawn?.(context, section));
    });
    explain(main);
  } else main.innerHTML = listPage();
  for (const [id, state] of unfolded) if ($(id)) $(id).open = state;
  fit(main);
  scrollTo(0, top);
  const again = selector && main.querySelector(selector);
  if (again && !again.disabled && !folded(again)) {
    if (range && !again.dataset.field) again.value = value;
    again.focus({ preventScroll: true });
    if (range) again.setSelectionRange(...range);
  } else if (place >= 0) {
    const all = reachable(main);
    const near = all[Math.min(place, all.length - 1)];
    (!near || near.matches(TYPED) ? main.querySelector("h1") : near)?.focus({ preventScroll: true });
  }
}

function redraw() {
  clearTimeout(pending);
  pending = setTimeout(paint);
}

async function openSample(id, mine) {
  let placed;
  try {
    placed = await placeSample(id);
  } catch (error) {
    reportError(error);
    if (mine === turn) $("main").innerHTML = `${head("Không mở được ví dụ", "Tải lại trang rồi thử lại.")}<p class="err">${esc(error.message)}</p>`;
    return;
  }
  const { project, fresh } = placed;
  deleted.delete(project.id);
  if (fresh) {
    projects.delete(project.id);
    for (const key of views.keys()) if (key.startsWith(`${project.id}/`)) views.delete(key);
  }
  if (mine !== turn) return;
  remember(project.id);
  const current = await projectFor(project.id);
  const reading = current.ran && !isTouched(current) ? PAGES.at(-1) : firstOpen(current);
  if (mine !== turn) return;
  location.replace(`#${reading.route}`);
}

async function show() {
  const mine = ++turn;
  flush();
  closeDialog();
  const sample = sampleIn(location.hash);
  if (sample) {
    shown = null;
    drawNav.last = null;
    await openSample(sample, mine);
    return;
  }
  if (!ours()) {
    shown = null;
    drawNav.last = null;
    return;
  }
  const [, step, rest = ""] = ADDRESS.exec(location.hash) ?? [];
  const page = PAGES.find((one) => one.route === `tu-cham-${step?.toLowerCase()}`);
  let project = null;
  let list = [];
  if (page) {
    project = await projectFor(remembered());
    if (!project) project = await projectFor((await store.listEditableProjects())[0]?.id);
  }
  if (!project) {
    list = await store.listEditableProjects();
    list = list.map((one) => projects.get(one.id) ?? one);
  }
  saved = saved && (await store.kept());
  if (mine !== turn) return;
  if (!project && location.hash !== "#tu-cham") history.replaceState(null, "", "#tu-cham");
  if (project) {
    remember(project.id);
    const contexts = contextsOf(project, page, rest);
    await Promise.all(stepsOf(project, page).map((one, index) => open(one, contexts[index])));
    if (mine !== turn) return;
  }
  const same =
    shown && shown.page === (project ? page : undefined) && shown.rest === (project ? rest : undefined) && (shown.project ?? null) === project;
  shown = project ? { project, page, rest } : { list, draft: same ? shown.draft : "" };
  document.body.className = project ? "self" : "self start";
  document.title = `${project ? page.name : "Chấm skill của bạn"} - Đánh giá skill`;
  $("top").hidden = true;
  $("top").innerHTML = "";
  $("nav").classList.remove("open");
  if (!project) {
    $("nav").innerHTML = "";
    nameWork();
  }
  drawNav.last = null;
  if (!same) $("main").innerHTML = "";
  paint();
  if (same) return;
  scrollTo(0, 0);
  $("main").querySelector("h1")?.focus({ preventScroll: true });
}

async function synced(id) {
  const mine = projects.get(id);
  const fresh = await store.readEditableProject(id);
  if (!fresh) {
    deleted.add(id);
    dirty.delete(mine);
    projects.delete(id);
  } else if (mine && !dirty.has(mine)) {
    for (const key of Object.keys(mine)) delete mine[key];
    Object.assign(mine, fresh);
    syncEditingProject(mine, fresh);
  }
  if (shown && (!shown.project || shown.project.id === id)) await show();
}

const ACTIONS = {
  async create() {
    const name = shown.draft.trim();
    if (!name) return;
    const project = emptyProject(name);
    shown.draft = "";
    projects.set(project.id, project);
    remember(project.id);
    await store.writeProject(project);
    location.hash = PAGES[0].route;
  },
  open: (id) => remember(id),
  async rename(id) {
    const project = await projectFor(id);
    const name = await inputBox({ title: "Đổi tên bài chấm", value: project.name, yes: "Lưu" });
    if (!name) return;
    project.name = name;
    save(project, true);
    await show();
  },
  async delete(id) {
    const project = await projectFor(id);
    const sure = await confirmBox({ title: "Xóa bài chấm?", text: `"${project.name}" cùng mọi lần chạy của nó sẽ mất hẳn.`, yes: "Xóa" });
    if (!sure) return;
    deleted.add(id);
    for (const [name, entry] of tasks) if (name.startsWith(`${id}/`)) entry.controller?.abort();
    dirty.delete(project);
    projects.delete(id);
    await store.deleteProject(id);
    await show();
    $("new-name")?.focus();
  },
  async approve() {
    const { project, page, rest } = shown;
    const contexts = contextsOf(project, page, rest);
    if (!page.part) return;
    if (missingOf(page, contexts).length || PARTS.slice(0, PARTS.indexOf(page.part)).some((part) => !project.approved[part])) return;
    for (const [index, step] of stepsOf(project, page).entries()) {
      if (step.beforeApprove && !(await step.beforeApprove(contexts[index]))) return;
    }
    approve(project, page.part);
    save(project, true);
    toast("Đã duyệt");
    paint();
    $("bar").querySelector("a")?.focus({ preventScroll: true });
  },
  stop(key) {
    const name = taskName(shown.project, key);
    tasks.get(name)?.controller?.abort();
    tasks.delete(name);
    redraw();
  },
  dismiss(key) {
    tasks.delete(taskName(shown.project, key));
    redraw();
  },
  steps() {
    $("nav").classList.toggle("open");
    drawNav.last = null;
    drawNav();
    $("nav").querySelector(".steps-toggle").focus();
  },
};

function stepAt(element) {
  const section = element.closest("[data-step]");
  if (!section || !shown?.project) return [];
  const index = Number(section.dataset.step);
  return [stepsOf(shown.project, shown.page)[index], contextsOf(shown.project, shown.page, shown.rest)[index]];
}

function onClick(event) {
  if (!shown) return;
  const target = event.target.closest("[data-act]");
  if (!target || target.disabled) return;
  const { act, v } = target.dataset;
  if (act.startsWith("frame:")) {
    ACTIONS[act.slice(6)](v);
    return;
  }
  const [step, ctx] = stepAt(target);
  step?.actions?.[act]?.(ctx, v, target);
}

async function typed(element) {
  const { project } = shown;
  const { field: path, part } = element.dataset;
  if (part && project.locked) {
    element.value = valueAt(project, path) ?? "";
    await change(project, part);
    return;
  }
  editByMentor(project, path, element.value);
  markChanged(project, part);
  save(project);
  const by = $("main").querySelector(`[data-by="${CSS.escape(path)}"]`);
  if (by) by.innerHTML = writtenBy(project, path);
  drawNav();
  drawBar();
}

function onInput({ target }) {
  if (!shown) return;
  if (target.id === "new-name") {
    shown.draft = target.value;
    $("main").querySelector('[data-act="frame:create"]').disabled = !target.value.trim();
  }
  if (!shown.project) return;
  if (target.dataset.field) typed(target);
  if (target.matches("textarea")) fit(target.parentElement);
  const [step, ctx] = stepAt(target);
  step?.input?.(ctx, target);
  drawBar();
}

function onChange({ target }) {
  if (!shown?.project) return;
  const [step, ctx] = stepAt(target);
  step?.change?.(ctx, target);
}

function onKey(event) {
  if (shown && event.key === "Enter" && !event.isComposing && event.target.id === "new-name") ACTIONS.create();
}

document.addEventListener("click", onClick);
document.addEventListener("input", onInput);
document.addEventListener("change", onChange);
document.addEventListener("keydown", onKey);
document.addEventListener("toggle", ({ target }) => shown?.project && target.open && fit(target), true);
addEventListener("resize", () => shown?.project && fit($("main")));
document.fonts?.ready.then(() => shown?.project && fit($("main")));
document.addEventListener("compositionstart", () => {
  composing = true;
});
document.addEventListener("compositionend", () => {
  const waited = composing === "waiting";
  composing = false;
  if (waited) redraw();
});
document.addEventListener("visibilitychange", flush);
addEventListener("pagehide", flush);
addEventListener("hashchange", show);
store.onOtherTab(synced);
show();
availability().then((found) => {
  canAsk = Boolean(found);
  redraw();
});
