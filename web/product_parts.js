// The parts the product panels are built from (web/product.js): the quality
// bars, the feature and brief cards and the product card. Each shows the
// decision first in plain words (web/words.js) and keeps the exact numbers
// behind a "Details" disclosure, so the whiteboard reads at a glance and
// nothing is lost.

import { h, chip } from "./ui.js";
import { tradeoff, riskLine, qualitySummary, valued } from "./words.js";

const signed = (n) => (n > 0 ? `+${n}` : `−${Math.abs(n)}`);
const capital = (id) => id[0].toUpperCase() + id.slice(1);

/** A "Details" disclosure in the kit's style (kit.css). */
export const details = (label, ...body) => h("details.disclosure", {},
  h("summary", {}, label), h("div.disclosure-body", {}, ...body));

/** Five bars: each quality, a star on the two the board values most, and weak spots. */
export function qualityBars(list) {
  const top = new Set(valued(list));
  return h("div.pd-bars", { role: "list", "aria-label": "Product qualities" },
    list.map((q) => h("div.pd-bar", { role: "listitem", dataset: { q: q.id, weak: String(Boolean(q.weak)), valued: String(top.has(q.id)) },
      title: `${q.label}: ${q.meaning}. The board gives it ${q.weight}% of its view.` },
    h("span.pd-bar-name", {},
      top.has(q.id) ? h("span.pd-star", { "aria-hidden": "true" }, "★") : null,
      q.label, top.has(q.id) ? h("span.sr", {}, ", valued most by the board") : null),
    h("span.pd-bar-track", { role: "meter", "aria-label": `${q.label} ${q.value} of 100${q.weak ? ", a weak spot" : ""}`,
      "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(q.value) },
    h("span.pd-bar-fill", { style: { width: `${q.value}%` } })),
    h("span.pd-bar-value", {}, q.shown ?? String(q.value)),
    q.weak ? h("span.tag.warn.pd-weak", {}, "Weak") : null)));
}

/** The qualities as one sentence, the bars, and how the board weighs them on tap. */
export function qualityPanel(list, board = "") {
  return h("div.pd-qualities", {},
    h("p.pd-summary", {}, qualitySummary(list)),
    qualityBars(list),
    details("How the board judges it",
      board ? h("p", {}, board) : null,
      h("p", {}, "The board weighs each quality by how much it values it: ",
        list.map((q, i) => `${i ? ", " : ""}${q.label.toLowerCase()} ${q.weight}%`).join(""), "."),
      h("ul.pd-meanings", {}, list.map((q) => h("li", {}, h("strong", {}, `${q.label}: `), q.meaning)))));
}

const needs = (f) => f.needs.map((n) => chip(n.toLowerCase().replace(" & ", "_"), n, "small"));

/** A feature at the whiteboard: name, who it needs, the trade-off, the risk, the button. */
export function featureCard(f, p, run) {
  const button = f.on
    ? h("button.choice", { type: "button", onclick: () => run("cut") }, "Cut it",
      h("span.cost", {}, ` · appeal ${signed(p.cut_rule.appeal)}, team rests`))
    : h("button.choice", { type: "button", disabled: Boolean(f.why), onclick: () => run("feature") }, "Add it",
      h("span.cost", {}, ` · ${f.cost}`));
  const risk = riskLine(f.risk_parts);
  return h(`li.pd-feature${f.on ? ".on" : ""}`, {},
    h("div.pd-feature-head", {}, h("h4", {}, f.name), needs(f),
      f.on ? h("span.tag.pd-in", {}, "In the product") : null),
    h("p.pd-trade", {}, `${tradeoff(f.qualities)}.`),
    risk ? h("p.risk-line", {}, risk) : null,
    h("div.pd-feature-foot", {}, button, f.why && !f.on ? h("p.pd-why", {}, f.why) : null),
    details("Details",
      h("p.pd-deltas", {}, Object.entries(f.qualities).map(([k, v]) => h("span.tag", {}, `${capital(k)} ${signed(v)}`))),
      h("p", {}, f.teaches),
      f.risks.length ? h("ul.pd-risks", {}, f.risks.map((r) => h("li", {}, `${r}.`))) : null));
}

/** A brief to pick at the start: the pitch, what it values, its risk, the button. */
export function briefCard(b, pick) {
  const weights = Object.entries(b.weights).map(([id, w]) => ({ id, label: capital(id), value: w * 2.5, shown: `${w}%`,
    weight: w, meaning: "how much this brief values it" }));
  const top = valued(weights).map((id) => id);
  return h("div.pd-brief", { dataset: { brief: b.id } },
    h("h3", {}, b.name), h("p", {}, b.pitch),
    h("p.pd-trade", {}, `Values ${top.join(" and ")} most.`),
    b.risk_parts?.length ? h("p.risk-line", {}, riskLine(b.risk_parts)) : null,
    h("button.primary", { type: "button", onclick: pick }, `Make the ${b.name}`),
    details("Details", h("p", {}, b.board), qualityBars(weights),
      h("ul.pd-risks", {}, b.risks.map((r) => h("li", {}, `${r}.`)))));
}

/** The product card on the milestone objects: qualities, features with their risk, milestones. */
export function productCard(p) {
  const on = p.features.filter((f) => f.on);
  return h("div.pd-card", {},
    h("p.pd-overall", {}, h("strong", {}, `${p.value}% ready.`), ` The ${p.brief.name}, ${p.brief.short}.`),
    qualityPanel(p.qualities, p.brief.board),
    h("div.pd-cols", {},
      h("div", {}, h("h3", {}, "Features"),
        on.length ? h("ul.pd-list", {}, on.map((f) => h("li", {}, h("strong", {}, f.name),
          riskLine(f.risk_parts) ? h("span.risk-line", {}, ` ${riskLine(f.risk_parts)}`) : null)))
          : h("p", {}, "None yet. Add them at the whiteboard.")),
      h("div", {}, h("h3", {}, "Milestones"),
        h("ol.pd-steps", {}, p.milestones.map((m) => h(`li${m.reached ? ".done" : ""}`, {}, m.name))))),
    p.risks.length ? details("Every risk in full", h("ul.pd-risks", {}, p.risks.map((r) => h("li", {}, `${r}.`)))) : null);
}
