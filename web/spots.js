// The people and things on the map: colleagues, problem characters, the
// problem waiting in each room, the department heads and what you can
// inspect. Each is a "spot" with a key, a room and a place. Everyone keeps
// their own place in a room (walk.js assignSeats), so people coming and going
// never reshuffle the others. When the office clock moves the world on,
// whoever changed room walks there along the doors, a few at a time; between
// slots people stand still or take a small idle step, which is only for show.

import { h, img, reducedMotion } from "./ui.js";
import { pct } from "./sitemap.js";
import { ENTRY } from "./walker.js";
import { places, assignSeats, seatAt, drift, walkable, roomAt, route, dist, mainFloor, declutter } from "./walk.js";

const MOOD_WORD = { focused: "Focused", chatty: "Chatty", busy: "Busy", stressed: "Stressed" };
const MAX_BUBBLES = 2;

const LOCK_BAND = 44; // map units at the bottom of a locked room kept free for its tag
// Room between people, in map units: with portraits at 2.8% of the map's width
// (walk.css), or at their smallest size on a small map, rings never touch.
// Who stands in a locked room is drawn a little smaller (walk.css .shut).
const GAP = 60;
const SHUT_GAP = 48;
const SQUEEZE = 44;

/** Where the player's token stands on walking into a room (walker.js placeIn
 *  and walkToRoom): kept free, so nobody stands on top of the player. */
const entry = (fl) => ENTRY.map((f) => ({ x: fl[0] + fl[2] / 2, y: fl[1] + fl[3] * f }));

function peopleIn(r, sick = {}) {
  return [
    ...r.people.map((p) => ({ key: `c:${p.id}`, kind: "person", id: p.id, name: p.name, portrait: p.portrait,
      disc: p.discipline.id, mood: p.mood, recruited: p.recruited, sick: Boolean(sick[p.id]) })),
    ...(r.roamers || []).map((m) => ({ key: `r:${m.id}`, kind: "roamer", id: m.id, name: m.name,
      portrait: m.portrait, problem: m.problem })),
  ];
}

const SEATS = new Map(); // room -> { spot key -> place index }: who stands where

/** Put ``list`` on stable places from ``pool``, remembering them under ``key``.
 *  Newcomers prefer the first ``prefer`` places. */
function seat(out, memory, key, room, pool, list, extra = {}, prefer = 10) {
  const at = assignSeats(pool.length, list.map((p) => p.key), memory.get(key), Math.min(prefer, 10));
  memory.set(key, at);
  for (const p of list) out.push({ room, ...p, ...seatAt(pool, at[p.key]), ...extra });
}

/** Everyone and everything on the map, from the campaign state. ``more``
 *  has the problems and heads with their pictures (bridge.catalog). */
export function spotModel(P, gs, more, memory = SEATS) {
  const problems = Object.fromEntries(more.problems.map((p) => [p.id, p]));
  const heads = Object.fromEntries(more.heads.map((x) => [x.id, x]));
  const sick = gs.squad?.sick || {}; // off sick after a shock (org_chart/shocks.py): shown, not in the squad
  const out = [];
  for (const r of gs.map) {
    const room = P.rooms[r.id];
    if (!room) continue;
    const fl = mainFloor(room);
    const put = (spot) => out.push({ room: r.id, ...spot });
    // A locked room shows its padlock tag along the bottom (sitemap.js). Nothing
    // there can be reached, so it shows only who is inside, standing clear of the tag.
    if (!r.open) {
      const shut = { ...room, floors: [[fl[0], fl[1], fl[2], Math.max(50, fl[3] - LOCK_BAND)]] };
      const inside = [...(r.head_ids || []).map((hid) => ({ key: `h:${hid}`, kind: "head", id: hid,
        name: heads[hid]?.name ?? hid, portrait: heads[hid]?.portrait })), ...peopleIn(r, sick)];
      seat(out, memory, `${r.id}#shut`, r.id, places(shut, [], SHUT_GAP), inside, { shut: true });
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
    const shown = new Set(gs.product?.spots || []); // product things show when web/product.py lists them
    for (const t of P.things.filter((t) => t.room === r.id && (!t.product || shown.has(t.id)))) {
      put({ key: `t:${t.id}`, kind: "thing", id: t.id, x: t.at[0], y: t.at[1], name: t.name,
        use: t.desk ? "desk" : t.present ? "lectern" : t.product ? `product-${t.product}` : "", flag: productFlag(t, gs) });
    }
    // Keep clear of where a problem or head would stand even when there is
    // none, so the places never change with what the room holds today.
    const marks = Object.values(room.spots || {}).map(([x, y]) => ({ x, y }));
    const avoid = [...marks, ...marks.map((m) => ({ x: m.x - 64, y: m.y })),
      ...P.things.filter((t) => t.room === r.id).map((t) => ({ x: t.at[0], y: t.at[1] })), ...entry(fl)];
    // A crowded room squeezes people in between the usual places, never on
    // top of each other; the usual places come first, so nobody moves.
    const usual = places(room, avoid, GAP);
    const squeeze = places(room, avoid, SQUEEZE).filter((p) => usual.every((q) => dist(p, q) >= SQUEEZE - 4));
    seat(out, memory, r.id, r.id, [...usual, ...squeeze], peopleIn(r, sick), {}, usual.length);
  }
  return out;
}

/** A marker on a product thing that wants the player: no brief yet, a decision, a visitor. */
function productFlag(t, gs) {
  const p = gs.product;
  if (!p) return "";
  if (t.product === "board") return !p.brief ? "Brief" : p.decision ? "Decide" : "";
  return t.product === "customer" ? "!" : "";
}

function face(spot) {
  if (spot.kind === "thing") return h("span.spot-face.spot-thing", {}, h("span.spot-glyph", { "aria-hidden": "true" }));
  return h("span.spot-face", {}, img(spot.portrait, ""));
}

function build(spot, onTap) {
  const el = h(`button.spot.spot-${spot.kind}`, {
    type: "button", tabindex: "-1", "aria-hidden": "true",
    dataset: { key: spot.key, disc: spot.disc ?? "", use: spot.use ?? "" },
    onclick: (e) => { e.stopPropagation(); onTap(spot.key); },
  }, face(spot),
  spot.kind === "problem" || spot.kind === "roamer" ? h("span.spot-flag", {}, "!") : null,
  spot.kind === "head" ? h("span.spot-flag.head", {}, "Head") : null,
  spot.kind === "thing" ? h("span.spot-flag.spot-pflag", { hidden: true }) : null,
  h("span.spot-seek", {}, "Looking for you"), h("span.spot-notice", { "aria-hidden": "true" }, "!"),
  h("span.spot-mood"), h("span.spot-sick", {}, "Off sick"), h("span.spot-name", {}, spot.name.split(",")[0]));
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

  const C = P.clock || {};
  const moving = new Map(); // key -> when their walk ends (ms)
  const offsets = new Map(); // key -> a small idle step from their place, map units

  /** Walk ``el`` from one place to another along the doors. ``delay`` holds
   *  them at the start for a moment, so not everyone sets off at once. */
  function walkAnim(el, from, to, pace = 0.6, delay = 0, cap = 2600) {
    if (reducedMotion() || !el.animate) return 0;
    const pts = [from, ...route(P, from, to)];
    let total = 0;
    for (let i = 1; i < pts.length; i++) total += dist(pts[i - 1], pts[i]);
    if (total < 2) return 0;
    let run = 0;
    const frames = pts.map((p, i) => {
      if (i) run += dist(pts[i - 1], p);
      return { ...pct(P, p.x, p.y), offset: run / total };
    });
    el.getAnimations?.().forEach((a) => a.cancel());
    const duration = Math.min(cap, Math.max(500, (total / P.speed) * 1000 * pace));
    el.animate(frames, { duration, delay, fill: "backwards", easing: "ease-in-out" });
    return delay + duration;
  }

  function still(el, key) {
    offsets.delete(key);
    el.style.translate = "";
  }

  /** ``animate`` is true only after a slot of the office clock: whoever
   *  changed place walks there, a few at a time at a calm pace. Anything
   *  else (a reload, the return from an encounter) puts people straight in place. */
  function sync(model, here, seeker = null, animate = false) {
    const next = new Map(model.map((s) => [s.key, s]));
    for (const [key, el] of els) {
      if (next.has(key)) continue;
      els.delete(key);
      el.classList.add("leaving");
      setTimeout(() => el.remove(), reducedMotion() ? 0 : 400);
    }
    let order = 0;
    for (const s of model) {
      let el = els.get(s.key);
      const before = current.get(s.key);
      if (!el) {
        el = build(s, onTap);
        els.set(s.key, el);
        layers.spots.append(el);
      } else if (before && (before.x !== s.x || before.y !== s.y)) {
        const from = { x: before.x + (offsets.get(s.key)?.x ?? 0), y: before.y + (offsets.get(s.key)?.y ?? 0) };
        still(el, s.key);
        const ms = animate ? walkAnim(el, from, s, C.walk_pace ?? 2, order++ * (C.stagger ?? 0.8) * 1000, 12000) : 0;
        if (ms) moving.set(s.key, performance.now() + ms);
      }
      place(el, s);
      el.dataset.mood = s.mood ?? "";
      el.classList.toggle("mine", Boolean(s.recruited));
      el.classList.toggle("inroom", s.room === here);
      el.classList.toggle("shut", Boolean(s.shut));
      el.classList.toggle("sick", Boolean(s.sick));
      el.classList.toggle("seeking", s.key === seeker);
      el.querySelector(".spot-mood").title = MOOD_WORD[s.mood] ?? "";
      const flag = el.querySelector(".spot-pflag"); // a product thing that wants the player
      if (flag) { flag.textContent = s.flag || ""; flag.hidden = !s.flag; }
    }
    current = next;
    tidyNames();
    const settle = Math.max(0, ...[...els.keys()].map(isMoving));
    if (settle) setTimeout(tidyNames, settle + 50); // again once everyone stands still
  }

  /** How many ms until ``key`` arrives where they are going: 0 when standing. */
  const isMoving = (key) => Math.max(0, (moving.get(key) ?? 0) - performance.now());

  /** Now and then one person takes a small step, or steps back to their
   *  place. Only for show: the game reads their place, never the step. */
  function idle(token) {
    if (reducedMotion()) return;
    const people = [...current.values()].filter((s) => (s.kind === "person" || s.kind === "roamer")
      && !s.shut && !isMoving(s.key) && !els.get(s.key)?.classList.contains("visiting"));
    const s = people[Math.floor(Math.random() * people.length)];
    if (!s) return;
    const el = els.get(s.key);
    if (offsets.has(s.key) && Math.random() < 0.5) { still(el, s.key); return; }
    const others = [...current.values()].filter((o) => o.key !== s.key)
      .map((o) => ({ x: o.x + (offsets.get(o.key)?.x ?? 0), y: o.y + (offsets.get(o.key)?.y ?? 0) }));
    if (token) others.push(token);
    const ok = (p) => walkable(P, p.x, p.y) && roomAt(P, p) === s.room;
    const off = drift(s, others, { radius: C.idle_radius ?? 10, gap: 48, ok });
    if (!off) return;
    offsets.set(s.key, off);
    const unit = layers.box.clientWidth / P.width;
    el.style.translate = `${off.x * unit}px ${off.y * unit}px`;
    tidyNames();
  }

  function near(keys) {
    for (const [key, el] of els) el.classList.toggle("near", keys.includes(key));
    tidyNames();
  }

  /** Names that would sit on each other give way (walk.js declutter); the
   *  person you are next to, then whoever came over, keeps theirs. Hover shows a hidden one. */
  function tidyNames() {
    const rank = (el) => (el.classList.contains("near") ? 0 : el.classList.contains("visiting") ? 1 : 2);
    const shown = [...els.values()].filter((el) => { el.classList.remove("hush"); return !el.classList.contains("leaving")
      && el.querySelector(".spot-name").offsetParent !== null; }).sort((a, b) => rank(a) - rank(b));
    declutter(shown.map((el) => el.querySelector(".spot-name").getBoundingClientRect()))
      .forEach((i) => shown[i].classList.add("hush"));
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
    still(el, key);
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

  return { sync, near, say, notice, approach, release, idle, tidyNames, moving: isMoving,
    get: (key) => current.get(key), all: () => [...current.values()] };
}
