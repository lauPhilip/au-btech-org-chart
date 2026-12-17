// Walking on the site map: pure geometry, no DOM, so it runs under `node --test`.
//
// Like Open Door's walking.ts: every room is one or more rectangles of floor,
// everything between rooms is wall, and a door is a small rectangle that
// bridges the wall between two rooms. A straight line inside one room is always free, so a
// route is a list of points: through each door in turn, then to the goal.
// Locked rooms are left out of the floor, so nobody walks into or through them.

const inside = (r, x, y) => x >= r[0] && x <= r[0] + r[2] && y >= r[1] && y <= r[1] + r[3];
export const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const clampTo = (r, p) => ({ x: Math.min(r[0] + r[2], Math.max(r[0], p.x)),
  y: Math.min(r[1] + r[3], Math.max(r[1], p.y)) });

/** Turn the floor plan data into regions (rectangles of floor, a room may
 *  have several) and passages between them: doors between rooms, and the
 *  overlap of two rectangles of the same room. */
export function prepare(plan) {
  const half = (plan.door ?? 72) / 2;
  const rooms = {};
  const regions = [];
  for (const [id, r] of Object.entries(plan.rooms)) {
    rooms[id] = { ...r, id, floors: r.floor };
    r.floor.forEach((rect, i) => regions.push({ key: `${id}#${i}`, room: id, rect }));
  }
  const nearestRegion = (room, p) => regions.filter((g) => g.room === room)
    .sort((g1, g2) => dist(clampTo(g1.rect, p), p) - dist(clampTo(g2.rect, p), p))[0];
  const passages = [];
  for (const [a, b, x, y] of plan.doors) {
    if (!rooms[a] || !rooms[b]) throw new Error(`door between unknown rooms ${a} and ${b}`);
    const at = { x, y };
    const A = nearestRegion(a, at).rect;
    const B = nearestRegion(b, at).rect;
    let rect;
    if (A[1] + A[3] <= B[1] || B[1] + B[3] <= A[1]) {
      const top = Math.min(A[1] + A[3], B[1] + B[3]);
      const bottom = Math.max(A[1], B[1]);
      rect = [x - half, top, 2 * half, bottom - top];
    } else if (A[0] + A[2] <= B[0] || B[0] + B[2] <= A[0]) {
      const left = Math.min(A[0] + A[2], B[0] + B[2]);
      const right = Math.max(A[0], B[0]);
      rect = [left, y - half, right - left, 2 * half];
    } else {
      throw new Error(`the floors of ${a} and ${b} overlap at their door`);
    }
    passages.push({ door: true, a, b, ra: nearestRegion(a, at).key, rb: nearestRegion(b, at).key, rect, at,
      horizontal: rect[2] > rect[3] });
  }
  for (let i = 0; i < regions.length; i++) {
    for (let j = i + 1; j < regions.length; j++) {
      const [g, k] = [regions[i], regions[j]];
      if (g.room !== k.room) continue;
      const x0 = Math.max(g.rect[0], k.rect[0]);
      const y0 = Math.max(g.rect[1], k.rect[1]);
      const x1 = Math.min(g.rect[0] + g.rect[2], k.rect[0] + k.rect[2]);
      const y1 = Math.min(g.rect[1] + g.rect[3], k.rect[1] + k.rect[3]);
      if (x1 <= x0 || y1 <= y0) continue;
      passages.push({ door: false, a: g.room, b: g.room, ra: g.key, rb: k.key,
        rect: [x0, y0, x1 - x0, y1 - y0], at: { x: (x0 + x1) / 2, y: (y0 + y1) / 2 } });
    }
  }
  return { ...plan, rooms, regions, passages, doors: passages.filter((p) => p.door) };
}

const openRegions = (P, blocked) => P.regions.filter((g) => !blocked.has(g.room));
const passable = (d, blocked) => !blocked.has(d.a) && !blocked.has(d.b);

/** Can the player stand here? */
export function walkable(P, x, y, blocked = new Set()) {
  return openRegions(P, blocked).some((g) => inside(g.rect, x, y))
    || P.doors.some((d) => passable(d, blocked) && inside(d.rect, x, y));
}

const regionAt = (P, p, blocked = new Set()) => openRegions(P, blocked).find((g) => inside(g.rect, p.x, p.y)) ?? null;

/** The room whose floor holds this point, or null in a doorway or a wall. */
export function roomAt(P, p) {
  return regionAt(P, p)?.room ?? null;
}

function nearestRegion(P, p, blocked) {
  let best = null;
  let gap = Infinity;
  for (const g of openRegions(P, blocked)) {
    const d = dist(clampTo(g.rect, p), p);
    if (d < gap) { best = g; gap = d; }
  }
  return best;
}

/** The closest place the player can stand: where a tap on a wall ends up. */
export function nearestWalkable(P, p, blocked = new Set()) {
  if (walkable(P, p.x, p.y, blocked)) return { x: p.x, y: p.y };
  const g = nearestRegion(P, p, blocked);
  return g ? clampTo(g.rect, p) : { x: p.x, y: p.y };
}

/** The points to walk through, in order, to get from one place to another by
 *  way of the doors. The last point is the goal (moved onto open floor). */
export function route(P, from, to, blocked = new Set()) {
  const goal = nearestWalkable(P, to, blocked);
  const start = (regionAt(P, from, blocked) ?? nearestRegion(P, from, blocked))?.key;
  const end = (regionAt(P, goal, blocked) ?? nearestRegion(P, goal, blocked))?.key;
  if (!start || !end || start === end) return [goal];
  const rect = Object.fromEntries(P.regions.map((g) => [g.key, g.rect]));
  const side = (d, key) => clampTo(rect[key], d.at);
  // Dijkstra over "came through passage i into region r".
  const best = new Map();
  const queue = [{ key: start, at: from, cost: 0, path: [] }];
  while (queue.length) {
    queue.sort((a, b) => a.cost - b.cost);
    const cur = queue.shift();
    if (cur.key === end) return [...cur.path, goal];
    for (const d of P.passages) {
      if (!passable(d, blocked) || (d.ra !== cur.key && d.rb !== cur.key)) continue;
      const next = d.ra === cur.key ? d.rb : d.ra;
      const exit = side(d, cur.key);
      const enter = side(d, next);
      const cost = cur.cost + dist(cur.at, exit) + dist(exit, enter);
      if (cost >= (best.get(next) ?? Infinity)) continue;
      best.set(next, cost);
      queue.push({ key: next, at: enter, cost, path: [...cur.path, exit, enter] });
    }
  }
  return [nearestWalkable(P, from, blocked)];
}

/** The rooms a route walks into, in order (not counting the one it starts in). */
export function roomsOnRoute(P, from, points) {
  const out = [];
  let here = roomAt(P, from);
  for (const p of points) {
    const r = roomAt(P, p);
    if (r && r !== here) { out.push(r); here = r; }
  }
  return out;
}

/** Move a little at a time and slide along walls instead of stopping dead. */
export function slide(P, from, to, blocked = new Set()) {
  const pieces = Math.max(1, Math.ceil(dist(from, to) / 4));
  const dx = (to.x - from.x) / pieces;
  const dy = (to.y - from.y) / pieces;
  let at = from;
  for (let i = 0; i < pieces; i++) {
    if (walkable(P, at.x + dx, at.y + dy, blocked)) at = { x: at.x + dx, y: at.y + dy };
    else if (dx && walkable(P, at.x + dx, at.y, blocked)) at = { x: at.x + dx, y: at.y };
    else if (dy && walkable(P, at.x, at.y + dy, blocked)) at = { x: at.x, y: at.y + dy };
    else break;
  }
  return at;
}

const KEYS = { ArrowUp: [0, -1], ArrowDown: [0, 1], ArrowLeft: [-1, 0], ArrowRight: [1, 0],
  w: [0, -1], s: [0, 1], a: [-1, 0], d: [1, 0] };

/** The direction for a key, or null. WASD works with Caps Lock too. */
export function keyDirection(key) {
  const d = KEYS[key] ?? KEYS[String(key).toLowerCase()];
  return d ? { dx: d[0], dy: d[1] } : null;
}

/** The combined direction of the keys held down, scaled to length 1. */
export function heldDirection(keys) {
  let dx = 0;
  let dy = 0;
  for (const k of keys) {
    const d = keyDirection(k);
    if (d) { dx += d.dx; dy += d.dy; }
  }
  const len = Math.hypot(dx, dy);
  return len ? { dx: dx / len, dy: dy / len } : { dx: 0, dy: 0 };
}

/** One frame of walking: along the keys if any are held, else toward the
 *  target. A long frame (a tab in the background) never jumps far. */
export function step(from, target, keys, seconds, speed) {
  const d = speed * Math.min(seconds, 0.1);
  if (keys.dx || keys.dy) return { at: { x: from.x + keys.dx * d, y: from.y + keys.dy * d }, arrived: false };
  if (!target) return { at: from, arrived: true };
  const gap = dist(from, target);
  if (gap <= d) return { at: { x: target.x, y: target.y }, arrived: true };
  return { at: { x: from.x + ((target.x - from.x) / gap) * d, y: from.y + ((target.y - from.y) / gap) * d },
    arrived: false };
}

/** A room's largest rectangle of floor. */
export const mainFloor = (room) => [...room.floors].sort((a, b) => b[2] * b[3] - a[2] * a[3])[0];

/** Every place a person can stand in a room: a grid on its largest floor,
 *  nearest the middle first, keeping clear of the room's fixed spots and things. */
export function places(room, avoid = [], gap = 54) {
  const [x, y, w, h] = mainFloor(room);
  const mid = { x: x + w / 2, y: y + h / 2 };
  const cols = Math.max(1, Math.floor((w - 20) / gap));
  const rows = Math.max(1, Math.floor((h - 20) / gap));
  const ox = x + (w - (cols - 1) * gap) / 2;
  const oy = y + (h - (rows - 1) * gap) / 2;
  const grid = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) grid.push({ x: ox + c * gap, y: oy + r * gap });
  }
  const clear = grid.filter((p) => avoid.every((a) => dist(a, p) >= gap * 0.8));
  return (clear.length ? clear : grid).sort((a, b) => dist(a, mid) - dist(b, mid));
}

/** Places for ``n`` people in a room. More people than places: the extras
 *  stand a little off the places already taken. */
export function seats(room, n, avoid = [], gap = 54) {
  const all = places(room, avoid, gap);
  const pool = all.length >= n ? all : places(room, [], gap);
  return Array.from({ length: n }, (_, i) => lapped(pool, i));
}

const lapped = (pool, i) => {
  const p = pool[i % pool.length];
  const lap = Math.floor(i / pool.length);
  return { x: p.x + lap * 14, y: p.y + lap * 10 };
};

export function hash(text) {
  let n = 0;
  for (const ch of text) n = (n * 31 + ch.charCodeAt(0)) >>> 0;
  return n;
}

/** Stable places in a room: who stands where never depends on who else is
 *  there or in what order. Everyone keeps the place they had (``previous``,
 *  id -> index); a newcomer takes their own preferred place (a hash of their
 *  id among the ``prefer`` places nearest the middle) or the next free one.
 *  Returns id -> index; an index past the places means a second lap. */
export function assignSeats(count, ids, previous = {}, prefer = 10) {
  const out = {};
  const taken = new Set();
  const sorted = [...ids].sort();
  for (const id of sorted) {
    const i = previous[id];
    if (Number.isInteger(i) && i < count && !taken.has(i)) { out[id] = i; taken.add(i); }
  }
  for (const id of sorted) {
    if (id in out) continue;
    let i = hash(id) % Math.max(1, Math.min(count, prefer));
    for (let k = 0; k < count && taken.has(i); k++) i = (i + 1) % count;
    while (taken.has(i)) i += 1; // every place is taken: stand off one
    out[id] = i;
    taken.add(i);
  }
  return out;
}

/** The point for place ``i`` of ``pool`` (``assignSeats``' index). */
export const seatAt = (pool, i) => lapped(pool, i);

/** A small, calm step for someone standing in a room: a new offset from
 *  their place of at most ``radius``, kept on ``ok`` floor and at least
 *  ``gap`` from everyone else (``others``: where they stand now). Null when
 *  there is no room to move. ``rand`` is Math.random or a test's dice. */
export function drift(home, others, { radius = 10, gap = 48, ok = () => true, rand = Math.random } = {}) {
  for (let tries = 0; tries < 6; tries++) {
    const a = rand() * Math.PI * 2;
    const r = radius * (0.4 + 0.6 * rand());
    const off = { x: Math.round(Math.cos(a) * r), y: Math.round(Math.sin(a) * r) };
    const at = { x: home.x + off.x, y: home.y + off.y };
    if (ok(at) && others.every((o) => dist(o, at) >= gap)) return off;
  }
  return null;
}

/** Spots within reach of a point, nearest first. */
export function within(spots, p, reach) {
  return spots.map((s) => ({ s, d: dist(s, p) })).filter((e) => e.d <= reach)
    .sort((a, b) => a.d - b.d).map((e) => e.s);
}

/** Which name labels to hide so that none overlap: ``labels`` are
 *  {left, top, right, bottom} boxes in order of priority (the person you are
 *  next to first). A label stays only if it clears every label kept before it.
 *  Returns the indices to hide. Nobody moves; only names give way. */
export function declutter(labels, pad = 2) {
  const kept = [], hide = [];
  const hits = (a, b) => a.left < b.right + pad && b.left < a.right + pad && a.top < b.bottom + pad && b.top < a.bottom + pad;
  labels.forEach((r, i) => (kept.some((k) => hits(r, k)) ? hide.push(i) : kept.push(r)));
  return hide;
}
