import { availability } from "../ask.js";
import { empty } from "../frame.js";
import {
  acceptLevels,
  agreement,
  askedCriteria,
  draftLevels,
  lockPilot,
  newPilot,
  openComparison,
  pendingCriteria,
  pendingOf,
  phaseOf,
  regrade,
  rowsOf,
  setMark,
  sidesOf,
  situationOf,
  staleReason,
  trialOf,
  unclearCriteria,
  unfinished,
} from "../pilot.js";
import {
  BUSY_ELSEWHERE,
  NO_CLAUDE,
  NO_TOOLS,
  activity,
  continueRun,
  estimate,
  faultsOf,
  isDone,
  onProgress,
  readProgress,
  startRun,
} from "../run.js";
import { STOPS, modelName } from "./run.js";

const KEY = "pilot";
const POLL = 1500;
const KINDS = { forbidden: "Điều cấm", required: "Bắt buộc", nice: "Nên có" };
const LEVEL_NAMES = { pass: "Đạt khi", partial: "Một phần khi", fail: "Trượt khi" };
const STALE = {
  unlocked: "Thước đo đã sửa sau khi khóa.",
  lost: "Không còn tìm thấy câu trả lời của lần chấm thử trước.",
  approved: "Đặc tả, milestone hoặc tình huống đã được duyệt lại sau lần chấm thử trước.",
  inputs: "Skill hoặc model đã đổi sau lần chấm thử trước.",
};
const watched = new WeakSet();
let poller;

const word = (mark, forbidden) => {
  if (forbidden && mark === "pass") return "Không phạm";
  if (forbidden && mark === "fail") return "Phạm";
  return { pass: "Đạt", partial: "Một phần", fail: "Trượt", unsure: "Không chắc", unclear: "Chưa rõ" }[mark];
};

const foundOf = ({ view, project }) => (view.found && view.found.run.id === project.pilot?.run ? view.found : null);

async function refresh(view, project) {
  view.found = project.pilot ? await readProgress(project.pilot.run) : null;
  view.active = await activity(project.id);
}

function watch(ctx) {
  const { view, project, redraw } = ctx;
  if (watched.has(view)) return;
  watched.add(view);
  availability().then((found) => {
    view.tools = found ? found.tools : null;
    redraw();
  });
  onProgress((event) => {
    if (event.project !== project.id || event.run.id !== project.pilot?.run) return;
    view.active = event.active ? "here" : null;
    view.found = { run: event.run, trials: event.trials };
  });
}

const flag = (...lines) => `<div class="pilot-flag">${lines.map((line) => `<p>${line}</p>`).join("")}</div>`;

const off = (view) => (view.tools === true ? "" : " disabled");

const blocker = (view) => (view.tools === null ? flag(NO_CLAUDE) : view.tools === false ? flag(NO_TOOLS) : "");

const lead =
  '<p class="pilot-lead">Bạn chấm sáu câu trả lời trước, để chắc AI chấm giống bạn. Trang giấu câu nào dùng skill và giấu điểm của AI cho tới khi bạn chấm xong.</p>';

function startView(ctx) {
  const { project, view } = ctx;
  const reason = staleReason(project, foundOf(ctx));
  const { calls } = estimate(project, { kind: "pilot" });
  return `${lead}${reason ? flag(`<b>${STALE[reason]}</b>`, "Bạn cần chấm thử lại. Điểm đã chấm lần trước không được dùng lại.") : ""}
    <p class="pilot-count">Khoảng <b>${calls}</b> lần gọi Claude, trừ vào gói Claude của bạn. Giữ tab này mở cho tới khi xong.</p>
    ${blocker(view)}<div class="pilot-acts"><button type="button" class="run" data-act="start"${off(view)}>${reason ? "Tạo lại sáu câu để chấm thử" : "Tạo sáu câu để chấm thử"}</button></div>`;
}

function runView(ctx) {
  const { view } = ctx;
  if (view.active === "elsewhere") return `${lead}${flag(BUSY_ELSEWHERE)}`;
  const { run, trials } = foundOf(ctx);
  const faults = faultsOf(trials).length;
  if (run.finished_at) {
    return `${lead}${flag(`<b>${faults} câu thiếu kết quả vì lỗi kỹ thuật.</b>`, "Chạy lại chỉ làm phần bị lỗi.")}${blocker(view)}
      <div class="pilot-acts"><button type="button" class="run" data-act="again"${off(view)}>Chạy lại phần lỗi</button></div>`;
  }
  const [cause, next] =
    run.stopped === "model"
      ? [
          `Claude trả lời bằng ${esc(modelName(run.stopped_model))} thay vì ${esc(modelName(run.frozen.model))}. Câu đó đã bị bỏ.`,
          'Bấm Chạy tiếp để thử lại, hoặc chọn model khác ở trang <a href="#tu-cham-skill">Skill của bạn</a>.',
        ]
      : (STOPS[run.stopped] ?? ["Việc tạo sáu câu đang tạm dừng.", "Bấm Chạy tiếp để làm nốt."]);
  return `${lead}${flag(`<b>${cause}</b>`, `Đã xong ${trials.filter(isDone).length}/${trials.length} câu.`, next)}${blocker(view)}
    <div class="pilot-acts"><button type="button" class="run" data-act="goOn"${off(view)}>Chạy tiếp</button></div>`;
}

const current = (ctx) => {
  const { project, view } = ctx;
  const { order } = project.pilot;
  view.at ??= Math.max(0, order.indexOf(unfinished(project, foundOf(ctx))[0]));
  return Math.min(view.at, order.length - 1);
};

const fileList = (trial) =>
  each(trial.files ?? [], (file) => `<div class="pilot-file"><p class="pilot-label">Tệp ${esc(file.path)}</p><pre>${esc(file.text)}</pre></div>`);

const answerBody = (trial) =>
  `${trial.answer?.trim() ? `<div class="pilot-text">${markdown(trial.answer)}</div>` : trial.files?.length ? "" : '<p class="soft">Không có câu trả lời.</p>'}${fileList(trial)}`;

function markRow(ctx, id, number, criterion) {
  const forbidden = criterion.kind === "forbidden";
  const chosen = ctx.project.pilot.mentor[id]?.[criterion.id];
  const choices = ["pass", ...(criterion.levels.partial !== null ? ["partial"] : []), "fail", "unsure"];
  const choice = (mark) => {
    const name = `pilot-${number}-${criterion.id}`;
    const about = mark === "unsure" ? "Chỗ này không tính là lệch." : criterion.levels[mark];
    return `<label class="pilot-choice"><input type="radio" id="${name}-${mark}" name="${name}" value="${mark}" data-criterion="${criterion.id}"${chosen === mark ? " checked" : ""}><span><b>${mark === "unsure" ? "Tôi không chắc" : word(mark, forbidden)}</b><span>${esc(about)}</span></span></label>`;
  };
  return `<fieldset class="pilot-row"><legend><b>${esc(criterion.name)}</b><span class="pilot-kind" data-kind="${criterion.kind}">${KINDS[criterion.kind]}</span></legend>${each(choices, choice)}</fieldset>`;
}

function markView(ctx) {
  const { project } = ctx;
  const found = foundOf(ctx);
  const { order } = project.pilot;
  const index = current(ctx);
  const id = order[index];
  const number = index + 1;
  const trial = trialOf(found, id);
  const situation = situationOf(found, id);
  const ending = found.run.frozen.endings.find((one) => one.id === situation.ending);
  const rows = rowsOf(project, found, id);
  const body =
    trial.state === "graded"
      ? `<p class="pilot-label">Câu trả lời</p>${answerBody(trial)}
        <dl class="pilot-key"><dt>Cách kết thúc đúng</dt><dd>${esc(ending?.name ?? "")}</dd><dt>Đáp án bạn đã duyệt</dt><dd>${esc(situation.answer)}</dd></dl>
        ${rows.length ? each(rows, (one) => markRow(ctx, id, number, one)) : '<p class="soft">Câu này không có gì cần bạn chấm.</p>'}`
      : '<p class="soft">Claude không trả lời được câu này, nên không có gì để chấm.</p>';
  const nav = (at, label, id) =>
    `<button type="button" class="btn" id="${id}" data-act="answer" data-v="${at}"${at < 0 || at >= order.length ? " disabled" : ""}>${label}</button>`;
  return `${lead}<ol class="pilot-tabs" aria-label="Sáu câu trả lời">${tabs(ctx)}</ol>
    <article class="pilot-answer"><h3>Câu ${number}/${order.length}</h3>
      <p class="pilot-label">Người dùng hỏi</p><p class="pilot-prompt">${esc(situation.prompt)}</p>
      ${situation.data?.trim() ? `<details class="pilot-data" id="pilot-data-${number}"><summary>Dữ liệu đi kèm</summary><p class="pilot-prompt">${esc(situation.data)}</p></details>` : ""}
      ${body}</article>
    <div class="pilot-nav">${nav(index - 1, "Câu trước", "pilot-back")}${nav(index + 1, "Câu sau", "pilot-next")}</div><div data-pilot-state>${state(ctx)}</div>`;
}

function tabs(ctx) {
  const { order } = ctx.project.pilot;
  const open = unfinished(ctx.project, foundOf(ctx));
  const index = current(ctx);
  const tab = (id, at) => {
    const done = !open.includes(id);
    return `<li><button type="button" data-act="answer" data-v="${at}" data-done="${done}" aria-label="Câu ${at + 1}, ${done ? "đã chấm" : "chưa chấm xong"}"${at === index ? ' aria-current="true"' : ""}>${at + 1}</button></li>`;
  };
  return order.map(tab).join("");
}

function state(ctx) {
  const { length } = ctx.project.pilot.order;
  const left = unfinished(ctx.project, foundOf(ctx)).length;
  return left
    ? `<p class="small soft">Còn ${left} câu chưa chấm xong.</p>`
    : `<div class="pilot-done"><p><b>Bạn đã chấm đủ ${length} câu.</b></p><p>Mở phần so sánh rồi thì không đổi được điểm đã chấm.</p><button type="button" class="run" id="pilot-compare" data-act="compare">Mở phần so sánh</button></div>`;
}

function difference(ctx, criterion, id) {
  const { project } = ctx;
  const found = foundOf(ctx);
  const forbidden = criterion.kind === "forbidden";
  const number = project.pilot.order.indexOf(id) + 1;
  const theirs = project.pilot.ai_now[id][criterion.id];
  const trial = trialOf(found, id);
  const answer = trial
    ? `<details class="pilot-data" id="pilot-see-${criterion.id}-${number}"><summary>Xem câu hỏi và câu trả lời</summary><p class="pilot-prompt">${esc(situationOf(found, id).prompt)}</p>${answerBody(trial)}</details>`
    : "";
  return `<li><p class="pilot-pair"><b>Câu ${number}</b><span>Bạn: <b>${word(project.pilot.mentor[id][criterion.id], forbidden)}</b></span><span>AI: <b>${word(theirs.mark, forbidden)}</b></span></p>
    ${theirs.quote ? `<p class="pilot-quote">AI dựa vào câu: <q>${esc(theirs.quote)}</q></p>` : ""}<p class="small soft">${esc(theirs.said)}</p>${answer}</li>`;
}

function draftForm(ctx, criterion) {
  const { id } = criterion;
  const draft = ctx.view[`draft.${id}`];
  const levels = Object.keys(LEVEL_NAMES).filter((level) => draft.drafted[level] !== null);
  const row = (level) =>
    `<div class="pilot-level"><div><p class="pilot-label">${LEVEL_NAMES[level]}, mô tả cũ</p><p>${esc(criterion.levels[level])}</p></div>
      <div><label class="pilot-label" for="pilot-new-${id}-${level}">${LEVEL_NAMES[level]}, mô tả mới</label><textarea id="pilot-new-${id}-${level}" rows="3" data-draft="${id}" data-level="${level}">\n${esc(draft.edited[level])}</textarea></div></div>`;
  const blank = levels.some((level) => !draft.edited[level].trim());
  return `<div class="pilot-draft">${each(levels, row)}<div class="pilot-acts"><button type="button" class="run" data-act="accept" data-v="${id}"${blank || !ctx.canAsk ? " disabled" : ""}>Dùng mô tả mới và chấm lại</button><button type="button" class="btn" data-act="discard" data-v="${id}">Giữ mô tả cũ</button></div></div>`;
}

function remedy(ctx, criterion, differs) {
  const { project } = ctx;
  const { id } = criterion;
  if (criterion.kind === "forbidden") {
    if (!differs) return "";
    const source = project.contract.requirements.find((one) => one.id === criterion.from);
    return `<div class="pilot-rule"><p>Điều cấm được chấm theo đúng câu chữ bạn đã duyệt, nên trang không viết lại.</p>
      <p class="pilot-quote"><q>${esc(source?.text ?? criterion.name)}</q></p>
      <p><a href="#tu-cham-buoc-1">Sửa ở đặc tả, bước 1</a>. Sửa rồi thì phải duyệt lại các phần sau và chấm thử lại.</p></div>`;
  }
  const rewriting = ctx.status(`rewrite-${id}`);
  const grading = ctx.status(`regrade-${id}`);
  if (project.pilot.rewritten.includes(id)) {
    const left = foundOf(ctx) ? pendingOf(project, foundOf(ctx), id).length : 0;
    const goOn =
      left && !ctx.running(`regrade-${id}`)
        ? `<p class="pilot-left">Còn ${left} câu chưa chấm lại.</p><div class="pilot-acts"><button type="button" class="run" data-act="regrade" data-v="${id}"${ctx.canAsk ? "" : " disabled"}>Chấm tiếp</button></div>`
        : "";
    return `${grading}${goOn}<p class="pilot-once small soft">Đã viết lại một lần. Muốn đổi nữa thì sửa ở <a href="#tu-cham-buoc-3">bước 3</a> rồi chấm thử lại.</p>`;
  }
  if (!differs || !foundOf(ctx)) return "";
  if (ctx.view[`draft.${id}`]) return draftForm(ctx, criterion);
  const button = ctx.running(`rewrite-${id}`)
    ? ""
    : `<div class="pilot-acts"><button type="button" class="btn" data-act="rewrite" data-v="${id}"${ctx.canAsk ? "" : " disabled"}>AI viết lại mô tả theo cách bạn chấm</button></div>`;
  return `${rewriting}${button}`;
}

function card(ctx, criterion, locked) {
  const { pilot } = ctx.project;
  const sides = sidesOf(pilot, pilot.ai_now, criterion.id);
  const rewritten = pilot.rewritten.includes(criterion.id);
  const waiting = foundOf(ctx) && pendingOf(ctx.project, foundOf(ctx), criterion.id).length && rewritten;
  const state = waiting
    ? '<span class="pilot-off">Chưa chấm lại xong</span>'
    : sides.off.length
    ? `<span class="pilot-off">Lệch ${sides.off.length}/${sides.counted} câu</span>`
    : `<span class="pilot-same">${rewritten ? "Đã khớp sau khi sửa" : "Khớp"}</span>`;
  return `<li class="pilot-card"><h3>${esc(criterion.name)}</h3><p class="pilot-tags"><span class="pilot-kind" data-kind="${criterion.kind}">${KINDS[criterion.kind]}</span>${state}${sides.unsure ? `<span class="soft">Bạn không chắc ${sides.unsure} câu, không tính</span>` : ""}</p>
    ${sides.off.length ? `<ul class="pilot-diffs">${each(sides.off, (id) => difference(ctx, criterion, id))}</ul>` : ""}
    ${locked ? "" : remedy(ctx, criterion, sides.off.length)}</li>`;
}

function cards(ctx, locked) {
  const { project } = ctx;
  const { pilot } = project;
  const count = (one) => sidesOf(pilot, pilot.ai_now, one.id).off.length;
  const all = askedCriteria(project);
  const top = all.filter((one) => count(one) || pilot.rewritten.includes(one.id)).sort((a, b) => count(b) - count(a));
  const rest = all.filter((one) => !top.includes(one));
  const same = rest.length
    ? `<details class="pilot-rest" id="pilot-rest"><summary>${rest.length} tiêu chí khớp</summary><ul>${each(rest, (one) => `<li>${esc(one.name)}</li>`)}</ul></details>`
    : "";
  return `${top.length ? `<ul class="pilot-cards">${each(top, (one) => card(ctx, one, locked))}</ul>` : ""}${same}`;
}

const isWaiting = (ctx) => Boolean(foundOf(ctx) && pendingCriteria(ctx.project, foundOf(ctx)).length);

function counts(ctx) {
  const { project } = ctx;
  const first = agreement(project, project.pilot.ai_first);
  const now = agreement(project, project.pilot.ai_now);
  const after = project.pilot.rewritten.length && !isWaiting(ctx) ? ` Sau khi sửa: <b>${now.same}/${now.total}</b>.` : "";
  return `Bạn và AI khớp <b>${first.same}/${first.total}</b> chỗ ở lần chấm đầu.${after}`;
}

function warning(ctx) {
  const { project } = ctx;
  if (isWaiting(ctx)) return "<p>Chấm lại xong thì trang mới tính được tiêu chí nào còn Chưa rõ.</p>";
  const unclear = unclearCriteria(project);
  if (!unclear.length) return "<p>Không tiêu chí nào còn Chưa rõ.</p>";
  const names = each(unclear, (one) => {
    const lines = sidesOf(project.pilot, project.pilot.ai_now, one.id).off.length;
    return `<li><b>${esc(one.name)}</b>: còn lệch ${lines} câu</li>`;
  });
  return `<p><b>Còn Chưa rõ:</b></p><ul>${names}</ul><p>Khi chạy thật, các tiêu chí này bị ghi Chưa rõ ở mọi lượt. Skill khi đó không thể nhận kết luận cao nhất, là Phù hợp trong phạm vi đã thử.</p>`;
}

const compareView = (ctx) =>
  `<p class="pilot-count">${counts(ctx)} Chỗ lệch nằm trên cùng, và bạn là người đúng.</p>${cards(ctx, false)}
    <div class="pilot-lock"><h3>Trước khi khóa</h3><p>${counts(ctx)}</p>${warning(ctx)}</div>`;

function lockedView(ctx) {
  const { project } = ctx;
  if (!project.pilot) return "";
  return `<div class="pilot-lock"><p>${counts(ctx)}</p>${warning(ctx)}</div>
    <details class="pilot-rest" id="pilot-locked"><summary>Xem lại phần so sánh</summary>${cards(ctx, true)}</details>`;
}

const VIEWS = {
  early: () => empty("Duyệt đặc tả, milestone và tình huống xong thì chấm thử được."),
  start: startView,
  run: runView,
  mark: markView,
  compare: compareView,
  locked: lockedView,
};

async function drive(ctx, work) {
  await ctx.task(KEY, "Đang tạo sáu câu trả lời", work);
  await refresh(ctx.view, ctx.project);
  ctx.redraw();
}

const progress = (say) => (text) => say(text.replace("Đang chạy", "Đang tạo sáu câu trả lời").replace("lượt", "câu"));

const goOn = (ctx, again) =>
  drive(ctx, (signal, say) => continueRun(ctx.project.pilot.run, { signal, say: progress(say), again }));

async function gradeAgain(ctx, id) {
  await ctx.task(`regrade-${id}`, "AI đang chấm lại tiêu chí này", (signal) =>
    regrade(ctx.project, foundOf(ctx), id, { signal, save: ctx.save }),
  );
  ctx.redraw();
}

export default {
  started: (project) => Boolean(project.pilot),
  missing(ctx) {
    const { project } = ctx;
    const found = foundOf(ctx);
    const phase = phaseOf(project, found);
    if (phase === "locked") return [];
    if (phase === "early") return ["chấm thử sáu câu"];
    if (phase === "start") return [project.pilot ? "chấm thử lại sáu câu" : "chấm thử sáu câu"];
    if (phase === "run") return ["tạo xong sáu câu trả lời"];
    if (phase === "mark") {
      const left = unfinished(project, found).length;
      return [left ? `chấm thêm ${left} câu` : "mở phần so sánh"];
    }
    return found && pendingCriteria(project, found).length ? ["chấm lại tiêu chí vừa sửa"] : [];
  },
  async load(ctx) {
    watch(ctx);
    ctx.view.focus = true;
    await refresh(ctx.view, ctx.project);
  },
  draw(ctx) {
    const phase = phaseOf(ctx.project, foundOf(ctx));
    const body = ctx.running(KEY) ? lead : VIEWS[phase](ctx);
    return body ? `<h2>Chấm thử</h2>${ctx.status(KEY)}${body}` : "";
  },
  drawn(ctx, section) {
    clearTimeout(poller);
    if (ctx.view.active === "elsewhere") {
      poller = setTimeout(async () => {
        await refresh(ctx.view, ctx.project);
        ctx.redraw();
      }, POLL);
    }
    const answer = section.querySelector(".pilot-answer");
    if (!answer || !ctx.view.focus) return;
    ctx.view.focus = false;
    const moved = ctx.view.moved;
    ctx.view.moved = false;
    setTimeout(() => {
      const rows = [...$("main").querySelectorAll(".pilot-row")];
      const open = rows.find((row) => !row.querySelector("input:checked"));
      const target =
        open?.querySelector("input") ?? $("main").querySelector("#pilot-compare") ?? $("main").querySelector("#pilot-next:enabled, #pilot-back");
      target?.focus({ preventScroll: true });
      if (moved) $("main").querySelector(".pilot-tabs")?.scrollIntoView({ block: "start" });
    });
  },
  input(ctx, element) {
    const { project } = ctx;
    if (element.dataset.draft) {
      const draft = ctx.view[`draft.${element.dataset.draft}`];
      draft.edited[element.dataset.level] = element.value;
      const accept = element.closest(".pilot-draft").querySelector('[data-act="accept"]');
      accept.disabled = !ctx.canAsk || Object.values(draft.edited).some((text) => text !== null && !text.trim());
      return;
    }
    if (element.type !== "radio") return;
    setMark(project.pilot, project.pilot.order[current(ctx)], element.dataset.criterion, element.value);
    ctx.save();
    const section = element.closest("[data-step]");
    section.querySelector(".pilot-tabs").innerHTML = tabs(ctx);
    section.querySelector("[data-pilot-state]").innerHTML = state(ctx);
  },
  beforeApprove(ctx) {
    lockPilot(ctx.project);
    return Promise.resolve(true);
  },
  actions: {
    start: (ctx) =>
      drive(ctx, async (signal, say) => {
        const run = await startRun(ctx.project, { kind: "pilot" });
        ctx.project.pilot = newPilot(run);
        ctx.save();
        ctx.view.at = 0;
        ctx.view.focus = true;
        return continueRun(run.id, { signal, say: progress(say) });
      }),
    goOn: (ctx) => goOn(ctx, false),
    again: (ctx) => goOn(ctx, true),
    answer(ctx, at) {
      ctx.view.at = Number(at);
      ctx.view.focus = true;
      ctx.view.moved = true;
      ctx.redraw();
    },
    compare(ctx) {
      openComparison(ctx.project, foundOf(ctx));
      ctx.save();
      ctx.redraw();
    },
    async rewrite(ctx, id) {
      const criterion = ctx.project.criteria.find((one) => one.id === id);
      const drafted = await ctx.task(`rewrite-${id}`, "AI đang viết lại mô tả", (signal) =>
        draftLevels(ctx.project, foundOf(ctx), criterion, { signal }),
      );
      if (!drafted) return;
      ctx.view[`draft.${id}`] = { drafted, edited: { ...drafted } };
      ctx.redraw();
    },
    discard(ctx, id) {
      delete ctx.view[`draft.${id}`];
      ctx.redraw();
    },
    async accept(ctx, id) {
      const draft = ctx.view[`draft.${id}`];
      if (!draft) return;
      delete ctx.view[`draft.${id}`];
      const done = await ctx.change("ruler", (project) => acceptLevels(project, foundOf(ctx), id, draft.drafted, draft.edited));
      if (done) await gradeAgain(ctx, id);
    },
    regrade: (ctx, id) => gradeAgain(ctx, id),
  },
};
