import { empty } from "./frame.js";

export default {
  started: () => false,
  missing: () => [],
  draw: () => empty("Chưa có lần chạy nào."),
};
