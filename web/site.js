// The site as a walkable map. Puts together the floor plan (sitemap.js), the
// people and things on it (spots.js), the player's token (walker.js) and the
// dialogue panel (room.js), and talks to the campaign through ``api``.
//
// Time: walking never moves the world; the office clock (clock.js) moves it on
// a slot at a time, and only then do people change room. Noticing works by
// distance at any moment: anyone the campaign says may come over (``ready``)
// in the same room within ``notice`` map units shows a cue, walks up and
// speaks first. One character at a time may go looking for you, a room a slot.

import { h, fill, reducedMotion } from "./ui.js";
import { prepare } from "./walk.js";
import { buildMap, paintRooms } from "./sitemap.js";
import { createSpots, spotModel } from "./spots.js";
import { createWalker, sfx } from "./walker.js";
import { renderSide, renderPrompt, inSentence, fitChrome } from "./map.js";
import { createAmbient } from "./ambient.js";
import { dialogueFor, talkPanel, renderDialogue, chatLine } from "./room.js";
import { createClock, chatter } from "./clock.js";
import { canteenKind } from "./canteen_scene.js";

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((r) => setTimeout(r, reducedMotion() ? 0 : ms));

let api = null;
let P = null;
let layers = null;
let spots = null;
let walker = null;
let ambient = null; // light and weather, only for show (ambient.js)
let dialog = null; // the key of the spot whose panel is open, or "talk"
let talk = null; // the recruiting talk, kept after it ends so the outcome stays
let busy = false; // someone is on their way over
let visit = null; // { key, at }: who came over, and where they stood

const gs = () => api.state();

function toast(text) {
  const el = $("walk-toast");
  fill(el, h("p", {}, text));
  el.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { el.hidden = true; }, 4200);
}

/** Speech bubbles over people: at most two, a moment apart. */
export function say(list) {
  let shown = 0;
  (list || []).forEach((b) => {
    if (shown >= 2) return;
    if (spots.say(b.id, b.text)) shown += 1;
  });
}

function drawWorld(animate = false) {
  const state = gs();
  const locked = paintRooms(P, layers, state.map, api.cat.rooms, state.here);
  walker.setBlocked(locked);
  const model = spotModel(P, state, api.more);
  const sid = state.approach?.seeker?.id;
  spots.sync(model, state.here, model.find((s) => s.id === sid && s.kind !== "head")?.key ?? null, animate);
  renderSide(state, api.cat, { walkToRoom: (id) => walker.walkToRoom(id), agm: api.agm, help: P.help, queued: api.queued });
  ambient.update(state);
  walker.refresh();
  return model.reduce((ms, s) => Math.max(ms, spots.moving(s.key)), 0);
}

/** Walking into a room changes only where the player is, never the world. */
function enterRoom(room) {
  if (room === gs().here || !api.active()) return;
  const out = api.act({ action: "visit", room });
  if (out.error) return;
  sfx("door");
  drawWorld();
  if (room === "canteen" && gs().canteen?.friday?.evening && !gs().canteen.friday.why) api.canteen("friday"); // the Friday bar
}

/** One slot of the office clock: people move, talk and may come over. */
function advance() {
  const out = api.act({ action: "advance" });
  if (out.error) return;
  const walking = drawWorld(true); // whoever moved is still on the way: notice them on arrival
  chatter(out, { say, talk: api.talk, toast, header: gs().header });
  setTimeout(() => { walker.refresh(); checkApproach(walker.pos); }, walking + 100);
}

// -- the dialogue panel ----------------------------------------------------------

function ctx() {
  return { gs: gs(), P, cat: api.cat, more: api.more, chat: (p) => chatLine(P, p), go: api.go,
    talk: startTalk, pitch, face: (id) => leave(() => api.face(id)),
    challenge: (id) => leave(() => api.challenge(id)), agm: () => leave(api.agm), present: (a) => leave(() => api.present(a)), desk: (t) => leave(() => api.desk(t)),
    train: { act: api.act, practice: (out) => leave(() => api.practice(out)), open: (d) => open(d, "train"), close, toast },
    avoid: (id) => { const out = api.act({ action: "avoid", problem: id }); if (!out.error) { close(); drawWorld(); } },
    rest: (kind) => { const out = api.act({ action: "break", kind }); if (!out.error) { close(); drawWorld(true); toast((out.notes || []).join(" ")); } } };
}

function open(d, key) {
  dialog = key;
  walker.stop();
  renderDialogue($("dialogue"), d, close);
  ($("dialogue").querySelector(".dlg-choices button:not(:disabled)") || $("dialogue").querySelector("button"))?.focus();
}

function close() {
  if (talk && !talk.outcome) return; // a talk runs until its pitches are used
  dialog = null;
  talk = null;
  convo = null;
  renderDialogue($("dialogue"), null);
  if (visit) spots.release(visit.key, visit.at);
  visit = null;
  busy = false;
  walker.refresh();
  if (api.active()) $("mapbox").focus({ preventScroll: true });
}

/** Close the panel and do something that leaves the map (an encounter). */
function leave(fn) {
  talk = null;
  close();
  fn();
}

async function openSpot(key) {
  const spot = spots.get(key);
  if (!spot || busy) return;
  if (["person", "roamer", "head"].includes(spot.kind)) {
    if (spot.kind !== "head") api.act({ action: "approach", who: spot.id, met: true });
    converse(spot, "greet");
    return;
  }
  if (canteenKind(P, spot)) { walker.stop(); api.canteen(canteenKind(P, spot)); return; } // canteen_scene.js
  const d = dialogueFor(spot, ctx());
  if (d) open(d, key);
}

// -- conversations (web/talk.py) --------------------------------------------------

let convo = null; // { spot, base, lines, note }

const voiced = (lines) => Promise.all((lines || []).map(async (l) =>
  ({ quote: true, text: await api.speak(l.voice ?? { kind: l.kind }, l.text) })));

/** Options the campaign can act on right now: no Join for someone who cannot
 *  be recruited, no Face it for a problem whose room is still locked. */
function usable(options, spot) {
  const p = gs().room.people.find((x) => x.id === spot.id);
  const faceable = spot.kind !== "roamer" || gs().room.problems.some((x) => x.id === spot.problem);
  return (options || []).filter((o) => (o.id !== "join" || p?.can_talk) && (faceable || !["face", "avoid"].includes(o.id)));
}

function showConvo(options) {
  const d = { ...convo.base, lines: convo.lines, note: convo.note || convo.base.note, mood: convo.mood, trust: gs().trust?.[convo.spot.id] ?? convo.base.trust,
    choices: usable(options, convo.spot).map((o) => ({ label: o.text, tone: o.tone_label, primary: o.id === "join" || o.id === "face",
      onclick: () => reply(o.id, o.text) })) };
  if (convo.decline) d.choices.push({ label: "Not now", onclick: close });
  open(d, convo.spot.key);
}

/** Talk to someone with the dialogue lines; ``how`` is approach or greet. */
async function converse(spot, how, extra = {}) {
  const res = api.talk ? api.talk[how](spot.id) : { error: "no dialogue" };
  const base = dialogueFor(spot, ctx()) || { portrait: spot.portrait, name: spot.name, lines: [] };
  if (res.error) { open({ ...base, ...extra, lines: [...(extra.lead || []), ...(base.lines || [])] }, spot.key); return; }
  if (spot.kind === "head") base.lines = [...(await voiced(res.lines)), ...base.lines];
  convo = { spot, base: { ...base, ...extra, choices: [] }, lines: [...(api.missed?.(spot.id) || []), ...(await voiced(res.lines))],
    decline: Boolean(extra.decline) && !(res.options || []).some((o) => o.id === "leave") };
  if (spot.kind === "head") { open({ ...base, ...extra }, spot.key); convo = null; return; }
  showConvo(res.options);
}

async function reply(option, text) {
  const { spot } = convo;
  if (/^(task|convo):/.test(option)) { const [kind, id] = option.split(":"); convo = null; api[kind](id, { open: (d) => open(d, spot.key), close, toast, draw: drawWorld }); return; }
  const res = api.talk.reply(spot.id, option);
  if (res.error) return;
  if (option === "leave") { const said = await voiced(res.lines); convo = null; close(); if (said.length) toast(`${spot.name}: ${said.map((l) => l.text).join(" ")}`); return; }
  convo.lines = [...convo.lines.map((l) => ({ ...l, fresh: false })), { text: `You: ${text}`, fresh: false }, ...(await voiced(res.lines))];
  convo.decline = false; convo.mood = res.reaction; // the tone's effect on their face (dialogue_tone.py)
  const fx = res.effects || [];
  const kept = fx.filter((e) => ["morale", "matchup", "value", "trust"].includes(e.type));
  if (kept.length) {
    const out = api.act({ action: "effects", effects: kept });
    convo.note = (out.notes || []).join(" ");
  }
  for (const e of fx) {
    if (e.type === "recruit") { convo = null; startTalk(e.who); return; }
    if (e.type === "face") { convo = null; ctx().face(e.problem); return; }
    if (e.type === "avoid") { convo = null; ctx().avoid(e.problem); return; }
  }
  showConvo(res.done ? [] : res.options);
  if (kept.length) drawWorld();
}

function startTalk(who) {
  const out = api.act({ action: "talk", who });
  if (out.error || !gs().talk) return;
  talk = { ...gs().talk, outcome: null, known: gs().room.people.find((p) => p.id === who)?.known };
  open(talkPanel(talk, ctx()), "talk");
}

async function pitch(value) {
  const out = api.act({ action: "pitch", value });
  if (out.error) return;
  const said = [...talk.said, ...(out.lines || [])];
  if (out.reply) {
    const fallback = out.lines[out.lines.length - 1];
    const live = await api.speak(out.reply, fallback, out.reply);
    if (live && live !== fallback) said.push(`“${live}”`);
  }
  talk = gs().talk ? { ...gs().talk, said, outcome: null, known: talk.known }
    : { ...talk, said, left: 0, tried: [...talk.tried, value], outcome: out.reply?.outcome === "yes" ? "yes" : "no" };
  if (talk.outcome === "yes") sfx("recruit");
  open(talkPanel(talk, ctx()), "talk");
  drawWorld();
}

// -- people who come over ------------------------------------------------------

function checkApproach(pos) {
  if (busy || dialog || !api.active() || api.quiet?.()) return; // nobody interrupts the introduction
  const state = gs();
  const ready = new Set(state.approach?.ready || []);
  const seeker = state.approach?.seeker?.id;
  const here = spots.all().filter((s) => (s.kind === "person" || s.kind === "roamer")
    && ready.has(s.id) && s.room === walker.room && !spots.moving(s.key));
  const dist = (s) => Math.hypot(s.x - pos.x, s.y - pos.y);
  const who = here.find((s) => s.id === seeker)
    || here.filter((s) => dist(s) <= P.notice).sort((a, b) => dist(a) - dist(b))[0];
  if (who) comeOver(who);
}

async function comeOver(spot) {
  busy = true;
  walker.stop();
  const out = api.act({ action: "approach", who: spot.id });
  if (out.error || !out.approach) { busy = false; return; }
  spots.notice(spot.key);
  sfx("door");
  await wait(650);
  const pos = walker.pos;
  const at = { x: pos.x + (spot.x < pos.x ? -48 : 48), y: pos.y - 8 };
  spots.approach(spot.key, at);
  visit = { key: spot.key, at };
  await wait(750);
  converse(spot, "approach", { eyebrow: `${spot.name.split(",")[0]} came over`,
    lead: [{ text: out.approach.line }], decline: out.approach.event.mode !== "recruited" });
}

// -- setting up ------------------------------------------------------------------

/** Draw the map once. ``a`` has state, cat, more, act, go, speak, active,
 *  face, challenge and agm. */
export async function setupSite(a) {
  api = a;
  const plan = await (await fetch("floorplan.json", { cache: "no-cache" })).json();
  P = prepare(plan);
  layers = buildMap($("mapbox"), P);
  ambient = createAmbient(P, layers);
  spots = createSpots(P, layers, { onTap: (key) => !busy && !dialog && walker.walkToSpot(key) });
  walker = createWalker(P, layers, $("walk-stage"), {
    spots: () => spots.all().filter((s) => !spots.moving(s.key)),
    active: () => api.active() && !dialog && !busy && !$("result").open,
    onEnter: enterRoom,
    onOpen: openSpot,
    onMove: checkApproach,
    onNear: (list) => { spots.near(list.map((s) => s.key)); renderPrompt(list, openSpot); },
    onBlocked: (id) => {
      const info = api.cat.rooms.find((r) => r.id === id);
      toast(`The ${info.name.toLowerCase()} is locked. It opens after you win over ${inSentence(info.opens_name)}.`);
    },
    onMissed: (key) => toast(`${spots.get(key)?.name ?? "They"} moved on before you got there.`),
  });
  createClock(P.clock, {
    paused: () => !api.active() || dialog || busy || api.quiet?.() || $("result").open || gs()?.battle || gs()?.talk,
    stopped: () => gs()?.clock?.stopped,
    tick: advance,
    idle: () => spots.idle(walker.pos),
  });
  window.addEventListener("resize", () => { fitChrome(); walker.refresh(); });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && dialog && api.active()) { e.preventDefault(); close(); }
  });
}

/** Show the map with the latest state. ``place`` puts the token in the room
 *  the campaign says you are in (a new game, a reload, after an encounter). */
export function showMap(place = false) {
  fitChrome();
  if (place || !walker.room || walker.room !== gs().here) walker.placeIn(gs().here);
  if (talk?.outcome || (dialog && dialog !== "talk")) { talk = null; close(); }
  drawWorld();
  if (gs().talk) {
    talk ??= { ...gs().talk, outcome: null };
    open(talkPanel(talk, ctx()), "talk");
  }
}

export const note = toast;
