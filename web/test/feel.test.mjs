// Node tests for the browser's pure modules: the turn sequencer, the matchup
// hints and the sound switch. Run with: node --test web/test/*.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { step, frames, cue } from "../sequence.js";
import { beginHints, learn, knows, rate, hintsFor, labels, describe, HINT_WORDS } from "../hints.js";
import { play, isEnabled, setEnabled, NAMES } from "../sound.js";
import { savedQuarter, continueLabel, needsConfirm, confirmText, strongText, classCode, nextIndex }
  from "../title_model.js";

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

// -- loading: the loading screen, the service worker and the build ---------------
import { readFileSync as readText, mkdtempSync, existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import vm from "node:vm";
import { STAGES, overall, statusText, explain, nextTip } from "../loading.js";

const webFile = (name) => readText(new URL(`../${name}`, import.meta.url), "utf8");

test("load progress is weighted by stage and the status names the stage still loading", () => {
  assert.equal(overall({}), 0);
  assert.equal(overall(Object.fromEntries(STAGES.map((s) => [s.id, 1]))), 1);
  assert.ok(overall({ engine: 1 }) > overall({ art: 1 }), "the engine is the biggest stage");
  assert.equal(overall({ engine: 7 }), overall({ engine: 1 }), "fractions are clamped");
  assert.equal(statusText({}), STAGES[0].doing);
  assert.equal(statusText({ engine: 1, packages: 1 }), STAGES[2].doing);
  assert.equal(statusText(Object.fromEntries(STAGES.map((s) => [s.id, 1]))), "Opening the office");
});

test("a failed load explains itself in plain English", () => {
  assert.match(explain(new Error("x"), false).title, /offline/);
  assert.match(explain(Object.assign(new Error("x"), { stage: "engine" })).text, /cdn\.jsdelivr\.net/);
  assert.match(explain(Object.assign(new Error("x"), { stage: "files" })).title, /game files/);
  assert.equal(explain(new Error("boom")).detail, "boom");
  assert.equal(nextTip(["a", "b"], 1), 0);
  assert.equal(nextTip([], 3), 0);
});

test("loading tips are short plain sentences", () => {
  const { tips } = JSON.parse(webFile("tips.json"));
  assert.ok(tips.length >= 10);
  for (const tip of tips) {
    assert.ok(tip.length <= 90, tip);
    assert.match(tip, /^[A-Z][^<>]*[.?!]$/, tip);
  }
});

test("the page preloads the same Pyodide version that python.js loads", () => {
  const version = /PYODIDE_VERSION = "([^"]+)"/.exec(webFile("python.js"))[1];
  const preloads = webFile("index.html").match(/cdn\.jsdelivr\.net\/pyodide\/v[^/]+\//g);
  assert.ok(preloads.length >= 3);
  for (const url of preloads) assert.equal(url, `cdn.jsdelivr.net/pyodide/v${version}/`);
});

function serviceWorker() {
  const listeners = {};
  const self = { addEventListener: (type, fn) => { listeners[type] = fn; }, registration: { scope: "" } };
  const sandbox = { self, URL, Request: class {}, Response: class {}, caches: {}, fetch: () => {} };
  vm.runInNewContext(webFile("sw.js"), sandbox);
  return { ...sandbox, listeners };
}

test("the service worker caches the site, Pyodide and fonts, and never the voice Worker", () => {
  const sw = serviceWorker();
  const scope = "https://lauphilip.github.io/au-btech-org-chart/";
  assert.deepEqual(Object.keys(sw.listeners).sort(), ["activate", "fetch", "install", "message"]);
  assert.equal(sw.route(`${scope}game.zip?v=1`, "GET", scope), "shell");
  assert.equal(sw.route("https://lauphilip.github.io/other-game/", "GET", scope), null);
  assert.equal(sw.route("https://cdn.jsdelivr.net/pyodide/v0.29.3/full/pyodide.asm.wasm", "GET", scope), "pyodide");
  assert.equal(sw.pyodideCache("https://cdn.jsdelivr.net/pyodide/v0.29.3/full/x.whl"), "oc-pyodide-0.29.3");
  assert.equal(sw.route("https://fonts.gstatic.com/s/x.woff2", "GET", scope), "fonts");
  assert.equal(sw.route("https://org-chart-voice.example.workers.dev/line", "POST", scope), null);
  assert.equal(sw.route("https://org-chart-voice.example.workers.dev/line", "GET", scope), null);
  assert.equal(sw.route(`${scope}save`, "POST", scope), null);
  assert.ok(sw.passThrough("https://cdn.jsdelivr.net/pyodide/v0.29.3/full/pyodide.asm.wasm", true));
  assert.ok(!sw.passThrough("https://cdn.jsdelivr.net/pyodide/v0.29.3/full/pyodide.asm.wasm", false));
  assert.ok(!sw.passThrough("https://cdn.jsdelivr.net/pyodide/v0.29.3/full/python_stdlib.zip", true));
  const names = ["oc-shell-old", "oc-shell-__BUILD__", "oc-pyodide-0.28.0", "oc-pyodide-0.29.3", "oc-fonts", "other"];
  assert.deepEqual(sw.staleCaches(names, "oc-shell-__BUILD__", "0.29.3"), ["oc-shell-old", "oc-pyodide-0.28.0"]);
});

test("the build bundles the game files, stamps the worker and lists the art", () => {
  const out = mkdtempSync(`${tmpdir()}/oc-site-`);
  const root = new URL("../../", import.meta.url).pathname;
  execFileSync("bash", ["web/build.sh", out], { cwd: root, env: { ...process.env, BUILD_STAMP: "t1" } });
  const manifest = JSON.parse(readText(`${out}/manifest.json`, "utf8"));
  assert.equal(manifest.version, "t1");
  assert.equal(manifest.archive, "game.zip?v=t1");
  assert.ok(existsSync(`${out}/game.zip`));
  assert.ok(manifest.files.includes("play.py") && manifest.files.includes("org_chart/content/campaign.yaml"));
  for (const file of [...manifest.shell.filter((f) => f !== "./"), ...manifest.art]) {
    assert.ok(existsSync(`${out}/${file}`), file);
  }
  assert.ok(manifest.firstArt.length > 1 && manifest.firstArt.every((a) => manifest.art.includes(a)));
  assert.match(readText(`${out}/sw.js`, "utf8"), /const BUILD = "t1";/);
  assert.match(readText(`${out}/index.html`, "utf8"), /src="app\.js\?v=t1"/);
});

test("the title screen reads the save and protects it", () => {
  const save = (c) => JSON.stringify({ campaign: { seed: 7, week: 4, heads_beaten: ["cto"], result: null, ...c } });
  const q = savedQuarter(save());
  assert.deepEqual(continueLabel(q), { title: "Continue your quarter", detail: "Week 5 of 13, 1 head won over" });
  assert.ok(needsConfirm(q) && confirmText(q).includes("week 5 of 13, with 1 department head won over"));
  const over = savedQuarter(save({ result: "won", week: 13 }));
  assert.equal(continueLabel(over).title, "See how your quarter ended");
  assert.equal(needsConfirm(over), false, "a finished quarter is not lost by starting again");
  assert.equal(savedQuarter(null), null);
  assert.equal(savedQuarter("{not json"), null);
  assert.equal(needsConfirm(null), false);
  assert.equal(savedQuarter(save({ week: 20 })).week, 13);
  assert.equal(continueLabel(savedQuarter(save({ week: 0, heads_beaten: [] }))).detail, "Week 1 of 13, no heads won over yet");
});

test("starter badges, class codes and arrow keys", () => {
  const t = (id, label) => ({ id, label });
  assert.equal(strongText({ strong: [t("audit", "Audit"), t("shadow_ai", "Shadow AI")] }), "Strong against Audit and Shadow AI");
  assert.equal(strongText({ strong: [t("a", "A"), t("b", "B"), t("c", "C")] }), "Strong against A, B and C");
  assert.equal(strongText({}), "");
  assert.equal(classCode(" 42 "), 42);
  assert.equal(classCode("-3"), 1);
  assert.equal(classCode("abc"), 1);
  assert.equal(nextIndex(3, "ArrowRight", 4), 0);
  assert.equal(nextIndex(0, "ArrowLeft", 4), 3);
  assert.equal(nextIndex(2, "End", 4), 3);
  assert.equal(nextIndex(2, "x", 4), 2);
});

import { toastText, sentences, clip, TOAST_MAX } from "../words.js";

test("toasts are one short sentence, and the long line is kept for the news", () => {
  const long = "Safety-tested connectors is in the product. Testing with small hands early is far cheaper than a recall later. "
    + "The product is 24% ready for the fair (+4: Safety-tested connectors was added; safety +16, quality +8, cost −4).";
  const t = toastText(long);
  assert.equal(t.text, "Safety-tested connectors is in the product.");
  assert.equal(t.cut, true);
  assert.deepEqual(toastText("The sales floor is locked."), { text: "The sales floor is locked.", cut: false });
  // A very short first sentence takes the next one along when both fit.
  assert.equal(toastText("Lunch is done. Everyone feels a little better. More here.").text, "Lunch is done. Everyone feels a little better.");
  // Brackets go, and nothing is ever longer than the limit.
  assert.equal(toastText("The product slips to 8% ready (-2: lost; appeal -3).").text, "The product slips to 8% ready.");
  const huge = toastText("Word ".repeat(60));
  assert.ok(huge.text.length <= TOAST_MAX && huge.text.endsWith("…") && huge.cut);
  assert.deepEqual(sentences("Mr. Smith waited... Then he left! “Fine.” Done"), ["Mr.", "Smith waited...", "Then he left!", "“Fine.”", "Done"]);
  assert.equal(clip("short", 10), "short");
});
