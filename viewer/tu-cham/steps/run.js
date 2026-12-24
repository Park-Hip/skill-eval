import { availability } from "../ask.js";
import { empty } from "../frame.js";
import { approvedAll } from "../project.js";
import {
  BUSY_ELSEWHERE,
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
  onProgress,
  startRun,
  waysOf,
} from "../run.js";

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

export const modelName = (id) => {
  const [family, ...version] = String(id).replace(/^claude-/, "").split("-");
  return `${family.charAt(0).toUpperCase()}${family.slice(1)} ${version.join(".")}`.trim();
};

const wayName = (project, way) =>
  way === "none" ? "Không dùng skill" : (project.skills.find((skill) => skill.id === way)?.name ?? `Skill ${way.toUpperCase()}`);

export const duration = (ms) => {
  const seconds = Math.floor(ms / 1000);
  const minutes = Math.floor(seconds / 60);
  return minutes ? `${minutes} phút ${seconds % 60} giây` : `${seconds} giây`;
};

const inputsOf = (project) => JSON.stringify([project.model, project.makes_files, project.skills]);

async function refresh(view, project) {
  view.found = await latestRun(project);
  view.active = await activity(project);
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
    redraw();
  });
}

export const flag = (...lines) => `<div class="run-flag">${lines.map((line) => `<p>${line}</p>`).join("")}</div>`;

const startButton = (ctx, label) => {
  return `<button type="button" class="run" data-act="start"${ctx.view.tools === true ? "" : " disabled"}>${label}</button>`;
};

export const blocker = (view) => (view.tools === null ? flag(NO_CLAUDE) : view.tools === false ? flag(NO_TOOLS) : "");

function offer(ctx) {
  const { project } = ctx;
  const found = estimate(project);
  const ways = waysOf(project).map((way) => esc(wayName(project, way)));
  return `<div class="run-offer"><p class="run-count"><b>${found.trials} lượt</b>: ${found.situations} tình huống, ${found.ways} cách chạy, mỗi cách ${found.repeats} lượt.</p>
    <p class="small soft">Các cách chạy: ${ways.join(", ")}.</p>
    <p>Khoảng <b>${found.calls}</b> lần gọi Claude. Đây là ước tính, các vòng gọi công cụ có thể làm tăng thêm.</p>
    <p>Số lần gọi này sẽ trừ vào gói Claude của bạn.</p>
    <p>Giữ tab này mở cho tới khi chạy xong. Lỡ đóng thì mở lại và bấm Chạy tiếp.</p></div>
    ${blocker(ctx.view)}<div class="run-acts">${startButton(ctx, "Chạy thật")}</div>`;
}

export function progress(run, trials, name = (way) => wayName(run.frozen, way)) {
  const project = run.frozen;
  const done = trials.filter(isDone).length;
  const cell = (situation, way) => {
    const own = trials.filter((trial) => trial.situation === situation && trial.way === way);
    const count = own.filter(isDone).length;
    return `<td data-full="${count === own.length}">${count}/${own.length}</td>`;
  };
  const row = (id) =>
    `<tr><th scope="row">${esc(project.situations.find((one) => one.id === id).title)}</th>${each(run.ways, (way) => cell(id, way))}</tr>`;
  return `<p class="run-total"><b>${done}/${trials.length}</b> lượt đã xong</p>
    <progress class="run-meter" max="${trials.length}" value="${done}" aria-label="Số lượt đã xong"></progress>
    <table class="run-table"><thead><tr><th scope="col">Tình huống</th>${each(run.ways, (way) => `<th scope="col">${esc(name(way))}</th>`)}</tr></thead><tbody>${each(run.situations, row)}</tbody></table>`;
}

const changedNote = (ctx, run) =>
  inputsOf(ctx.project) === inputsOf(run.frozen)
    ? ""
    : `<div class="run-changed"><p>Bạn đã đổi skill hoặc model sau khi lần chạy này bắt đầu. Lần chạy này vẫn dùng bản cũ.</p>
      <button type="button" class="btn" data-act="start"${ctx.view.tools === true ? "" : " disabled"}>Chạy lại từ đầu</button></div>`;

function running(ctx, { run, trials }) {
  return `<p class="run-time">Đã chạy <span data-elapsed>${duration(elapsedOf(run))}</span>. Giữ tab này mở.</p>${progress(run, trials)}`;
}

export function stopped(run, trials, otherModel) {
  const count = trials.filter(isDone).length;
  const [cause, next] =
    run.stopped === "model"
      ? [
          `Claude trả lời bằng ${esc(modelName(run.stopped_model))} thay vì ${esc(modelName(run.frozen.model))}. Câu đó đã bị bỏ, vì một lần chạy không được trộn hai model.`,
          otherModel,
        ]
      : (STOPS[run.stopped] ?? ["Lần chạy đang tạm dừng.", "Bấm Chạy tiếp để làm nốt."]);
  const kept = `Đã giữ ${count} lượt xong và mọi câu trả lời đã có. Trang không hỏi lại những câu đó.`;
  return flag(`<b>${cause}</b>`, kept, next);
}

function paused(ctx, { run, trials }) {
  const otherModel =
    'Chọn model khác ở trang <a href="#tu-cham-skill">Skill của bạn</a> rồi chạy lại từ đầu. Nếu model cũ dùng lại được thì bấm Chạy tiếp.';
  return `${stopped(run, trials, otherModel)}${blocker(ctx.view)}
    <div class="run-acts"><button type="button" class="run" data-act="goOn"${ctx.view.tools === true ? "" : " disabled"}>Chạy tiếp</button></div>
    ${changedNote(ctx, run)}${progress(run, trials)}`;
}

function finished(ctx, { run, trials }) {
  const faults = faultsOf(trials);
  const refused = trials.filter((trial) => trial.state === "failed" && !faults.includes(trial)).length;
  const lost = refused ? `<p>${refused} lượt không có kết quả vì Claude không trả lời được.</p>` : "";
  const again = faults.length
    ? `${flag(`<b>${faults.length} lượt thiếu kết quả vì lỗi kỹ thuật.</b>`, "Chạy lại chỉ làm phần bị lỗi, không hỏi lại câu đã chấm.")}${blocker(ctx.view)}
      <div class="run-acts"><button type="button" class="run" data-act="again"${ctx.view.tools === true ? "" : " disabled"}>Chạy lại phần lỗi</button></div>`
    : "";
  return `<div class="run-done">${icon("p")}<div><p><b>Đã chạy xong ${trials.length} lượt.</b></p>${lost}<p><a href="#tu-cham-buoc-6">Đọc kết luận ở bước 6</a></p></div></div>
    ${again}${changedNote(ctx, run)}<details class="run-detail" id="run-detail"><summary>Số lượt theo tình huống</summary>${progress(run, trials)}</details>`;
}

function body(ctx) {
  const { project, view } = ctx;
  const { found, active } = view;
  const locked = approvedAll(project);
  const driven = activeRun(project.id);
  if (found && driven === found.run.id) return running(ctx, found);
  if (driven && locked) return empty("Bài chấm này đang có một lần chạy khác. Chờ xong rồi chạy thật.");
  if (ctx.running(KEY)) return "";
  const current = found && locked && found.run.frozen.approved.ruler === project.approved.ruler;
  if (active === "elsewhere" && locked) return `${flag(BUSY_ELSEWHERE)}${current ? progress(found.run, found.trials) : ""}`;
  if (current) return found.run.finished_at ? finished(ctx, found) : paused(ctx, found);
  const old = found ? '<p class="small soft">Thước đo đã đổi sau lần chạy trước, nên phải chạy lại từ đầu. Lần chạy cũ vẫn được giữ.</p>' : "";
  return locked ? `${old}${offer(ctx)}` : `${old}${empty("Khóa thước đo xong thì chạy thật được.")}`;
}

async function drive(ctx, work) {
  await ctx.task(KEY, "Đang chạy", work);
  await refresh(ctx.view, ctx.project.id);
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
  started: () => false,
  missing: () => [],
  async load(ctx) {
    watch(ctx);
    await refresh(ctx.view, ctx.project.id);
  },
  draw: (ctx) => `<h2>Chạy thật</h2>${ctx.status(KEY)}${body(ctx)}`,
  drawn: (ctx, section) =>
    keepClock(section, {
      run: ctx.view.found?.run,
      elsewhere: ctx.view.active === "elsewhere",
      again: async () => {
        await refresh(ctx.view, ctx.project.id);
        ctx.redraw();
      },
    }),
  actions: {
    start: (ctx) =>
      drive(ctx, async (signal, say) => {
        const run = await startRun(ctx.project, { kind: "full" });
        return continueRun(run.id, { signal, say });
      }),
    goOn: (ctx) => drive(ctx, (signal, say) => continueRun(ctx.view.found.run.id, { signal, say })),
    again: (ctx) => drive(ctx, (signal, say) => continueRun(ctx.view.found.run.id, { signal, say, again: true })),
  },
};
