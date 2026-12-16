// The product readiness meter in the campaign bar: how ready the product is
// for the spring trade fair, from 0 to 100. Self-contained so the bar can call
// it in one place; it remembers the last value to show which way it moved.

import { h } from "./ui.js";

let last = null;

/** Add the readiness meter to the end of the campaign bar. */
export function renderMeter(hd) {
  const bar = document.getElementById("gamebar");
  const r = hd?.readiness;
  if (!bar || !r) return;
  const moved = last === null ? 0 : r.value - last;
  last = r.value;
  bar.append(h("div.gb-ready", {
    title: r.meaning,
    dataset: { moved: moved > 0 ? "up" : moved < 0 ? "down" : "" },
  },
  h("span.gb-label", {}, "Product"),
  h("span.gb-rtrack", { role: "meter", "aria-label": `Product readiness: ${r.value}%, ${r.label}`,
    "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(r.value) },
  h("span.gb-rfill", { style: { width: `${r.value}%` } }),
  r.marks.map((m) => h("span.gb-rmark", { style: { left: `${m}%` }, "aria-hidden": "true" }))),
  h("span.gb-rvalue", {}, `${r.value}%`,
    moved ? h("span.gb-rdelta", { "aria-hidden": "true" }, moved > 0 ? ` +${moved}` : ` ${moved}`) : null),
  h("span.gb-sub.gb-rlabel", {}, r.label)));
}
