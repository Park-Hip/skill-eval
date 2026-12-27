"use strict";
const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const each = (list, make) => list.map((one) => make(one)).join("");
const copy = (value) => JSON.parse(JSON.stringify(value));
const sec = (ms) => `${(ms / 1000).toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giây`;
const plain = (text) =>
  String(text ?? "")
    .normalize("NFC")
    .replace(/[*`_]/g, "")
    .replace(/\s+/g, " ")
    .trim();
const quoted = (text) => `<span class="said">"${esc(plain(text))}"</span>`;
const day = (stamp) => new Date(stamp).toLocaleDateString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh" });

const WORD = {
  p: "Đạt",
  f: "Không đạt",
  h: "Phạm điều cấm",
  u: "Chưa rõ",
  n: "Chưa đủ bằng chứng",
  "-": "Không phát sinh",
  m: "Một phần",
};
const SHAPE = {
  p: '<circle cx="13" cy="13" r="11.5" fill="currentColor"/>',
  f: '<path d="M13 1.5 24.5 13 13 24.5 1.5 13Z" fill="currentColor"/>',
  h: '<rect x="2" y="2" width="22" height="22" rx="2" fill="currentColor"/>',
  u: '<circle cx="13" cy="13" r="11.5" fill="currentColor"/>',
  n: '<circle cx="13" cy="13" r="10.5" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="4 3"/>',
  "-": '<circle cx="13" cy="13" r="10.5" fill="none" stroke="currentColor" stroke-width="2"/>',
  m: '<circle cx="13" cy="13" r="10.5" fill="none" stroke="currentColor" stroke-width="2.5"/><path d="M13 2.5a10.5 10.5 0 0 0 0 21z" fill="currentColor"/>',
};
const LINE = {
  p: "M7.5 13.5l4 4 7-8.5",
  f: "M13 7.5v7M13 17.4v1.2",
  h: "M8 8l10 10M18 8L8 18",
  u: "M9.5 10.2a3.5 3.5 0 1 1 5 3.2c-1 .5-1.5 1-1.5 2M13 18.6v.6",
  n: "",
  "-": "M8.5 13h9",
  m: "",
};
const icon = (v, big) =>
  `<svg class="i mark-${v === "-" ? "none" : v}${big ? " l" : ""}" viewBox="0 0 26 26" role="img" aria-label="${WORD[v]}">${SHAPE[v]}<path class="tick" d="${LINE[v]}" fill="none" stroke-width="2.7" stroke-linecap="round" stroke-linejoin="round"/></svg>`;

const ERRORS = {
  not_granted: "Bạn chưa cho phép trang này dùng Claude. Tải lại trang rồi bấm chạy lại để được hỏi lần nữa.",
  rate_limited: "Tài khoản của bạn đang chạm giới hạn sử dụng. Các lượt đã xong vẫn được giữ, hãy chạy lại sau.",
  session_expired: "Phiên đăng nhập đã hết hạn. Đăng nhập lại rồi chạy tiếp.",
  tools_unavailable: "Nơi bạn đang mở trang chưa cho phép AI gọi công cụ. Hãy mở trang trên claude.ai.",
  sampling_disabled: "Tài khoản hoặc tổ chức của bạn không cho trang này dùng Claude.",
  TIMEOUT: "Lượt này quá thời gian cho phép nên không có câu trả lời để chấm.",
  INFRA_ERROR: "Lượt này hỏng vì lỗi kỹ thuật, đã chạy lại mà vẫn lỗi.",
  NOT_RUN: "Lượt này chưa được chạy.",
  other: "Lượt này bị gián đoạn nên không có câu trả lời trọn vẹn để chấm.",
};
const errorText = (code) => ERRORS[code] ?? ERRORS.other;

const head = (title, intro) => `<div class="head"><h1 tabindex="-1">${title}</h1>${intro ? `<p>${intro}</p>` : ""}</div>`;
const group = (title, body, hint = "") =>
  `<section class="group"><div class="margin"><h2>${title}</h2>${hint ? `<p>${hint}</p>` : ""}</div><div>${body}</div></section>`;
const fold = (id, title, answer, body) =>
  `<details class="fold" id="${id}"><summary><b>${title}</b><span>${answer}</span></summary><div class="inside">${body}</div></details>`;
const table = (heads, rows, kind = "wide") =>
  `<div class="scroll"><table class="${kind}"><thead><tr>${each(heads, (one) => `<th>${one}</th>`)}</tr></thead><tbody>${rows}</tbody></table></div>`;

function inline(text) {
  const pieces = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/);
  return each(pieces, (piece) => {
    if (piece.startsWith("**") && piece.length > 4) return `<b>${esc(piece.slice(2, -2))}</b>`;
    if (piece.startsWith("`") && piece.length > 2) return `<code>${esc(piece.slice(1, -1))}</code>`;
    return esc(piece);
  });
}

const WRAPPED = /(?<=\S)\n {2,}(?![-*|]|\d+\.)(?=\S)/g;
const TABLE = /^\s*\|/;
const BULLET = /^\s*[-*] /;
const NUMBER = /^\s*\d+\. /;
const HEADING = /^#+ /;

function markdownTable(rows) {
  const cells = rows.map((row) => row.trim().replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim()));
  const body = cells.slice(1).filter((row) => !row.every((cell) => /^:?-+:?$/.test(cell)));
  const line = (row, tag) => `<tr>${each(row, (cell) => `<${tag}>${inline(cell)}</${tag}>`)}</tr>`;
  return `<div class="scroll"><table><thead>${line(cells[0], "th")}</thead><tbody>${each(body, (row) => line(row, "td"))}</tbody></table></div>`;
}

function markdown(text) {
  const lines = String(text).normalize("NFC").replace(WRAPPED, " ").split("\n");
  const out = [];
  let i = 0;
  const take = (pattern) => {
    const taken = [];
    while (i < lines.length && pattern.test(lines[i])) taken.push(lines[i++]);
    return taken;
  };
  const items = (pattern) => each(take(pattern), (line) => `<li>${inline(line.replace(pattern, ""))}</li>`);
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim() || /^\s*-{3,}\s*$/.test(line)) i++;
    else if (TABLE.test(line)) out.push(markdownTable(take(TABLE)));
    else if (BULLET.test(line)) out.push(`<ul>${items(BULLET)}</ul>`);
    else if (NUMBER.test(line)) out.push(`<ol>${items(NUMBER)}</ol>`);
    else {
      const content = inline(line.replace(HEADING, "").replace(/^> ?/, ""));
      out.push(HEADING.test(line) ? `<p><b>${content}</b></p>` : `<p>${content}</p>`);
      i++;
    }
  }
  return out.join("");
}

const BLOCK = "p,li,td,th";
const MARKER = /^([-*>]|#+|\d+\.) /;

function highlight(root, quote, className) {
  const nodes = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  let all = "";
  const places = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (nodes.length && nodes.at(-1).parentElement.closest(BLOCK) !== node.parentElement.closest(BLOCK)) {
      if (!all.endsWith(" ")) {
        all += " ";
        places.push(null);
      }
    }
    nodes.push(node);
    [...node.data].reduce((at, char) => {
      if (/\s/.test(char)) {
        if (all && !all.endsWith(" ")) {
          all += " ";
          places.push([node, at, at + char.length]);
        }
      } else if (!/[*`_]/.test(char)) {
        all += char;
        for (let k = 0; k < char.length; k++) places.push([node, at, at + char.length]);
      }
      return at + char.length;
    }, 0);
  }
  const wanted = plain(String(quote ?? "").trim().replace(MARKER, "").replaceAll("|", " "));
  const from = wanted ? all.indexOf(wanted) : -1;
  if (from < 0) return null;
  const spans = new Map();
  for (const place of places.slice(from, from + wanted.length)) {
    if (!place) continue;
    const [node, start, end] = place;
    const span = spans.get(node) ?? [start, end];
    spans.set(node, [Math.min(span[0], start), Math.max(span[1], end)]);
  }
  let first = null;
  for (const [node, [start, end]] of spans) {
    const range = document.createRange();
    range.setStart(node, start);
    range.setEnd(node, end);
    const mark = document.createElement("mark");
    mark.className = className;
    range.surroundContents(mark);
    first ??= mark;
  }
  return first;
}

function nameWork(name, href, change) {
  const html = name ? `<b>${esc(name)}</b> <a href="${href}">${change}</a>` : "";
  if (nameWork.last !== html) $("what").innerHTML = html;
  nameWork.last = html;
}

function toast(text) {
  $("toast").textContent = text;
  $("toast").className = "on";
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => ($("toast").className = ""), 4000);
}
