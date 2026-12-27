"""A fake Claude for the pages that call `claude.use("sample")`.

    install(page, rule("Đúng giọng", value={...}), rule("Điều cấm", error="refused"))
    page.goto(...)
    page.evaluate("fake.on(one)", rule("Y", text="Chào"))
    calls(page)

Call `install` before the page is loaded. A call takes the first rule that still has uses left and
whose `match` (one string or a list, all of them) is in the prompt. A call with no rule fails with
`invalid_request` and the message `fake: no rule`.

A rule answers with `text`, with `value` (a JSON value) or with an `error` code, which may carry
`text` as the partial answer. `tool_calls` is a list of (name, input) run through `execute` before
the answer. A tool result over 32000 bytes of JSON fails the call and logs a console error. `wait`
is in milliseconds, `times` limits the uses, `model` is what `modelApplied` says.

`calls(page)` lists every call: kind ("text" or "json"), input, prompt (all turns joined), options
(tools as names), offered (name, description and input schema of each tool), remembered, and tools
(name, input, result or error). `fake.kits` keeps, for each call with tools, the `execute` functions
by name, so a test can call a tool itself. `fake.peak` is the highest number of calls at once.
`fake.clear()` forgets the rules, the calls and the remembered answers. An answer is remembered and
given again, as the platform does, unless `cache: false` was passed.
"""

import json

SCRIPT = """
(() => {
  const given = %s;
  const memory = new Map();
  const fake = (window.fake = {
    ...given,
    calls: [],
    kits: [],
    running: 0,
    peak: 0,
    on(...rules) {
      this.rules.push(...rules);
    },
    clear() {
      this.rules.length = 0;
      this.calls.length = 0;
      this.kits.length = 0;
      this.peak = 0;
      memory.clear();
    },
  });
  const pause = (ms, signal) =>
    new Promise((resolve, reject) => {
      if (signal?.aborted) return reject({ code: "cancelled", message: "cancelled" });
      const timer = ms ? setTimeout(resolve, ms) : (queueMicrotask(resolve), 0);
      signal?.addEventListener("abort", () => {
        clearTimeout(timer);
        reject({ code: "cancelled", message: "cancelled" });
      });
    });
  const RESULT_BYTES = 32000;
  const bounded = (tool) => {
    const check = (result) => {
      const encoded = typeof result === "string" ? result : JSON.stringify(result);
      const size = new TextEncoder().encode(encoded).length;
      if (size <= RESULT_BYTES) return result;
      const said = `fake: tool ${tool.name} returned ${size} bytes, over ${RESULT_BYTES}`;
      console.error(said);
      throw new Error(said);
    };
    const execute = (given) => {
      const result = tool.execute(given);
      return result?.then ? result.then(check) : check(result);
    };
    return { ...tool, execute };
  };
  const answer = async (kind, input, options) => {
    const prompt = typeof input === "string" ? input : input.map((turn) => turn.content).join("\\n\\n");
    const { signal, tools: given, ...rest } = options;
    const tools = given?.map(bounded);
    const call = {
      kind,
      input,
      prompt,
      options: { ...rest, ...(tools ? { tools: tools.map((tool) => tool.name) } : {}) },
      offered: (tools ?? []).map(({ execute, ...described }) => described),
      remembered: false,
      tools: [],
    };
    fake.calls.push(call);
    if (tools) fake.kits.push(Object.fromEntries(tools.map((tool) => [tool.name, tool.execute])));
    fake.peak = Math.max(fake.peak, ++fake.running);
    try {
      if (tools && options.cache !== false) throw { code: "invalid_request", message: "cache with tools" };
      if (tools && !fake.tools) throw { code: "tools_unavailable", message: "tools_unavailable" };
      const key = JSON.stringify([kind, input, options.model, options.modelTier, options.effort]);
      if (options.cache !== false && memory.has(key)) {
        call.remembered = true;
        return memory.get(key);
      }
      const rule = fake.rules.find(
        (one) => one.times !== 0 && [one.match].flat().every((part) => prompt.includes(part)),
      );
      if (!rule) throw { code: "invalid_request", message: "fake: no rule" };
      if (rule.times) rule.times--;
      await pause(rule.wait ?? fake.wait, signal);
      for (const [name, given] of rule.tool_calls ?? []) {
        const used = { name, input: given };
        call.tools.push(used);
        try {
          const tool = tools?.find((one) => one.name === name);
          if (!tool) throw new Error("no such tool");
          used.result = await tool.execute(given);
        } catch (error) {
          used.error = String(error.message ?? error);
        }
      }
      if (rule.error) {
        const partial = "text" in rule ? { text: rule.text } : {};
        throw { code: rule.error, message: rule.error, ...partial };
      }
      const text = "value" in rule ? JSON.stringify(rule.value) : (rule.text ?? "");
      let reply;
      if (kind === "json") {
        try {
          reply = JSON.parse(text);
        } catch {
          throw { code: "invalid_json", message: "invalid_json", text };
        }
      } else {
        reply = {
          text,
          truncated: Boolean(rule.truncated),
          modelTierApplied: options.modelTier ?? "default",
          modelApplied: rule.model ?? options.model,
        };
      }
      if (options.cache !== false) memory.set(key, reply);
      return reply;
    } finally {
      fake.running--;
    }
  };
  const sample = (input, options = {}) => answer("text", input, options);
  sample.json = (input, options = {}) => answer("json", input, options);
  sample.limits = async () => ({ maxInputBytes: 262144, ...(fake.tools ? { tools: {} } : {}) });
  window.claude = { use: async (name) => (name === "sample" && fake.available ? sample : null) };
})();
"""


def rule(match="", **answer):
    return {"match": match, **answer}


def install(page, *rules, available=True, tools=True, wait=0):
    given = {"rules": list(rules), "available": available, "tools": tools, "wait": wait}
    page.add_init_script(SCRIPT % json.dumps(given, ensure_ascii=False))


def calls(page):
    return page.evaluate("fake.calls")
