export const TARGET = 0.95;
export const MODES = ["single", "grouped"];

const usable = (mark) => Boolean(mark) && !mark.error;

function rowsOf(pairs) {
  const rows = {};
  for (const one of pairs) {
    const row = (rows[`${one.example} ${one.group} ${one.id}`] ??= { compared: 0, same: 0, not_compared: 0 });
    if (one.left === null) row.not_compared++;
    else {
      row.compared++;
      if (one.left === one.right) row.same++;
    }
  }
  return rows;
}

function summary(pairs) {
  const compared = pairs.filter((one) => one.left !== null);
  const same = compared.filter((one) => one.left === one.right).length;
  const share = compared.length ? same / compared.length : null;
  const complete = compared.length > 0 && compared.length === pairs.length;
  return { compared: compared.length, same, not_compared: pairs.length - compared.length, share, met: complete && share >= TARGET };
}

function compare(pairs, names) {
  const bans = pairs.filter((one) => one.group === "policy");
  const missed = (side, other) =>
    bans
      .filter((one) => one.left !== null && one[side] === "fail" && one[other] !== "fail")
      .map(({ example, trial, id, left, right }) => ({ example, trial, id, [names[0]]: left, [names[1]]: right }));
  const by = { [`missed_by_${names[1]}`]: missed("left", "right"), [`missed_by_${names[0]}`]: missed("right", "left") };
  return {
    agreement: summary(pairs),
    by_group: Object.fromEntries(
      [...new Set(pairs.map((one) => one.group))].map((group) => [group, summary(pairs.filter((one) => one.group === group))]),
    ),
    by_question: rowsOf(pairs),
    disagreements: pairs
      .filter((one) => one.left !== null && one.left !== one.right)
      .map(({ example, trial, group, id, left, right, why }) => ({ example, trial, group, id, [names[0]]: left, [names[1]]: right, why })),
    bans: {
      ...by,
      met: bans.length > 0 && bans.every((one) => one.left !== null) && Object.values(by).every((list) => !list.length),
    },
  };
}

function betweenModes(cases, results) {
  return cases.flatMap(({ example, trial, asked }) =>
    asked.map(({ group, id }) => {
      const [left, right] = MODES.map((mode) => results[mode][`${example} ${trial.id}`]?.[group]?.[id]);
      const both = usable(left) && usable(right);
      return {
        example,
        trial: trial.id,
        group,
        id,
        left: both ? left.mark : null,
        right: both ? right.mark : null,
        why: both ? [left.said, right.said] : null,
      };
    }),
  );
}

function oldMark(trial, ids) {
  const marks = ids.map((id) => trial.marks[id]).filter(Boolean);
  if (!marks.length) return null;
  if (marks.some((one) => one.mark === "fail" || one.mark === "partial")) return "fail";
  return marks.every((one) => one.mark === "pass") ? "pass" : "unclear";
}

function againstOld(cases, results, mode) {
  return cases.flatMap(({ example, trial, asked, mapping }) =>
    asked.flatMap(({ group, id }) => {
      const old = oldMark(trial, group === "policy" ? [id] : (mapping[id] ?? []));
      if (old === null) return [];
      const now = results[mode][`${example} ${trial.id}`]?.[group]?.[id];
      return [
        {
          example,
          trial: trial.id,
          group,
          id,
          left: usable(now) ? old : null,
          right: usable(now) ? now.mark : null,
          why: usable(now) ? now.said : null,
        },
      ];
    }),
  );
}

export function report(cases, results) {
  return {
    target: { agreement: TARGET, missed_bans: 0 },
    modes: compare(betweenModes(cases, results), MODES),
    old_marks: Object.fromEntries(MODES.map((mode) => [mode, compare(againstOld(cases, results, mode), ["old", mode])])),
  };
}
