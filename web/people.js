// People are not interchangeable: a colleague's personality and how much they
// trust you, drawn small on Team cards and in the dialogue panel. Reads
// state.trust (org_chart/trust.py, docs/trust.md) and the "person" field of a
// roster entry (org_chart/personalities.py).

import { h } from "./ui.js";

const ICON = { cold: "❄", wary: "◔", neutral: "◑", warm: "♥", loyal: "♥" };

/** A small meter from -100 to 100 with the band's label, e.g. "♥ Warm trust":
 *  a compact tag names what it measures, since "Warm" alone could mean a mood. */
export function trustMeter(t, compact = false) {
  if (!t) return null;
  const pct = Math.round((t.level + 100) / 2);
  return h("span.trust", { dataset: { band: t.band }, title: `Trust ${t.level}: ${t.meaning}` },
    h("span.trust-icon", { "aria-hidden": "true" }, ICON[t.band] || "◑"),
    h("span.trust-track", { role: "meter", "aria-label": `Trust: ${t.label}`, "aria-valuemin": "-100",
      "aria-valuemax": "100", "aria-valuenow": String(t.level) },
    h("span.trust-fill", { style: { width: `${pct}%` } })),
    h("span.trust-label", {}, compact ? `${t.label} trust` : t.label),
    compact ? null : h("span.trust-meaning", {}, t.meaning));
}

/** Traits and the one battle quirk, under a Team card's "More" (the trust meter sits on the card). */
export function personTag(p) {
  if (!p) return null;
  return h("span.persona", {},
    h("span.persona-traits", {}, p.traits.map((x) => h("span.trait", {}, x))),
    h("span.persona-quirk", {}, h("strong", {}, `${p.quirk.name}: `), p.quirk.text));
}
