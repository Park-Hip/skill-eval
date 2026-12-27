import * as store from "./store.js";

const IDS = ["bao-gia", "phong-van"];

export function sampleIn(hash) {
  const id = hash.slice(1).split("/")[0].toLowerCase();
  return IDS.includes(id) ? id : null;
}

// Bản đi kèm trang giữ nguyên updated_at. Người dùng sửa hoặc chạy lại thì mốc này đổi.
export const isTouched = (project) => project.updated_at !== project.sample.stamp;

async function keepAsCopy(project) {
  const id = crypto.randomUUID();
  const { sample, ...rest } = project;
  const runs = await store.listRuns(project.id);
  const renamed = new Map(runs.map((run) => [run.id, crypto.randomUUID()]));
  const fresh = (run) => renamed.get(run) ?? run;
  for (const run of runs) {
    for (const trial of await store.readTrials(run.id)) await store.writeTrial({ ...trial, run: fresh(run.id) });
    const { fix } = run.frozen;
    const frozen = fix ? { ...run.frozen, fix: { ...fix, line: fresh(fix.line) } } : run.frozen;
    await store.updateRun({ ...run, id: fresh(run.id), project: id, frozen });
  }
  const links = { locked: fresh(project.locked), ran: fresh(project.ran), read: fresh(project.read) };
  await store.writeProject({ ...rest, ...links, id, name: `${project.name} (bản bạn đã sửa)` });
}

export async function placeSample(id) {
  const response = await fetch(`data/vi-du/${id}.json`);
  if (!response.ok) throw new Error(`data/vi-du/${id}.json: ${response.status}`);
  const { project, run, trials } = await response.json();
  project.sample.stamp = project.updated_at;
  const mine = await store.readProject(project.id);
  if (mine && mine.sample.stamp === project.sample.stamp) return { project: mine, fresh: false };
  if (mine) {
    if (isTouched(mine)) await keepAsCopy(mine);
    await store.deleteProject(mine.id);
  }
  if (run) {
    await Promise.all(trials.map(store.writeTrial));
    await store.updateRun(run);
  }
  await store.writeProject(project);
  return { project, fresh: true };
}
