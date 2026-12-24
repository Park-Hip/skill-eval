import { PARTS, WRITTEN, partOf, valueAt } from "./project.js";

export const APPROVAL = {
  contract: { button: "Duyệt đặc tả", first: "duyệt đặc tả nghiệp vụ" },
  milestones: { button: "Duyệt milestone", first: "duyệt milestone" },
  situations: { button: "Duyệt tình huống", first: "duyệt tình huống" },
  ruler: { button: "Khóa thước đo", first: "khóa thước đo", done: "Đã khóa" },
};

export const STATE = { todo: "Chưa làm", doing: "Đang làm", approved: "Đã duyệt", review: "Cần xem lại", done: "Đã xong" };

export function writtenLabel(project, path) {
  return WRITTEN[project.written[path]] ?? "";
}

export function field(ctx, path, label, { rows = 3, single = false, part = partOf(path) } = {}) {
  const id = `field-${path.replaceAll(".", "-")}`;
  const value = esc(valueAt(ctx.project, path) ?? "");
  const attributes = `id="${esc(id)}" data-field="${esc(path)}" data-part="${part ?? ""}"`;
  const box = single
    ? `<input type="text" ${attributes} value="${value}">`
    : `<textarea ${attributes} rows="${rows}">\n${value}</textarea>`;
  return `<div class="field"><div class="field-head"><label for="${esc(id)}">${esc(label)}</label><span class="by" data-by="${esc(path)}">${writtenLabel(ctx.project, path)}</span></div>${box}</div>`;
}

export const empty = (text) => `<p class="empty">${esc(text)}</p>`;

export const errorLine = (text, key) =>
  `<div class="err line" role="alert"><span>${esc(text)}</span>${key ? `<button type="button" class="btn" data-act="frame:dismiss" data-v="${esc(key)}">Đóng</button>` : ""}</div>`;

export const waitingLine = (label, key) =>
  `<div class="wait line" role="status"><span class="spin" aria-hidden="true"></span><span data-say="${esc(key)}">${esc(label)}</span><button type="button" class="btn" data-act="frame:stop" data-v="${esc(key)}">Dừng</button></div>`;

export function approveBar(project, part, missing, next) {
  const onward = next ? `<a class="run" href="#${next.route}">Sang bước sau</a>` : "";
  if (part && project.approved[part]) {
    const word = APPROVAL[part].done ?? "Đã duyệt";
    return `<p class="bar-done">${icon("p")}<span>${word} ngày ${day(project.approved[part])}</span></p>${onward}`;
  }
  const before = part ? PARTS.slice(0, PARTS.indexOf(part)).find((one) => !project.approved[one]) : null;
  const wanted = before ? [APPROVAL[before].first, ...missing] : missing;
  const note = wanted.length ? `<p class="bar-note" id="bar-note">Còn thiếu: ${esc(wanted.join(", "))}</p>` : "";
  if (!part && !wanted.length) return onward;
  const label = part ? APPROVAL[part].button : "Sang bước sau";
  const locked = wanted.length ? ' disabled aria-describedby="bar-note"' : "";
  return `<button type="button" class="run" data-act="frame:approve"${locked}>${label}</button>${note}`;
}

let open = null;

function dialog({ title, text = "", yes = "Đồng ý", no = "Thôi", value }) {
  open?.close();
  const box = document.createElement("dialog");
  box.className = "ask-box";
  const input = value === undefined ? "" : `<input type="text" aria-label="${esc(title)}" value="${esc(value)}">`;
  box.innerHTML = `<h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ""}${input}<div class="row"><button type="button" class="run" value="yes">${esc(yes)}</button><button type="button" class="btn" value="no">${esc(no)}</button></div>`;
  document.body.append(box);
  open = box;
  const from = document.activeElement;
  return new Promise((resolve) => {
    const answer = () => box.querySelector("input")?.value.trim();
    const done = (accepted) => box.close(accepted ? "yes" : "no");
    box.addEventListener("click", ({ target }) => {
      const button = target.closest("button");
      if (button) done(button.value === "yes" && answer() !== "");
    });
    box.addEventListener("keydown", (event) => {
      if (event.key === "Enter" && event.target.matches("input") && answer()) done(true);
    });
    box.addEventListener("close", () => {
      const accepted = box.returnValue === "yes";
      box.remove();
      if (open === box) open = null;
      if (from?.isConnected) {
        from.blur();
        from.focus({ preventScroll: true });
      }
      resolve(value === undefined ? accepted : accepted ? answer() : null);
    });
    box.showModal();
    box.querySelector(value === undefined ? 'button[value="no"]' : "input").focus();
  });
}

export const confirmBox = (options) => dialog(options);
export const inputBox = (options) => dialog({ value: "", ...options });
export const closeDialog = () => open?.close("no");
