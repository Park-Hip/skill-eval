import * as legacy from "./legacy-score.js";
import { VERSION, isLegacyRun } from "./v4-project.js";

export { MARGIN, appliesTo, isBlank, milestoneMark, pairedGap, shown, verdictBetween } from "./legacy-score.js";

const unavailable = () => new Error("Cách chấm mới chưa sẵn sàng để tính điểm.");

export function scoreTrial(project, trial) {
  if (project.version >= VERSION) throw unavailable();
  return legacy.scoreTrial(project, trial);
}

export function scoreRun(run, trials) {
  if (!isLegacyRun(run)) throw unavailable();
  return legacy.scoreRun(run, trials);
}
