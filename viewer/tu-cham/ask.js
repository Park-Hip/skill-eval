export const ASKING_MODEL = "claude-sonnet-5-6";

const AT_ONCE = 2;
const KNOWN = new Set([
  ...STOP,
  "images_unavailable",
  "refused",
  "empty_completion",
  "invalid_json",
  "invalid_request",
  "prompt_too_large",
  "transform_error",
  "queue_overflow",
  "upstream_error",
]);

let connection;
let halt = null;
let running = 0;
const waiting = [];

export const halts = (code) => code !== "cancelled" && STOP.has(code);
export const halted = () => halt;
export function resume() {
  halt = null;
}

function connect() {
  connection ??= (async () => (await window.claude?.use?.("sample")) ?? null)().catch(() => null);
  return connection;
}

export async function availability() {
  const sample = await connect();
  if (!sample) return null;
  const limits = await sample.limits?.().catch(() => null);
  return { tools: Boolean(limits?.tools) };
}

const failure = (code, rest = {}) => ({ code, message: "", ...rest });

function normalise(error) {
  const code = KNOWN.has(error?.code) ? error.code : "upstream_error";
  const rest = {};
  for (const name of ["message", "text", "field"]) if (error?.[name] !== undefined) rest[name] = error[name];
  return failure(code, rest);
}

function stop(code) {
  halt = code;
  for (const job of waiting.splice(0)) {
    job.signal?.removeEventListener("abort", job.leave);
    job.reject(failure(code));
  }
}

async function send({ task, signal, again }) {
  for (let attempt = 1; ; attempt++) {
    const control = new AbortController();
    const abort = () => control.abort();
    signal?.addEventListener("abort", abort, { once: true });
    try {
      return await task(control.signal);
    } catch (error) {
      const failed = normalise(error);
      if (halts(failed.code)) stop(failed.code);
      else if (signal?.aborted) throw failure("cancelled");
      if (attempt > 1 || !again.includes(failed.code)) throw failed;
      if (halt) throw failure(halt);
    } finally {
      signal?.removeEventListener("abort", abort);
    }
  }
}

function pump() {
  while (running < AT_ONCE && waiting.length) {
    const job = waiting.shift();
    job.signal?.removeEventListener("abort", job.leave);
    running++;
    send(job)
      .then(job.resolve, job.reject)
      .finally(() => {
        running--;
        pump();
      });
  }
}

async function queued(signal, again, call) {
  const sample = await connect();
  if (!sample) throw failure("capability_disabled");
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(failure("cancelled"));
    if (halt) return reject(failure(halt));
    const job = { task: (own) => call(sample, own), signal, again, resolve, reject };
    job.leave = () => {
      waiting.splice(waiting.indexOf(job), 1);
      reject(failure("cancelled"));
    };
    signal?.addEventListener("abort", job.leave, { once: true });
    waiting.push(job);
    pump();
  });
}

const settings = (model, effort, signal) => ({
  signal,
  model,
  modelTier: TIER[model] ?? "default",
  effort,
  cache: false,
});

export function askText(input, { model = ASKING_MODEL, effort = "medium", tools, signal } = {}) {
  return queued(signal, ["upstream_error"], async (sample, own) => {
    const given = typeof tools === "function" ? tools() : tools;
    const options = { ...settings(model, effort, own), ...(given?.length ? { tools: given } : {}) };
    const reply = await sample(input, options);
    return { text: reply.text, truncated: Boolean(reply.truncated), modelApplied: reply.modelApplied ?? null };
  });
}

function shaped(input, schema) {
  const shape = `Chỉ trả về một JSON đúng schema sau, không thêm chữ nào khác:\n${JSON.stringify(schema)}`;
  if (typeof input === "string") return `${input}\n\n${shape}`;
  const last = input.at(-1);
  return [...input.slice(0, -1), { ...last, content: `${last.content}\n\n${shape}` }];
}

export function askJson(
  input,
  schema,
  { model = ASKING_MODEL, effort = "high", signal, retryInvalid = false, accept = schema } = {},
) {
  const again = retryInvalid ? ["upstream_error", "invalid_json"] : ["upstream_error"];
  return queued(signal, again, async (sample, own) => {
    const value = await sample.json(shaped(input, schema), settings(model, effort, own));
    const field = misfit(value, accept);
    if (field !== null) throw failure("invalid_json", { message: `Trường ${field} không đúng.`, field });
    return value;
  });
}
