// Org Chart in the browser: boots the Python engine, then runs either the
// campaign (game.js) or a quick battle (the squad picker). Both play their
// encounters on the same screen through a small "driver" object.

import { boot } from "./python.js";
import { createLoader, registerWorker } from "./loading.js";
import { show } from "./ui.js";
import { setupPicker } from "./picker.js";
import { renderEncounter, renderLog, setHandlers, setBusy, isBusy } from "./encounter.js";
import { animateTurn } from "./fx.js";
import { beginHints } from "./hints.js";
import * as sound from "./sound.js";
import { setupGame, openTitle } from "./game.js";

let engine = null;
let catalog = null;
let request = null;
let state = null;
let driver = null;
let voiceFn = null;

const $ = (id) => document.getElementById(id);

async function loadVoice() {
  // web/voice.js adds live lines when its Worker is deployed. Without it the
  // game uses the written lines from the engine.
  try {
    const mod = await import("./voice.js");
    if (typeof mod.voice === "function") voiceFn = mod.voice;
  } catch {
    voiceFn = null;
  }
}

/** Swap in a live line for one event, keeping the written one on any failure. */
export async function speak(event, fallback, context = {}) {
  if (!voiceFn || !fallback) return fallback;
  try {
    const said = await voiceFn(event, fallback, context);
    return typeof said === "string" && said.trim() ? said.trim() : fallback;
  } catch {
    return fallback;
  }
}

async function spoken(events, fallbacks) {
  const entries = events.map((e, i) => ({ kind: e.kind, event: e, text: fallbacks[i] || "" }));
  await Promise.all(entries.map(async (entry) => {
    entry.text = await speak(entry.event, entry.text);
  }));
  return entries;
}

/** Show an encounter. ``d`` has state, ctx, act(action) and done(out, state),
 * and in the campaign ``known``: the notebook cells seen so far. */
export function runEncounter(d) {
  driver = d;
  beginHints(d.known);
  state = d.state;
  renderEncounter(state, d.ctx);
  renderLog(0, state.opening || []); // pairs and tired colleagues, before the first turn
  show("encounter");
}

async function play(action) {
  if (isBusy() || !state || state.result || !driver) return;
  setBusy(true);
  try {
    sound.play("click");
    const prev = state;
    const out = driver.act(action);
    if (out.state) state = out.state;
    const events = out.events || [];
    await animateTurn({ prev, final: state, events, ctx: driver.ctx, error: out.error,
      entries: await spoken(events, out.lines || []),
      learned: out.learned ?? out.raw?.turn?.learned });
    if (state.result) driver.done(out, state);
  } finally {
    setBusy(false);
  }
}

// -- quick battle ------------------------------------------------------------------

function quickContext(req) {
  const head = req.head && catalog.heads.find((x) => x.id === req.head);
  return { headName: head?.name ?? "", headPortrait: head?.portrait ?? "", place: head ? head.place : "" };
}

function quickFinish(out, s) {
  const won = s.result === "won";
  const standing = s.squad.filter((c) => !c.fainted).map((c) => c.name);
  $("result-title").textContent = won ? "Problem solved" : "Back to the drawing board";
  $("result-text").textContent = won
    ? `${s.problem.name} is convinced after ${s.turn} turns. Still standing: ${standing.join(", ")}.`
    : `${s.problem.name} wore the squad down in ${s.turn} turns. Try a squad that covers the type chart, or a different seed.`;
  $("result-img").src = won ? "art/scenes/key-art-squad.jpg" : (s.problem.scene || "art/scenes/office-night.jpg");
  $("result").dataset.result = s.result;
  $("result-list").hidden = true;
  $("result-more").hidden = true;
  $("again").hidden = $("new-squad").hidden = false;
  $("to-site").hidden = true;
  $("result").showModal();
  $("result-title").focus();
}

function startQuick(req) {
  request = req;
  const out = engine.start(req);
  $("to-picker").hidden = false;
  runEncounter({ state: out.state, ctx: quickContext(req), act: (a) => engine.act(a), done: quickFinish });
}

export function toPicker() {
  if ($("result").open) $("result").close();
  $("to-picker").hidden = true;
  $("to-title").hidden = false;
  $("gamebar").hidden = true;
  state = null;
  setupPicker(catalog, startQuick, request ? { squad: request.squad,
    target: request.head ? { kind: "head", id: request.head } : { kind: "problem", id: request.problem },
    seed: request.seed } : null);
  show("picker");
}

// -- shared ------------------------------------------------------------------------

function onKey(e) {
  if (!state || state.result || $("encounter").hidden) return;
  if (e.target.closest("input, textarea, select")) return;
  if (e.altKey || e.ctrlKey || e.metaKey) return;
  if (e.code === "KeyW" && state.can_wait) { e.preventDefault(); play({ wait: true }); return; }
  const m = /^Digit([1-4])$/.exec(e.code);
  if (!m) return;
  const i = Number(m[1]) - 1;
  if (e.shiftKey) {
    if (state.squad[i]?.can_swap) { e.preventDefault(); play({ swap: i }); }
  } else if (state.moves[i]?.available) {
    e.preventDefault();
    play({ move: state.moves[i].id });
  }
}

function storeFlag(key, value) {
  try { localStorage.setItem(key, value); } catch { /* private mode */ }
}

function readFlag(key) {
  try { return localStorage.getItem(key); } catch { return null; }
}

function setupProjector() {
  const btn = $("projector");
  const apply = (on) => {
    document.documentElement.classList.toggle("projector", on);
    btn.setAttribute("aria-pressed", String(on));
  };
  apply(readFlag("oc-projector") === "1");
  btn.addEventListener("click", () => {
    const on = btn.getAttribute("aria-pressed") !== "true";
    storeFlag("oc-projector", on ? "1" : "0");
    apply(on);
  });
}

function setupSound() {
  const btn = $("sound");
  const apply = () => {
    btn.setAttribute("aria-pressed", String(sound.isEnabled()));
    btn.textContent = sound.isEnabled() ? "Sound on" : "Sound off";
  };
  apply();
  btn.addEventListener("click", () => {
    sound.setEnabled(!sound.isEnabled());
    apply();
    sound.play("click");
  });
}

async function main() {
  setupProjector();
  setupSound();
  show("boot");
  setHandlers({ move: (id) => play({ move: id }), swap: (i) => play({ swap: i }),
    wait: () => play({ wait: true }) });
  document.addEventListener("keydown", onKey);
  $("to-picker").addEventListener("click", toPicker);
  $("new-squad").addEventListener("click", toPicker);
  $("again").addEventListener("click", () => {
    $("result").close();
    startQuick({ ...request, seed: (request.seed || 0) + 1 });
  });
  const loader = createLoader($("boot"));
  try {
    const [bridge] = await Promise.all([boot(loader.report), loadVoice()]);
    engine = bridge;
    catalog = engine.catalog();
    setupGame({ engine, runEncounter, speak, toPicker });
    window.orgChart = { engine, catalog };
    loader.finish();
    openTitle();
    registerWorker(); // after loading, so caching never competes with the first start
  } catch (err) {
    console.error(err);
    loader.fail(err);
  }
}

main();
