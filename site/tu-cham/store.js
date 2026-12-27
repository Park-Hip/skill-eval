import { editingProject, storedProject, upgraded, withLevel } from "./project.js";

const NAME = "skill-eval-tu-cham";
const KEYS = { projects: ["id"], runs: ["id"], trials: ["run", "id"] };
const INDEXED = { runs: "project" };
const WAIT = 4000;

const memory = Object.fromEntries(Object.keys(KEYS).map((name) => [name, new Map()]));
let db;

const keyOf = (name, value) => JSON.stringify(KEYS[name].map((part) => value[part]));

const opening = new Promise((resolve) => {
  const give = (found) => {
    if (db !== undefined) return found?.close();
    db = found;
    resolve(found);
  };
  setTimeout(() => give(null), WAIT);
  try {
    const request = indexedDB.open(NAME, 1);
    request.onupgradeneeded = () => {
      for (const [name, key] of Object.entries(KEYS)) {
        const store = request.result.createObjectStore(name, { keyPath: key.length > 1 ? key : key[0] });
        if (INDEXED[name]) store.createIndex(INDEXED[name], INDEXED[name]);
      }
    };
    request.onsuccess = () => give(request.result);
    request.onerror = () => give(null);
  } catch {
    give(null);
  }
});

const others = typeof BroadcastChannel === "function" ? new BroadcastChannel(NAME) : null;
const announce = (id) => db && others?.postMessage(id);

export const onOtherTab = (listen) => others?.addEventListener("message", ({ data }) => listen(data));

const opened = (work) => (db === undefined ? opening.then(work) : work());

function transact(names, mode, work) {
  return new Promise((resolve, reject) => {
    const transaction = db.transaction(names, mode);
    const request = work((name) => transaction.objectStore(name));
    transaction.oncomplete = () => resolve(request?.result);
    transaction.onabort = () => reject(transaction.error);
    if (mode === "readwrite") transaction.commit?.();
  });
}

const put = (name, value) =>
  opened(async () => {
    if (db) await transact(name, "readwrite", (store) => void store(name).put(value));
    else memory[name].set(keyOf(name, value), structuredClone(value));
  });

const putWithin = (name, value, run) =>
  opened(async () => {
    if (!db) {
      const known = memory.runs.has(JSON.stringify([run]));
      if (known) memory[name].set(keyOf(name, value), structuredClone(value));
      return known;
    }
    return new Promise((resolve, reject) => {
      const transaction = db.transaction(["runs", "trials"], "readwrite");
      const found = transaction.objectStore("runs").getKey(run);
      found.onsuccess = () => {
        if (found.result !== undefined) transaction.objectStore(name).put(value);
        transaction.commit?.();
      };
      transaction.oncomplete = () => resolve(found.result !== undefined);
      transaction.onabort = () => reject(transaction.error);
    });
  });

const get = (name, id) =>
  opened(async () => {
    if (db) return transact(name, "readonly", (store) => store(name).get(id));
    return structuredClone(memory[name].get(JSON.stringify([id])));
  });

const list = (name, { index, range, matches = () => true } = {}) =>
  opened(async () => {
    if (!db) return structuredClone([...memory[name].values()].filter(matches));
    return transact(name, "readonly", (store) => (index ? store(name).index(index) : store(name)).getAll(range?.()));
  });

export const kept = () => opened(async () => Boolean(db));

export async function listProjects() {
  const found = (await list("projects")).map(upgraded);
  return found.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
}

export async function readProject(id) {
  const found = await get("projects", id);
  return found && upgraded(found);
}

export const readEditableProject = async (id) => {
  const project = await readProject(id);
  return project && editingProject(project);
};
export const listEditableProjects = async () => (await listProjects()).map(editingProject);
export const writeProject = (project) => put("projects", upgraded(storedProject(project))).then(() => announce(project.id));

export async function deleteProject(id) {
  const runs = await listRuns(id);
  if (db) {
    await transact(["projects", "runs", "trials"], "readwrite", (store) => {
      store("projects").delete(id);
      for (const run of runs) {
        store("runs").delete(run.id);
        store("trials").delete(IDBKeyRange.bound([run.id], [run.id, []]));
      }
    });
    announce(id);
    return;
  }
  memory.projects.delete(JSON.stringify([id]));
  for (const run of runs) {
    memory.runs.delete(JSON.stringify([run.id]));
    for (const [key, trial] of memory.trials) if (trial.run === run.id) memory.trials.delete(key);
  }
}

export async function createRun(fields) {
  const run = { id: crypto.randomUUID(), started_at: new Date().toISOString(), finished_at: null, ...fields };
  await put("runs", run);
  return run;
}

const readable = (run) =>
  run?.frozen ? { ...run, frozen: { ...run.frozen, situations: run.frozen.situations.map(withLevel) } } : run;

export const readRun = async (id) => readable(await get("runs", id));
export const readStoredRun = (id) => get("runs", id);
export const updateRun = (run) => put("runs", run);
export const keepRun = (run) => putWithin("runs", run, run.id);

export async function listRuns(project) {
  const found = await list("runs", { index: "project", range: () => IDBKeyRange.only(project), matches: (run) => run.project === project });
  return found.map(readable).sort((a, b) => a.started_at.localeCompare(b.started_at));
}

export const readTrials = (run) =>
  list("trials", { range: () => IDBKeyRange.bound([run], [run, []]), matches: (trial) => trial.run === run });
export const writeTrial = (trial) => put("trials", trial);
export const keepTrial = (trial) => putWithin("trials", trial, trial.run);
