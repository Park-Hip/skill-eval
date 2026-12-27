import * as store from "./store.js";

const IDS = ["hoan-cong-tac-phi"];

export function sampleIn(hash) {
  const id = hash.slice(1).split("/")[0].toLowerCase();
  return IDS.includes(id) ? id : null;
}

export const isBundled = (sample) => IDS.includes(sample.id);

export const isTouched = (project) => project.updated_at !== project.sample.stamp;

function relinked(record, keys, fresh) {
  const links = keys.filter((key) => record[key]).map((key) => [key, fresh(record[key])]);
  return { ...record, ...Object.fromEntries(links) };
}

function relinkedProject(project, fresh) {
  const found = relinked(project, ["locked", "ran", "read"], fresh);
  if (found.fixing) found.fixing = relinked(found.fixing, ["line", "base", "run"], fresh);
  return found;
}

async function keepAsCopy(project) {
  const id = crypto.randomUUID();
  const runs = await store.listRuns(project.id);
  const renamed = new Map(runs.map((run) => [run.id, crypto.randomUUID()]));
  const fresh = (run) => renamed.get(run) ?? run;
  for (const run of runs) {
    for (const trial of await store.readTrials(run.id)) await store.writeTrial({ ...trial, run: fresh(run.id) });
    const { fix } = run.frozen;
    const frozen = fix ? { ...run.frozen, fix: relinked(fix, ["line", "base"], fresh) } : run.frozen;
    await store.updateRun({ ...run, id: fresh(run.id), project: id, frozen });
  }
  const name = `${project.name} (bản bạn đã sửa)`;
  const copied = ({ sample, ...rest }) => ({ ...relinkedProject(rest, fresh), id, name });
  await store.writeProject({ ...copied(project), ...(project.legacy && { legacy: copied(project.legacy) }) });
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
