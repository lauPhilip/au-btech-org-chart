// Node tests for the browser's pure modules: the turn sequencer, the matchup
// hints and the sound switch. Run with: node --test web/test/*.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { step, frames, cue } from "../sequence.js";
import { beginHints, learn, knows, rate, hintsFor, labels, describe, HINT_WORDS } from "../hints.js";
import { play, isEnabled, setEnabled, NAMES } from "../sound.js";

const disc = (id, label) => ({ id, label });
const state = () => ({
  turn: 0, active: 0, phase: 0, phases: 1, result: null,
  problem: { name: "Surprise audit", type: { id: "audit", label: "Audit" }, scepticism: 300, max: 300,
    chart: { compliance: 2, sales: 0.5, finance: 1 } },
  status: { frozen: null, backlog: 0, credibility: 1, safeguard: false, shield: false },
  moves: [{ id: "a", name: "Audit trail", discipline: disc("compliance", "Compliance"),
    available: true, frozen: false, uses_left: null }],
  squad: [{ name: "Mette", discipline: disc("compliance", "Compliance"), morale: 100, fainted: false, burnout: false },
    { name: "Nadia", discipline: disc("sales", "Sales"), morale: 80, fainted: false, burnout: false }],
});

test("each event moves the in-between state on", () => {
  const s0 = state();
  const s1 = step(s0, { kind: "move", scepticism: 180, damage: 120, effectiveness: 2 }, s0);
  assert.equal(s1.problem.scepticism, 180);
  assert.equal(s0.problem.scepticism, 300, "the state before is left alone");
  const s2 = step(s1, { kind: "attack", who: "Nadia", morale: 30 }, s0);
  assert.equal(s2.squad[1].morale, 50);
  const s3 = step(s2, { kind: "freeze", move: "Audit trail" }, s0);
  assert.ok(s3.moves[0].frozen && !s3.moves[0].available && s3.status.frozen);
  const s4 = step(s3, { kind: "burnout" }, s0);
  assert.ok(s4.squad.every((c) => c.burnout));
  const s5 = step(s4, { kind: "swap", who: "Nadia" }, s0);
  assert.equal(s5.active, 1);
});

test("the last frame is the engine's final state", () => {
  const s0 = state();
  const final = { ...state(), turn: 1 };
  const out = frames(s0, [{ kind: "swap", who: "Nadia" }, { kind: "attack", who: "Nadia", morale: 5 }], final);
  assert.equal(out.length, 2);
  assert.equal(out[1], final);
});

test("cues name the stamps the players read", () => {
  assert.equal(cue({ kind: "move", damage: 103, effectiveness: 2 }).stamp, "Landed hard");
  assert.equal(cue({ kind: "move", damage: 20, effectiveness: 0.5 }).stamp, "Barely registered");
  assert.equal(cue({ kind: "move", damage: 103, effectiveness: 2 }).float, "-103");
  assert.equal(cue({ kind: "misfire", victim: "Mette", morale: 8 }).stamp, "Misfire");
  assert.equal(cue({ kind: "won" }).sound, "win");
  for (const k of ["move", "attack", "misfire", "won", "lost", "phase", "dance"]) {
    const c = cue({ kind: k, damage: 1, effectiveness: 1 });
    assert.ok(c.hold > 0 && (!c.sound || NAMES.includes(c.sound)));
  }
});

test("hints show only what was seen", () => {
  beginHints();
  const s = state();
  assert.equal(hintsFor(s).rate("compliance"), "unknown");
  const fresh = learn({ "compliance|audit": 2, "sales|audit": 0.5 });
  assert.equal(fresh.length, 2);
  assert.equal(learn({ "compliance|audit": 2 }).length, 0, "seen twice is not new");
  assert.equal(hintsFor(s).rate("compliance"), "strong");
  assert.deepEqual(hintsFor(s).hitsHarder, ["sales"]);
  assert.equal(HINT_WORDS[rate(s.problem.chart, "audit", "finance")], "?");
  assert.equal(describe(fresh[0], labels(s)), "Compliance is strong against Audit");
});

test("the campaign notebook replaces the quick-battle memory", () => {
  beginHints({ "finance|audit": 1 });
  assert.ok(knows("finance|audit") && !knows("compliance|audit"));
  beginHints();
  assert.ok(knows("compliance|audit"), "quick battles remember this visit");
});

test("sound is off by default and never throws without audio", () => {
  assert.equal(isEnabled(), false);
  setEnabled(true);
  assert.equal(isEnabled(), true);
  for (const n of NAMES) play(n);
  play("nonsense");
  setEnabled(false);
});

// -- the debrief's text report (debrief_export.js) --------------------------------
import { markdown, outcome, facts, fileName } from "../debrief_export.js";

const report = () => ({
  seed: 7, result: "won", partial: false, readiness: 62, band: "Getting there", heads: 2, heads_total: 3,
  weeks: 13, weeks_total: 13, won: 8, encounters: 9, recruits: 5, pitches: 9,
  panels: [{ id: "problems", title: "Problems faced and dodged", alt: "Walked away from: Budget freeze (twice).",
    sentence: "You avoided the budget freeze twice. In a real project that is how scope creep starts." }],
  questions: ["Which problem did you walk away from?", "What would you do differently?"],
});

test("the text report carries the name, date, seed, outcome, sentences and questions", () => {
  const md = markdown(report(), { name: "  Ada  ", date: "17 December 2026" });
  for (const bit of ["Name: Ada", "Date: 17 December 2026", "Seed: 7", "the product went to the spring trade fair",
    "## Problems faced and dodged", "how scope creep starts", "The numbers: Walked away from",
    "1. Which problem did you walk away from?", "2. What would you do differently?", "Product readiness: 62% (Getting there)"]) {
    assert.ok(md.includes(bit), bit);
  }
  assert.ok(!markdown(report(), { name: " " }).includes("Name:"), "the name is optional");
  assert.equal(fileName(report()), "org-chart-quarter-seed-7.md");
});

test("the outcome and facts read for every ending", () => {
  assert.match(outcome({ result: "lost" }), /missed the fair/);
  assert.match(outcome({ result: null }), /still running/);
  assert.deepEqual(facts(report())[3], ["Encounters won", "8 of 9"]);
  assert.match(markdown({ ...report(), partial: true }), /saved before the debrief existed/);
});
