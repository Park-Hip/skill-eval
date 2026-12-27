import { reportHref } from "./answer.js";
import { sameScoring } from "./project.js";

const CONTEXT = 3;
const EDITS = 2000;

export const concluding = (runs) => runs.filter((run) => run.kind === "full" || run.kind === "fix");
const newestRun = (runs) => runs.filter((run) => run.kind === "full" || (run.kind === "fix" && run.finished_at)).at(-1) ?? null;
export const shownRun = (runs, id) => (id ? (runs.find((run) => run.id === id) ?? null) : newestRun(runs));
export const lineOf = (run) => run.frozen.fix?.line ?? run.id;

const fixesOf = (runs, line, slot) =>
  runs.filter((run) => run.kind === "fix" && run.frozen.fix?.line === line && run.frozen.fix.skill === slot);

const numberOf = (runs, run) => fixesOf(runs, lineOf(run), run.frozen.fix?.skill).indexOf(runs.find((one) => one.id === run.id)) + 1;

export function versionsOf(runs, full, slot) {
  const fixed = fixesOf(runs, full.id, slot)
    .map((run, index) => ({ id: run.id, run, way: "b", number: index + 1 }))
    .filter((one) => one.run.finished_at && sameScoring(full, one.run));
  return [{ id: full.id, run: full, way: slot, number: 0 }, ...fixed];
}

export const skillOf = ({ run, way }) => run.frozen.skills.find((skill) => skill.id === way);

export function when(stamp) {
  const time = new Date(stamp).toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Ho_Chi_Minh" });
  return `${day(stamp)} lúc ${time}`;
}

const front = (value) => (/^[^\s"'|>#][^\n]*$/.test(value) && !/\s#|\s$/.test(value) ? value : JSON.stringify(value));

export const skillText = (skill) => `---\nname: ${front(skill.name)}\ndescription: ${front(skill.description)}\n---\n\n${skill.body}\n`;

export const sameSkill = (one, other) => {
  const whole = (skill) =>
    JSON.stringify([skill.name, skill.description, skill.body, skill.files.map((file) => [file.path, file.text]).sort()]);
  return whole(one) === whole(other);
};

function brokenBy(report) {
  if (!report.criteria) return ({ broken }) => broken;
  const forbidden = new Set(report.criteria.filter((one) => one.kind === "forbidden").map((one) => one.id));
  return ({ marks }) => Object.keys(marks).filter((id) => forbidden.has(id) && marks[id].mark === "fail");
}

function changesOf(report) {
  const bans = brokenBy(report);
  const broke = (trials) => new Set(trials.flatMap((id) => bans(report.trials[id])));
  const scored = report.ways.a.complete && report.ways.b.complete;
  const found = { scored, worse: [], better: [], same: [], unknown: [] };
  for (const { id, ways } of report.situations) {
    const { a, b } = ways;
    const before = broke(a.trials);
    const fresh = a.complete && [...broke(b.trials)].some((criterion) => !before.has(criterion));
    let change = "unknown";
    if (fresh) change = "worse";
    else if (scored && a.score && b.score) {
      const gate = report.criteria ? 0 : a.broken - b.broken;
      const gap = gate || b.score.shown - a.score.shown;
      change = gap < 0 ? "worse" : gap > 0 ? "better" : "same";
    }
    found[change].push(id);
  }
  return found;
}

export function worseFirst(report) {
  const { worse } = changesOf(report);
  return [...report.weakest.filter((id) => worse.includes(id)), ...report.weakest.filter((id) => !worse.includes(id))];
}

export function fixWords(report) {
  const count = report.situations.length;
  const { scored, worse, better, same } = changesOf(report);
  const titles = worse.map((id) => report.situations.find((one) => one.id === id).title);
  return [
    scored ? `So từng tình huống: ${better.length} tốt lên, ${same.length} giữ nguyên, ${worse.length} xấu đi.` : null,
    worse.length ? `Xấu đi: ${titles.join("; ")}. Xem ở phần Từng tình huống.` : null,
    `Bạn đã thấy lỗi ở ${count} tình huống này trước khi sửa. Điểm tăng cho biết lỗi cũ đã hết, chưa chứng minh skill tốt hơn ở tình huống mới.`,
  ]
    .filter(Boolean)
    .join("\n");
}

function between(before, after) {
  const whole = () => [...before.map((text) => ({ kind: "del", text })), ...after.map((text) => ({ kind: "add", text }))];
  const limit = Math.min(before.length + after.length, EDITS);
  const reach = new Int32Array(2 * limit + 3);
  const at = limit + 1;
  const trace = [];
  let edits = -1;
  for (let d = 0; d <= limit && edits < 0; d++) {
    for (let k = -d; k <= d; k += 2) {
      let x = k === -d || (k !== d && reach[at + k - 1] < reach[at + k + 1]) ? reach[at + k + 1] : reach[at + k - 1] + 1;
      let y = x - k;
      while (x < before.length && y < after.length && before[x] === after[y]) {
        x++;
        y++;
      }
      reach[at + k] = x;
      if (x >= before.length && y >= after.length) {
        edits = d;
        break;
      }
    }
    trace.push(reach.slice(at - d, at + d + 1));
  }
  if (edits < 0) return whole();
  const found = [];
  let x = before.length;
  let y = after.length;
  for (let d = edits; d > 0; d--) {
    const last = trace[d - 1];
    const k = x - y;
    const down = k === -d || (k !== d && last[k - 1 + d - 1] < last[k + 1 + d - 1]);
    const from = last[(down ? k + 1 : k - 1) + d - 1];
    const start = down ? from : from + 1;
    while (x > start) {
      found.push({ kind: "same", text: before[--x] });
      y--;
    }
    if (down) found.push({ kind: "add", text: after[--y] });
    else found.push({ kind: "del", text: before[--x] });
  }
  while (x > 0) found.push({ kind: "same", text: before[--x] });
  return found.reverse();
}

export function diffLines(old, fresh) {
  const lines = (text) => (text ? text.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n") : []);
  const before = lines(old);
  const after = lines(fresh);
  let head = 0;
  while (head < before.length && head < after.length && before[head] === after[head]) head++;
  let tail = 0;
  while (tail < before.length - head && tail < after.length - head && before.at(-1 - tail) === after.at(-1 - tail)) tail++;
  const same = (list) => list.map((text) => ({ kind: "same", text }));
  return [
    ...same(before.slice(0, head)),
    ...between(before.slice(head, before.length - tail), after.slice(head, after.length - tail)),
    ...same(before.slice(before.length - tail)),
  ];
}

export function diffBlocks(lines) {
  const near = new Array(lines.length).fill(false);
  lines.forEach((line, index) => {
    if (line.kind === "same") return;
    for (let i = Math.max(index - CONTEXT, 0); i <= Math.min(index + CONTEXT, lines.length - 1); i++) near[i] = true;
  });
  const blocks = [];
  lines.forEach((line, index) => {
    const folded = !near[index];
    if (blocks.at(-1)?.folded !== folded) blocks.push({ folded, lines: [] });
    blocks.at(-1).lines.push(line);
  });
  return blocks.flatMap((block) => (block.folded && block.lines.length < 3 ? [{ ...block, folded: false }] : [block]));
}

export function runTitle(runs, run) {
  if (run.kind !== "fix") return "Chạy thật";
  const skill = run.frozen.skills.find((one) => one.id === "b");
  return `Chạy lại sau khi sửa ${skill.name}, lần ${numberOf(runs, run)}`;
}

export function olderNote(runs, shown) {
  const newest = newestRun(runs);
  if (!newest || newest.id === shown.id) return "";
  const newer = shown.started_at < newest.started_at;
  return `<p class="fix-older-note">Bạn đang xem lần chạy ngày ${when(shown.started_at)}: ${esc(runTitle(runs, shown))}. <a href="${reportHref({ run: newest.id })}">${newer ? "Mở lần chạy mới nhất" : "Mở lần chạy xong gần nhất"}</a></p>`;
}

export function historyList(entries) {
  const item = (one) =>
    `<li${one.shown ? ' aria-current="true"' : ""}><p><b>${esc(one.title)}</b><span>${when(one.run.started_at)}</span></p>
      <div><p>${esc(one.conclusion)}</p><p class="hint">${esc(one.scores ? `${one.state}: ${one.scores}` : `${one.compared}. ${one.state}`)}.</p></div>
      <p>${one.shown ? '<span class="soft">Đang xem</span>' : `<a href="${reportHref({ run: one.run.id })}" aria-label="Mở báo cáo: ${esc(one.title)}, ${when(one.run.started_at)}">Mở báo cáo</a>`}</p></li>`;
  const list = (some) => `<ul class="fix-runs">${some.map(item).join("")}</ul>`;
  const older = entries.slice(3);
  return `<section class="fix-history"><h2>Các lần chạy</h2>${list(entries.slice(0, 3))}${
    older.length ? `<details class="fold" id="fix-earlier"><summary><b>${older.length} lần chạy trước đó</b></summary><div class="inside">${list(older)}</div></details>` : ""
  }</section>`;
}
