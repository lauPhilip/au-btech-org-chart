// Plain words for the screens: short toasts from long engine lines, and the
// product's numbers said as sentences. Pure, so node tests cover them
// (web/test/*.test.mjs). The full lines stay in the news and the log.

export const TOAST_MAX = 90;

/** Sentences in ``text``, split after . ! ? (and a closing quote) before a capital. */
export function sentences(text) {
  return String(text ?? "").replace(/\s+/g, " ").trim()
    .split(/(?<=[.!?]["”’]?)\s+(?=["“‘(]?[A-Z0-9])/).filter(Boolean);
}

/** Cut ``text`` at a word boundary so it fits ``max`` characters, with an ellipsis. */
export function clip(text, max = TOAST_MAX) {
  if (text.length <= max) return text;
  const cut = text.slice(0, max - 1);
  const at = cut.lastIndexOf(" ");
  return `${(at > max * 0.5 ? cut.slice(0, at) : cut).replace(/[\s,;:.–—-]+$/, "")}…`;
}

/**
 * One short sentence for a toast: no bracketed numbers, the first sentence
 * (two if the first is very short), at most ``max`` characters.
 * Returns { text, cut }: ``cut`` says something was left out.
 */
export function toastText(text, max = TOAST_MAX) {
  const full = String(text ?? "").replace(/\s+/g, " ").trim();
  const plain = full.replace(/\s*\([^()]*\)/g, "").replace(/\s+([.,;:!?])/g, "$1");
  const parts = sentences(plain);
  let out = parts[0] ?? "";
  if (out.length < 28 && parts[1] && `${out} ${parts[1]}`.length <= max) out = `${out} ${parts[1]}`;
  out = clip(out, max);
  return { text: out, cut: out !== full };
}

// -- the product as sentences ------------------------------------------------------

// How a quality moving up or down reads. Cost is how cheap it is: up is cheaper.
const SAY = {
  appeal: ["more appealing", "less appealing"],
  quality: ["better made", "less well made"],
  cost: ["cheaper", "dearer"],
  safety: ["safer", "less safe"],
  compliance: ["closer to the rules", "further from the rules"],
};
const size = (v) => (Math.abs(v) >= 12 ? "much " : Math.abs(v) <= 5 ? "a little " : "");
const join = (list) => (list.length < 2 ? list.join("") : `${list.slice(0, -1).join(", ")} and ${list.at(-1)}`);
const upper = (t) => (t ? t[0].toUpperCase() + t.slice(1) : t);

/** "Safer and better made, but a little dearer": a feature's trade-off in words. */
export function tradeoff(qualities) {
  const all = Object.entries(qualities || {}).filter(([q, v]) => SAY[q] && v)
    .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  // A nudge of 3 or less is left to the details when something bigger moves.
  const moves = all.filter(([, v]) => Math.abs(v) > 3).length ? all.filter(([, v]) => Math.abs(v) > 3) : all;
  const ups = moves.filter(([, v]) => v > 0).slice(0, 2).map(([q, v]) => size(v) + SAY[q][0]);
  const downs = moves.filter(([, v]) => v < 0).slice(0, 2).map(([q, v]) => size(v) + SAY[q][1]);
  if (!ups.length && !downs.length) return "";
  if (!ups.length) return upper(join(downs));
  return upper(downs.length ? `${join(ups)}, but ${join(downs)}` : join(ups));
}

/** "shadow AI" from "Shadow AI": lower case inside a sentence, acronyms kept. */
const lower = (label) => label.split(" ").map((w) => (w === w.toUpperCase() ? w : w.toLowerCase())).join(" ");

/**
 * A feature's or brief's risk in one short line, from the parts the bridge
 * sends: [{kind: "type", label, pct}, {kind: "shock", title, times}].
 * "Harder shadow AI and audit problems, and “A rumour of a data leak” is likelier."
 */
export function riskLine(parts) {
  const types = (parts || []).filter((p) => p.kind === "type").sort((a, b) => b.pct - a.pct).map((p) => lower(p.label));
  const shocks = (parts || []).filter((p) => p.kind === "shock").sort((a, b) => b.times - a.times);
  const bits = [];
  if (types.length) bits.push(`harder ${join(types)} problems`);
  if (shocks.length === 1) bits.push(`“${shocks[0].title}” is likelier`);
  else if (shocks.length > 1) bits.push(`${shocks.length} shocks are likelier`);
  return bits.length ? `${upper(bits.join(", and "))}.` : "";
}

/**
 * The qualities in one line: what the board values most, and what is weak.
 * ``list`` is the bridge's qualities: [{id, label, value, weight, weak}].
 */
export function valued(list, n = 2) {
  return [...(list || [])].sort((a, b) => b.weight - a.weight).slice(0, n).map((q) => q.id);
}

export function qualitySummary(list) {
  const top = valued(list).map((id) => list.find((q) => q.id === id).label.toLowerCase());
  const weak = (list || []).filter((q) => q.weak).map((q) => q.label);
  const head = top.length ? `The board values ${join(top)} most.` : "";
  const tail = weak.length ? `${upper(join(weak.map((w, i) => (i ? w.toLowerCase() : w))))} ${weak.length > 1 ? "are" : "is"} weak.`
    : "No weak spots yet.";
  return [head, tail].filter(Boolean).join(" ");
}

/** A talk line without "(Pitches left: 2.)": the dialogue shows that as pips. */
export const withoutPitchCount = (text) => String(text ?? "").replace(/\s*\(Pitches left: \d+\.?\)/, "");

// -- results: the few lines that matter, the rest on tap ----------------------------

const XP = /^(.+) gains (\d+) experience\.$/;
// big moments first, then warnings and shocks, gains, plain news; colleague stories last.
const RANK = (cls = "") => (/\bbig\b/.test(cls) ? 0 : /\b(warn|shock)\b/.test(cls) ? 1 : /\bup\b/.test(cls) ? 2
  : /\bstory\b/.test(cls) ? 4 : 3);

/** "Mette, Søren and Jonas gain 10 experience": one line for everyone who gained the same. */
export function mergeExperience(items) {
  const out = [];
  const groups = new Map();
  for (const it of items) {
    const m = XP.exec(it.text);
    if (!m) { out.push(it); continue; }
    const g = groups.get(m[2]);
    if (g) { g.who.push(m[1]); continue; }
    const fresh = { ...it, who: [m[1]], xp: m[2] };
    groups.set(m[2], fresh);
    out.push(fresh);
  }
  return out.map((it) => (it.who ? { cls: it.cls, text: it.who.length === 1 ? `${it.who[0]} gains ${it.xp} experience.`
    : `${join(it.who)} gain ${it.xp} experience.` } : it));
}

/**
 * A result moment: at most ``max`` short lines, the most important first
 * (``cls`` from the result list: big, warn, up, story, shock), with bracketed
 * numbers dropped. ``more`` says how many lines the full list holds.
 */
export function resultSummary(items, max = 5) {
  const merged = mergeExperience(items.filter((it) => it.text));
  const shown = merged.map((it, i) => ({ ...it, i })).sort((a, b) => RANK(a.cls) - RANK(b.cls) || a.i - b.i).slice(0, max)
    .sort((a, b) => a.i - b.i).map(({ cls, text }) => ({ cls, text: toastText(text, 140).text }));
  const all = items.filter((it) => it.text);
  // ``cut``: something was left out or shortened, so the full list is worth offering.
  return { shown, more: all.length, cut: shown.length < all.length || shown.some((it, i) => it.text !== all[i]?.text) };
}
