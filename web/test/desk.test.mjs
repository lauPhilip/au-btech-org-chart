// Node tests for the desk computer (web/desk.js, web/desk_board.js) and the canteen scenes: where the
// monitor sits in the art, and the planning board's sums.
// Run with: node --test web/test/*.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { fitDesk, SCREEN_RECT } from "../desk.js";
import { loads, status, place, isSafety } from "../desk_board.js";

test("the monitor rectangle matches the blank screen in the art", () => {
  // Measured in art/scenes/desk-closeup.jpg (1600 x 900): x 469-1130, y 175-541.
  assert.equal(Math.round(SCREEN_RECT.x * 1600), 469);
  assert.equal(Math.round((SCREEN_RECT.x + SCREEN_RECT.w) * 1600), 1131);
  assert.equal(Math.round(SCREEN_RECT.y * 900), 175);
  assert.equal(Math.round((SCREEN_RECT.y + SCREEN_RECT.h) * 900), 542);
});

test("the desk art is drawn so the monitor is centred and fits the window", () => {
  for (const [vw, vh] of [[1366, 768], [1920, 1080], [3840, 2160], [1024, 768]]) {
    const f = fitDesk(vw, vh);
    const left = f.left + SCREEN_RECT.x * f.width;
    const top = f.top + SCREEN_RECT.y * f.height;
    const w = SCREEN_RECT.w * f.width;
    const hgt = SCREEN_RECT.h * f.height;
    assert.ok(Math.abs(left + w / 2 - vw / 2) < 0.5 && Math.abs(top + hgt / 2 - vh / 2) < 0.5, `${vw}x${vh} centred`);
    assert.ok(w <= vw * 0.94 + 0.5 && hgt <= vh * 0.8 + 0.5, `${vw}x${vh} fits`);
    assert.ok(w >= vw * 0.6 || hgt >= vh * 0.6, `${vw}x${vh} is large`);
    assert.ok(f.whole < 1 && f.whole * f.width <= vw + 0.5, "the zoom starts from the whole desk");
  }
});

const jobs = [{ id: "samples", name: "Trade fair samples", hours: 30 }, { id: "klods", name: "Klodsekassen order", hours: 40 },
  { id: "spares", name: "Spare parts", hours: 10 }, { id: "service", name: "Press two maintenance", hours: 8 }];
const slots = [{ id: "p1", name: "Press one", capacity: 40 }, { id: "p2", name: "Press two", capacity: 40 },
  { id: "p3", name: "Press three", capacity: 40 }];

test("the board adds up hours per press and spots the safety work", () => {
  assert.ok(isSafety(jobs[3]) && !isSafety(jobs[0]));
  assert.ok(isSafety({ id: "x", name: "Paint", safety: true }));
  let plan = place({}, "samples", "p1");
  plan = place(plan, "spares", "p1");
  assert.deepEqual(loads(plan, jobs, slots), { p1: 40, p2: 0, p3: 0 });
  let st = status(plan, jobs, slots);
  assert.ok(!st.done && st.fits && !st.safe);
  assert.match(st.text, /maintenance is not planned/);
  plan = place(plan, "service", "p1");
  st = status(plan, jobs, slots);
  assert.deepEqual(st.over, ["p1"]);
  assert.match(st.text, /Press one is 8 hours over/);
  plan = place(place(plan, "service", "p3"), "klods", "p2");
  st = status(plan, jobs, slots);
  assert.ok(st.done && st.fits && st.safe);
  assert.equal(st.text, "Everything fits, safety work included.");
  assert.ok(!("service" in place(plan, "service", null)), "a job can go back to the tray");
});

// Dialogue at a readable pace (pace.js): pauses on an ellipsis and at the end of a sentence.
import { delayAfter } from "../pace.js";

test("dialogue pauses on an ellipsis and after a sentence, not inside a word", () => {
  const text = "...Right. Fine, e.g. later.";
  assert.ok(delayAfter(text, 2) > delayAfter(text, 8), "the ellipsis pause is the longest");
  assert.equal(delayAfter(text, 0), delayAfter(text, 4), "the first dots of an ellipsis are quick");
  assert.ok(delayAfter(text, 8) > delayAfter(text, 5), "a full stop before a space pauses");
  assert.equal(delayAfter(text, 17), delayAfter(text, 5), "a dot inside e.g. does not");
  assert.ok(delayAfter(text, 26) > delayAfter(text, 5), "the end of the line pauses");
});

// -- the canteen's scenes (web/canteen_scene.js, canteen_board.js, canteen_games.js) --------
import { fitArt, fridayArt, canteenKind, TABLES, ART } from "../canteen_scene.js";
import { boardCards, CARDS } from "../canteen_board.js";
import { ballAt, inZone, gameSpec, ZONES } from "../canteen_games.js";

test("the canteen art always shows whole, and the tables sit on the picture", () => {
  for (const [w, hgt] of [[768, 600], [1366, 500], [1920, 820], [3840, 1700], [500, 900]]) {
    const f = fitArt(w, hgt);
    assert.ok(f.width <= w + 0.01 && f.height <= hgt + 0.01 && f.left >= -0.01 && f.top >= -0.01);
    assert.ok(Math.abs(f.width / f.height - 16 / 9) < 1e-9);
    assert.ok(Math.abs(f.width - w) < 0.01 || Math.abs(f.height - hgt) < 0.01); // as large as it can be
  }
  assert.equal(TABLES.length, 4);
  for (const t of TABLES) assert.ok(t.x > 0.1 && t.x < 0.9 && t.y > 0.3 && t.y < 0.8);
});

test("the Friday bar uses its own art only once it is in the build", () => {
  assert.deepEqual(fridayArt([ART.lunch]), { src: ART.lunch, evening: true });
  assert.deepEqual(fridayArt(null), { src: ART.lunch, evening: true });
  assert.deepEqual(fridayArt([ART.lunch, ART.friday]), { src: ART.friday, evening: false });
});

test("canteen things on the map open their scene, and nothing else does", async () => {
  const plan = JSON.parse(await (await import("node:fs/promises")).readFile(new URL("../floorplan.json", import.meta.url), "utf8"));
  const kinds = plan.things.filter((t) => t.canteen).map((t) => canteenKind(plan, { kind: "thing", id: t.id }));
  assert.deepEqual(kinds.sort(), ["board", "coffee", "football", "lunch"]);
  assert.equal(canteenKind(plan, { kind: "thing", id: "sofa" }), null);
  assert.equal(canteenKind(plan, { kind: "person", id: "coffee" }), null);
  for (const t of plan.things.filter((x) => x.room === "canteen")) {
    const [x, y, w, hgt] = plan.rooms.canteen.floor[0];
    assert.ok(t.at[0] >= x && t.at[0] <= x + w && t.at[1] >= y && t.at[1] <= y + hgt, t.id);
  }
});

test("the noticeboard fills only the cards in the art, and stays on the board", () => {
  const b = { labels: { events: "This week", news: "News", rumours: "Overheard", signup: "Sign-up", ads: "Hiring" },
    events: [{ day: "Tuesday", name: "Cake in the canteen" }], quiet: "Quiet", news: [], week: 3,
    rumours: ["a", "b"], signup: ["Søren", "Lin"], signup_none: "Nobody", ads: ["x", "y", "z"], ads_none: "None" };
  const cards = boardCards(b);
  assert.deepEqual(cards.map((c) => c.id).sort(), Object.keys(CARDS).sort());
  assert.deepEqual(cards.find((c) => c.id === "week").lines, ["Tue: Cake in the canteen"]);
  assert.deepEqual(cards.find((c) => c.id === "signup").lines, ["Søren", "Lin"]);
  for (const [x, y, w, hgt] of Object.values(CARDS)) assert.ok(x > 0.1 && y > 0.1 && x + w < 0.9 && y + hgt < 0.9);
  const empty = boardCards({ ...b, events: [], signup: [], ads: [] });
  assert.deepEqual(empty.find((c) => c.id === "week").lines, ["Quiet"]);
  assert.deepEqual(empty.find((c) => c.id === "ad0").lines, ["None"]);
});

test("table football: the ball goes there and back, and reduced motion is kinder", () => {
  const { period, zone } = gameSpec(false);
  assert.equal(ballAt(0, period), 0);
  assert.equal(ballAt(period, period), 1);
  assert.ok(Math.abs(ballAt(1.5 * period, period) - 0.5) < 1e-9);
  assert.equal(ballAt(2 * period, period), 0);
  const slow = gameSpec(true);
  assert.ok(slow.period > period && slow.zone > zone);
  for (const c of ZONES) {
    assert.ok(inZone(c, c, zone) && !inZone(c + zone, c, zone));
    assert.ok(c - slow.zone / 2 >= 0 && c + slow.zone / 2 <= 1); // the zone stays on the pitch
  }
});

import { tradeoff, riskLine, qualitySummary, valued } from "../words.js";

test("the product's numbers read as plain sentences", () => {
  assert.equal(tradeoff({ safety: 16, quality: 8, cost: -4 }), "Much safer and better made, but a little dearer");
  assert.equal(tradeoff({ appeal: 16, cost: -6 }), "Much more appealing, but dearer");
  assert.equal(tradeoff({ cost: 10 }), "Cheaper");
  assert.equal(tradeoff({ compliance: -8 }), "Further from the rules");
  assert.equal(tradeoff({}), "");
  assert.equal(tradeoff({ appeal: 12, compliance: 10, cost: -5, quality: -2 }), "Much more appealing and closer to the rules, but a little dearer");
  assert.equal(tradeoff({ quality: -2 }), "A little less well made");
  assert.equal(riskLine([{ kind: "type", label: "Audit", pct: 5 }, { kind: "type", label: "Shadow AI", pct: 12 },
    { kind: "shock", title: "A rumour of a data leak", times: 3 }]),
  "Harder shadow AI and audit problems, and “A rumour of a data leak” is likelier.");
  assert.equal(riskLine([{ kind: "shock", title: "A", times: 2 }, { kind: "shock", title: "B", times: 1.5 }]), "2 shocks are likelier.");
  assert.equal(riskLine([]), "");
  const qs = [{ id: "appeal", label: "Appeal", weight: 30, weak: true }, { id: "quality", label: "Quality", weight: 30, weak: false },
    { id: "cost", label: "Cost", weight: 10, weak: false }, { id: "compliance", label: "Compliance", weight: 15, weak: true }];
  assert.deepEqual(valued(qs), ["appeal", "quality"]);
  assert.equal(qualitySummary(qs), "The board values appeal and quality most. Appeal and compliance are weak.");
  assert.equal(qualitySummary(qs.map((q) => ({ ...q, weak: false }))), "The board values appeal and quality most. No weak spots yet.");
});
