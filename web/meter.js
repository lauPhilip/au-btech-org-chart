// The product meter in the campaign bar: how ready the product is for the
// spring trade fair, from 0 to 100. Once a brief is picked it is a compact
// product meter: the overall number with five tiny quality bars, and a tap
// (or Enter) opens the breakdown of the five qualities. Before that, and in
// older saves, it is the single readiness meter. It remembers the last value
// to show which way it moved.

import { h } from "./ui.js";
import { qualityBars } from "./product.js";

let last = null;
let open = false; // the breakdown stays open across redraws of the bar

function readinessMeter(r, moved) {
  return h("div.gb-ready", { title: r.meaning, dataset: { moved: moved > 0 ? "up" : moved < 0 ? "down" : "" } },
    h("span.gb-label", {}, "Product"),
    h("span.gb-rtrack", { role: "meter", "aria-label": `Product readiness: ${r.value}%, ${r.label}`,
      "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(r.value) },
    h("span.gb-rfill", { style: { width: `${r.value}%` } }),
    r.marks.map((m) => h("span.gb-rmark", { style: { left: `${m}%` }, "aria-hidden": "true" }))),
    h("span.gb-rvalue", {}, `${r.value}%`,
      moved ? h("span.gb-rdelta", { "aria-hidden": "true" }, moved > 0 ? ` +${moved}` : ` ${moved}`) : null),
    h("span.gb-sub.gb-rlabel", {}, r.label));
}

function productMeter(r, p, moved) {
  const panel = h("div.gb-breakdown", { id: "gb-breakdown", hidden: !open, role: "dialog", "aria-label": "Product qualities" },
    h("p", {}, h("strong", {}, `${p.brief}: ${p.value}% ready, ${r.label.toLowerCase()}.`),
      " The board weighs each quality by how much it values it."),
    qualityBars(p.qualities));
  const toggle = (e) => {
    open = !open;
    panel.hidden = !open;
    e.currentTarget.setAttribute("aria-expanded", String(open));
  };
  const button = h("button", { type: "button", "aria-expanded": String(open), "aria-controls": "gb-breakdown", onclick: toggle,
    title: `${r.meaning} Tap for the five qualities.` },
  h("span.gb-label", {}, "Product"),
  h("span.gb-rtrack", { role: "meter", "aria-label": `Product readiness: ${p.value}%, ${r.label}`,
    "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(p.value) },
  h("span.gb-rfill", { style: { width: `${p.value}%` } })),
  h("span.gb-rvalue", {}, `${p.value}%`,
    moved ? h("span.gb-rdelta", { "aria-hidden": "true" }, moved > 0 ? ` +${moved}` : ` ${moved}`) : null),
  h("span.gb-sub.gb-rlabel", {}, r.label),
  h("span.gb-mini", { "aria-hidden": "true" }, p.qualities.map((q) =>
    h("span", { dataset: { q: q.id, weak: String(q.weak) }, style: { height: `${Math.max(8, q.value)}%` } }))));
  return h("div.gb-ready.gb-product", { dataset: { moved: moved > 0 ? "up" : moved < 0 ? "down" : "" },
    onkeydown: (e) => { if (e.key === "Escape" && open) { e.stopPropagation(); button.click(); button.focus(); } } }, button, panel);
}

/** Add the product meter to the end of the campaign bar. */
export function renderMeter(hd) {
  const bar = document.getElementById("gamebar");
  const r = hd?.readiness;
  if (!bar || !r) return;
  const moved = last === null ? 0 : r.value - last;
  last = r.value;
  bar.append(hd.product ? productMeter(r, hd.product, moved) : readinessMeter(r, moved));
}
