import { DATA_LIMIT } from "./situations-prompt.js";

const size = (value) => [...String(value ?? "")].length;
const count = (value) => value.toLocaleString("vi-VN");

export const flat = (value) => plain(value).toLowerCase();
export const filled = (value) => typeof value === "string" && value.trim() !== "";
export const tooLong = (data) =>
  size(data) > DATA_LIMIT
    ? `Dữ liệu dài ${count(size(data))} ký tự, tối đa ${count(DATA_LIMIT)}. Hãy rút gọn, trang không tự cắt.`
    : "";
