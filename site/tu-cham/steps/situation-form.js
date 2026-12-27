import { field } from "../frame.js";
import { LEVELS } from "../project.js";
import { filled, flat, tooLong } from "./situation-text.js";
import { schemaFor, situationsPrompt } from "./situations-prompt.js";

function lacks(project, one) {
  const found = [];
  if (!filled(one.title)) found.push("tên");
  if (!filled(one.prompt)) found.push("câu người dùng hỏi");
  if (!project.endings.some((ending) => ending.id === one.ending)) found.push("cách kết thúc đúng");
  if (!filled(one.answer)) found.push("đáp án");
  if (!Object.hasOwn(LEVELS, one.level)) found.push("mức khó");
  if (tooLong(one.data)) found.push("dữ liệu ngắn hơn");
  return found;
}

const joined = (what, name) => (what === "dữ liệu ngắn hơn" ? `${what} cho tình huống ${name}` : `${what} của tình huống ${name}`);

export default {
  dataLabel: "Dữ liệu đi kèm (có thể để trống)",
  prompt: situationsPrompt,
  schema: schemaFor,
  lacks,
  missing: (project, nameOf) => project.situations.flatMap((one) => lacks(project, one).map((what) => joined(what, nameOf(one)))),
  given: ({ prompt, data }) => ({ prompt, data }),
  kept: (project, { prompt, data }) => ({ prompt, data }),
  key: ({ prompt, data }) => `${flat(prompt)}\n${flat(data)}`,
  content(project, item, given) {
    const data = given ? given.data : typeof item.data === "string" ? item.data : "";
    if (!filled(item.answer) || tooLong(data)) return null;
    return { prompt: given?.prompt ?? item.prompt, data, ending: item.ending, answer: item.answer };
  },
  texts: () => ["title", "prompt", "data", "answer", "level_why"],
  own: () => ["prompt", "data"],
  ending: (one) => one.ending,
  setEnding: (_, one, value) => (one.ending = value),
  body(ctx, one, { because, ending }) {
    const path = `situations.${one.id}`;
    return `${field(ctx, `${path}.title`, "Tên tình huống", { single: true })}
      ${field(ctx, `${path}.prompt`, "Người dùng hỏi", { rows: 1 })}
      ${field(ctx, `${path}.data`, "Dữ liệu đi kèm (có thể để trống)", { rows: 1 })}
      <p class="situations-long" id="situations-long-${one.id}">${tooLong(one.data)}</p>
      ${field(ctx, `${path}.answer`, "Đáp án", { rows: 1 })}${because}${ending}`;
  },
  typed(element, one, key) {
    if (key === "data") element.closest("[data-situation]").querySelector(".situations-long").textContent = tooLong(one.data);
  },
  remember: (kept, { prompt, data }) => Object.assign(kept, { prompt, data }),
};
