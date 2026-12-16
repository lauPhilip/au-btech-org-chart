// Small DOM helpers shared by the picker and the encounter screen.

/** Create an element: h("div.card.big", {onclick}, child, "text", ...). */
export function h(tag, attrs = {}, ...children) {
  const [name, ...classes] = tag.split(".");
  const el = document.createElement(name || "div");
  if (classes.length) el.className = classes.join(" ");
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "style" && typeof value === "object") Object.assign(el.style, value);
    else if (key === "dataset") Object.assign(el.dataset, value);
    else if (key in el && typeof value !== "string") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    el.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return el;
}

/** A coloured discipline or problem-type chip. */
export function chip(kind, label, extra = "") {
  return h(`span.chip.chip-${kind}${extra ? "." + extra : ""}`, {}, label);
}

/** A labelled bar from 0 to max. ``tone`` picks the colour. */
export function bar(label, value, max, tone = "morale") {
  const pct = max ? Math.max(0, Math.min(100, (value / max) * 100)) : 0;
  const low = tone === "morale" && pct <= 30 ? ".low" : "";
  return h(`div.bar.bar-${tone}${low}`, {
    role: "meter", "aria-label": label,
    "aria-valuemin": "0", "aria-valuemax": String(max), "aria-valuenow": String(value),
  },
  h("span.bar-fill", { style: { width: `${pct}%` } }));
}

/** An image that hides itself if the file is missing. */
export function img(src, alt, cls = "") {
  if (!src) return null;
  return h(`img${cls ? "." + cls : ""}`, {
    src, alt, decoding: "async",
    onerror: (e) => { e.target.hidden = true; },
  });
}

/** Swap the visible screen and move focus to its heading. */
export function show(id) {
  for (const s of document.querySelectorAll("[data-screen]")) s.hidden = s.id !== id;
  const heading = document.querySelector(`#${id} [data-focus]`);
  if (heading) heading.focus({ preventScroll: false });
  window.scrollTo(0, 0);
}

/** Replace an element's children, skipping empty ones. */
export function fill(el, ...children) {
  el.replaceChildren(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

export function clear(el) {
  return fill(el);
}

export const reducedMotion = () =>
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;
