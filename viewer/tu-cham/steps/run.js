import { availability } from "../ask.js";
import { APPROVAL, empty } from "../frame.js";
import { PARTS, approvedAll, isLegacyEditing, modelName, runnableV4 } from "../project.js";
import {
  BUSY_ELSEWHERE,
  NOT_APPROVED,
  NO_CLAUDE,
  NO_TOOLS,
  activeRun,
  activity,
  continueRun,
  elapsedOf,
  estimate,
  faultsOf,
  isDone,
  latestRun,
  notReady,
  onProgress,
  startRun,
  waysOf,
} from "../run.js";
import { renew, renewal } from "./renewal.js";

const KEY = "run";
const POLL = 1500;
const watched = new WeakSet();
let ticker;
let poller;

const OFF = ["Trang này hiện không được dùng Claude.", "Kiểm tra cài đặt của tài khoản hoặc tổ chức, rồi bấm Chạy tiếp."];
export const STOPS = {
  rate_limited: ["Tài khoản của bạn đã chạm giới hạn sử dụng Claude.", "Chờ một lúc cho hạn mức mở lại, rồi bấm Chạy tiếp."],
  session_expired: ["Phiên đăng nhập đã hết hạn.", "Đăng nhập lại claude.ai, tải lại trang rồi bấm Chạy tiếp."],
  not_granted: ["Bạn chưa cho phép trang này dùng Claude.", "Tải lại trang, bấm Chạy tiếp rồi chọn cho phép."],
  tools_unavailable: ["Nơi bạn đang mở trang chưa cho AI gọi công cụ.", "Mở trang trên claude.ai rồi bấm Chạy tiếp."],
  sampling_disabled: OFF,
  capability_disabled: OFF,
  capability_removed: OFF,
  not_declared: OFF,
  failures: ["Ba lượt liền nhau bị lỗi kỹ thuật.", "Đợi vài phút rồi bấm Chạy tiếp. Các lượt bị lỗi sẽ được thử lại một lần."],
};

const wayName = (project, way) =>
  way === "none" ? "Không dùng skill" : (project.skills.find((skill) => skill.id === way)?.name ?? `Skill ${way.toUpperCase()}`);

const duration = (ms) => {
  const seconds = Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes} phút ${seconds % 60} giây` : `${seconds} giây`;
};

const isCurrent = (project, found) => Boolean(found) && found.run.id === project.locked;

function noteDone({ view, project, save }) {
  if (!isCurrent(project, view.found) || !view.found.run.finished_at || project.ran === project.locked) return;
  project.ran = project.locked;
  save();
}

async function refresh(ctx) {
  const { view, project } = ctx;
  view.found = await latestRun(project.id);
  view.active = await activity(project.id);
  noteDone(ctx);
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
    if (event.project !== project.id) return;
    view.active = event.active ? "here" : null;
    if (event.run.kind === "full") view.found = { run: event.run, trials: event.trials };
    noteDone(ctx);
    redraw();
  });
}

export const flag = (...lines) => `<div class="run-flag">${lines.map((line) => `<p>${line}</p>`).join("")}</div>`;

const startButton = (ctx, label) => {
  return `<button type="button" class="run" data-act="start" data-ai${ctx.view.tools === true ? "" : " disabled"}>${label}</button>`;
};

export const blocker = (view) => (view.tools === null ? flag(NO_CLAUDE) : view.tools === false ? flag(NO_TOOLS) : "");

function offer(ctx) {
  const { project } = ctx;
  const found = estimate(project);
  const ways = waysOf(project).map((way) => esc(wayName(project, way)));
  return `<div class="run-offer"><p class="run-count"><b>${found.trials} lượt</b>: ${found.situations} tình huống, ${found.ways} cách chạy, mỗi cách ${found.repeats} lượt.</p>
    <dl class="facts"><div><dt>Cách chạy</dt><dd>${ways.join(", ")}</dd></div>
      <div><dt>Chi phí</dt><dd>Khoảng <b>${found.calls}</b> lần gọi Claude. Đây là ước tính, gọi công cụ nhiều vòng thì có thể tăng thêm. Số lần gọi này sẽ trừ vào gói Claude của bạn.</dd></div>
      <div><dt>Khi đang chạy</dt><dd>Giữ tab này mở cho tới khi chạy xong. Lỡ đóng thì mở lại và bấm Chạy tiếp.</dd></div></dl></div>
    ${blocker(ctx.view)}<div class="run-acts">${startButton(ctx, "Chạy thật")}</div>`;
}

const meter = (trials) =>
  `<progress class="run-meter" max="${trials.length}" value="${trials.filter(isDone).length}" aria-label="Số lượt đã xong"></progress>`;

function counts(run, trials, name = (way) => wayName(run.frozen, way)) {
  const project = run.frozen;
  const cell = (situation, way) => {
    const own = trials.filter((trial) => trial.situation === situation && trial.way === way);
    const count = own.filter(isDone).length;
    return `<td data-full="${count === own.length}">${count}/${own.length}</td>`;
  };
  const row = (id) =>
    `<tr><th scope="row">${esc(project.situations.find((one) => one.id === id).title)}</th>${each(run.ways, (way) => cell(id, way))}</tr>`;
  return `<div class="scroll"><table class="run-table"><thead><tr><th scope="col">Tình huống</th>${each(run.ways, (way) => `<th scope="col">${esc(name(way))}</th>`)}</tr></thead><tbody>${each(run.situations, row)}</tbody></table></div>`;
}

export const progress = (run, trials, name) =>
  `<p class="run-total"><b>${trials.filter(isDone).length}/${trials.length}</b> lượt đã xong</p>${meter(trials)}${counts(run, trials, name)}`;

export const running = (run, trials, said, name) =>
  `${meter(trials)}<p class="run-time">${said} <span data-elapsed>${duration(elapsedOf(run))}</span>. Giữ tab này mở.</p>${counts(run, trials, name)}`;

export function stopped(run, trials, otherModel) {
  const count = trials.filter(isDone).length;
  const [cause, next] =
    run.stopped === "model"
      ? [
          `Claude trả lời bằng ${esc(modelName(run.stopped_model))} thay vì ${esc(modelName(run.frozen.model))}. Câu đó đã bị bỏ, vì một lần chạy không được trộn hai model.`,
          otherModel,
        ]
      : (STOPS[run.stopped] ?? ["Lần chạy đang tạm dừng.", "Bấm Chạy tiếp để làm nốt."]);
  const kept = count
    ? `Đã giữ ${count} lượt xong và mọi câu trả lời đã có. Trang không hỏi lại những câu đó.`
    : "Chưa lượt nào xong. Câu nào đã trả lời thì trang giữ lại, không hỏi lại.";
  return flag(`<b>${cause}</b>`, kept, next);
}

function paused(ctx, { run, trials }) {
  const otherModel =
    'Chọn model khác ở trang <a href="#tu-cham-skill">Skill của bạn</a> rồi chạy lại từ đầu. Nếu model cũ dùng lại được thì bấm Chạy tiếp.';
  return `${stopped(run, trials, otherModel)}${blocker(ctx.view)}
    <div class="run-acts"><button type="button" class="run" data-act="goOn" data-ai${ctx.view.tools === true ? "" : " disabled"}>Chạy tiếp</button></div>
    ${progress(run, trials)}`;
}

function finished(ctx, { run, trials }) {
  const faults = faultsOf(trials);
  const refused = trials.filter((trial) => trial.state === "failed" && !faults.includes(trial)).length;
  const lost = refused ? `<p>${refused} lượt không có kết quả vì Claude không trả lời được.</p>` : "";
  const again = faults.length
    ? `${flag(`<b>${faults.length} lượt thiếu kết quả vì lỗi kỹ thuật.</b>`, "Chạy lại chỉ làm phần bị lỗi, không hỏi lại câu đã chấm.")}${blocker(ctx.view)}
      <div class="run-acts"><button type="button" class="run" data-act="again" data-ai${ctx.view.tools === true ? "" : " disabled"}>Chạy lại phần lỗi</button></div>`
    : "";
  return `<div class="run-done">${icon("p")}<div><p><b>Đã chạy xong ${trials.length} lượt.</b></p>${lost}<p><a href="#tu-cham-buoc-5">Đọc kết luận ở bước 5</a></p></div></div>
    ${again}<details class="peek run-detail" id="run-detail"><summary>Số lượt theo tình huống</summary>${progress(run, trials)}</details>`;
}

function body(ctx) {
  const { project, view } = ctx;
  const { found, active } = view;
  const approved = approvedAll(project);
  const driven = activeRun(project.id);
  if (found && driven === found.run.id) return running(found.run, found.trials, "Đã chạy");
  if (driven && approved) return empty("Bài chấm này đang có một lần chạy khác. Chờ xong rồi chạy thật.");
  if (ctx.running(KEY)) return "";
  const current = isCurrent(project, found);
  if (active === "elsewhere" && approved) return `${flag(BUSY_ELSEWHERE)}${current ? progress(found.run, found.trials) : ""}`;
  if (current) return found.run.finished_at ? finished(ctx, found) : paused(ctx, found);
  const old = found ? '<p class="run-old">Bài chấm đã đổi sau lần chạy trước, nên phải chạy lại từ đầu. Lần chạy cũ vẫn được giữ.</p>' : "";
  if (approved && !isLegacyEditing(project) && !runnableV4(project)) return flag(esc(notReady(project)));
  return `${renewal(ctx)}${old}${approved ? offer(ctx) : empty(NOT_APPROVED)}`;
}

async function drive(ctx, work) {
  await ctx.task(KEY, "Đang chạy", work);
  await refresh(ctx);
  ctx.redraw();
}

export function keepClock(section, { run, elsewhere, again }) {
  clearInterval(ticker);
  clearTimeout(poller);
  const clock = section.querySelector("[data-elapsed]");
  if (clock && run) {
    ticker = setInterval(() => {
      if (clock.isConnected) clock.textContent = duration(elapsedOf(run));
    }, 1000);
  }
  if (elsewhere) poller = setTimeout(again, POLL);
}

export default {
  started: (project) => Boolean(project.locked),
  missing({ project }) {
    const unapproved = PARTS.filter((part) => !project.approved[part]).map((part) => APPROVAL[part].first);
    return project.locked && project.ran === project.locked ? unapproved : [...unapproved, "chạy thật cho xong"];
  },
  async load(ctx) {
    watch(ctx);
    await refresh(ctx);
  },
  draw: (ctx) => `<h2>Chạy thật</h2>${ctx.status(KEY)}${body(ctx)}`,
  drawn: (ctx, section) =>
    keepClock(section, {
      run: ctx.view.found?.run,
      elsewhere: ctx.view.active === "elsewhere",
      again: async () => {
        await refresh(ctx);
        ctx.redraw();
      },
    }),
  actions: {
    renew,
    start: (ctx) =>
      drive(ctx, async (signal, say) => {
        const run = await startRun(ctx.project, { kind: "full" });
        ctx.save();
        return continueRun(run.id, { signal, say });
      }),
    goOn: (ctx) => drive(ctx, (signal, say) => continueRun(ctx.view.found.run.id, { signal, say })),
    again: (ctx) => drive(ctx, (signal, say) => continueRun(ctx.view.found.run.id, { signal, say, again: true })),
  },
};
