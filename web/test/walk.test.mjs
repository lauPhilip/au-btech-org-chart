// Tests for web/walk.js: run with `node --test web/test/`.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { mainFloor, prepare, walkable, roomAt, route, roomsOnRoute, slide, step, heldDirection, seats, within, nearestWalkable,
  places, assignSeats, seatAt, drift, dist, declutter } from "../walk.js";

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

test("places in a room stay put when people come and go", () => {
  const pool = places(P.rooms.open_office, [{ x: 300, y: 600 }]);
  const crew = ["nadia", "kasper", "freja", "lin", "rasmus"];
  const first = assignSeats(pool.length, crew);
  assert.equal(new Set(Object.values(first)).size, crew.length);
  // Without memory, the order people are listed in does not matter.
  assert.deepEqual(assignSeats(pool.length, [...crew].reverse()), first);
  // Someone arrives, someone leaves: everyone else keeps their place.
  const more = assignSeats(pool.length, [...crew, "amira", "mikkel"], first);
  for (const id of crew) assert.equal(more[id], first[id], `${id} moved when others arrived`);
  const fewer = assignSeats(pool.length, ["lin", "freja"], more);
  assert.equal(fewer.lin, first.lin);
  assert.equal(fewer.freja, first.freja);
  // A newcomer whose place is taken takes another free one; nobody is moved for them.
  const full = assignSeats(3, ["a", "b", "c", "d"], { a: 0, b: 1, c: 2 });
  assert.deepEqual([full.a, full.b, full.c], [0, 1, 2]);
  assert.equal(full.d, 3);
  assert.ok(dist(seatAt(pool.slice(0, 3), 3), seatAt(pool.slice(0, 3), 0)) > 10);
});

test("idle steps are small, stay on the floor and keep clear of others", () => {
  const home = { x: 1200, y: 570 };
  let n = 0;
  const rand = () => ((n = (n * 9301 + 49297) % 233280) / 233280);
  const ok = (p) => roomAt(P, p) === "canteen";
  for (let i = 0; i < 50; i++) {
    const off = drift(home, [{ x: 1250, y: 570 }], { radius: 10, gap: 40, ok, rand });
    if (!off) continue;
    const at = { x: home.x + off.x, y: home.y + off.y };
    assert.ok(Math.hypot(off.x, off.y) <= 10.5 && ok(at) && dist(at, { x: 1250, y: 570 }) >= 40);
  }
  assert.equal(drift(home, [home], { gap: 40, rand }), null);
});

test("the office clock counts only active time and stops at the end of the week", async () => {
  const { clockStep } = await import("../clock.js");
  let t = { elapsed: 0, fire: false };
  const fired = [];
  for (let i = 0; i < 50; i++) {
    t = clockStep(t.elapsed, 0.25, { paused: i >= 10 && i < 30, stopped: false, seconds: 3 });
    if (t.fire) fired.push(i);
  }
  assert.deepEqual(fired, [31, 43]); // 12 active steps of a quarter second per slot, none while paused
  assert.deepEqual(clockStep(2.9, 0.25, { paused: false, stopped: true, seconds: 3 }), { elapsed: 0, fire: false });
});

test("people keep clear of each other and of where the player walks in", async () => {
  const { spotModel } = await import("../spots.js");
  const person = (id) => ({ id, name: id, portrait: "", discipline: { id: "sales" }, mood: "focused" });
  const room = (id, open, people, extra = {}) => ({ id, open, people: people.map(person), roamers: [],
    problem_ids: [], head_ids: [], ...extra });
  const gs = { map: [room("sales_floor", false, ["a", "b", "c"], { head_ids: ["boss"] }),
    room("reception", true, ["d", "e", "f", "g"]), room("open_office", true, ["h", "i", "j", "k", "l", "m"])] };
  const model = spotModel(P, gs, { problems: [], heads: [{ id: "boss", name: "Boss" }] }, new Map());
  for (const id of ["sales_floor", "reception", "open_office"]) {
    const here = model.filter((s) => s.room === id && s.kind !== "thing");
    const gap = id === "sales_floor" ? 48 : 40; // a full room squeezes people in between the usual places
    for (let i = 0; i < here.length; i++) {
      for (let j = i + 1; j < here.length; j++) assert.ok(dist(here[i], here[j]) >= gap - 0.01, `${id}: too close`);
    }
  }
  const [x, y, w, h] = mainFloor(P.rooms.reception);
  const entry = { x: x + w / 2, y: y + h * 0.82 };
  assert.ok(model.filter((s) => s.room === "reception").every((s) => dist(s, entry) >= 48), "someone stands on the player");
  const shut = model.filter((s) => s.room === "sales_floor");
  assert.ok(shut.every((s) => s.shut && s.y <= 48 + 162 - 44), "people in a locked room stay clear of its tag");
});

test("light, season and weather come from the floor plan data and are the same every time", async () => {
  const { seasonFor, weatherFor, lightFor, outsidePath, dayHash } = await import("../ambient.js");
  const A = plan.ambient;
  assert.equal(seasonFor(1, A.seasons).weather, "snow");
  assert.equal(seasonFor(5, A.seasons).weather, "snow");
  assert.equal(seasonFor(7, A.seasons).weather, "rain");
  assert.equal(seasonFor(12, A.seasons).name, "spring");
  assert.equal(seasonFor(14, A.seasons).name, "spring");
  for (let week = 1; week <= 13; week++) {
    for (let day = 0; day < 5; day++) {
      const sea = seasonFor(week, A.seasons);
      const a = weatherFor(sea, week, day);
      assert.equal(a, weatherFor(sea, week, day));
      assert.ok(a === 0 || (a >= 0.45 && a <= 1));
    }
  }
  const days = Array.from({ length: 25 }, (_, i) => weatherFor(A.seasons[0], 1 + Math.floor(i / 5), i % 5));
  assert.ok(days.some((a) => a > 0) && days.some((a) => a === 0), "some snowy days and some clear ones");
  assert.equal(weatherFor(A.seasons[2], 11, 2), 0);
  assert.deepEqual(["morning", "midday", "afternoon", "evening"].map((n, i) => lightFor(i, A.light).name),
    ["morning", "midday", "afternoon", "evening"]);
  assert.ok(lightFor("evening", A.light).lamps && !lightFor("midday", A.light).strength);
  assert.equal(lightFor("night", A.light).name, "midday");
  assert.ok(outsidePath(P, A.building).startsWith("M0 0H1600"));
  assert.ok(dayHash("x") >= 0 && dayHash("x") < 1);
  for (const [room] of A.windows) assert.ok(P.rooms[room], `a window for an unknown room ${room}`);
});

test("the map prompt reads as a sentence: Look at the finance PC", async () => {
  const { promptLabel } = await import("../map.js");
  assert.equal(promptLabel({ kind: "thing", name: "The finance PC" }), "Look at the finance PC");
  assert.equal(promptLabel({ kind: "person", name: "Søren, controller" }), "Talk to Søren");
  assert.equal(promptLabel({ kind: "thing", name: "A desk computer" }), "Look at a desk computer");
  for (const t of plan.things) assert.doesNotMatch(promptLabel({ kind: "thing", name: t.name }), / (The|A|An) /);
});

import { withoutPitchCount } from "../words.js";

test("a talk line drops the pitch count the pips already show", () => {
  assert.equal(withoutPitchCount("Freja asks about the stand-up. (Pitches left: 2.)"), "Freja asks about the stand-up.");
  assert.equal(withoutPitchCount("Nothing to drop here."), "Nothing to drop here.");
});

import { resultSummary, mergeExperience } from "../words.js";

test("a result shows the lines that matter, short, with experience on one line", () => {
  const items = [{ cls: "plain", text: "Week 5 is done. 8 weeks to the trade fair." },
    { cls: "warn", text: "Mette and Søren are tired now." },
    { cls: "plain", text: "The product slips to 8% ready (-2: the encounter was lost; appeal -3)." },
    ...["Mette", "Søren", "Rasmus"].map((n) => ({ cls: "plain", text: `${n} gains 10 experience.` })),
    { cls: "story", text: "Rasmus has a new whiteboard." }, { cls: "plain", text: "Jonas gains 5 experience." }];
  assert.deepEqual(mergeExperience(items.slice(3, 6)).map((x) => x.text), ["Mette, Søren and Rasmus gain 10 experience."]);
  const r = resultSummary(items, 4);
  assert.equal(r.more, 8);
  assert.deepEqual(r.shown.map((x) => x.text), ["Week 5 is done. 8 weeks to the trade fair.", "Mette and Søren are tired now.",
    "The product slips to 8% ready.", "Mette, Søren and Rasmus gain 10 experience."]);
  assert.equal(r.cut, true);
  assert.equal(resultSummary([{ cls: "plain", text: "Søren gains 3 experience." }]).cut, false);
});

test("name labels that would overlap give way in order of priority, and apart ones all stay", () => {
  const box = (left, top, w = 60, h = 16) => ({ left, top, right: left + w, bottom: top + h });
  assert.deepEqual(declutter([box(0, 0), box(40, 4), box(200, 0), box(230, 10)]), [1, 3]);
  assert.deepEqual(declutter([box(0, 0), box(80, 0), box(0, 40)]), []);
  assert.deepEqual(declutter([box(50, 0), box(0, 0), box(100, 0)]), [1, 2]); // the first (nearest) always keeps its name
});
