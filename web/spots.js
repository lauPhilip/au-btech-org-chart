// The people and things on the map: colleagues, problem characters, the
// problem waiting in each room, the department heads and what you can
// inspect. Each is a "spot" with a key, a room and a place. When the world
// moves on, colleagues walk to their new room along the doors.

import { h, img, reducedMotion } from "./ui.js";
import { pct } from "./sitemap.js";
import { seats, route, dist, mainFloor } from "./walk.js";

const MOOD_WORD = { focused: "Focused", chatty: "Chatty", busy: "Busy", stressed: "Stressed" };
const MAX_BUBBLES = 2;

function hash(text) {
  let n = 0;
  for (const ch of text) n = (n * 31 + ch.charCodeAt(0)) >>> 0;
  return n;
}

const LOCK_BAND = 56; // map units at the bottom of a locked room kept free for its tag

function peopleIn(r) {
  return [
    ...r.people.map((p) => ({ key: `c:${p.id}`, kind: "person", id: p.id, name: p.name, portrait: p.portrait,
      disc: p.discipline.id, mood: p.mood, recruited: p.recruited })),
    ...(r.roamers || []).map((m) => ({ key: `r:${m.id}`, kind: "roamer", id: m.id, name: m.name,
      portrait: m.portrait, problem: m.problem })),
  ];
}

/** Everyone and everything on the map, from the campaign state. ``more``
 *  has the problems and heads with their pictures (bridge.catalog). */
export function spotModel(P, gs, more) {
  const problems = Object.fromEntries(more.problems.map((p) => [p.id, p]));
  const heads = Object.fromEntries(more.heads.map((x) => [x.id, x]));
  const out = [];
  for (const r of gs.map) {
    const room = P.rooms[r.id];
    if (!room) continue;
    const fixed = [];
    const fl = mainFloor(room);
    const put = (spot) => { out.push({ room: r.id, ...spot }); fixed.push(spot); };
    // A locked room shows its padlock tag along the bottom (sitemap.js). Nothing
    // there can be reached, so it shows only who is inside, standing clear of the tag.
    if (!r.open) {
      const shut = { ...room, floors: [[fl[0], fl[1], fl[2], Math.max(50, fl[3] - LOCK_BAND)]] };
      const inside = [...(r.head_ids || []).map((hid) => ({ key: `h:${hid}`, kind: "head", id: hid,
        name: heads[hid]?.name ?? hid, portrait: heads[hid]?.portrait })), ...peopleIn(r)];
      seats(shut, inside.length, [], 46).forEach((p, i) => out.push({ room: r.id, ...inside[i], ...p }));
      continue;
    }
    (r.problem_ids || []).forEach((pid, i) => {
      const [x, y] = room.spots?.problem ?? [fl[0] + 30, fl[1] + 30];
      put({ key: `p:${pid}`, kind: "problem", id: pid, x: x - i * 64, y, name: problems[pid]?.name ?? pid,
        portrait: problems[pid]?.portrait || problems[pid]?.scene, type: problems[pid]?.type?.id });
    });
    for (const hid of r.head_ids || []) {
      const [x, y] = room.spots?.head ?? [fl[0] + fl[2] - 30, fl[1] + 30];
      put({ key: `h:${hid}`, kind: "head", id: hid, x, y, name: heads[hid]?.name ?? hid, portrait: heads[hid]?.portrait });
    }
    for (const t of P.things.filter((t) => t.room === r.id)) {
      put({ key: `t:${t.id}`, kind: "thing", id: t.id, x: t.at[0], y: t.at[1], name: t.name });
    }
    const people = peopleIn(r);
    // Stable places: each person prefers the same place in a room.
    const places = seats(room, Math.max(people.length, 6), fixed);
    const taken = new Set();
    for (const p of people) {
      let i = hash(p.id) % places.length;
      while (taken.has(i)) i = (i + 1) % places.length;
      taken.add(i);
      out.push({ room: r.id, ...p, ...places[i] });
    }
  }
  return out;
}

function face(spot) {
  if (spot.kind === "thing") return h("span.spot-face.spot-thing", {}, h("span.spot-glyph", { "aria-hidden": "true" }));
  return h("span.spot-face", {}, img(spot.portrait, ""));
}

function build(spot, onTap) {
  const el = h(`button.spot.spot-${spot.kind}`, {
    type: "button", tabindex: "-1", "aria-hidden": "true",
    dataset: { key: spot.key, disc: spot.disc ?? "" },
    onclick: (e) => { e.stopPropagation(); onTap(spot.key); },
  }, face(spot),
  spot.kind === "problem" || spot.kind === "roamer" ? h("span.spot-flag", {}, "!") : null,
  spot.kind === "head" ? h("span.spot-flag.head", {}, "Head") : null,
  h("span.spot-seek", {}, "Looking for you"), h("span.spot-notice", { "aria-hidden": "true" }, "!"),
  h("span.spot-mood"), h("span.spot-name", {}, spot.name.split(",")[0]));
  return el;
}

/** Keep the spot layer in step with the model; animate people who moved. */
export function createSpots(P, layers, { onTap }) {
  const els = new Map();
  let current = new Map();
  const bubbles = [];

  function place(el, s) {
    Object.assign(el.style, pct(P, s.x, s.y));
  }

  function walkAnim(el, from, to, pace = 0.6) {
    if (reducedMotion() || !el.animate) return;
    const pts = [from, ...route(P, from, to)];
    let total = 0;
    for (let i = 1; i < pts.length; i++) total += dist(pts[i - 1], pts[i]);
    if (total < 2) return;
    let run = 0;
    const frames = pts.map((p, i) => {
      if (i) run += dist(pts[i - 1], p);
      return { ...pct(P, p.x, p.y), offset: run / total };
    });
    el.animate(frames, { duration: Math.min(2600, Math.max(500, (total / P.speed) * 1000 * pace)), easing: "ease-in-out" });
  }

  function sync(model, here, seeker = null) {
    const next = new Map(model.map((s) => [s.key, s]));
    for (const [key, el] of els) {
      if (next.has(key)) continue;
      els.delete(key);
      el.classList.add("leaving");
      setTimeout(() => el.remove(), reducedMotion() ? 0 : 400);
    }
    for (const s of model) {
      let el = els.get(s.key);
      const before = current.get(s.key);
      if (!el) {
        el = build(s, onTap);
        els.set(s.key, el);
        layers.spots.append(el);
      } else if (before && (before.x !== s.x || before.y !== s.y)) {
        walkAnim(el, before, s);
      }
      place(el, s);
      el.dataset.mood = s.mood ?? "";
      el.classList.toggle("mine", Boolean(s.recruited));
      el.classList.toggle("inroom", s.room === here);
      el.classList.toggle("seeking", s.key === seeker);
      el.querySelector(".spot-mood").title = MOOD_WORD[s.mood] ?? "";
    }
    current = next;
  }

  function near(keys) {
    for (const [key, el] of els) el.classList.toggle("near", keys.includes(key));
  }

  /** Show a short speech bubble over a person: at most two at a time. */
  function say(idOrKey, text, ms = 5200) {
    const key = current.has(idOrKey) ? idOrKey : [`c:${idOrKey}`, `r:${idOrKey}`].find((k) => current.has(k));
    const s = key && current.get(key);
    if (!s || !text || bubbles.some((b) => b.key === key)) return false;
    if (bubbles.length >= MAX_BUBBLES) bubbles.shift().el.remove();
    const el = h("p.bubble", { style: pct(P, s.x, s.y), dataset: { key } }, text);
    if (s.x > P.width * 0.8) el.classList.add("left");
    if (s.x < P.width * 0.15) el.classList.add("right");
    layers.bubbles.append(el);
    const entry = { key, el };
    bubbles.push(entry);
    setTimeout(() => {
      el.classList.add("leaving");
      setTimeout(() => { el.remove(); const i = bubbles.indexOf(entry); if (i >= 0) bubbles.splice(i, 1); }, 400);
    }, ms);
    return true;
  }

  /** Someone noticed you: a quick cue over their head, then they walk over. */
  function notice(key) {
    els.get(key)?.classList.add("noticed");
  }

  function approach(key, to) {
    const el = els.get(key);
    const s = current.get(key);
    if (!el || !s) return;
    walkAnim(el, s, to, 1.4);
    place(el, to);
    el.classList.add("visiting");
  }

  /** The visit is over: back to their place in the room. */
  function release(key, from) {
    const el = els.get(key);
    const s = current.get(key);
    if (!el) return;
    el.classList.remove("noticed", "visiting");
    if (!s) return;
    if (from) walkAnim(el, from, s);
    place(el, s);
  }

  return { sync, near, say, notice, approach, release, get: (key) => current.get(key), all: () => [...current.values()] };
}
