// Matchup hints: what the player has found out about the type chart, and how
// that reads on the encounter screen. The chart itself comes from the engine
// (bridge.state() sends the current problem's column of types.CHART); this
// module only decides which cells the player has seen.
//
// In the campaign the notebook in the save is the source. In a quick battle
// the hints build up over this visit to the page, as the player sees them.

const session = new Map();
let known = session;

/** Start an encounter's hints. ``cells`` is the campaign notebook
 * ({"discipline|type": effectiveness}); leave it out for a quick battle. */
export function beginHints(cells) {
  known = cells ? new Map(Object.entries(cells)) : session;
}

/** Add what a turn showed. Returns the cells that were new, as [key, value]. */
export function learn(cells) {
  const fresh = [];
  for (const [key, value] of Object.entries(cells || {})) {
    if (known.get(key) !== value) fresh.push([key, value]);
    known.set(key, value);
  }
  return fresh;
}

export function knows(key) {
  return known.has(key);
}

const RATING = { 2: "strong", 1: "normal", 0.5: "weak" };

/** "strong", "weak" or "normal" once seen, "unknown" before. */
export function rate(chart, type, disc, seen = knows) {
  if (!chart || !(disc in chart) || !seen(`${disc}|${type}`)) return "unknown";
  return RATING[chart[disc]] || "normal";
}

export const HINT_WORDS = {
  strong: "Strong here", weak: "Weak here", normal: "Normal", unknown: "?",
};

export const HINT_LONG = {
  strong: "strong against this problem", weak: "weak against this problem",
  normal: "normal against this problem", unknown: "not tried against this problem yet",
};

/** Hints for one encounter state: a rating per discipline, and the
 * disciplines the problem is known to hit harder (the weak cells). */
export function hintsFor(s, seen = knows) {
  const p = s.problem;
  const type = p.type.id;
  return {
    rate: (disc) => rate(p.chart, type, disc, seen),
    hitsHarder: Object.keys(p.chart || {}).filter((d) => rate(p.chart, type, d, seen) === "weak"),
  };
}

/** Discipline and problem-type labels found in a state, for the toast. */
export function labels(s) {
  const out = { [s.problem.type.id]: s.problem.type.label };
  for (const c of s.squad) out[c.discipline.id] = c.discipline.label;
  for (const m of s.moves) out[m.discipline.id] = m.discipline.label;
  return out;
}

/** "Finance is strong against Budget freeze". */
export function describe([key, value], names = {}) {
  const [disc, type] = key.split("|");
  const word = { 2: "strong", 1: "normal", 0.5: "weak" }[value] || "normal";
  return `${names[disc] || disc} is ${word} against ${names[type] || type}`;
}
