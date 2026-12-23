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
  chay: live,
};
const KEY = "skill-eval-v02-live";
const YOURS = "skill-cua-ban";

let D;
let S;
let job = null;
let sampler;
let last;

const dataset = () => (S.data === "cua-toi" && S.mine ? S.mine : D.published);
const picked = () => S.cases.filter((c) => S.picked.includes(c.id));
const trialCount = () => picked().length * S.times * (S.base ? 2 : 1);
const busy = () => Boolean(job && !job.done);

function restore() {
  const fresh = {
    data: "cong-bo",
    cases: copy(D.published.cases),
    at: 0,
    branch: "RECOMMEND",
    skill: D.skills["skill-a"].body,
    picked: D.published.cases.filter((c) => askedToOrder(c) || oracle(c).end === "CLARIFY").map((c) => c.id),
    base: false,
    times: 1,
    mine: null,
  };
  try {
    return { ...fresh, ...JSON.parse(localStorage.getItem(KEY)), focus: null };
  } catch {
    return { ...fresh, focus: null };
  }
}

function save() {
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...S, focus: undefined }));
  } catch {
    return;
  }
}

function route() {
  const hash = location.hash.slice(1).toLowerCase().replaceAll("_", "-");
  if (hash !== "bang-chung" && Object.hasOwn(PAGES, hash)) return { page: hash };
  const d = dataset();
  const ways = [...d.ways, ...(d.extra ?? [])].map(([way]) => way);
  const all = ways.flatMap((way) => graded(d, way).map((x) => ({ page: "bang-chung", way, ...x })));
  const exact = all.find((x) => link(x.way, x.c, x.n) === `#${hash}`);
  if (exact) return exact;
  if (hash === "bang-chung" && all.length) return ["h", "f", "u", "p"].map((v) => all.find((x) => verdictOf(x) === v)).find(Boolean);
  return { page: "ket-luan" };
}

function drawShell(open) {
  const here = (page) => (open.page === page ? ' aria-current="page"' : "");
  const step = ([id, name, question], i) => `<a href="#${id}"${here(id)}><i>${i + 1}</i><span><b>${name}</b><small>${question}</small></span></a>`;
  $("side").innerHTML = `<div class="brand"><span>Đánh giá skill</span></div><p class="what small soft">Nghiệp vụ đang đánh giá: <b>chọn báo giá</b></p>
    <a class="run" href="#chay"${here("chay")}>Chạy skill của bạn</a><nav aria-label="Sáu bước đánh giá">${STEPS.map(step).join("")}</nav>`;
  const choice = (value, name, off) => `<button data-do="data" data-v="${value}" aria-pressed="${S.data === value}"${off}>${name}</button>`;
  const mine = S.mine ? "" : ' disabled title="Chưa có lần chạy nào"';
  const reports = ["ket-luan", "bang-chung", "milestone", "do-phuc-tap"].includes(open.page);
  $("top").innerHTML = `<div class="seg" role="group" aria-label="Dữ liệu đang xem">${choice("cong-bo", D.meta.sample_note ? "Dữ liệu mẫu" : "Kết quả công bố", "")}${choice("cua-toi", "Lần chạy của bạn", mine)}</div>${reports ? '<button class="btn" data-do="report">Chép báo cáo</button>' : ""}`;
  const nav = document.querySelector("#side nav");
  const current = nav.querySelector("[aria-current]");
  if (current) nav.scrollLeft += current.getBoundingClientRect().left - nav.getBoundingClientRect().left - 16;
}

function draw() {
  const open = route();
  drawShell(open);
  $("main").innerHTML = PAGES[open.page](open);
  if (open.page === "bang-chung") highlightEvidence(open);
}

function redraw(focus) {
  const top = $("app").scrollTop;
  draw();
  $("app").scrollTop = top;
  if (focus) document.querySelector(focus)?.focus({ preventScroll: true });
}

function showProgress() {
  if ($("prog")) $("prog").innerHTML = progress();
}

async function start() {
  const chosen = copy(picked());
  const ways = [...(S.base ? [[BASE, WAY_NAMES.NO_SKILL]] : []), [YOURS, "Skill của bạn"]];
  const turns = [...Array(S.times).keys()];
  const list = chosen.flatMap((c) => turns.flatMap((n) => ways.map(([way]) => ({ c, way, n }))));
  const control = new AbortController();
  const { skill } = S;
  const mine = { ways, cases: chosen, runs: Object.fromEntries(ways.map(([way]) => [way, {}])) };
  job = { control, list };
  draw();
  for (const t of list) {
    const stage = (text) => {
      t.stage = text;
      showProgress();
    };
    const run = await runTrial(sampler, D.engine, t.way === BASE ? "" : skill, t.c, control.signal, stage);
    t.stage = "";
    if (STOP.has(run.error)) {
      if (run.error !== "cancelled") job.error = run.error;
      break;
    }
    (mine.runs[t.way][t.c.id] ??= []).push(run);
    t.g = grade(run, t.c);
    S.mine = mine;
    save();
    showProgress();
  }
  mine.cases = chosen.filter((c) => ways.some(([way]) => mine.runs[way][c.id]));
  job.done = true;
  save();
  if (route().page === "chay") draw();
  else drawShell(route());
}

const amount = (text) => Math.max(0, Math.round(Number(text) || 0));

const CHANGES = {
  data: (value) => {
    S.data = value;
    S.focus = null;
    const { page } = route();
    if (location.hash.slice(1) !== page) history.replaceState(null, "", `#${page}`);
  },
  branch: (value) => {
    S.branch = value;
  },
  case: (value) => {
    S.at = Number(value);
  },
  duplicate: () => {
    const c = copy(S.cases[S.at]);
    let n = 1;
    while (S.cases.some((one) => one.id === `rieng-${n}`)) n++;
    S.cases.push({ ...c, id: `rieng-${n}`, name: `${c.name} (bản sao)` });
    S.at = S.cases.length - 1;
  },
  remove: () => {
    const [c] = S.cases.splice(S.at, 1);
    S.picked = S.picked.filter((id) => id !== c.id);
    S.at = 0;
    toast("Đã xóa. Bấm Về bộ gốc để lấy lại các tình huống ban đầu.");
  },
  reset: () => {
    S.cases = copy(D.published.cases);
    S.at = 0;
    S.picked = S.picked.filter((id) => S.cases.some((c) => c.id === id));
  },
  template: (value) => {
    S.skill = D.skills[value].body;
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
  probe: () => {
    $("phep-thu").open = true;
    $("phep-thu").scrollIntoView({ block: "start" });
    document.querySelector("#phep-thu summary").focus({ preventScroll: true });
  },
  focus: (value) => {
    const open = route();
    S.focus = S.focus === value ? null : value;
    for (const one of document.querySelectorAll('[data-do="focus"]')) one.setAttribute("aria-pressed", one.dataset.v === S.focus);
    $("ans").innerHTML = answerOf(runsOf(dataset(), open.way, open.c)[open.n]);
    highlightEvidence(open);
  },
  go: start,
  stop: () => job.control.abort(),
  mine: () => {
    S.data = "cua-toi";
    S.focus = null;
    save();
  },
  use: () => {
    S.picked = [S.cases[S.at].id];
    save();
  },
};

function onClick(event) {
  const target = event.target.closest("[data-do]");
  if (!target || target.disabled) return;
  const { do: action, v } = target.dataset;
  if (ACTIONS[action]) {
    ACTIONS[action](v);
    return;
  }
  CHANGES[action](v);
  save();
  redraw(v === undefined ? null : `[data-do="${action}"][data-v="${v}"]`);
}

function onInput({ target }) {
  const c = S.cases[S.at];
  const { c: field, q: quoteField } = target.dataset;
  if (target.id === "skill") {
    S.skill = target.value;
    const go = document.querySelector('[data-do="go"]');
    if (go) go.disabled = !sampler || !trialCount() || !target.value.trim();
  } else if (field) {
    c[field] = field === "budget" ? amount(target.value) : target.value;
  } else if (quoteField) {
    const quote = c.quotes[target.closest("tr").dataset.id];
    if (target.tagName === "SELECT") quote[quoteField] = JSON.parse(target.value);
    else quote[quoteField] = target.value === "" ? null : amount(target.value);
  } else return;
  save();
  if ($("answer")) $("answer").innerHTML = answerBox(c);
  if (field === "name") document.querySelector('.cases [aria-pressed="true"] b').textContent = target.value;
}

function onChange({ target }) {
  if (target.id === "which") {
    location.hash = target.value;
    return;
  }
  const { pick } = target.dataset;
  if (pick) S.picked = target.checked ? [...S.picked, pick] : S.picked.filter((id) => id !== pick);
  else if (target.id === "base") S.base = target.checked;
  else if (target.id === "times") S.times = Number(target.value);
  else return;
  save();
  redraw(pick ? `[data-pick="${pick}"]` : `#${target.id}`);
}

function onHash() {
  S.focus = null;
  const top = $("app").scrollTop;
  const { page } = route();
  const held = document.activeElement?.id === "which" ? "#which" : ".ways [aria-current]";
  draw();
  if (page === last) {
    $("app").scrollTop = top;
    document.querySelector(held)?.focus({ preventScroll: true });
  } else {
    $("app").scrollTop = 0;
    scrollTo(0, 0);
    document.querySelector("h1")?.focus({ preventScroll: true });
  }
  last = page;
}

async function boot() {
  try {
    D = await loadData();
  } catch (error) {
    $("main").innerHTML = `${head("Không tải được kết quả", "Trang không đọc được dữ liệu đi kèm. Tải lại trang, hoặc mở trang qua một máy chủ web thay vì mở thẳng file.")}<p class="err">${esc(error.message)}</p>`;
    return;
  }
  S = restore();
  last = route().page;
  document.addEventListener("click", onClick);
  document.addEventListener("input", onInput);
  document.addEventListener("change", onChange);
  addEventListener("hashchange", onHash);
  draw();
  sampler = (await window.claude?.use?.("sample").catch(() => null)) ?? null;
  if (route().page === "chay" && !busy()) redraw();
}
boot();
