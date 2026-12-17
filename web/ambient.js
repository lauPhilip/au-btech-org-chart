// Light and weather on the site map, only for show: nothing here reaches the
// game. The office clock's slot sets the light (cool morning, neutral midday,
// warm afternoon, dusk with lamps in the rooms where someone is), and the
// week sets the season outside the building edges (snow on the Jutland heath,
// then grey rain, then the first spring green), with a little weather that
// is seeded by the day. All of it comes from floorplan.json "ambient".
//
// The light is one SVG layer over the floor plan and under the room names,
// people and bubbles, so it never dims text. Weather is a small canvas at a
// low frame rate, drawn only outside the building, and it stops while the
// tab is hidden, the map is off screen or the player prefers less motion.
// ``?week=7&daytime=evening`` in the address shows a week and a time of day
// for a quick look; it changes nothing in the game.

import { reducedMotion } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";
const SLOTS = ["morning", "midday", "afternoon", "evening"];

function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined) el.setAttribute(k, v);
  for (const k of kids.flat()) if (k) el.append(k);
  return el;
}

/** A small stable hash, for dice that only decide the look of a day. */
export function dayHash(text) {
  let n = 2166136261;
  for (const ch of String(text)) n = Math.imul(n ^ ch.charCodeAt(0), 16777619) >>> 0;
  return n / 4294967296;
}

/** The season of ``week``: the first whose ``until`` is not passed yet. */
export function seasonFor(week, seasons) {
  return seasons.find((x) => week <= x.until) ?? seasons[seasons.length - 1];
}

/** How much weather a day has, from 0 (dry) to 1, the same for everyone. */
export function weatherFor(season, week, day) {
  if (!season?.weather || season.weather === "none") return 0;
  const roll = dayHash(`${season.name}:${week}:${day}`);
  if (roll >= (season.chance ?? 1)) return 0;
  return 0.45 + 0.55 * (roll / (season.chance || 1));
}

/** The light of a slot (a name or its number), falling back to midday. */
export function lightFor(slot, light) {
  const name = typeof slot === "number" ? SLOTS[slot] : slot;
  return { name: light[name] ? name : "midday", ...(light[name] ?? light.midday ?? {}) };
}

/** The path of everything outside the building, in map units. */
export function outsidePath(P, building) {
  const box = `M0 0H${P.width}V${P.height}H0Z`;
  return box + building.map(([x, y, w, hh]) => `M${x} ${y}V${y + hh}H${x + w}V${y}Z`).join("");
}

function overrides() {
  const q = new URLSearchParams(globalThis.location?.search ?? "");
  const week = Number(q.get("week"));
  return { week: week > 0 ? week : null, daytime: SLOTS.includes(q.get("daytime")) ? q.get("daytime") : null };
}

/** Particles for the weather canvas, in map units. */
function particles(kind, n, P, out) {
  out.length = 0;
  for (let i = 0; i < n; i++) {
    out.push({ x: Math.random() * P.width, y: Math.random() * P.height, r: 1.6 + Math.random() * 2.4,
      v: kind === "rain" ? 380 + Math.random() * 160 : 14 + Math.random() * 18, p: Math.random() * 6.28 });
  }
  return out;
}

/** Build the layers into ``layers.box``, right over the floor plan. */
export function createAmbient(P, layers) {
  const A = P.ambient;
  if (!A) return { update() {} };
  const box = layers.box;
  const plan = box.querySelector(".plan");
  const pick = overrides();
  link();

  // Outside the building: the season's tint.
  const outside = outsidePath(P, A.building);
  const ground = s("path", { d: outside, "fill-rule": "evenodd", class: "season-ground" });
  const season = s("svg", { viewBox: `0 0 ${P.width} ${P.height}`, preserveAspectRatio: "none", class: "map-season",
    "aria-hidden": "true" }, ground);

  // The light: one tint per slot, crossfaded, and dusk with holes where lamps are on.
  const lampGrad = s("radialGradient", { id: "amb-lamp" },
    s("stop", { offset: "0", "stop-color": "#000", "stop-opacity": A.lamp_strength ?? 0.85 }),
    s("stop", { offset: "0.65", "stop-color": "#000", "stop-opacity": (A.lamp_strength ?? 0.85) * 0.55 }),
    s("stop", { offset: "1", "stop-color": "#000", "stop-opacity": 0 }));
  const lamps = new Map();
  const mask = s("mask", { id: "amb-dusk", maskUnits: "userSpaceOnUse", x: 0, y: 0, width: P.width, height: P.height },
    s("rect", { width: P.width, height: P.height, fill: "#fff" }));
  const warm = s("g", { class: "amb-warm" });
  for (const r of Object.values(P.rooms)) {
    const [x, y, w, hh] = r.rect;
    const at = { cx: x + w / 2, cy: y + hh / 2, rx: w * 0.62, ry: hh * 0.62 };
    const hole = s("ellipse", { ...at, fill: "url(#amb-lamp)", class: "amb-lamp" });
    const glow = s("ellipse", { ...at, fill: "url(#amb-glow)", class: "amb-lamp" });
    mask.append(hole);
    warm.append(glow);
    lamps.set(r.id, [hole, glow]);
  }
  for (const [room, x, y, w, hh] of A.windows || []) {
    const at = { cx: x + w / 2, cy: y + hh / 2, rx: w / 2 + 26, ry: hh / 2 + 26 };
    const hole = s("ellipse", { ...at, fill: "url(#amb-lamp)", class: "amb-lamp" });
    const glow = s("ellipse", { ...at, fill: "url(#amb-glow)", class: "amb-lamp" });
    mask.append(hole);
    warm.append(glow);
    lamps.get(room)?.push(hole, glow);
  }
  const tints = Object.fromEntries(SLOTS.map((name) => {
    const L = A.light[name] || {};
    const rect = s("rect", { width: P.width, height: P.height, fill: L.tint || "#fff", class: `amb-tint amb-${name}`,
      mask: L.lamps ? "url(#amb-dusk)" : null });
    return [name, rect];
  }));
  const light = s("svg", { viewBox: `0 0 ${P.width} ${P.height}`, preserveAspectRatio: "none", class: "map-light",
    "aria-hidden": "true" },
  s("defs", {}, lampGrad, s("radialGradient", { id: "amb-glow" },
    s("stop", { offset: "0", "stop-color": A.lamp_tint || "#FFC879", "stop-opacity": 0.55 }),
    s("stop", { offset: "1", "stop-color": A.lamp_tint || "#FFC879", "stop-opacity": 0 })), mask),
  Object.values(tints), warm);

  const canvas = document.createElement("canvas");
  canvas.className = "map-weather";
  canvas.setAttribute("aria-hidden", "true");
  plan.after(season, canvas, light);

  // -- weather: a light canvas at a low frame rate --------------------------
  const ctx = canvas.getContext("2d");
  const clip = new Path2D(outside);
  const drops = [];
  let kind = "none";
  let amount = 0;
  let timer = 0;
  let last = 0;
  let onScreen = true;
  let scale = 1;

  function size() {
    const w = box.clientWidth;
    if (!w) return false;
    const px = Math.min(w * Math.min(globalThis.devicePixelRatio || 1, 1.5), A.canvas_max ?? 1600);
    scale = px / P.width;
    canvas.width = Math.round(px);
    canvas.height = Math.round((px * P.height) / P.width);
    return true;
  }

  function draw(dt) {
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!amount) return;
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    ctx.save();
    ctx.clip(clip, "evenodd");
    const rain = kind === "rain";
    ctx.fillStyle = A.snow_color || "rgba(255,255,255,0.9)";
    ctx.strokeStyle = A.rain_color || "rgba(70,92,124,0.42)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    for (const d of drops) {
      d.y += d.v * dt;
      d.p += dt;
      if (rain) d.x += d.v * 0.18 * dt; else d.x += Math.sin(d.p) * 6 * dt;
      if (d.y > P.height + 10) { d.y = -10; d.x = Math.random() * P.width; }
      if (d.x > P.width + 10) d.x = -10;
      if (rain) { ctx.moveTo(d.x, d.y); ctx.lineTo(d.x - 3.5, d.y - 18); } else { ctx.moveTo(d.x + d.r, d.y); ctx.arc(d.x, d.y, d.r, 0, 6.29); }
    }
    if (rain) ctx.stroke(); else ctx.fill();
    ctx.restore();
  }

  const running = () => amount > 0 && onScreen && !document.hidden && !reducedMotion();

  function loop() {
    timer = 0;
    if (!running()) { last = 0; return; }
    const now = performance.now();
    draw(last ? Math.min(0.25, (now - last) / 1000) : 0);
    last = now;
    timer = setTimeout(loop, 1000 / (A.fps ?? 12));
  }

  function wake() {
    if (!size()) return;
    draw(0); // reduced motion or a pause: one still picture
    if (!timer && running()) loop();
  }

  new IntersectionObserver((entries) => { onScreen = entries.some((e) => e.isIntersecting); wake(); }).observe(box);
  document.addEventListener("visibilitychange", wake);
  new ResizeObserver(() => wake()).observe(box);

  let shown = "";
  /** Bring the light and the weather in step with the campaign state. */
  function update(gs) {
    const slot = pick.daytime ?? gs.header?.slot ?? SLOTS[gs.clock?.slot ?? 1];
    const week = pick.week ?? gs.header?.week ?? 1;
    const day = gs.clock?.day ?? 0;
    const L = lightFor(slot, A.light);
    for (const [name, rect] of Object.entries(tints)) {
      rect.style.opacity = name === L.name ? String(A.light[name]?.strength ?? 0) : "0";
    }
    const lit = new Set(gs.map.filter((r) => r.open && (r.here || r.people?.length || r.roamers?.length
      || r.head_ids?.length)).map((r) => r.id));
    for (const [id, els] of lamps) els.forEach((el) => el.classList.toggle("on", lit.has(id)));
    warm.classList.toggle("on", Boolean(A.light[L.name]?.lamps));
    const sea = seasonFor(week, A.seasons);
    ground.style.fill = sea.tint;
    ground.style.opacity = String(sea.strength ?? 0.6);
    box.dataset.daytime = L.name;
    box.dataset.season = sea.name;
    const scene = document.getElementById("here-scene");
    if (scene) scene.dataset.daytime = L.name;
    const key = `${sea.name}:${week}:${day}`;
    if (key !== shown) {
      shown = key;
      kind = sea.weather || "none";
      amount = weatherFor(sea, week, day);
      particles(kind, Math.round((kind === "rain" ? A.rain_drops ?? 90 : A.snow_flakes ?? 70) * amount), P, drops);
      box.dataset.weather = amount ? kind : "dry";
    }
    wake();
    if (!box.dataset.ambient && box.clientWidth) {
      box.dataset.ambient = "drawn"; // from the next change on, the light crossfades
      requestAnimationFrame(() => requestAnimationFrame(() => { box.dataset.ambient = "live"; }));
    }
  }
  return { update };
}

function link() {
  if (document.querySelector('link[href="ambient.css"]')) return;
  const el = document.createElement("link");
  el.rel = "stylesheet";
  el.href = "ambient.css";
  document.head.append(el);
}
