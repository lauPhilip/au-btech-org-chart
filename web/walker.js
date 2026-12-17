// The player's token: a circle that walks the map. Tap or click a spot, a
// person or a room and it walks there through the doors; arrow keys or WASD
// walk it directly. Walking into a room tells the game where you are (it
// never moves time on: that is the office clock, web/clock.js), and reaching
// a person or thing opens what you can do there.
//
// The movement model follows Open Door's walk view: a route of points from
// web/walk.js, one small step per animation frame, keys that slide along
// walls, and a close-up that opens when the token arrives.

import { reducedMotion } from "./ui.js";
import { pct } from "./sitemap.js";
import { mainFloor, route, roomAt, slide, step, heldDirection, keyDirection, nearestWalkable, within } from "./walk.js";

let soundMod = null;
/** Play a sound from web/sound.js if it is there; silently do nothing if not. */
export async function sfx(name) {
  soundMod ??= import("./sound.js").catch(() => null);
  const s = await soundMod;
  try { s?.play?.(name); } catch { /* no sound is fine */ }
}

/** The quiet office hum, only on the map and only with sound on. */
export async function ambience(on) {
  soundMod ??= import("./sound.js").catch(() => null);
  const s = await soundMod;
  try { s?.setAmbience?.(Boolean(on && s.isEnabled?.())); } catch { /* fine */ }
}

/** How far down a room's floor the token stands on arriving: placed (a new
 *  game, a reload) and walked in. spots.js keeps people clear of both. */
export const ENTRY = [0.82, 0.78];

const rectAt = (P, p) => Object.values(P.rooms).find((r) =>
  p.x >= r.rect[0] && p.x <= r.rect[0] + r.rect[2] && p.y >= r.rect[1] && p.y <= r.rect[1] + r.rect[3])?.id ?? null;

export function createWalker(P, layers, stage, hooks) {
  let pos = { x: 0, y: 0 };
  let room = null;
  let target = null;
  let rest = [];
  let pending = null; // the spot to open on arrival
  let blocked = new Set();
  let frame = 0;
  let last = 0;
  let nearKeys = "";
  const held = new Set();

  function draw() {
    Object.assign(layers.token.style, pct(P, pos.x, pos.y));
    follow();
  }

  /** On small screens the map is wider than the screen: keep the token in view. */
  function follow() {
    if (!stage || stage.scrollWidth <= stage.clientWidth + 2) return;
    const box = layers.box;
    const px = (pos.x / P.width) * box.clientWidth;
    const py = (pos.y / P.height) * box.clientHeight;
    const { scrollLeft: sl, scrollTop: st, clientWidth: cw, clientHeight: ch } = stage;
    if (px < sl + cw * 0.25 || px > sl + cw * 0.75) stage.scrollLeft = px - cw / 2;
    if (stage.scrollHeight > ch + 2 && (py < st + ch * 0.25 || py > st + ch * 0.75)) stage.scrollTop = py - ch / 2;
  }

  function nearby() {
    const spots = hooks.spots().filter((s) => s.room === room);
    return within(spots, pos, P.reach);
  }

  function checkNear() {
    const list = nearby();
    const keys = list.map((s) => s.key).join(",");
    if (keys !== nearKeys) {
      nearKeys = keys;
      hooks.onNear(list);
    }
  }

  function enterCheck() {
    const r = roomAt(P, pos);
    if (r && r !== room) {
      room = r;
      hooks.onEnter(r);
    }
  }

  function arrive() {
    target = null;
    rest = [];
    checkNear();
    if (pending) {
      const key = pending;
      pending = null;
      if (nearby().some((s) => s.key === key)) hooks.onOpen(key);
      else hooks.onMissed?.(key);
    }
  }

  function tick(now) {
    frame = 0;
    const seconds = last ? (now - last) / 1000 : 0;
    last = now;
    const keys = heldDirection(held);
    const { at, arrived } = step(pos, target, keys, seconds, P.speed);
    pos = keys.dx || keys.dy ? slide(P, pos, at, blocked) : at;
    let done = arrived;
    if (arrived && rest.length) { target = rest.shift(); done = false; }
    draw();
    enterCheck();
    hooks.onMove?.(pos);
    if (done && (target || pending)) arrive();
    else if (held.size) checkNear();
    if (target || held.size) frame = requestAnimationFrame(tick);
    else { last = 0; checkNear(); }
  }

  function wake() {
    if (!frame) frame = requestAnimationFrame(tick);
  }

  /** Walk to a point in map units, through the doors. */
  function walkTo(x, y, open = null) {
    pending = open;
    const goal = { x, y };
    const locked = rectAt(P, goal);
    if (locked && blocked.has(locked)) hooks.onBlocked(locked);
    const path = route(P, pos, goal, blocked);
    showRing(path[path.length - 1]);
    if (reducedMotion()) {
      // No animation: jump from point to point, still noticing each room.
      for (const p of path) { pos = p; enterCheck(); }
      draw();
      arrive();
      hooks.onMove?.(pos);
      return;
    }
    sfx("step");
    target = path.shift();
    rest = path;
    wake();
  }

  function showRing(p) {
    const ring = layers.ring;
    ring.hidden = false;
    Object.assign(ring.style, pct(P, p.x, p.y));
    ring.classList.remove("pop");
    void ring.offsetWidth;
    ring.classList.add("pop");
  }

  function walkToRoom(id) {
    const [x, y, w, hh] = mainFloor(P.rooms[id]);
    walkTo(x + w / 2, y + hh * ENTRY[1]);
  }

  /** Walk to just beside a spot, on the side nearer the token, then open it. */
  function walkToSpot(key) {
    const s = hooks.spots().find((x) => x.key === key);
    if (!s) return;
    if (s.room === room && nearby().some((n) => n.key === key)) { hooks.onOpen(key); return; }
    if (blocked.has(s.room)) { walkTo(s.x, s.y); return; } // a locked room: walk up to its door
    const side = pos.x < s.x ? -1 : 1;
    const spot = nearestWalkable(P, { x: s.x + side * 44, y: s.y + 30 }, blocked);
    walkTo(spot.x, spot.y, key);
  }

  function stop() {
    held.clear();
    target = null;
    rest = [];
    pending = null;
  }

  /** Put the token in a room without walking (a new game, a reload). */
  function placeIn(id) {
    const [x, y, w, hh] = mainFloor(P.rooms[id]);
    pos = { x: x + w / 2, y: y + hh * ENTRY[0] };
    room = id;
    nearKeys = "";
    draw();
    checkNear();
  }

  function onKeyDown(e) {
    if (!hooks.active() || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest?.("input, textarea, select")) return;
    const k = e.key;
    if ((k === "e" || k === "E" || (k === "Enter" && e.target === stage)) && !e.repeat) {
      const first = nearby()[0];
      if (first) { e.preventDefault(); hooks.onOpen(first.key); }
      return;
    }
    if (!keyDirection(k)) return;
    e.preventDefault();
    held.add(k.length === 1 ? k.toLowerCase() : k);
    target = null;
    rest = [];
    pending = null;
    if (reducedMotion()) {
      const d = heldDirection([k]);
      pos = slide(P, pos, { x: pos.x + d.dx * 40, y: pos.y + d.dy * 40 }, blocked);
      held.clear();
      draw();
      enterCheck();
      checkNear();
      hooks.onMove?.(pos);
      return;
    }
    wake();
  }

  function onKeyUp(e) {
    held.delete(e.key.length === 1 ? e.key.toLowerCase() : e.key);
  }

  /** A tap or click on the floor: walk there. Taps on spots are handled by them. */
  function onClick(e) {
    if (!hooks.active()) return;
    const box = layers.box.getBoundingClientRect();
    const x = ((e.clientX - box.left) / box.width) * P.width;
    const y = ((e.clientY - box.top) / box.height) * P.height;
    walkTo(x, y);
  }

  document.addEventListener("keydown", onKeyDown);
  document.addEventListener("keyup", onKeyUp);
  window.addEventListener("blur", () => held.clear());
  layers.box.addEventListener("click", onClick);

  return {
    placeIn, walkTo, walkToRoom, walkToSpot, stop, nearby, checkNear,
    get room() { return room; },
    get pos() { return { ...pos }; },
    setBlocked(set) { blocked = set; },
    refresh() { nearKeys = null; draw(); checkNear(); }, // null: always repaint the prompt
  };
}
