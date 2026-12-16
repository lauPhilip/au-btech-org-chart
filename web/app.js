// Org Chart in the browser: boots the Python engine, then moves between the
// squad picker, the encounter and the result overlay.

import { boot } from "./python.js";
import { show } from "./ui.js";
import { setupPicker } from "./picker.js";
import { renderEncounter, renderLog, setHandlers, setBusy, isBusy, pulse } from "./encounter.js";

let engine = null;
let catalog = null;
let request = null;
let state = null;
let voiceFn = null;

const $ = (id) => document.getElementById(id);

async function loadVoice() {
  // web/voice.js is optional: it adds live lines later. Without it the game
  // uses the written lines from org_chart/lines.py.
  try {
    const mod = await import("./voice.js");
    if (typeof mod.voice === "function") voiceFn = mod.voice;
  } catch {
    voiceFn = null;
  }
}

async function spoken(events, fallbacks) {
  const entries = events.map((e, i) => ({ kind: e.kind, event: e, text: fallbacks[i] || "" }));
  if (voiceFn) {
    await Promise.all(entries.map(async (entry) => {
      if (!entry.text) return;
      try {
        const said = await voiceFn(entry.event, entry.text);
        if (typeof said === "string" && said.trim()) entry.text = said.trim();
      } catch { /* keep the written line */ }
    }));
  }
  return entries.filter((e) => e.text);
}

function context() {
  const head = request.head && catalog.heads.find((x) => x.id === request.head);
  return {
    headName: head?.name ?? "",
    headPortrait: head?.portrait ?? "",
    place: head ? head.place : "",
  };
}

function startEncounter(req) {
  request = req;
  const out = engine.start(req);
  state = out.state;
  $("to-picker").hidden = false;
  renderEncounter(state, context());
  renderLog(0, []);
  show("encounter");
}

async function play(action) {
  if (isBusy() || !state || state.result) return;
  setBusy(true);
  try {
    const out = engine.act(action);
    state = out.state;
    renderEncounter(state, context());
    pulse(out.events);
    renderLog(state.turn, await spoken(out.events, out.lines), out.error);
    if (state.result) finish(out);
  } finally {
    setBusy(false);
  }
}

function finish(out) {
  const won = state.result === "won";
  const standing = state.squad.filter((c) => !c.fainted).map((c) => c.name);
  $("result-title").textContent = won ? "Problem solved" : "Back to the drawing board";
  $("result-text").textContent = won
    ? `${state.problem.name} is convinced after ${state.turn} turns. Still standing: ${standing.join(", ")}.`
    : `${state.problem.name} wore the squad down in ${state.turn} turns. Try a squad that covers the type chart, or a different seed.`;
  const art = $("result-img");
  art.src = won ? "art/scenes/key-art-squad.jpg" : (state.problem.scene || "art/scenes/office-night.jpg");
  $("result").dataset.result = state.result;
  setTimeout(() => {
    $("result").showModal();
    $("result-title").focus();
  }, out.events.length ? 600 : 0);
}

function toPicker() {
  if ($("result").open) $("result").close();
  $("to-picker").hidden = true;
  state = null;
  setupPicker(catalog, startEncounter, request ? { squad: request.squad,
    target: request.head ? { kind: "head", id: request.head } : { kind: "problem", id: request.problem },
    seed: request.seed } : null);
  show("picker");
}

function onKey(e) {
  if (!state || state.result || $("encounter").hidden) return;
  if (e.target.closest("input, textarea, select")) return;
  if (e.code === "KeyW" && state.can_wait && !e.altKey && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    play({ wait: true });
    return;
  }
  const m = /^Digit([1-4])$/.exec(e.code);
  if (!m || e.altKey || e.ctrlKey || e.metaKey) return;
  const i = Number(m[1]) - 1;
  if (e.shiftKey) {
    if (state.squad[i]?.can_swap) { e.preventDefault(); play({ swap: i }); }
  } else if (state.moves[i]?.available) {
    e.preventDefault();
    play({ move: state.moves[i].id });
  }
}

function setupProjector() {
  const btn = $("projector");
  const apply = (on) => {
    document.documentElement.classList.toggle("projector", on);
    btn.setAttribute("aria-pressed", String(on));
  };
  apply(localStorage.getItem("oc-projector") === "1");
  btn.addEventListener("click", () => {
    const on = btn.getAttribute("aria-pressed") !== "true";
    localStorage.setItem("oc-projector", on ? "1" : "0");
    apply(on);
  });
}

async function main() {
  setupProjector();
  show("boot");
  setHandlers({ move: (id) => play({ move: id }), swap: (i) => play({ swap: i }),
    wait: () => play({ wait: true }) });
  document.addEventListener("keydown", onKey);
  $("to-picker").addEventListener("click", toPicker);
  $("new-squad").addEventListener("click", toPicker);
  $("again").addEventListener("click", () => {
    $("result").close();
    startEncounter({ ...request, seed: (request.seed || 0) + 1 });
  });
  try {
    const [bridge] = await Promise.all([
      boot((step) => { $("boot-step").textContent = step; }),
      loadVoice(),
    ]);
    engine = bridge;
    catalog = engine.catalog();
    window.orgChart = { engine, catalog };
    toPicker();
  } catch (err) {
    console.error(err);
    $("boot-step").textContent = `The game could not start: ${err.message}. Check your connection and reload the page.`;
    document.querySelector("#boot .boot-progress").hidden = true;
  }
}

main();
