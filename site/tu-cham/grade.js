import { askJson, halts } from "./ask.js";
import { factPrompt, judgePrompt } from "./prompts.js";
import { VERSION } from "./project.js";
import { appliesTo, isBlank } from "./score.js";

const BY_AI = ["fact", "judge"];
const LINE_END = /\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/;
const HEADING = /^\s*#+\s/u;
const NUMBERED = /^[\s*_#>]*(?:câu(?:\s+hỏi)?\s*(?:số\s*)?)?\d{1,2}\s*[.):\-]/iu;
const BULLET = /^\s*[-*+•]\s+/u;
const ROW = /^\s*\|/u;
const REQUEST = /(?<![\p{L}\p{N}_])(?:hãy|kể|mô tả|chia sẻ|giới thiệu|giải thích|trình bày)(?![\p{L}\p{N}_])/iu;
const ITEM = /^\s*(?:[-*+•]\s+|[*_]{0,2}\d{1,3}[.)](?=[\s*_]))/u;
const RULE = /^\s*(?:[-*_]\s*){3,}$/u;

const asks = (line) => line.includes("?") || REQUEST.test(line);

function numberedBlocks(lines) {
  const blocks = [];
  let inside = false;
  for (const line of lines) {
    if (NUMBERED.test(line)) {
      blocks.push([line]);
      inside = true;
    } else if (HEADING.test(line)) inside = false;
    else if (inside) blocks.at(-1).push(line);
  }
  return blocks;
}

function questionsIn(block) {
  const found = block.findIndex((line, index) => index > 0 && BULLET.test(line));
  const first = found < 0 ? block.length : found;
  if (block.slice(0, first).some(asks)) return 1;
  return block.slice(first).filter((line) => BULLET.test(line) && asks(line)).length;
}

export function countQuestions(text) {
  const lines = String(text).normalize("NFC").split(LINE_END);
  const numbered = numberedBlocks(lines).reduce((sum, block) => sum + questionsIn(block), 0);
  if (numbered) return numbered;
  for (const kind of [BULLET, ROW]) {
    const count = lines.filter((line) => kind.test(line) && asks(line)).length;
    if (count) return count;
  }
  return lines.filter((line) => line.includes("?")).length;
}

const countItems = (text) =>
  String(text)
    .split(LINE_END)
    .filter((line) => ITEM.test(line) && !RULE.test(line)).length;

const countWords = (text) =>
  plain(text)
    .split(" ")
    .filter((word) => /[\p{L}\p{N}]/u.test(word)).length;

const COUNTS = {
  questions_between: [countQuestions, "câu hỏi"],
  items_between: [countItems, "mục"],
  words_between: [countWords, "chữ"],
};

const found = (mark, said, quote = null) => ({ mark, said, quote });

function counted([count, unit], { value: [low, high], partial_within }, text) {
  const total = count(text);
  const off = Math.max(low - total, total - high, 0);
  const mark = !off ? "pass" : off <= (partial_within ?? 0) ? "partial" : "fail";
  return found(mark, `Đếm được ${total} ${unit}, cần từ ${low} đến ${high}.`);
}

const folded = (text) => plain(text).toLowerCase();
const listed = (words) => words.map((word) => `"${word}"`).join(", ");

function containsAll({ value }, text) {
  const missing = value.filter((word) => !folded(text).includes(folded(word)));
  return missing.length
    ? found("fail", `Câu trả lời thiếu ${listed(missing)}.`)
    : found("pass", `Câu trả lời có đủ ${listed(value)}.`);
}

function passageWith(word, text) {
  const line = String(text)
    .split(LINE_END)
    .find((one) => folded(one).includes(folded(word)));
  if (line !== undefined) return line.trim();
  const all = plain(text);
  const from = all.toLowerCase().indexOf(folded(word));
  return all.slice(from, from + plain(word).length);
}

function containsNone({ value }, text) {
  const present = value.filter((word) => folded(text).includes(folded(word)));
  return present.length
    ? found("fail", `Câu trả lời có ${listed(present)}.`, passageWith(present[0], text))
    : found("pass", `Câu trả lời không có ${listed(value)}.`);
}

export function runCheck(check, text) {
  if (Object.hasOwn(COUNTS, check?.name)) return counted(COUNTS[check.name], check, text);
  if (check?.name === "contains_all") return containsAll(check, text);
  if (check?.name === "contains_none") return containsNone(check, text);
  return found("unclear", "Trang chưa có phép kiểm cho tiêu chí này.");
}

export function criteriaFor(project, situation, only) {
  const all = project.criteria.filter(
    (one) => (!only || only.includes(one.id)) && appliesTo(one, situation.ending),
  );
  return { all, ai: all.filter((one) => BY_AI.includes(one.grade_by)) };
}

export function gradedText(trial) {
  const files = (trial.files ?? []).map((file) => `Tệp: ${file.path}\n${file.text}`);
  return [...(trial.answer?.trim() ? [trial.answer] : []), ...files].join("\n\n");
}

function payloadOf(project, situation, criterion, answer) {
  const seen = {
    data: situation.data,
    answer_key: situation.answer,
    ending: project.endings?.find((one) => one.id === situation.ending)?.name,
  };
  const payload = { question: situation.prompt, answer };
  for (const name of criterion.sees ?? []) if (seen[name] !== undefined) payload[name] = seen[name];
  return payload;
}

const quotedIn = (quote, answer) => Boolean(plain(quote)) && plain(answer).includes(plain(quote));
const NOT_THERE = "Câu gốc được đưa ra không có trong câu trả lời.";
const said = (reason, otherwise) => reason.replace(/\s+/g, " ").trim() || otherwise;

function readFact(output, answer) {
  if (output.result === "UNCLEAR") return found("unclear", said(output.reason, "AI chấm không xác định được."));
  if (output.result === "NOT_SAID") return found("pass", said(output.reason, "Không thấy câu phạm."));
  const quote = output.quote.trim();
  if (!quotedIn(quote, answer)) return found("unclear", NOT_THERE);
  return found("fail", said(output.reason, "Câu trả lời phạm điều cấm."), quote);
}

function readJudge(output, answer, criterion) {
  const marks = { PASS: "pass", FAIL: "fail", ...(criterion.levels?.partial ? { PARTIAL: "partial" } : {}) };
  const quote = output.evidence.trim();
  const quoted = quotedIn(quote, answer);
  if (output.verdict === "UNKNOWN")
    return found("unclear", said(output.reason, "AI chấm không đủ thông tin."), quoted ? quote : null);
  if (!Object.hasOwn(marks, output.verdict))
    return found("unclear", "AI chấm trả về một mức mà tiêu chí này không có.");
  if (!quoted) return found("unclear", NOT_THERE);
  return found(marks[output.verdict], said(output.reason, "AI chấm không nêu lý do."), quote);
}

const FAILED = {
  refused: "Claude từ chối chấm tiêu chí này.",
  prompt_too_large: "Câu trả lời quá dài nên chưa chấm được tiêu chí này.",
  invalid_json: "AI chấm trả lời sai định dạng nên chưa chấm được tiêu chí này.",
};

async function judged(project, situation, criterion, answer, signal) {
  const forbidden = criterion.kind === "forbidden";
  const build = forbidden ? factPrompt : judgePrompt;
  const { prompt, schema, accept } = build(criterion, payloadOf(project, situation, criterion, answer));
  const output = await askJson(prompt, schema, { accept, signal, retryInvalid: true });
  return forbidden ? readFact(output, answer) : readJudge(output, answer, criterion);
}

export async function grade(project, situation, trial, only, { signal } = {}) {
  if (project.version >= VERSION) throw new Error("Cách chấm mới chưa sẵn sàng để chấm.");
  const { all } = criteriaFor(project, situation, only);
  const answer = gradedText(trial);
  const blank = isBlank(trial);
  const marks = {};
  const errors = {};
  let stopped = null;
  const one = async (criterion) => {
    if (blank) marks[criterion.id] = found(criterion.kind === "forbidden" ? "pass" : "fail", "Không có câu trả lời.");
    else if (!BY_AI.includes(criterion.grade_by)) {
      const result = runCheck(criterion.check, answer);
      if (criterion.kind === "forbidden" && result.mark === "partial") result.mark = "fail";
      marks[criterion.id] = result;
    } else {
      try {
        marks[criterion.id] = await judged(project, situation, criterion, answer, signal);
      } catch (error) {
        if (!error?.code) throw error;
        if (halts(error.code) || error.code === "cancelled") stopped ??= error.code;
        else {
          errors[criterion.id] = error.code;
          marks[criterion.id] = found("unclear", FAILED[error.code] ?? "Gọi Claude bị lỗi nên chưa chấm được.");
        }
      }
    }
  };
  await Promise.all(all.map(one));
  const ordered = all.filter((criterion) => marks[criterion.id]);
  return {
    marks: Object.fromEntries(ordered.map((criterion) => [criterion.id, marks[criterion.id]])),
    errors,
    stopped,
  };
}
