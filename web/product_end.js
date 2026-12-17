// The product at the end of the quarter: the trade-fair results card on the
// final screen, and the debrief's product panel (the five qualities week by
// week, then the features with their risks, the decisions and the customers).
// The data comes from web/product.py (the fair) and org_chart/product_debrief.py.

import { h, img } from "./ui.js";
import { s } from "./debrief_charts.js";
import { riskLine } from "./words.js";
import { details } from "./product_parts.js";

const COLOUR = { appeal: "#C9962F", quality: "#2F4FB5", cost: "#3E9E72", safety: "#D9688F", compliance: "#1C2740" };
const DASH = { appeal: "", quality: "6 3", cost: "2 3", safety: "8 3 2 3", compliance: "" };
const MUTED = "#55607A";
const TIER = { sold_out: "Sold out", well: "Sold well", mixed: "A mixed fair", slow: "A slow fair" };
const r1 = (n) => Math.round(n * 10) / 10;

/** The trade fair after the AGM: a headline and up to two remarks. */
export function fairCard(fair) {
  if (!fair) return null;
  return h("section.fair-card", { dataset: { tier: fair.tier }, "aria-labelledby": "fair-title" },
    img("art/scenes/trade-fair-crowd.jpg", "", "fair-art"),
    h("div.fair-text", {},
      h("p.eyebrow", {}, `The spring trade fair · ${TIER[fair.tier]}`),
      h("h2", { id: "fair-title" }, fair.headline),
      fair.remarks.map((r) => h("p", {}, r)),
      h("p.fine", {}, `How the ${fair.brief} did comes from its qualities at the AGM, the board's verdict and a little luck on the day.`)));
}

/** The five qualities week by week, one labelled line each. */
function lines(p, w, fs) {
  const left = fs * 2.4, right = fs * 6.4, top = fs * 0.8, hgt = Math.max(fs * 8, Math.min(w * 0.36, fs * 14)), bottom = fs * 2.2;
  const pw = Math.max(fs * 6, w - left - right);
  const x = (wk) => left + (pw * wk) / Math.max(p.weeks, 1);
  const y = (v) => top + hgt - (hgt * v) / 100;
  const kids = [];
  for (const v of [0, 50, 100]) {
    kids.push(s("line", { x1: r1(left), x2: r1(left + pw), y1: r1(y(v)), y2: r1(y(v)), stroke: "rgba(28, 39, 64, 0.09)" }));
    kids.push(s("text", { x: r1(left - fs * 0.4), y: r1(y(v)), "font-size": r1(fs * 0.8), fill: MUTED, "text-anchor": "end",
      "dominant-baseline": "middle" }, String(v)));
  }
  kids.push(s("text", { x: r1(left + pw / 2), y: r1(top + hgt + fs * 1.4), "font-size": r1(fs * 0.8), fill: MUTED,
    "text-anchor": "middle" }, "Week"));
  const ends = [];
  for (const [q, label] of Object.entries(p.labels)) {
    const pts = p.log.map((d) => [x(d.week), y(d[q])]);
    if (!pts.length) continue;
    const d = pts.map(([a, b], i) => `${i ? "L" : "M"}${r1(a)},${r1(b)}`).join(" ");
    kids.push(s("path", { d: pts.length > 1 ? d : `${d} h1`, fill: "none", stroke: COLOUR[q], "stroke-width": 2.4,
      "stroke-dasharray": DASH[q], "stroke-linejoin": "round" }, s("title", {}, `${label}: ${p.log.map((e) => e[q]).join(", ")}`)));
    ends.push({ q, label, value: p.log.at(-1)[q], at: pts.at(-1)[1] });
  }
  ends.sort((a, b) => a.at - b.at); // keep the end labels apart
  ends.forEach((e, i) => {
    e.at = Math.max(e.at, i ? ends[i - 1].at + fs * 1.05 : top);
    kids.push(s("text", { x: r1(left + pw + fs * 0.4), y: r1(e.at), "font-size": r1(fs * 0.82), fill: COLOUR[e.q],
      "font-weight": 700, "dominant-baseline": "middle" }, `${e.label} ${e.value}`));
  });
  const height = Math.max(top + hgt + bottom, ends.at(-1) ? ends.at(-1).at + fs : 0);
  return s("svg", { viewBox: `0 0 ${r1(w)} ${r1(height)}`, width: r1(w), height: r1(height), role: "img", class: "dchart",
    "aria-label": p.alt, "font-family": "Schibsted Grotesk, system-ui, sans-serif" }, s("title", {}, p.alt), ...kids);
}

/** A feature in the debrief: its name and the whiteboard's short risk line,
 *  with every risk in full behind "Details" (product_parts.js). */
const feature = (f) => {
  const risk = riskLine(f.risk_parts);
  return h("li", {}, h("strong", {}, f.name), risk ? h("span.risk-line", {}, risk) : null,
    f.risks?.length ? details("Details", h("ul.pd-risks", {}, f.risks.map((r) => h("li", {}, `${r}.`)))) : null);
};

/** The debrief's product panel (debrief_charts.js CHARTS.product). */
export function product(panel, { w, fs }) {
  const p = { ...panel.data, alt: panel.alt };
  const on = p.features.filter((f) => f.on), cut = p.features.filter((f) => !f.on);
  return h("div.dproduct", {},
    lines(p, w, fs),
    h("div.dproduct-lists", {},
      h("div", {}, h("h3", {}, "Features and their risks"),
        on.length || cut.length ? h("ul.dproduct-features", {}, on.map(feature),
          cut.map((f) => h("li.cut", {}, `${f.name}, cut`))) : h("p", {}, "No features: the brief as it was.")),
      h("div", {}, h("h3", {}, "Decisions"),
        p.decisions.length ? h("ul", {}, p.decisions.map((d) => h("li", {}, d.title.endsWith("?") ? `${d.title} ${d.choice}.`
          : `${d.title}: ${d.choice[0].toLowerCase()}${d.choice.slice(1)}.`,
          d.default ? " (made for you)" : ""))) : h("p", {}, "None came up.")),
      h("div", {}, h("h3", {}, "Customers"),
        p.visits.length ? h("ul", {}, p.visits.map((v) => h("li", {}, v.result === "left" ? `${v.name} left unmet`
          : `${v.who} met ${v.name}: ${v.result}`))) : h("p", {}, "No visits this quarter."))));
}
