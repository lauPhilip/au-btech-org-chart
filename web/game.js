// The campaign in the browser: title, site map, rooms, recruiting talks, the
// team and the end of the quarter. Every action goes to web/play.py, and the
// reply carries the whole state and a save, which is stored after each action.

import { h, img, fill, show } from "./ui.js";
import { renderMap, renderGamebar, renderNews } from "./map.js";
import { renderRoom, renderTalk } from "./room.js";
import { renderTeam, renderFinal } from "./team.js";
import { renderMeter } from "./meter.js";

const SAVE_KEY = "oc-campaign";
const $ = (id) => document.getElementById(id);

let deps = null;
let game = null;
let cat = null;
let gs = null;
let screen = "title";
let starter = null;
let talk = null; // the talk on screen, kept after it ends so the outcome stays
let debriefing = false; // the result dialog is showing a campaign debrief

function readSave() {
  try { return localStorage.getItem(SAVE_KEY); } catch { return null; }
}

function writeSave(save) {
  if (!save) return;
  try { localStorage.setItem(SAVE_KEY, JSON.stringify(save)); } catch { /* full or private */ }
}

function note(text) {
  const el = screen === "title" ? $("title-note") : null;
  if (el) { el.textContent = text; return; }
  const news = $("news");
  if (news && screen === "map") news.prepend(h("p.news-line.bad", {}, text));
  else if (screen === "room") $("room-lines").prepend(h("p.bad", {}, text));
}

function apply(out) {
  if (out.error) note(out.error);
  if (!out.state) return out;
  gs = out.state;
  writeSave(out.save);
  if (out.news?.length || out.lines?.length) renderNews([...(out.lines || []), ...(out.news || [])]);
  return out;
}

function act(req) {
  return apply(game.do(req));
}

/** Show a campaign screen, drawn from the latest state. */
export function go(next) {
  screen = next;
  $("gamebar").hidden = next === "title" || next === "final";
  $("to-title").hidden = next === "title";
  $("to-picker").hidden = true;
  if (!$("gamebar").hidden) { renderGamebar(gs.header, next, { go }); renderMeter(gs.header); }
  if (next === "map") renderMap(gs, cat, { visit, agm });
  if (next === "room") renderRoom(gs, { talk: startTalk, face, avoid, challenge, agm, go });
  if (next === "talk") renderTalk(talk, { pitch, go });
  if (next === "team") renderTeam(gs.squad, cat, { save: saveSquad });
  if (next === "final") renderFinal(gs.final, { newGame: openTitle });
  show(next);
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

function newGame() {
  const seed = Math.max(0, parseInt($("game-seed").value, 10) || 0);
  const out = apply(game.new({ starter, seed }));
  if (!out.error) go("map");
}

function continueGame() {
  const out = apply(game.load(readSave()));
  if (out.error) return;
  if (gs.talk) talk = { ...gs.talk, outcome: null };
  go(gs.final ? "final" : gs.talk ? "talk" : "map");
  if (gs.battle) battle(out); // back into the fight that was going on
}

// -- the site --------------------------------------------------------------------

function visit(room) {
  const out = act({ action: "visit", room });
  if (!out.error) go("room");
}

function startTalk(who) {
  const out = act({ action: "talk", who });
  if (out.error || !gs.talk) return;
  talk = { ...gs.talk, outcome: null };
  go("talk");
}

async function pitch(value) {
  const out = act({ action: "pitch", value });
  if (out.error) return;
  const said = [...talk.said, ...(out.lines || [])];
  if (out.reply) {
    const fallback = out.lines[out.lines.length - 1];
    const live = await deps.speak(out.reply, fallback, out.reply);
    if (live && live !== fallback) said.push(`“${live}”`);
  }
  talk = gs.talk ? { ...gs.talk, said, outcome: null }
    : { ...talk, said, left: 0, tried: [...talk.tried, value],
      outcome: out.reply?.outcome === "yes" ? "yes" : "no" };
  go("talk");
}

function saveSquad(ids) {
  const out = act({ action: "squad", ids });
  if (!out.error) go("team");
  return out;
}

function avoid(problem) {
  const out = act({ action: "avoid", problem });
  if (!out.error) go("room");
}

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
const agm = () => battle(act({ action: "agm" }));

const LINE_CLASS = { promoted: "big", unlocked: "big", head_beaten: "big", level_up: "up",
  agm_won: "big", agm_lost: "big", quarter_over: "warn" };

function debrief(out, ctx) {
  const won = out.result === "won";
  const titles = { problem: ["Problem solved", "Not this time"],
    head: [`${ctx.title} is on your side`, `${ctx.title} is not convinced`],
    agm: ["The board signs off", "The board says no"] };
  $("result-title").textContent = titles[ctx.mode][won ? 0 : 1];
  $("result-text").textContent = won
    ? "Here is what the team got out of it."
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
  $("new-game").addEventListener("click", newGame);
  $("continue").addEventListener("click", continueGame);
  $("quick-battle").addEventListener("click", () => deps.toPicker());
  $("to-title").addEventListener("click", openTitle);
  $("to-site").addEventListener("click", () => $("result").close());
  // Closing the debrief in any way (the button or Escape) returns to the site.
  $("result").addEventListener("close", () => {
    if (!debriefing) return;
    debriefing = false;
    go(gs.final ? "final" : "map");
  });
  document.querySelector("#room .back").addEventListener("click", () => go("map"));
}
