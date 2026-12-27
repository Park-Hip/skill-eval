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

const OWN_COPY =
  window.parent === window
    ? "Muốn dùng AI, hãy mở trang trên claude.ai, đăng nhập, bấm <b>Duplicate</b> ở góc trên bên phải rồi làm trong bản vừa tạo."
    : "AI chỉ chạy trong bản của riêng bạn. Đăng nhập Claude, bấm <b>Duplicate</b> ở góc trên bên phải rồi làm trong bản vừa tạo. Chữ gõ ở trang này không tự sang bản đó.";

const kindOf = (value) => (value === null ? "null" : Array.isArray(value) ? "array" : typeof value);
const isA = (value, type) => (type === "integer" ? Number.isInteger(value) : kindOf(value) === type);

function misfit(value, schema, at = "") {
  const here = at || "$";
  if (schema.enum && !schema.enum.includes(value)) return here;
  if (schema.type && ![schema.type].flat().some((type) => isA(value, type))) return here;
  if (schema.items && Array.isArray(value)) {
    for (const [index, item] of value.entries()) {
      const found = misfit(item, schema.items, `${at}[${index}]`);
      if (found) return found;
    }
  }
  if (schema.properties && kindOf(value) === "object") {
    const inside = (name) => (at ? `${at}.${name}` : name);
    const required = schema.required ?? [];
    const missing = required.find((name) => !Object.hasOwn(value, name));
    if (missing !== undefined) return inside(missing);
    for (const [name, part] of Object.entries(schema.properties)) {
      const found = Object.hasOwn(value, name) ? misfit(value[name], part, inside(name)) : null;
      if (found) return found;
    }
  }
  return null;
}

const fits = (value, schema) => misfit(value, schema) === null;
