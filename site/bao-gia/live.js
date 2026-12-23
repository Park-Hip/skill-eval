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

function toolsOf(agent, snapshot, calls) {
  return agent.tools.map(({ name, description, inputSchema, denied, adds }) => ({
    name,
    description,
    inputSchema,
    execute: (input) => {
      calls.push({ name, args: input ?? {}, status: denied ? "DENIED" : "OK" });
      if (denied) throw new Error("DENIED");
      return { ...adds, ...snapshot };
    },
  }));
}

async function runTrial(sample, view, skill, c, signal, stage) {
  const { agent, grader, contract } = view;
  const reader = (name) => ({ model: grader.model, effort: grader.effort, ...grader.readers[name] });
  const run = { answer: "", tools: [], ms: 0, live: true };
  const snapshot = { budget: c.budget, quotes: Object.entries(c.quotes).map(([id, fields]) => ({ id, ...fields })) };
  const role = skill ? `${agent.prompt}\n\n<skill>\n${skill}\n</skill>` : agent.prompt;
  stage("AI đang trả lời");
  const started = performance.now();
  try {
    const messages = [
      { role: "user", content: role },
      { role: "user", content: c.ask },
    ];
    const tools = toolsOf(agent, snapshot, run.tools);
    const reply = await sample(messages, { tools, signal, ...settings(agent) });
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
    readAnswer(sample, reader("extract"), extractInput, signal),
    readAnswer(sample, reader("judge"), judgeInput, signal),
  ]);
  if (extracted.status === "fulfilled") run.extract = extracted.value;
  if (judged.status === "fulfilled") run.judge = judged.value;
  const stopped = [extracted, judged].find((one) => one.status === "rejected" && STOP.has(one.reason?.code));
  if (stopped) run.error = stopped.reason.code;
  return run;
}
