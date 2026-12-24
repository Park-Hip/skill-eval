"use strict";
const SECTIONS = [
  ["ket-luan", "Kết luận", "Dùng được chưa, cần sửa gì?"],
  ["bang-chung", "Bằng chứng", "AI làm sai ở đâu?"],
  ["cach-cham", "Cách chấm", "Vì sao kết luận như vậy?"],
];
const MEASURING = ["dac-ta", "tinh-huong", "milestone", "do-phuc-tap"];
const PAGES = {
  "ket-luan": conclusion,
  "bang-chung": (open) => (open.c ? trialPage(open) : errorsPage(open)),
  "cach-cham": method,
  "dac-ta": spec,
  "do-phuc-tap": levels,
  "tinh-huong": cases,
  milestone,
  chay: () => P.own.live(),
};
const WITH_REPORT = ["ket-luan", "bang-chung", "cach-cham"];
const FIRST_TASK = "bao-gia";
const V = { data: {}, branch: {}, at: {}, focus: null };

let packs = [];
let P = null;
let last;
const loaded = new Map();

const dataset = () => P.sets[current()] ?? null;
const hasPage = (name) => Object.hasOwn(PAGES, name) && (name !== "chay" || Boolean(P.own?.live));

const selfGraded = () => /^#tu-cham(-|$)/i.test(location.hash);

function address() {
  const hash = selfGraded() ? "" : location.hash.slice(1).toLowerCase().replaceAll("_", "-");
  const [first, ...rest] = hash.split("/");
  if (!hash) return {};
  if (packs.some((one) => one.id === first)) return { pack: first, rest: rest.join("/") };
  return { pack: FIRST_TASK, rest: hash };
}

function trialAt(d, name) {
  const all = d ? d.ways.flatMap((way) => graded(d, way.id)) : [];
  return all.find((x) => link(x) === to(name));
}

function place() {
  const { rest } = address();
  const [name, part] = (rest ?? "").split("/");
  if (name === "ket-luan" || name === "bang-chung") return { page: name, picked: part };
  if (name === "cach-cham") return { page: name, fold: part };
  if (hasPage(rest)) return { page: rest };
  const x = trialAt(dataset(), rest);
  return x ? { page: "bang-chung", ...x } : { page: "ket-luan" };
}

function openWay({ page, picked, way }) {
  const d = dataset();
  if (!d || (page !== "ket-luan" && page !== "bang-chung")) return undefined;
  if (way) return d.ways.find((one) => one.id === way);
  return page === "ket-luan" ? cardWay(d, picked) : evidenceWay(d, picked);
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
  const marked = MEASURING.includes(open.page) ? "cach-cham" : open.page;
  const here = (page) => (marked === page ? ' aria-current="page"' : "");
  const way = openWay(open);
  const carried = (page) => (way && (page === "bang-chung" || (page === "ket-luan" && !way.base)) ? `${page}/${way.id}` : page);
  const section = ([id, name, question]) => `<a href="${to(carried(id))}"${here(id)}><b>${name}</b><small>${question}</small></a>`;
  $("side").innerHTML = `<a class="brand" href="#"><span>Đánh giá skill</span></a><p class="what"><b>${esc(P.view.title)}</b><a class="small" href="#">Đổi nghiệp vụ</a></p>
    ${P.own?.live ? `<a class="run" href="${to("chay")}"${here("chay")}>Chạy skill của bạn</a>` : ""}<nav aria-label="Các phần">${SECTIONS.map(section).join("")}</nav>`;
  const names = { [PUBLISHED]: P.sets[PUBLISHED]?.meta.sample_note ? "Dữ liệu mẫu" : "Kết quả công bố", [TRIED]: "Chạy thử", [YOURS]: "Lần chạy của bạn" };
  const offered = [PUBLISHED, ...(P.sets[TRIED] ? [TRIED] : []), ...(P.own?.live ? [YOURS] : [])];
  const choice = (one) => `<button data-do="data" data-v="${one}" aria-pressed="${current() === one}"${one === YOURS && !P.sets[one] ? ' disabled title="Chưa có lần chạy nào"' : ""}>${names[one]}</button>`;
  const choices = offered.length > 1 ? `<div class="seg" role="group" aria-label="Dữ liệu đang xem">${each(offered, choice)}</div>` : "";
  const copying = dataset() && WITH_REPORT.includes(open.page) ? '<button class="btn" data-do="report">Chép báo cáo</button>' : "";
  $("top").innerHTML = choices + copying;
  $("top").hidden = !choices && !copying;
}

function draw() {
  const open = P ? place() : {};
  drawShell(open);
  $("main").innerHTML = P ? PAGES[open.page](open) : home();
  highlightEvidence(open);
}

function reveal() {
  const { fold: id } = P ? place() : {};
  const found = id ? $(id) : null;
  if (!found?.matches(".fold")) return;
  found.open = true;
  found.scrollIntoView({ block: "start" });
  found.querySelector("summary").focus({ preventScroll: true });
}

const shownPage = () => {
  if (!P) return "";
  const { page, c } = place();
  return `${P.id}/${page}${c ? "/trial" : ""}`;
};

function redraw(focus) {
  const top = $("app").scrollTop;
  draw();
  $("app").scrollTop = top;
  if (focus) document.querySelector(focus)?.focus({ preventScroll: true });
}

const CHANGES = {
  data: (value) => {
    const { page, way } = place();
    V.data[P.id] = value;
    V.focus = null;
    if (address().rest.split("/")[0] !== page) history.replaceState(null, "", to(way ? `${page}/${way}` : page));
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
  const held = document.activeElement?.id === "which" ? "#which" : ".ways [aria-current], .picker [aria-current]";
  if (selfGraded()) {
    P = null;
    last = null;
    return;
  }
  try {
    if (!(await enter())) return;
  } catch (error) {
    failure(error);
    return;
  }
  V.focus = null;
  draw();
  const page = shownPage();
  if (page === last) {
    $("app").scrollTop = top;
    document.querySelector(held)?.focus({ preventScroll: true });
  } else {
    $("app").scrollTop = 0;
    scrollTo(0, 0);
    document.querySelector("h1")?.focus({ preventScroll: true });
  }
  last = page;
  reveal();
  P?.own?.connect?.();
}

async function boot() {
  try {
    packs = await readJson("packs");
    await enter();
  } catch (error) {
    if (!selfGraded()) failure(error);
    else addEventListener("hashchange", () => selfGraded() || location.reload());
    return;
  }
  last = selfGraded() ? null : shownPage();
  document.addEventListener("click", onClick);
  document.addEventListener("input", ({ target }) => P?.own?.input?.(target));
  document.addEventListener("change", onChange);
  addEventListener("hashchange", onHash);
  if (selfGraded()) return;
  draw();
  reveal();
  P?.own?.connect?.();
}
boot();
