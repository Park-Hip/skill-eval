import { availability } from "../ask.js";
import { address, readAddress, reportHref } from "../answer.js";
import { empty, errorLine } from "../frame.js";
import {
  concluding,
  diffBlocks,
  diffLines,
  historyList,
  lineOf,
  runTitle,
  sameSkill,
  shownRun,
  skillOf,
  skillText,
  versionsOf,
  when,
} from "../history.js";
import { scoredRun } from "../faults.js";
import { isLegacyRun, sameScoring } from "../project.js";
import { headline } from "../report.js";
import { BUSY_ELSEWHERE, V4_NOT_READY, activeRun, activity, continueRun, estimate, faultsOf, isDone, onProgress, startRun } from "../run.js";
import { scoreRun } from "../score.js";
import * as store from "../store.js";
import { lower } from "../words.js";
import { blocker, flag, keepClock, progress, running, stopped } from "./run.js";
import { checkSkill, classifySkill, parseSkill, readSkillFiles, refusalLine, REFUSED, skippedLine, withBlanks } from "./skill.js";

const KEY = "fix";
const READ = "fixread";
const ROUTE = "tu-cham-buoc-5";
const TOP = 3;
const NAMES = { a: "Bản cũ", b: "Bản mới" };
const watched = new WeakSet();
let typing;

async function refresh(ctx) {
  const { view, project } = ctx;
  const runs = concluding(await store.listRuns(project.id));
  const read = await Promise.all(runs.map(async (run) => [run.id, { run, trials: await store.readTrials(run.id) }]));
  view.runs = runs;
  view.data = new Map(read);
  view.active = await activity(project.id);
  const launched = project.fixing?.run;
  if (launched && view.data.get(launched)?.run.finished_at) {
    delete project.fixing;
    ctx.save();
  }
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
    if (event.project !== project.id || event.run.kind !== "fix" || !view.runs) return;
    view.active = event.active ? "here" : null;
    view.data.set(event.run.id, { run: event.run, trials: event.trials });
    const at = view.runs.findIndex((run) => run.id === event.run.id);
    if (at < 0) view.runs.push(event.run);
    else view.runs[at] = event.run;
    redraw();
  });
}

function sourceOf(ctx) {
  const { view, project, rest } = ctx;
  const at = readAddress(rest);
  if (at.trial || !view.runs?.some((run) => run.kind === "full" && run.finished_at)) return null;
  const shown = shownRun(view.runs, at.run);
  if (!shown) return null;
  const line = shown.finished_at || shown.kind === "fix" ? view.runs.find((run) => run.id === lineOf(shown)) : null;
  const found = { shown, line: line?.finished_at && sameScoring(line, shown) ? line : null };
  const draft = project.fixing;
  if (!found.line || draft?.line !== found.line.id || draft.run) return found;
  const versions = versionsOf(view.runs, found.line, draft.skill);
  const version = versions.find((one) => one.id === draft.base) ?? versions.at(-1);
  const base = skillOf(version);
  if (!base) return found;
  const skill = { ...parseSkill(draft.text), files: draft.files ?? base.files };
  return { ...found, draft, versions, version, base, skill };
}

const lineLabel = (version) => (version.number ? `Bản sửa lần ${version.number}` : "Bản trong lần chạy thật");

function versionLabel(ctx, version) {
  const { run, trials } = ctx.view.data.get(version.id);
  const summary = scoreRun(run, trials).ways[version.way];
  const score = summary.complete && summary.score ? `, ${summary.score.shown} điểm` : "";
  return `${lineLabel(version)}, chạy ngày ${when(version.run.started_at)}${score}`;
}

function choices(ctx, { line, draft, versions, version }) {
  const skills = line.frozen.skills;
  const which =
    skills.length > 1
      ? `<div class="checks" role="radiogroup" aria-labelledby="fix-which"><span id="fix-which">Sửa skill nào</span><div>${each(
          skills,
          (skill) =>
            `<label><input type="radio" name="fix-skill" id="fix-skill-${skill.id}" data-fix="skill" value="${skill.id}"${draft.skill === skill.id ? " checked" : ""}><span>Skill ${skill.id.toUpperCase()}: ${esc(skill.name)}</span></label>`,
        )}</div></div>`
      : "";
  const from =
    versions.length > 1
      ? `<div class="pick"><label for="fix-base">Sửa tiếp từ bản nào</label><div><select id="fix-base" data-fix="base">${[...versions]
          .reverse()
          .map((one) => `<option value="${one.id}"${one.id === version.id ? " selected" : ""}>${esc(versionLabel(ctx, one))}</option>`)
          .join("")}</select></div></div>`
      : `<p class="hint">Bạn đang sửa bản đã chạy thật ngày ${when(version.run.started_at)}.</p>`;
  return `<div class="fix-choices">${which}${from}</div>`;
}

function mistakes(ctx, { version }) {
  const { run, trials } = ctx.view.data.get(version.id);
  const errors = scoredRun(run, trials).errors[version.way];
  const hints = run.suggestions?.[version.way] ?? {};
  const one = (error) => {
    const fault = error.trials.find((trial) => trial.quote) ?? error.trials[0];
    const hint = hints[error.criterion];
    return `<li class="fix-mistake${error.forbidden ? " bad" : ""}"><h4>${esc(error.name)}</h4>
      <p class="tags">${error.forbidden ? '<span class="tag h">Phạm điều cấm</span>' : ""}<span class="soft">${error.count} lượt bị lỗi</span></p>
      ${fault.quote ? `<p><span class="soft">AI viết:</span> ${quoted(fault.quote)}</p>` : ""}
      ${fault.noAnswer ? "<p>Không có câu trả lời.</p>" : fault.said ? `<p><span class="soft">Vì sao bị trừ:</span> ${esc(fault.said)}</p>` : ""}
      ${hint ? `<div class="bc-hint fix-hint"><p>${esc(hint.why)}</p><p><b>Nên dặn thêm:</b> ${esc(hint.fix)}</p><p class="soft">Gợi ý của AI</p></div>` : ""}
      <p><a href="${reportHref({ trial: fault.id, run: run.id })}" aria-label="Mở câu trả lời bị lỗi: ${esc(error.name)}">Mở câu trả lời</a></p></li>`;
  };
  const list = (some) => `<ol>${some.map(one).join("")}</ol>`;
  const more = errors.slice(TOP);
  const unasked = errors.slice(0, TOP).some((error) => !hints[error.criterion]);
  return `<aside class="fix-side" aria-label="Lỗi của bản đang sửa"><h3>Lỗi của bản đang sửa</h3>
    ${errors.length ? list(errors.slice(0, TOP)) : '<p class="soft">Không thấy lỗi nào ở các câu đã chấm.</p>'}
    ${more.length ? `<details class="peek" id="fix-more"><summary>Thêm ${more.length} lỗi</summary><div class="inside">${list(more)}</div></details>` : ""}
    ${unasked ? `<p class="hint">Muốn có gợi ý thì bấm nút nhờ AI trong <a href="${reportHref({ at: "p2", run: run.id })}">báo cáo của lần chạy đó</a>.</p>` : ""}</aside>`;
}

const SIGN = { add: ["ins", "+", "Thêm:"], del: ["del", "-", "Bỏ:"], same: ["span", " ", ""] };

function diffRow({ kind, text }) {
  const [tag, sign, word] = SIGN[kind];
  return `<li class="fix-line ${kind}"><span class="fix-sign" aria-hidden="true">${sign}</span><${tag}>${word ? `<span class="unseen">${word} </span>` : ""}${esc(text) || "&nbsp;"}</${tag}></li>`;
}

const rows = (lines) => `<ul>${lines.map(diffRow).join("")}</ul>`;

function diffOf(id, old, fresh) {
  const lines = diffLines(old, fresh);
  const added = lines.filter((line) => line.kind === "add").length;
  const removed = lines.filter((line) => line.kind === "del").length;
  if (!added && !removed) return "";
  const block = ({ folded, lines: some }, index) =>
    folded ? `<details id="fix-same-${id}-${index}"><summary>${some.length} dòng giữ nguyên</summary>${rows(some)}</details>` : rows(some);
  return `<p class="hint">Thêm ${added} dòng, bỏ ${removed} dòng.</p>
    <div class="fix-diff" role="region" aria-label="Chỗ khác nhau theo từng dòng" tabindex="0">${diffBlocks(lines).map(block).join("")}</div>`;
}

function differences({ base, draft, skill }) {
  const before = new Map(base.files.map((file) => [file.path, file.text]));
  const after = new Map(skill.files.map((file) => [file.path, file.text]));
  const paths = [...new Set([...before.keys(), ...after.keys()])].sort();
  const files = paths
    .filter((path) => before.get(path) !== after.get(path))
    .map((path, index) => {
      const what = !before.has(path) ? "File thêm mới" : !after.has(path) ? "File bị bỏ" : "File bị sửa";
      return `<h4>${what}: ${esc(path)}</h4>${diffOf(`file${index}`, before.get(path) ?? "", after.get(path) ?? "")}`;
    })
    .join("");
  const main = diffOf("main", skillText(base), draft.text);
  return `<h3>Khác với bản cũ</h3>${main}${files}${main || files ? "" : '<p class="soft">Chưa sửa chỗ nào.</p>'}`;
}

const identical = ({ base, skill }) => sameSkill(skill, base);

function runBar(ctx, found) {
  const { line } = found;
  const count = estimate(line.frozen, { kind: "fix", situations: line.situations });
  const same = identical(found);
  const off = same || ctx.view.tools !== true || ctx.running(READ) ? " disabled" : "";
  const doubt = ctx.view.doubt?.text === found.draft.text ? ctx.view.doubt : null;
  const asked = doubt
    ? `<div class="skill-doubt" role="alert"><p>${esc(REFUSED[doubt.kind])} AI không chỉ ra được câu nào trong skill nói vậy, nên bạn quyết định.</p>
      <div class="row"><button type="button" class="btn" data-act="keep" data-v="text">Vẫn chạy, skill trả lời bằng chữ</button><button type="button" class="btn" data-act="keep" data-v="text_files">Vẫn chạy, skill tạo file chữ</button><button type="button" class="btn" data-act="drop">Không chạy</button></div></div>`
    : "";
  return `<div class="fix-go">
    <p><b>${count.trials} lượt</b>: ${count.situations} tình huống, bản cũ và bản mới, mỗi bản ${count.repeats} lượt. Bản cũ cũng chạy lại từ đầu.</p>
    <p class="hint">Khoảng ${count.calls} lần gọi Claude, thêm một lần để đọc bản mới. Số này trừ vào gói Claude của bạn. Thước đo, tình huống và model giữ như lần chạy thật.</p>
    ${ctx.view.problem ? errorLine(ctx.view.problem) : ""}${asked}${ctx.status(READ)}${blocker(ctx.view)}
    <p class="fix-same-note"${same ? "" : " hidden"}>Bản mới giống hệt bản cũ. Sửa ít nhất một chỗ thì mới chạy được.</p>
    <div class="row"><button type="button" class="run" data-act="go" data-ai${off}>Chạy bản cũ và bản mới</button><button type="button" class="quiet" data-act="close">Thôi</button></div></div>`;
}

function editor(ctx, found) {
  const { draft, skill } = found;
  const busy = ctx.running(READ);
  const attached = skill.files.length
    ? `File kèm theo: ${esc(skill.files.map((file) => file.path).join(", "))}. ${draft.files ? "Lấy từ lần chọn lại." : "Giữ nguyên từ bản cũ."}`
    : "Bản này không có file kèm theo.";
  const picker = (id, label, extra) =>
    `<label class="btn skill-pick"${busy ? ' aria-disabled="true"' : ""}>${label}<input type="file" id="${id}" data-ai data-fix="files" ${extra}${busy ? " disabled" : ""}></label>`;
  return `<div class="fix-editor">${choices(ctx, found)}
    <div class="fix-columns"><div class="fix-main">
      <label class="fix-label" for="fix-text">Nội dung SKILL.md của bản mới</label>
      <textarea id="fix-text" rows="18" spellcheck="false"${busy ? " readonly" : ""}>\n${esc(draft.text)}</textarea>
      <p class="hint">${attached} Muốn đổi file thì chọn lại cả skill đã sửa, gồm SKILL.md.</p>
      <div class="row">${picker("fix-files", "Chọn file", "multiple")}${picker("fix-folder", "Chọn cả thư mục", "webkitdirectory")}</div>
      ${skippedLine(ctx.view.left)}
    </div>${mistakes(ctx, found)}</div>
    <div id="fix-changes">${differences(found)}</div>
    ${runBar(ctx, found)}</div>`;
}

const goOnButton = (ctx, run) =>
  `<div class="run-acts"><button type="button" class="run" data-act="goOn" data-ai data-v="${run.id}"${ctx.view.tools === true ? "" : " disabled"}>Chạy tiếp</button></div>`;

const fold = (run, trials) =>
  `<details class="peek run-detail" id="fix-progress"><summary>Số lượt theo tình huống</summary>${progress(run, trials, (way) => NAMES[way])}</details>`;

function work(ctx, found) {
  const { view, project } = ctx;
  const { shown, line } = found;
  const driven = activeRun(project.id);
  if (driven) {
    const own = view.data.get(driven);
    if (own?.run.kind !== "fix") return empty("Bài chấm này đang có một lần chạy khác. Chờ xong rồi sửa tiếp.");
    return running(own.run, own.trials, "Đang chạy bản cũ và bản mới, đã", (way) => NAMES[way]);
  }
  if (ctx.running(KEY)) return "";
  const last = view.runs.filter((run) => run.kind === "fix").at(-1);
  const open = last && !last.finished_at ? view.data.get(last.id) : null;
  if (view.active === "elsewhere") return `${flag(BUSY_ELSEWHERE)}${open ? fold(open.run, open.trials) : ""}`;
  const paused = open
    ? `<p><b>${esc(runTitle(view.runs, open.run))}</b> chưa chạy xong.</p>${stopped(open.run, open.trials, "Khi model cũ dùng lại được thì bấm Chạy tiếp. Muốn đổi model thì phải chạy thật lại ở bước 4.")}${blocker(view)}${goOnButton(ctx, open.run)}${fold(open.run, open.trials)}`
    : "";
  const faults = shown.kind === "fix" && shown.finished_at ? faultsOf(view.data.get(shown.id).trials).length : 0;
  const again = faults
    ? `${flag(`<b>${faults} lượt thiếu kết quả vì lỗi kỹ thuật.</b>`, "Chạy lại chỉ làm phần bị lỗi, không hỏi lại câu đã chấm.")}${blocker(view)}
      <div class="run-acts"><button type="button" class="run" data-act="again" data-ai data-v="${shown.id}"${view.tools === true ? "" : " disabled"}>Chạy lại phần lỗi</button></div>`
    : "";
  if (!line) return `${paused}${empty("Sửa skill được khi lần chạy đang xem đã chạy xong.")}`;
  if (!isLegacyRun(line)) return `${paused}${flag(V4_NOT_READY)}`;
  if (found.draft) return `${paused}${again}${editor(ctx, found)}`;
  const intro = paused ? "" : '<p class="soft">Sửa skill theo các lỗi ở trên, rồi chạy bản cũ và bản mới cạnh nhau trên cùng các tình huống.</p>';
  return `${paused}${again}${intro}<div class="fix-open"><button type="button" class="${paused || again ? "btn" : "run"}" data-act="open">${paused ? "Sửa một bản khác" : "Sửa rồi chạy lại"}</button></div>`;
}

const listed = (names) => `${names.slice(0, -1).join(", ")} và ${names.at(-1)}`;

function entry(ctx, run, shown) {
  const { runs } = ctx.view;
  const { trials } = ctx.view.data.get(run.id);
  const report = scoreRun(run, trials);
  const name = (way) =>
    run.kind === "fix" ? NAMES[way] : way === "none" ? "Không dùng skill" : (run.frozen.skills.find((one) => one.id === way)?.name ?? way);
  const count = trials.filter(isDone).length;
  return {
    run,
    shown: run.id === shown.id,
    title: runTitle(runs, run),
    compared: `So sánh ${listed(run.ways.map((way) => (run.kind === "fix" || way === "none" ? lower(name(way)) : name(way))))}`,
    state: run.finished_at ? "Đã xong" : activeRun(ctx.project.id) === run.id ? `Đang chạy, ${count}/${trials.length} lượt` : `Chưa xong, ${count}/${trials.length} lượt`,
    scores: run.ways
      .filter((way) => report.ways[way].complete && report.ways[way].score)
      .map((way) => `${name(way)} ${report.ways[way].score.shown} điểm`)
      .join(", "),
    conclusion: headline(run, trials) ?? "Chưa chạy đủ nên chưa kết luận.",
  };
}

function redrawChanges(ctx) {
  const found = sourceOf(ctx);
  const place = document.getElementById("fix-changes");
  if (!found?.draft || !place) return;
  place.innerHTML = differences(found);
  const same = identical(found);
  const bar = place.parentElement;
  bar.querySelector(".fix-same-note").hidden = !same;
  bar.querySelector('[data-act="go"]').disabled = same || ctx.view.tools !== true;
}

const reset = (view) => {
  delete view.problem;
  delete view.doubt;
  delete view.left;
};

const startDraft = (line, skill, version) => ({ line: line.id, skill, base: version.id, text: skillText(skillOf(version)) });

const untouched = (found) => !found.draft.files && found.draft.text === skillText(found.base);

async function swap(ctx, slot, base) {
  const found = sourceOf(ctx);
  if (!found?.draft) return;
  const versions = versionsOf(ctx.view.runs, found.line, slot);
  const version = versions.find((one) => one.id === base) ?? versions.at(-1);
  const sure =
    untouched(found) ||
    (await ctx.confirm({ title: "Bỏ chỗ vừa sửa?", text: "Ô sửa sẽ mở lại bằng bản bạn vừa chọn.", yes: "Bỏ và đổi" }));
  if (!sure) return ctx.redraw();
  reset(ctx.view);
  await ctx.change(null, (project) => {
    project.fixing = startDraft(found.line, slot, version);
  });
}

async function chosenFiles(ctx, chosen) {
  const before = sourceOf(ctx);
  if (!before?.draft) return;
  const read = await readSkillFiles(chosen);
  reset(ctx.view);
  if (read.problem) {
    ctx.view.problem = read.problem;
    return ctx.redraw();
  }
  const sure =
    untouched(before) ||
    (await ctx.confirm({ title: "Thay nội dung đang sửa?", text: "Nội dung trong ô sẽ được thay bằng file bạn vừa chọn.", yes: "Thay" }));
  if (!sure) return ctx.redraw();
  ctx.view.left = read.left;
  await ctx.change(null, (project) => {
    project.fixing = { ...project.fixing, text: read.text, files: read.files };
  });
}

function toResult(ctx, run) {
  if (!ctx.isShown) return;
  const rest = location.hash.slice(ROUTE.length + 2);
  if (readAddress(rest).trial) return;
  const next = address({ run: run.id });
  ctx.go(ROUTE, rest === next ? address({ run: run.id, at: "tong" }) : next);
}

async function drive(ctx, job) {
  const result = await ctx.task(KEY, "Đang chạy", job);
  await refresh(ctx);
  ctx.redraw();
  if (result?.run.finished_at) toResult(ctx, result.run);
}

function launch(ctx, found, kind) {
  const { line, version, base, skill, draft } = found;
  reset(ctx.view);
  const project = {
    ...line.frozen,
    id: ctx.project.id,
    fix: { line: line.id, skill: draft.skill, base: version.id },
    makes_files: [base.kind, kind].includes("text_files"),
  };
  delete project.fixing;
  return drive(ctx, async (signal, say) => {
    const skills = [base, { ...skill, kind }];
    const run = await startRun(project, { kind: "fix", situations: line.situations, skills });
    ctx.project.fixing = { ...draft, run: run.id };
    ctx.save();
    await refresh(ctx);
    ctx.redraw();
    return continueRun(run.id, { signal, say });
  });
}

async function go(ctx) {
  const found = sourceOf(ctx);
  if (!found?.draft || identical(found)) return;
  const { draft, skill } = found;
  const text = draft.text;
  reset(ctx.view);
  const wrong = checkSkill(skill);
  if (wrong) {
    if (wrong.code === "missing") draft.text = withBlanks(text, wrong.fields);
    ctx.save();
    ctx.view.problem = wrong.text.replace("ô bên dưới", "ô sửa");
    return ctx.redraw();
  }
  const answer = await ctx.task(READ, "AI đang đọc bản mới", (signal) => classifySkill(skill, { signal }));
  if (answer === undefined || ctx.project.fixing !== draft || draft.text !== text) return;
  if (!answer.refused) return launch(ctx, found, answer.kind);
  if (answer.proven) ctx.view.problem = refusalLine(answer);
  else ctx.view.doubt = { text, kind: answer.kind };
  ctx.redraw();
}

export default {
  started: () => false,
  missing: () => [],
  async load(ctx) {
    watch(ctx);
    await refresh(ctx);
  },
  draw(ctx) {
    const found = sourceOf(ctx);
    if (!found) return "";
    const entries = [...ctx.view.runs].reverse().map((run) => entry(ctx, run, found.shown));
    return `<div class="fix"><h2>Sửa skill rồi chạy lại</h2>${ctx.status(KEY)}${work(ctx, found)}${historyList(entries)}</div>`;
  },
  drawn(ctx, section) {
    const driven = activeRun(ctx.project.id);
    keepClock(section, {
      run: ctx.view.data?.get(driven)?.run,
      elsewhere: ctx.view.active === "elsewhere",
      again: async () => {
        await refresh(ctx);
        ctx.redraw();
      },
    });
    const version = sourceOf(ctx)?.version;
    if (!version) return;
    store.readRun(version.id).then((run) => {
      const held = ctx.view.data.get(version.id)?.run;
      if (!run || !held || JSON.stringify(run.suggestions) === JSON.stringify(held.suggestions)) return;
      held.suggestions = run.suggestions;
      ctx.redraw();
    });
  },
  input(ctx, element) {
    if (element.id !== "fix-text" || !ctx.project.fixing) return;
    ctx.project.fixing.text = element.value;
    delete ctx.project.fixing.run;
    delete ctx.view.problem;
    delete ctx.view.doubt;
    element.closest(".fix").querySelectorAll(".fix-go .err, .fix-go .skill-doubt").forEach((one) => one.remove());
    ctx.save();
    clearTimeout(typing);
    typing = setTimeout(() => redrawChanges(ctx), 200);
  },
  async change(ctx, element) {
    const what = element.dataset.fix;
    if (what === "skill") await swap(ctx, element.value, null);
    else if (what === "base") await swap(ctx, ctx.project.fixing.skill, element.value);
    else if (what === "files" && element.files.length) await chosenFiles(ctx, [...element.files]);
  },
  actions: {
    async open(ctx) {
      const found = sourceOf(ctx);
      if (!found?.line) return;
      const before = ctx.project.fixing;
      if (before && !before.run && before.line !== found.line.id) {
        const sure = await ctx.confirm({
          title: "Bỏ bản đang sửa dở?",
          text: "Bạn đang sửa dở một bản từ lần chạy thật khác.",
          yes: "Bỏ",
        });
        if (!sure) return;
      }
      const slot = found.shown.frozen.fix?.skill ?? "a";
      reset(ctx.view);
      await ctx.change(null, (project) => {
        project.fixing = startDraft(found.line, slot, versionsOf(ctx.view.runs, found.line, slot).at(-1));
      });
    },
    async close(ctx) {
      const found = sourceOf(ctx);
      if (!found?.draft) return;
      const sure = untouched(found) || (await ctx.confirm({ title: "Bỏ bản đang sửa?", yes: "Bỏ" }));
      if (!sure) return;
      reset(ctx.view);
      await ctx.change(null, (project) => delete project.fixing);
    },
    go,
    keep(ctx, kind) {
      const found = sourceOf(ctx);
      if (found?.draft && ctx.view.doubt?.text === found.draft.text) return launch(ctx, found, kind);
    },
    drop(ctx) {
      delete ctx.view.doubt;
      ctx.redraw();
    },
    goOn: (ctx, id) => drive(ctx, (signal, say) => continueRun(id, { signal, say })),
    again: (ctx, id) => drive(ctx, (signal, say) => continueRun(id, { signal, say, again: true })),
  },
};
