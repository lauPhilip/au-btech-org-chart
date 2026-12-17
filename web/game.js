// The campaign in the browser: title, the walkable site (site.js), the team,
// encounters and the end of the quarter. Every action goes to web/play.py, and the
// reply carries the whole state and a save, which is stored after each action.

import { h, img, fill, show } from "./ui.js";
import { renderGamebar, renderNews } from "./map.js";
import { setupSite, showMap, note as toast, say } from "./site.js";
import { ambience } from "./walker.js";
import { renderTeam, renderFinal } from "./team.js";
import { renderMeter } from "./meter.js";
import { renderDebrief } from "./debrief.js";
import { startIntro, introRunning, introSeen, skip as skipIntro } from "./intro.js";
import { openPresentation } from "./present.js";
import { runTask } from "./tasks.js";
import { runConvo } from "./convo.js";
import { openDesk } from "./desk.js";
import { openCanteen } from "./canteen_scene.js";

const SAVE_KEY = "oc-campaign";
const $ = (id) => document.getElementById(id);

let deps = null;
let game = null;
let cat = null;
let gs = null;
let screen = "title";
let starter = null;
let place = false; // put the token in the campaign's room when the map shows
let siteReady = null;
let debriefing = false; // the result dialog is showing a campaign debrief

function readSave() {
  try { return localStorage.getItem(SAVE_KEY); } catch { return null; }
}

function writeSave(save) {
  if (!save) return;
  // The dialogue memory (who said what lately) travels with the save.
  try { save.talk = deps.engine.talk.memory(); } catch { /* no dialogue loaded */ }
  try { localStorage.setItem(SAVE_KEY, JSON.stringify(save)); } catch { /* full or private */ }
}

function note(text) {
  const el = screen === "title" ? $("title-note") : null;
  if (el) { el.textContent = text; return; }
  if (screen === "map") toast(text);
}

function apply(out) {
  if (out.error) note(out.error);
  if (!out.state) return out;
  gs = out.state;
  writeSave(out.save);
  if (out.news?.length || out.lines?.length) renderNews([...(out.lines || []), ...(out.news || [])]);
  if (!$("gamebar").hidden) { renderGamebar(gs.header, screen, { go }); renderMeter(gs.header); }
  return out;
}

function act(req) {
  return apply(game.do(req));
}

/** Show a campaign screen, drawn from the latest state. */
export function go(next) {
  screen = next;
  $("gamebar").hidden = next === "title" || next === "final" || next === "debrief";
  $("to-title").hidden = next === "title";
  $("to-picker").hidden = true;
  if (!$("gamebar").hidden) { renderGamebar(gs.header, next, { go }); renderMeter(gs.header); }
  if (next === "team") renderTeam(gs.squad, cat, { save: saveSquad });
  if (next === "final") renderFinal(gs.final, { newGame: openTitle, debrief: () => go("debrief"),
    again: () => restart(Math.floor(Math.random() * 100000), gs.final.starter),
    replay: gs.final.seed != null ? () => restart(gs.final.seed, gs.final.starter) : null });
  if (next === "debrief") renderDebrief(gs.final, { back: () => go("final"), newGame: openTitle });
  show(next);
  if (next === "map") { showMap(place); place = false; }
  ambience(next === "map");
}

// -- title ---------------------------------------------------------------------

function renderStarters() {
  starter ??= cat.starters[0].id;
  fill($("starters"), cat.starters.map((c) => h("button.person.starter", {
    type: "button", role: "radio", "aria-checked": String(c.id === starter),
    dataset: { id: c.id, disc: c.discipline.id },
    onclick: () => { starter = c.id; renderStarters(); $(`starters`).querySelector(`[data-id="${c.id}"]`).focus(); },
  },
  h("span.person-photo", {}, img(c.portrait, "")),
  h("span.person-text", {},
    h("span.person-head", {}, h("span.person-name", {}, c.name),
      h(`span.chip.chip-${c.discipline.id}`, {}, c.discipline.label)),
    h("span.person-role", {}, c.role),
    h("span.person-quirk", {}, c.quirk)))));
}

export function openTitle() {
  if ($("result").open) $("result").close();
  renderStarters();
  const saved = readSave();
  $("continue-row").hidden = !saved;
  if (saved) {
    try {
      const s = JSON.parse(saved).campaign;
      $("continue-note").textContent = s.result
        ? "Your last quarter is over. See how it ended."
        : `Week ${Math.min(s.week + 1, 13)}, ${s.heads_beaten.length} department head${s.heads_beaten.length === 1 ? "" : "s"} won over.`;
    } catch { $("continue-note").textContent = ""; }
  }
  $("title-note").textContent = "";
  go("title");
}

/** Play again from the final screen: same starter, a new or the same seed. */
function restart(seed, who) {
  $("game-seed").value = String(seed);
  starter = who || starter;
  if (!starter) return openTitle(); // no starter known: pick one first
  newGame();
}

async function newGame() {
  await siteReady;
  const seed = Math.max(0, parseInt($("game-seed").value, 10) || 0);
  const out = apply(game.new({ starter, seed }));
  if (out.error) return;
  deps.engine.talk.restore(null);
  place = true;
  go("map");
  if (!introSeen()) beginIntro(); // offered once, on a new game; the Menu can replay it
}

/** The guided first encounter (web/intro.js). */
function beginIntro() {
  startIntro({ engine: deps.engine, state: () => gs, go, save: writeSave, runEncounter: deps.runEncounter,
    walkToRoom: (id) => document.querySelector(`#rooms .room-row[data-id="${id}"]`)?.click() });
}

async function replayIntro() {
  await continueGame();
  if (screen === "map" && !gs.battle && !gs.talk && !gs.final) beginIntro();
}

async function continueGame() {
  await siteReady;
  const saved = readSave();
  const out = apply(game.load(saved));
  if (out.error) return;
  try { deps.engine.talk.restore(JSON.parse(saved).talk ?? null); } catch { /* an older save */ }
  place = true;
  go(gs.final ? "final" : "map");
  if (gs.battle) battle(out); // back into the fight that was going on
}

function saveSquad(ids) {
  const out = act({ action: "squad", ids });
  if (!out.error) go("team");
  return out;
}

/** Hook for other sources of lines (web/talk.py): a bubble over a person. */
export const speakOnMap = (id, text) => say([{ id, text }]);

// -- encounters ------------------------------------------------------------------

function battle(out) {
  if (out.error || !gs.battle) return;
  const ctx = gs.battle.context;
  deps.runEncounter({
    state: gs.battle.state,
    known: gs.squad.notebook.cells,
    ctx: { headName: ctx.mode === "problem" ? "" : ctx.title, headPortrait: ctx.portrait || "",
      place: ctx.place || "" },
    act: (a) => {
      const r = game.do({ action: "act", ...a });
      if (r.state) apply({ ...r, lines: [], news: [] });
      return { state: r.turn?.state, events: r.turn?.events || [], lines: r.turn?.lines || [],
        error: r.error, raw: r };
    },
    done: (turn) => debrief(turn.raw, ctx),
  });
  // The encounter has the whole screen; the bar comes back with the site.
  $("gamebar").hidden = true;
}

const face = (problem) => battle(act({ action: "face", problem }));
const challenge = (head) => battle(act({ action: "challenge", head }));
/** A talk at the lectern; the AGM opens with one to the board, then the battle. */
const present = (audience, after = () => go("map")) =>
  openPresentation({ bridge: deps.engine.present, apply, audience, after });
const agm = () => (deps.engine.present.options({ audience: "board" }).given
  ? battle(act({ action: "agm" })) : present("board", () => battle(act({ action: "agm" }))));
const queued = () => battle(act({ action: "queued" })); // a fight a task let come to a head
/** A practice fight from a workshop or the AGM rehearsal (train.js): no week is spent. */
function practice(out) {
  if (out.error || !out.practice) return;
  const p = out.practice;
  deps.runEncounter({ state: p.state, known: gs.squad.notebook.cells,
    ctx: { headName: "", headPortrait: "", place: p.context.place },
    act: (a) => {
      const r = game.do({ action: "practice_act", ...a });
      if (r.state) apply({ ...r, lines: [], news: [] });
      return { state: r.turn?.state, events: r.turn?.events || [], lines: r.turn?.lines || [], error: r.error, raw: r };
    },
    done: (turn) => debrief(turn.raw, p.context) });
  $("gamebar").hidden = true;
}
const task = (id, ui) => runTask({ act, queued }, id, ui); // a small task in the panel (tasks.js)
const convo = (id, ui) => runConvo({ act, queued }, id, ui); // a branching conversation (convo.js)
/** Sit down at a desk computer for a small task with a screen (desk.js). */
const desk = (t) => openDesk({ act, room: t.room, screens: t.screens, name: t.name, after: () => go("map"), fight: queued });

/** The canteen's scenes (canteen_scene.js); the lunch counter is the Friday bar on Friday evening. */
let more = null;
const canteen = (kind) => openCanteen({ act, more: (more ??= deps.engine.catalog()), state: () => gs, after: () => go("map") },
  kind === "lunch" && gs.canteen?.friday?.evening ? "friday" : kind);
/** What someone says, once, about a birthday cake the player missed. */
const missed = (id) => ((gs.canteen?.missed || []).includes(id) ? [{ text: act({ action: "noted", who: id }).said, quote: true }] : [])
  .filter((l) => l.text);

const LINE_CLASS = { promoted: "big", unlocked: "big", head_beaten: "big", level_up: "up",
  agm_won: "big", agm_lost: "big", quarter_over: "warn",
  story_progress: "story", story_done: "story up", story_agm: "story", // colleague stories
  shock: "shock warn", shock_eased: "shock", shock_resolved: "shock up", shock_over: "shock" };

function debrief(out, ctx) {
  const won = out.result === "won";
  const titles = { problem: ["Problem solved", "Not this time"],
    head: [`${ctx.title} is on your side`, `${ctx.title} is not convinced`],
    agm: ["The board signs off", "The board says no"], practice: [`${ctx.title}: a good session`, `${ctx.title}: a rough session`] };
  $("result-title").textContent = titles[ctx.mode][won ? 0 : 1];
  $("result-text").textContent = won
    ? "Here is what the team got out of it."
    : ctx.mode === "practice" ? "No week was spent, and the team learned where it struggles."
      : "The week is gone, but the team still learned something.";
  $("result-img").src = won ? "art/scenes/key-art-squad.jpg" : "art/scenes/office-night.jpg";
  $("result").dataset.result = out.result;
  const items = (out.events || []).map((e, i) => [e.kind, out.lines[i]])
    .filter(([kind, text]) => text && kind !== "debrief");
  fill($("result-list"), items.map(([kind, text]) => h(`li.${LINE_CLASS[kind] || "plain"}`, {}, text)));
  $("result-list").hidden = !items.length;
  $("again").hidden = $("new-squad").hidden = true;
  $("to-site").hidden = false;
  $("to-site").textContent = gs.final ? "See how the quarter ended" : "Back to the site";
  debriefing = true;
  $("result").showModal();
  $("result-title").focus();
}

export function setupGame(d) {
  deps = d;
  game = d.engine.game;
  cat = game.catalog();
  siteReady = setupSite({ state: () => gs, cat, more: d.engine.catalog(), act, go, speak: d.speak, talk: d.engine.talk,
    active: () => screen === "map" && !$("map").hidden, quiet: introRunning, face, challenge, agm, present, task, convo, queued, practice, desk,
    canteen, missed });
  $("new-game").addEventListener("click", newGame);
  $("continue").addEventListener("click", continueGame);
  $("replay-intro").addEventListener("click", replayIntro);
  $("quick-battle").addEventListener("click", () => deps.toPicker());
  $("to-title").addEventListener("click", () => { if (introRunning()) skipIntro(); openTitle(); });
  $("to-site").addEventListener("click", () => $("result").close());
  // Closing the debrief in any way (the button or Escape) returns to the site.
  $("result").addEventListener("close", () => {
    if (!debriefing) return;
    debriefing = false;
    go(gs.final ? "final" : "map");
  });
}
