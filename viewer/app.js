"use strict";
const STEPS = [
  ["dac-ta", "Đặc tả nghiệp vụ", "Skill có nghĩa vụ gì?"],
  ["do-phuc-tap", "Độ phức tạp", "Tình huống khác nhau ở đâu?"],
  ["milestone", "Milestone và trách nhiệm", "Khi nào làm, dừng, chuyển giao?"],
  ["tinh-huong", "Tình huống đánh giá", "Cần kiểm chứng điều gì?"],
  ["bang-chung", "Bằng chứng", "Điều gì đã xảy ra?"],
  ["ket-luan", "Kết luận", "Skill phù hợp tới đâu?"],
];
const PAGES = {
  "ket-luan": conclusion,
  "bang-chung": evidence,
  "dac-ta": spec,
  "do-phuc-tap": levels,
  "tinh-huong": cases,
  milestone,
  chay: () => P.own.live(),
};
const WITH_REPORT = ["ket-luan", "bang-chung", "milestone", "do-phuc-tap"];
const FIRST_TASK = "bao-gia";
const V = { data: {}, branch: {}, at: {}, focus: null };

let packs = [];
let P = null;
let last;
const loaded = new Map();

const dataset = () => P.sets[current()] ?? null;
const hasPage = (name) => Object.hasOwn(PAGES, name) && (name !== "chay" || Boolean(P.own?.live));

function address() {
  const hash = location.hash.slice(1).toLowerCase().replaceAll("_", "-");
  const [first, ...rest] = hash.split("/");
  if (!hash) return {};
  if (packs.some((one) => one.id === first)) return { pack: first, rest: rest.join("/") };
  return { pack: FIRST_TASK, rest: hash };
}

function trialAt(d, name) {
  const all = d ? d.ways.flatMap((way) => graded(d, way.id)) : [];
  if (name !== "bang-chung") return all.find((x) => link(x) === to(name));
  return ["h", "f", "u", "p"].map((v) => all.find((x) => verdictOf(x) === v)).find(Boolean);
}

function place() {
  const { rest } = address();
  if (rest !== "bang-chung" && hasPage(rest)) return { page: rest };
  const x = trialAt(dataset(), rest);
  if (x || rest === "bang-chung") return { page: "bang-chung", ...x };
  return { page: "ket-luan" };
}

function followTrial() {
  const { rest } = address();
  if (!rest || hasPage(rest) || trialAt(dataset(), rest)) return;
  const other = Object.keys(P.sets).find((name) => trialAt(P.sets[name], rest));
  if (other) V.data[P.id] = other;
}

function drawShell(open) {
  document.body.className = P ? "" : "start";
  document.title = P ? `${P.view.title} - Đánh giá skill` : "Đánh giá skill";
  if (!P) return;
  const here = (page) => (open.page === page ? ' aria-current="page"' : "");
  const step = ([id, name, question], i) => `<a href="${to(id)}"${here(id)}><i>${i + 1}</i><span><b>${name}</b><small>${question}</small></span></a>`;
  $("side").innerHTML = `<a class="brand" href="#"><span>Đánh giá skill</span></a><p class="what"><b>${esc(P.view.title)}</b><a class="small" href="#">Đổi nghiệp vụ</a></p>
    ${P.own?.live ? `<a class="run" href="${to("chay")}"${here("chay")}>Chạy skill của bạn</a>` : ""}<nav aria-label="Sáu bước đánh giá">${STEPS.map(step).join("")}</nav>`;
  const names = { [PUBLISHED]: P.sets[PUBLISHED]?.meta.sample_note ? "Dữ liệu mẫu" : "Kết quả công bố", [TRIED]: "Chạy thử", [YOURS]: "Lần chạy của bạn" };
  const offered = [PUBLISHED, ...(P.sets[TRIED] ? [TRIED] : []), ...(P.own?.live ? [YOURS] : [])];
  const choice = (one) => `<button data-do="data" data-v="${one}" aria-pressed="${current() === one}"${one === YOURS && !P.sets[one] ? ' disabled title="Chưa có lần chạy nào"' : ""}>${names[one]}</button>`;
  const choices = offered.length > 1 ? `<div class="seg" role="group" aria-label="Dữ liệu đang xem">${each(offered, choice)}</div>` : "";
  const copying = dataset() && WITH_REPORT.includes(open.page) ? '<button class="btn" data-do="report">Chép báo cáo</button>' : "";
  $("top").innerHTML = choices + copying;
  $("top").hidden = !choices && !copying;
  const nav = document.querySelector("#side nav");
  const now = nav.querySelector("[aria-current]");
  if (now) nav.scrollLeft += now.getBoundingClientRect().left - nav.getBoundingClientRect().left - 16;
}

function draw() {
  const open = P ? place() : {};
  drawShell(open);
  $("main").innerHTML = P ? PAGES[open.page](open) : home();
  if (open.page === "bang-chung") highlightEvidence(open);
}

function redraw(focus) {
  const top = $("app").scrollTop;
  draw();
  $("app").scrollTop = top;
  if (focus) document.querySelector(focus)?.focus({ preventScroll: true });
}

const CHANGES = {
  data: (value) => {
    V.data[P.id] = value;
    V.focus = null;
    const { rest } = address();
    const { page } = place();
    if (rest !== page) history.replaceState(null, "", to(page));
  },
  branch: (value) => {
    V.branch[P.id] = value;
  },
  case: (value) => {
    V.at[P.id] = Number(value);
  },
};

const ACTIONS = {
  report: () => {
    const copied = navigator.clipboard?.writeText(report()) ?? Promise.reject();
    copied.then(
      () => toast("Đã chép báo cáo"),
      () => toast("Trình duyệt không cho chép"),
    );
  },
  open: (value) => {
    $(value).open = true;
    $(value).scrollIntoView({ block: "start" });
    document.querySelector(`#${value} summary`).focus({ preventScroll: true });
  },
  focus: (value) => {
    const open = place();
    V.focus = V.focus === value ? null : value;
    for (const one of document.querySelectorAll('[data-do="focus"]')) one.setAttribute("aria-pressed", one.dataset.v === V.focus);
    $("ans").innerHTML = answerOf(runsOf(dataset(), open.way, open.c)[open.n]);
    highlightEvidence(open);
  },
};

function onClick(event) {
  const target = event.target.closest("[data-do]");
  if (!target || target.disabled) return;
  const { do: name, v } = target.dataset;
  const act = P.own?.actions?.[name] ?? ACTIONS[name];
  if (act) {
    act(v);
    return;
  }
  (P.own?.changes?.[name] ?? CHANGES[name])(v);
  P.own?.keep?.();
  redraw(v === undefined ? null : `[data-do="${name}"][data-v="${v}"]`);
}

function onChange({ target }) {
  if (target.id === "which") location.hash = target.value;
  else P?.own?.change?.(target);
}

function failure(error) {
  P = null;
  drawShell({});
  $("main").innerHTML = `${head("Không tải được kết quả", "Trang không đọc được dữ liệu đi kèm. Tải lại trang, hoặc mở trang qua một máy chủ web thay vì mở thẳng file.")}<p class="err">${esc(error.message)}</p>`;
}

async function enter() {
  const { pack } = address();
  if (pack && !loaded.has(pack)) {
    const next = await loadPack(pack);
    if (next.own?.restore) V.data[pack] = next.own.restore(next);
    loaded.set(pack, next);
  }
  if (pack !== address().pack) return false;
  P = pack ? loaded.get(pack) : null;
  if (P) followTrial();
  return true;
}

async function onHash() {
  const top = $("app").scrollTop;
  const held = document.activeElement?.id === "which" ? "#which" : ".ways [aria-current]";
  try {
    if (!(await enter())) return;
  } catch (error) {
    failure(error);
    return;
  }
  V.focus = null;
  draw();
  const page = P ? `${P.id}/${place().page}` : "";
  if (page === last) {
    $("app").scrollTop = top;
    document.querySelector(held)?.focus({ preventScroll: true });
  } else {
    $("app").scrollTop = 0;
    scrollTo(0, 0);
    document.querySelector("h1")?.focus({ preventScroll: true });
  }
  last = page;
  P?.own?.connect?.();
}

async function boot() {
  try {
    packs = await readJson("packs");
    await enter();
  } catch (error) {
    failure(error);
    return;
  }
  last = P ? `${P.id}/${place().page}` : "";
  document.addEventListener("click", onClick);
  document.addEventListener("input", ({ target }) => P?.own?.input?.(target));
  document.addEventListener("change", onChange);
  addEventListener("hashchange", onHash);
  draw();
  P?.own?.connect?.();
}
boot();
