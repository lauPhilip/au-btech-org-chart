// Pure helpers for the title screen (web/title.js): what the saved quarter
// says, whether starting over needs a confirmation, and the words on the
// buttons and badges. No DOM here, so node tests can check them.

/** Read a stored save (the JSON text) into what the title screen shows, or null. */
export function savedQuarter(text, { weeks = 13, heads = 3 } = {}) {
  if (!text) return null;
  let camp;
  try { camp = JSON.parse(text)?.campaign; } catch { return null; }
  if (!camp || typeof camp.week !== "number") return null;
  const won = Array.isArray(camp.heads_beaten) ? camp.heads_beaten.length : 0;
  return {
    over: Boolean(camp.result),
    week: Math.min(camp.week + 1, weeks),
    weeks,
    heads: Math.min(won, heads),
    headsTotal: heads,
    seed: typeof camp.seed === "number" ? camp.seed : null,
  };
}

const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

/** The words on the Continue button: a title and a progress line. */
export function continueLabel(q) {
  if (!q) return null;
  if (q.over) return { title: "See how your quarter ended", detail: "The board has decided" };
  return {
    title: "Continue your quarter",
    detail: `Week ${q.week} of ${q.weeks}, ${q.heads ? `${plural(q.heads, "head", "heads")} won over` : "no heads won over yet"}`,
  };
}

/** Starting a new quarter over a save that is still running asks first. */
export function needsConfirm(q) {
  return Boolean(q && !q.over);
}

/** What the confirmation says will be lost. */
export function confirmText(q) {
  if (!needsConfirm(q)) return "";
  return `Your current quarter is in week ${q.week} of ${q.weeks}, with `
    + `${q.heads ? plural(q.heads, "department head", "department heads") : "no department heads"} won over. `
    + "Starting a new quarter replaces it, and it cannot be brought back.";
}

/** "Strong against Audit and Shadow AI" from a starter's catalog entry. */
export function strongText(starter) {
  const names = (starter?.strong || []).map((t) => t.label);
  if (!names.length) return "";
  const list = names.length === 1 ? names[0]
    : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  return `Strong against ${list}`;
}

/** A class code is a whole number; anything else falls back to 1. */
export function classCode(value) {
  const n = parseInt(String(value ?? "").trim(), 10);
  return Number.isFinite(n) && n >= 0 ? n : 1;
}

/** The next starter for arrow keys in the radio group, wrapping around. */
export function nextIndex(i, key, count) {
  if (!count) return 0;
  if (key === "ArrowRight" || key === "ArrowDown") return (i + 1) % count;
  if (key === "ArrowLeft" || key === "ArrowUp") return (i - 1 + count) % count;
  if (key === "Home") return 0;
  if (key === "End") return count - 1;
  return i;
}
