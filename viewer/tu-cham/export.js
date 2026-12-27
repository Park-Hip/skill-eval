import * as store from "./store.js";

function asRun(current, run) {
  if (current.locked === run.id) return current;
  const { fix, ...rubric } = run.frozen;
  const { id, name, sample, updated_at } = current;
  return { ...rubric, id, name, updated_at, lapsed: {}, ...(sample && { sample }) };
}

function portable({ fixing, sample, ...project }) {
  if (!sample) return project;
  const { stamp, ...kept } = sample;
  return { ...project, sample: kept };
}

export const resultName = (run) => `ket-qua-${run.project}.json`;

export async function resultText(id) {
  const run = await store.readStoredRun(id);
  const current = await store.readProject(run.project);
  const done = run.finished_at ? run.id : null;
  const project = { ...portable(asRun(current, run)), locked: run.id, ran: done, read: done };
  return JSON.stringify({ project, run, trials: await store.readTrials(run.id) }, null, 1);
}

export function saveByLink(name, text) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
}
