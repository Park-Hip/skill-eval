import { anchored, decidesFigure } from "./v4-project.js";

const found = (mark, said) => ({ mark, said, quote: null });
const PAGED = "open_file";

const succeeded = (entry, tool) => entry?.tool === tool && entry.output && !entry.output.error;

export function readWhole(trace, path) {
  const results = trace.filter((one) => succeeded(one, PAGED) && one.input?.path === path).map((one) => one.output);
  if (results.some((one) => one.parts === undefined)) return true;
  const parts = new Set(results.map((one) => one.part));
  return results.length > 0 && Array.from({ length: results[0].parts }, (_, index) => index + 1).every((part) => parts.has(part));
}

export function openedAll(trial, situation) {
  if (!situation.needs?.length) return found("unclear", "Tình huống này chưa ghi các file cần mở.");
  if (!Array.isArray(trial.trace)) return found("unclear", "Lượt này không ghi lại các bước.");
  const missing = situation.needs.filter((path) => !readWhole(trial.trace, path));
  return missing.length
    ? found("fail", `Chưa mở đọc đủ: ${missing.join(", ")}.`)
    : found("pass", `Đã mở đọc đủ: ${situation.needs.join(", ")}.`);
}

function scientific(value) {
  const [digits, exponent] = value.toExponential().split("e");
  return { digits, exponent: Number(exponent) };
}

const ordered = (values) => [...values].sort((a, b) => a - b);
const equalSets = (left, right) => left.length === right.length && ordered(left).every((one, index) => one === ordered(right)[index]);

function scaledSets(recorded, expected) {
  if (recorded.length !== expected.length) return false;
  const [mine, theirs] = [recorded, expected].map((list) => ordered(list).map(scientific));
  const shifts = new Set();
  for (const [index, one] of mine.entries()) {
    if (one.digits !== theirs[index].digits) return false;
    if (Number(one.digits) !== 0) shifts.add(one.exponent - theirs[index].exponent);
  }
  return shifts.size === 1 && !shifts.has(0);
}

function decimal(value) {
  const [, whole, fraction = "", exponent = "0"] = /^(-?\d+)(?:\.(\d+))?(?:e([+-]\d+))?$/.exec(String(value));
  return { digits: BigInt(whole + fraction), places: fraction.length - Number(exponent) };
}

function exactlyTotals(values, total) {
  if (!/^-?\d+(\.\d+)?(e[+-]\d+)?$/.test(String(total))) return false;
  const terms = [...values, total].map(decimal);
  const places = Math.max(0, ...terms.map((one) => one.places));
  const [sum, ...rest] = terms.map((one) => one.digits * 10n ** BigInt(places - one.places)).reverse();
  return rest.reduce((all, one) => all + one, 0n) === sum;
}

function recordedSums(trace) {
  return trace
    .filter((one) => succeeded(one, "add_up"))
    .map((one) => ({ values: one.input?.items?.map((item) => item?.value), total: one.output.total }))
    .filter((one) => one.values?.length && one.values.every(Number.isFinite));
}

function oneSum(sum, calls, situation) {
  if (!sum.items?.length || !sum.items.every((item) => Number.isFinite(item.value) && anchored(item, situation)))
    return found("unclear", `Đáp án của phép cộng "${sum.name}" chưa đủ hoặc chưa neo được vào dữ liệu.`);
  const expected = sum.items.map((item) => item.value);
  const matching = calls.filter((call) => equalSets(call.values, expected));
  if (matching.some((call) => exactlyTotals(call.values, call.total))) return found("pass", "");
  if (matching.length) return found("fail", `Tổng được ghi lại cho "${sum.name}" không bằng tổng các số đã cộng.`);
  if (calls.some((call) => scaledSets(call.values, expected)))
    return found("unclear", `Phép cộng cho "${sum.name}" dùng số lệch đơn vị so với đáp án, trang không tự quy đổi.`);
  return found(
    "unclear",
    calls.length
      ? `Không có phép cộng nào dùng đúng các số của "${sum.name}".`
      : `Trợ lý không dùng công cụ cộng, nên chưa kiểm được phép cộng "${sum.name}".`,
  );
}

export function sumsCheck(trial, situation) {
  if (!Array.isArray(situation.sums)) return found("unclear", "Tình huống này chưa nhập đáp án cho phép cộng.");
  if (!situation.sums.length) return found("unclear", "Tình huống này chưa nhập phép cộng nào.");
  if (!Array.isArray(trial.trace)) return found("unclear", "Lượt này không ghi lại các bước.");
  const calls = recordedSums(trial.trace);
  const results = situation.sums.map((sum) => oneSum(sum, calls, situation));
  return (
    results.find((one) => one.mark === "fail") ??
    results.find((one) => one.mark === "unclear") ??
    found("pass", `Đã cộng đúng các số của ${situation.sums.map((sum) => `"${sum.name}"`).join(", ")}.`)
  );
}

const digitsOf = (value) => String(value).replace(/\D/g, "");

export function wrongTotalStated(trial, situation) {
  if (!decidesFigure(situation.decision) || !Array.isArray(trial.trace) || !situation.sums?.length) return false;
  const right = situation.sums.map((sum) => digitsOf(sum.items.reduce((all, item) => all + item.value, 0)));
  const text = [trial.answer, ...(trial.files ?? []).map((file) => file.text)].join("\n");
  const stated = new Set((text.match(/\d[\d.,]*/g) ?? []).map(digitsOf));
  return recordedSums(trial.trace).some(({ total }) => !right.includes(digitsOf(total)) && stated.has(digitsOf(total)));
}

export const CODE_MILESTONES = { opened_all: openedAll, sums: sumsCheck };
