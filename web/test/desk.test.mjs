// Node tests for the desk computer (web/desk.js, web/desk_board.js): where the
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
