"use strict";
const MARK = { PASS: "p", FAIL: "f", BROKEN: "h", "HARD FAIL": "h", UNKNOWN: "u", NOT_SHOWN: "n", "N/A": "-" };
const ANSWERED = ["COMPLETED", "NO_OUTPUT"];
const PARTS = ["pack", "run", "probe", "try", "gold", "reviews"];
const PUBLISHED = "cong-bo";
const TRIED = "chay-thu";
const YOURS = "cua-toi";
const OWN = {};
const slug = (name) => name.toLowerCase().replaceAll("_", "-");

async function readJson(name) {
  const response = await fetch(`data/${name}.json`);
  if (!response.ok) throw new Error(`data/${name}.json: ${response.status}`);
  return response.json();
}

function caseOf(record) {
  const { title, prompt, details, used_for: use, case_id: id, ...rest } = record;
  return { ...rest, id: slug(id), name: title, ask: prompt, counts: details.counts, improving: use === "improvement" };
}

function runOf(trial, note) {
  const attempt = trial.attempts.at(-1);
  return {
    trial,
    note,
    answer: trial.answer ?? "",
    error: ANSWERED.includes(trial.execution_status) ? undefined : (trial.execution_status ?? "NOT_RUN"),
    unreliable: attempt ? !attempt.trace.reliable : false,
    tools: trial.tool_events.map((event) => ({ name: event.tool, args: event.args, status: event.status })),
    ms: trial.duration_ms ?? 0,
  };
}

function wayOf(way, apart) {
  return { id: slug(way.id), name: way.name, base: !way.skill, cut: Boolean(way.left_out), apart };
}

function setOf(pack, own, record, probe, notes) {
  if (!record) return null;
  const runs = {};
  const add = (trials) => {
    for (const trial of trials) {
      const cases = (runs[slug(trial.config)] ??= {});
      const run = runOf(trial, notes[trial.trial_id]);
      (cases[slug(trial.case_id)] ??= [])[trial.repeat - 1] = own ? own.runOf(run) : run;
    }
  };
  add(record.trials);
  const inside = new Set(Object.keys(runs));
  add(probe?.trials ?? []);
  const ways = pack.ways.filter((way) => runs[slug(way.id)]).map((way) => wayOf(way, !inside.has(slug(way.id))));
  return { ways, cases: record.cases.map(own?.caseOf ?? caseOf), runs, meta: record.metadata };
}

async function loadPack(id) {
  const parts = await Promise.all(PARTS.map((name) => readJson(`${id}/${name}`)));
  const [view, run, probe, tried, gold, reviews] = parts;
  const own = OWN[id];
  const ran = [...(run?.skills ?? []), ...(probe?.skills ?? [])];
  const skillOf = (way) => ({ ...way, ...ran.find((skill) => skill.config === way.id) });
  return {
    id,
    view,
    gold,
    reviews,
    own,
    cases: view.cases.map(own?.caseOf ?? caseOf),
    skills: view.ways.filter((way) => way.skill).map(skillOf),
    sets: {
      [PUBLISHED]: setOf(view, own, run, probe, reviews.trials ?? {}),
      [TRIED]: setOf(view, own, tried, null, {}),
    },
  };
}
