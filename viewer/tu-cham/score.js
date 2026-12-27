import * as legacy from "./legacy-score.js";
import { VERSION, isLegacyRun } from "./v4-project.js";
import * as current from "./v4-score.js";

export { MARGIN, appliesTo, isBlank, milestoneMark, pairedGap, shown, verdictBetween } from "./legacy-score.js";
export { WEIGHTS } from "./v4-score.js";

export function scoreTrial(project, trial) {
  return project.version >= VERSION ? current.scoreTrial(project, trial) : legacy.scoreTrial(project, trial);
}

export function scoreRun(run, trials, options) {
  return isLegacyRun(run) ? legacy.scoreRun(run, trials) : current.scoreRun(run, trials, options);
}
