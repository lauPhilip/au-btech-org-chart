// Tests for web/walk.js: run with `node --test web/test/`.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { mainFloor, prepare, walkable, roomAt, route, roomsOnRoute, slide, step, heldDirection, seats, within, nearestWalkable } from "../walk.js";

const plan = JSON.parse(readFileSync(new URL("../floorplan.json", import.meta.url)));
const P = prepare(plan);
const mid = (id) => { const [x, y, w, h] = mainFloor(P.rooms[id]); return { x: x + w / 2, y: y + h / 2 }; };

/** Walk a route in small steps and check every step stays on open floor. */
function walkIt(from, points, blocked = new Set()) {
  let at = from;
  for (const target of points) {
    for (let i = 0; i < 10000; i++) {
      const { at: next, arrived } = step(at, target, { dx: 0, dy: 0 }, 0.02, plan.speed);
      assert.ok(walkable(P, next.x, next.y, blocked), `stepped into a wall at ${next.x},${next.y}`);
      at = next;
      if (arrived) break;
    }
  }
  return at;
}

test("every room's middle is open floor", () => {
  for (const id of Object.keys(P.rooms)) assert.equal(roomAt(P, mid(id)), id);
});

test("a route goes through doors, never through walls", () => {
  for (const a of Object.keys(P.rooms)) {
    for (const b of Object.keys(P.rooms)) {
      const end = walkIt(mid(a), route(P, mid(a), mid(b)));
      assert.equal(roomAt(P, end), b, `${a} to ${b}`);
    }
  }
});

test("reception to the boardroom walks into the rooms between", () => {
  const points = route(P, mid("reception"), mid("boardroom"));
  const rooms = roomsOnRoute(P, mid("reception"), points);
  assert.equal(rooms.at(-1), "boardroom");
  assert.ok(rooms.length >= 3 && rooms.length <= 4);
});

test("locked rooms are walked around, and never entered", () => {
  const blocked = new Set(["server_room", "data_corner", "sales_floor", "finance_office", "boardroom"]);
  const points = route(P, mid("reception"), mid("factory_floor"), blocked);
  const rooms = roomsOnRoute(P, mid("reception"), points);
  assert.deepEqual(rooms, ["open_office", "factory_floor"]);
  walkIt(mid("reception"), points, blocked);
  const stop = route(P, mid("open_office"), mid("server_room"), blocked).at(-1);
  assert.notEqual(roomAt(P, stop), "server_room");
  assert.ok(walkable(P, stop.x, stop.y, blocked));
});

test("keys slide along a wall instead of passing through it", () => {
  const start = { x: mid("reception").x + 50, y: mid("reception").y };
  const up = { x: start.x, y: start.y - 400 }; // the wall to the sales floor, away from the door
  const at = slide(P, start, up);
  assert.equal(roomAt(P, at), "reception");
  assert.deepEqual(heldDirection(["ArrowUp", "w"]), { dx: 0, dy: -1 });
  assert.deepEqual(heldDirection(["a", "d"]), { dx: 0, dy: 0 });
});

test("the open office is L-shaped, and a walk round its corner stays on the floor", () => {
  const from = { x: 300, y: 600 }; // the bottom of the open office
  const to = { x: 620, y: 300 }; // the strip by the factory door
  const points = route(P, from, to);
  assert.ok(points.length >= 2);
  assert.equal(roomAt(P, walkIt(from, points)), "open_office");
});

test("a tap on a wall ends on the nearest floor", () => {
  const p = nearestWalkable(P, { x: 400, y: 200 });
  assert.ok(walkable(P, p.x, p.y));
});

test("seats keep clear of spots and fit a full canteen", () => {
  const canteen = P.rooms.canteen;
  const spots = [{ x: 1205, y: 520 }];
  const twelve = seats(canteen, 12, spots);
  assert.equal(twelve.length, 12);
  for (const s of twelve) assert.equal(roomAt(P, s), "canteen");
  const few = seats(P.rooms.meeting_room, 3, [{ x: 505, y: 180 }]);
  for (const s of few) assert.ok(Math.hypot(s.x - 505, s.y - 180) >= 40);
});

test("within finds the nearest spots in reach", () => {
  const spots = [{ id: "a", x: 0, y: 0 }, { id: "b", x: 50, y: 0 }, { id: "c", x: 500, y: 0 }];
  assert.deepEqual(within(spots, { x: 40, y: 0 }, 82).map((s) => s.id), ["b", "a"]);
});
