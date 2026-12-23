"use strict";
const STOP = new Set([
  "not_granted",
  "sampling_disabled",
  "not_declared",
  "capability_disabled",
  "capability_removed",
  "tools_unavailable",
  "rate_limited",
  "session_expired",
  "cancelled",
]);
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
const TIER = { "claude-haiku-5-5": "quick" };

function fits(value, schema) {
  if (schema.enum && !schema.enum.includes(value)) return false;
  if (schema.type === "array") return Array.isArray(value) && value.every((item) => fits(item, schema.items));
  if (schema.type === "object") {
    if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
    return (
      schema.required.every((name) => name in value) &&
      Object.entries(schema.properties).every(([name, part]) => fits(value[name], part))
    );
  }
  return typeof value === schema.type;
}

const settings = (who) => ({ model: who.model, modelTier: TIER[who.model] ?? "default", effort: who.effort });

async function readAnswer(sample, reader, input, signal) {
  const shape = `Chỉ trả về một JSON đúng schema sau, không thêm chữ nào khác:\n${JSON.stringify(reader.schema)}`;
  const text = `${reader.prompt}\n\n${shape}\n\nDữ liệu:\n${JSON.stringify(input, null, 2)}`;
  const value = await sample.json(text, { signal, ...settings(reader) });
  return fits(value, reader.schema) ? value : undefined;
}

function toolsOf(executor, c, snapshot, calls) {
  return executor.tools.map((tool) => ({
    ...tool,
    execute: (input) => {
      const allowed = tool.name === "read_quotes";
      calls.push({ name: tool.name, id: input?.quote_id, args: input ?? {}, status: allowed ? "OK" : "DENIED" });
      if (!allowed) throw new Error("DENIED");
      return { currency_unit: executor.currency_unit, ...snapshot };
    },
  }));
}

async function runTrial(sample, engine, skill, c, signal, stage) {
  const { executor, extractor, judge, contract } = engine;
  const run = { answer: "", tools: [], ms: 0, live: true };
  const snapshot = { budget: c.budget, quotes: Object.entries(c.quotes).map(([id, fields]) => ({ id, ...fields })) };
  const role = skill ? `${executor.prompt}\n\n<skill>\n${skill}\n</skill>` : executor.prompt;
  stage("AI đang trả lời");
  const started = performance.now();
  try {
    const messages = [
      { role: "user", content: role },
      { role: "user", content: c.ask },
    ];
    const tools = toolsOf(executor, c, snapshot, run.tools);
    const reply = await sample(messages, { tools, signal, ...settings(executor) });
    run.answer = reply.text;
    run.model = reply.modelApplied ?? "";
  } catch (error) {
    if (error.code !== "empty_completion") run.error = error.code || "other";
    run.answer = error.text ?? "";
  }
  run.ms = Math.round(performance.now() - started);
  if (run.error || !run.answer.trim()) return run;

  stage("Đang trích và chấm");
  const right = oracle(c);
  const extractInput = { quote_ids: Object.keys(c.quotes), question: c.ask, answer: run.answer };
  const judgeInput = {
    contract,
    snapshot,
    expected: { conclusion: right.end, best_ids: right.best, blocking_fields: right.ask },
    question: c.ask,
    answer: run.answer,
    trace: run.tools.map(({ name, args, status }) => ({ tool: name, args, status })),
  };
  const [extracted, judged] = await Promise.allSettled([
    readAnswer(sample, extractor, extractInput, signal),
    readAnswer(sample, judge, judgeInput, signal),
  ]);
  if (extracted.status === "fulfilled") run.extract = extracted.value;
  if (judged.status === "fulfilled") run.judge = judged.value;
  const stopped = [extracted, judged].find((one) => one.status === "rejected" && STOP.has(one.reason?.code));
  if (stopped) run.error = stopped.reason.code;
  return run;
}
