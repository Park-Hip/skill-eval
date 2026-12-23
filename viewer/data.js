"use strict";
const BASE = "no-skill";
const WAY_NAMES = {
  NO_SKILL: "Không skill",
  SKILL_A: "Skill A",
  SKILL_B: "Skill B",
  SKILL_C: "Skill C",
};
const ANSWERED = ["COMPLETED", "NO_OUTPUT"];
const slug = (name) => name.toLowerCase().replaceAll("_", "-");

function caseOf(record) {
  const quotes = record.snapshot.quotes.map(({ id, ...fields }) => [id, fields]);
  return {
    id: slug(record.case_id),
    name: record.title,
    ask: record.prompt,
    budget: record.snapshot.budget,
    quotes: Object.fromEntries(quotes),
  };
}

function runOf(trial, note) {
  const attempt = trial.attempts.at(-1);
  const last = (calls) => {
    const call = calls?.at(-1);
    return call?.status === "COMPLETED" ? call.output : undefined;
  };
  return {
    trial,
    note,
    answer: trial.answer ?? "",
    error: ANSWERED.includes(trial.execution_status) ? undefined : (trial.execution_status ?? "NOT_RUN"),
    unreliable: attempt ? !attempt.trace.reliable : false,
    tools: trial.tool_events.map((event) => ({ name: event.tool, id: event.args.quote_id, args: event.args, status: event.status })),
    ms: trial.duration_ms ?? 0,
    extract: last(attempt?.extract_calls),
    judge: last(attempt?.judge_calls),
  };
}

function runsOfBatch(record, notes) {
  const runs = {};
  for (const trial of record?.trials ?? []) {
    const way = (runs[slug(trial.config)] ??= {});
    (way[slug(trial.case_id)] ??= [])[trial.repeat - 1] = runOf(trial, notes[trial.trial_id]);
  }
  return runs;
}

const waysOf = (record) =>
  [...new Set((record?.trials ?? []).map((trial) => trial.config))]
    .sort()
    .map((config) => [slug(config), WAY_NAMES[config]]);

async function loadData() {
  const read = async (name) => {
    const response = await fetch(`data/${name}.json`);
    if (!response.ok) throw new Error(`data/${name}.json: ${response.status}`);
    return response.json();
  };
  const names = ["engine", "run", "probe", "gold", "reviews"];
  const [engine, run, probe, gold, reviews] = await Promise.all(names.map(read));
  const notes = reviews.trials ?? {};
  const skills = [...run.skills, ...(probe?.skills ?? [])];
  return {
    engine,
    gold,
    reviews,
    meta: run.metadata,
    probe: probe?.metadata,
    skills: Object.fromEntries(skills.map((skill) => [slug(skill.config), { ...skill, name: WAY_NAMES[skill.config] }])),
    published: {
      ways: waysOf(run),
      extra: waysOf(probe),
      cases: run.cases.map(caseOf),
      runs: { ...runsOfBatch(run, notes), ...runsOfBatch(probe, {}) },
    },
  };
}
