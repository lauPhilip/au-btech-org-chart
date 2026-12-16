// The illustrated floor plan: floors, furniture, walls and doors in one SVG,
// with HTML layers on top for room names, locks, people, the player's token
// and speech bubbles. Everything is placed in map units (web/floorplan.json)
// and turned into percentages, so the map scales to any screen.

import { h } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";

function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, v);
  for (const k of kids.flat()) if (k) el.append(k);
  return el;
}

/** Map units to a CSS position inside the map box. */
export const pct = (P, x, y) => ({ left: `${(x / P.width) * 100}%`, top: `${(y / P.height) * 100}%` });

function patterns() {
  const plank = (id, a, b) => s("pattern", { id, width: 64, height: 22, patternUnits: "userSpaceOnUse" },
    s("rect", { width: 64, height: 22, fill: a }),
    s("path", { d: "M0 21.5H64M30 0V11M62 11V22", stroke: b, "stroke-width": 1.4 }));
  return s("defs", {},
    plank("f-warm", "#F3E6CC", "#E2CFAA"),
    plank("f-dark", "#E7D3AE", "#D2B98E"),
    s("pattern", { id: "f-tile", width: 40, height: 40, patternUnits: "userSpaceOnUse" },
      s("rect", { width: 40, height: 40, fill: "#F6F0E4" }),
      s("path", { d: "M0 0.5H40M0.5 0V40", stroke: "#E3D8C3", "stroke-width": 1.5 })),
    s("pattern", { id: "f-cool", width: 40, height: 40, patternUnits: "userSpaceOnUse" },
      s("rect", { width: 40, height: 40, fill: "#E4E8EE" }),
      s("path", { d: "M0 0.5H40M0.5 0V40", stroke: "#CCD3DD", "stroke-width": 1.5 })),
    s("pattern", { id: "f-concrete", width: 120, height: 120, patternUnits: "userSpaceOnUse" },
      s("rect", { width: 120, height: 120, fill: "#E6E1D7" }),
      s("path", { d: "M0 0.5H120M0.5 0V120", stroke: "#D3CCBE", "stroke-width": 2 })),
    s("filter", { id: "soft", x: "-10%", y: "-10%", width: "130%", height: "140%" },
      s("feDropShadow", { dx: 0, dy: 3, stdDeviation: 3, "flood-color": "#1C2740", "flood-opacity": 0.18 })));
}

function chair(x, y) {
  return s("circle", { cx: x, cy: y, r: 9, fill: "#3B4A6B" });
}

/** One piece of furniture, drawn simply in the house style. */
function decor([kind, x, y, w, hgt]) {
  const g = s("g", { class: `decor ${kind}`, filter: "url(#soft)" });
  const rect = (fill, stroke, rx = 4, o = {}) => s("rect", { x, y, width: w, height: hgt, rx, fill, stroke, "stroke-width": 2, ...o });
  if (kind === "desk") {
    for (let i = 0; i < Math.floor(w / 60); i++) {
      g.append(chair(x + 30 + i * 60, y - 6), chair(x + 30 + i * 60, y + hgt + 6));
    }
    g.append(rect("#D9B582", "#A47E4E"));
    for (let i = 0; i < Math.floor(w / 60); i++) {
      g.append(s("rect", { x: x + 18 + i * 60, y: y + 8, width: 24, height: 6, rx: 1, fill: "#1C2740" }));
    }
  } else if (kind === "table") {
    for (let cx = x + 30; cx < x + w; cx += 50) g.append(chair(cx, y - 8), chair(cx, y + hgt + 8));
    g.append(rect("#C79A64", "#94703F", 14));
  } else if (kind === "round") {
    [[-1, 0], [1, 0], [0, -1], [0, 1]].forEach(([a, b]) => g.append(chair(x + a * (w / 2 + 8), y + b * (w / 2 + 8))));
    g.append(s("circle", { cx: x, cy: y, r: w / 2, fill: "#D9B582", stroke: "#A47E4E", "stroke-width": 2 }));
  } else if (kind === "counter") {
    g.append(rect("#E0C08F", "#A47E4E", 6));
  } else if (kind === "sofa") {
    g.append(rect("#6F86B8", "#3E5488", 12));
  } else if (kind === "plant") {
    g.append(s("circle", { cx: x, cy: y, r: w, fill: "#5E9E6E" }), s("circle", { cx: x - 5, cy: y - 4, r: w * 0.55, fill: "#7DB98A" }));
  } else if (kind === "board") {
    g.append(rect("#FFFFFF", "#1C2740", 2), s("path", { d: `M${x + 12} ${y + 7}H${x + w * 0.6}`, stroke: "#2F4FB5", "stroke-width": 2.5 }));
  } else if (kind === "screen") {
    g.append(rect("#1C2740", "#1C2740", 2), s("path", { d: `M${x + 10} ${y + 6}H${x + w - 30}`, stroke: "#E3B34C", "stroke-width": 3 }));
  } else if (kind === "shelf") {
    g.append(rect("#C79A64", "#94703F", 3));
    ["#2F4FB5", "#E3B34C", "#3E9E72", "#C0533A"].forEach((c, i) => g.append(s("rect", { x: x + 8, y: y + 10 + i * 32, width: w - 16, height: 20, rx: 2, fill: c })));
  } else if (kind === "rack") {
    g.append(rect("#1C2740", "#0E1528", 3));
    for (let i = 0; i < 5; i++) g.append(s("circle", { cx: x + 10 + (i % 2) * 18, cy: y + 12 + i * 16, r: 2.5, fill: i % 3 ? "#7DDB9A" : "#E3B34C" }));
  } else if (kind === "machine") {
    g.append(rect("#2F4FB5", "#1C2740", 10), s("rect", { x: x + w / 2 - 18, y: y + 14, width: 36, height: 36, rx: 4, fill: "#D4DAE6", stroke: "#1C2740", "stroke-width": 2 }));
  } else if (kind === "belt") {
    g.append(rect("#9AA2B1", "#6B7383", 4));
    for (let cx = x + 20; cx < x + w; cx += 40) g.append(s("rect", { x: cx, y: y + 5, width: 14, height: hgt - 10, rx: 2, fill: "#E3B34C" }));
  } else if (kind === "pallet") {
    g.append(rect("#D9B582", "#A47E4E", 2));
    for (let cy = y + 10; cy < y + hgt; cy += 16) g.append(s("path", { d: `M${x} ${cy}H${x + w}`, stroke: "#A47E4E", "stroke-width": 2 }));
  }
  return g;
}

function doorMark(P, d, annex) {
  const t = P.wall + 6;
  const half = (P.door ?? 72) / 2;
  const [x, y, w, hgt] = d.horizontal ? [d.at.x - half, d.at.y - t / 2, 2 * half, t] : [d.at.x - t / 2, d.at.y - half, t, 2 * half];
  const leaf = d.horizontal ? `M${x + 4} ${d.at.y}L${x + 14} ${d.at.y + 30}` : `M${d.at.x} ${y + 4}L${d.at.x + 30} ${y + 14}`;
  return s("g", { class: "door", "data-a": d.a, "data-b": d.b },
    annex ? s("rect", { x, y, width: w, height: hgt, class: "door-gap" }) : null,
    annex ? s("path", { d: leaf, class: "door-leaf" }) : null,
    s("rect", { x: x + (d.horizontal ? 4 : 1), y: y + (d.horizontal ? 1 : 4), width: d.horizontal ? w - 8 : w - 2,
      height: d.horizontal ? hgt - 2 : hgt - 8, rx: 3, class: "door-shut" }));
}

/** Draw the whole map once into ``box``: the illustration of the ground floor,
 *  the annex rooms that are not in it, and the doors. Returns the layers. */
export function buildMap(box, P) {
  const svg = s("svg", { viewBox: `0 0 ${P.width} ${P.height}`, class: "plan", "aria-hidden": "true", focusable: "false" },
    patterns(),
    s("rect", { width: P.width, height: P.height, fill: "#F6F0E4" }),
    s("image", { href: P.art.href, x: 0, y: 0, width: P.art.width, height: P.art.height, preserveAspectRatio: "none" }));
  const annex = Object.values(P.rooms).filter((r) => r.annex);
  for (const r of annex) {
    const [x, y, w, hgt] = r.rect;
    svg.append(s("rect", { x, y, width: w, height: hgt, fill: `url(#f-${r.look || "warm"})`, class: "floor" }));
  }
  for (const r of annex) for (const d of r.decor || []) svg.append(decor(d));
  for (const r of annex) {
    const [x, y, w, hgt] = r.rect;
    svg.append(s("rect", { x, y, width: w, height: hgt, class: "wall", "stroke-width": P.wall }));
  }
  for (const d of P.doors) svg.append(doorMark(P, d, P.rooms[d.a].annex || P.rooms[d.b].annex));
  const layer = (cls) => h(`div.${cls}`);
  const layers = { labels: layer("map-labels"), locks: layer("map-locks"), spots: layer("map-spots"),
    bubbles: layer("map-bubbles") };
  layers.box = box;
  layers.ring = h("div.tap-ring", { hidden: true });
  layers.token = h("div.token", { "aria-hidden": "true" }, h("span.token-tag", {}, "You"));
  for (const r of Object.values(P.rooms)) {
    layers.labels.append(h("span.room-label", { dataset: { room: r.id }, style: pct(P, r.rect[0] + 14, r.rect[1] + 12) }));
  }
  box.replaceChildren(svg, layers.locks, layers.labels, layers.spots, layers.ring, layers.token, layers.bubbles);
  return layers;
}

/** Room names, the room you are in, and padlocks on the rooms still closed. */
export function paintRooms(P, layers, rooms, catRooms, here) {
  const info = Object.fromEntries(catRooms.map((r) => [r.id, r]));
  const locked = new Set(rooms.filter((r) => !r.open).map((r) => r.id));
  for (const el of layers.labels.children) {
    const id = el.dataset.room;
    el.textContent = info[id]?.name ?? id;
    el.classList.toggle("here", id === here);
  }
  layers.locks.replaceChildren(...[...locked].map((id) => {
    const [x, y, w, hgt] = P.rooms[id].rect;
    const head = (info[id]?.opens_name || "").replace(/^The /, "the ");
    return h("div.lock", { dataset: { room: id }, style: { ...pct(P, x, y), width: `${(w / P.width) * 100}%`, height: `${(hgt / P.height) * 100}%` } },
      h("span.lock-tag", {}, h("span.lock-icon", { "aria-hidden": "true" }), h("strong", {}, info[id]?.name ?? id),
        h("span", {}, P.locked.replace("{head}", head))));
  }));
  layers.box.querySelectorAll(".door").forEach((d) => {
    d.classList.toggle("shut", locked.has(d.dataset.a) || locked.has(d.dataset.b));
  });
  return locked;
}
