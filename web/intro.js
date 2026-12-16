// The guided first encounter: about two minutes, offered on a new game and
// skippable at any point (Esc). A guide walks up to the player at reception,
// explains the goal and how to walk, leads the way to the meeting room, runs a
// practice round with callouts and then hands control back. The lines come
// from org_chart/content/intro.yaml through web/intro.py; this module decides
// what each step points at. The practice round never counts (web/intro.py).

import { h, img, fill, reducedMotion } from "./ui.js";
import { prepare, route, dist, mainFloor } from "./walk.js";
import { pct } from "./sitemap.js";

const SEEN_KEY = "oc-intro-seen";
const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, reducedMotion() ? 0 : ms));
const TEAM = ".gb-nav .gb-btn:last-child";

let deps = null; // engine, state(), go(screen), save(save), runEncounter, walkToRoom(id)
let P = null;
let S = null; // the script from web/intro.py
let steps = [];
let at = -1;
let card = null;
let ring = null;
let guide = null; // { el, x, y }
let loop = 0;
let waiting = null; // "room", "turn" or "battle": what moves the intro on by itself
let turned = false;

export const introRunning = () => at >= 0;

export function introSeen() {
  try { return localStorage.getItem(SEEN_KEY) === "1"; } catch { return false; }
}

function remember() {
  try { localStorage.setItem(SEEN_KEY, "1"); } catch { /* private mode */ }
}

// -- the guide on the map --------------------------------------------------------

function tokenPos() {
  const t = document.querySelector("#mapbox .token");
  return { x: (parseFloat(t?.style.left) || 0) / 100 * P.width, y: (parseFloat(t?.style.top) || 0) / 100 * P.height };
}

function placeGuide(p) {
  guide.x = p.x; guide.y = p.y;
  Object.assign(guide.el.style, pct(P, p.x, p.y));
}

/** Walk the guide along the doors to ``to``, like a colleague coming over. */
async function walkGuide(to, pace = 1.4) {
  if (!guide || !to) return; // the introduction ended on the way
  const from = { x: guide.x, y: guide.y };
  const pts = [from, ...route(P, from, to)];
  let total = 0;
  for (let i = 1; i < pts.length; i++) total += dist(pts[i - 1], pts[i]);
  placeGuide(to);
  if (reducedMotion() || !guide.el.animate || total < 2) return;
  let run = 0;
  const frames = pts.map((p, i) => { if (i) run += dist(pts[i - 1], p); return { ...pct(P, p.x, p.y), offset: run / total }; });
  const ms = Math.min(3200, Math.max(600, (total / P.speed) * 1000 * pace));
  await guide.el.animate(frames, { duration: ms, easing: "ease-in-out" }).finished.catch(() => {});
}

function showGuide() {
  const layer = document.querySelector("#mapbox .map-spots");
  if (!layer || guide?.el.isConnected) return;
  const g = S.guide;
  const el = h("button.spot.spot-person.inroom.visiting.intro-guide", { type: "button", tabindex: "-1", "aria-hidden": "true",
    dataset: { disc: g.discipline } }, h("span.spot-face", {}, img(g.portrait, "")),
    h("span.spot-notice", {}, "!"), h("span.spot-name", {}, g.name));
  layer.append(el);
  const [x, y, w, hh] = mainFloor(P.rooms.reception);
  guide = { el, x: 0, y: 0 };
  placeGuide({ x: x + w / 2, y: y + hh - 10 });
}

const beside = () => { if (!guide) return null; const p = tokenPos(); return { x: p.x + (p.x > guide.x ? -50 : 50), y: p.y - 6 }; };

async function guideToPlayer() {
  showGuide();
  guide.el.classList.add("noticed");
  await sleep(500);
  guide?.el.classList.remove("noticed");
  await walkGuide(beside());
}

async function leadTheWay() {
  const [px, py] = P.rooms[S.room].spots?.problem ?? mainFloor(P.rooms[S.room]);
  await walkGuide({ x: px - 70, y: py - 10 });
}

function dropGuide() {
  if (!guide) return;
  const el = guide.el;
  el.classList.add("leaving");
  setTimeout(() => el.remove(), reducedMotion() ? 0 : 400);
  guide = null;
}

// -- the steps -------------------------------------------------------------------

function mapSteps() {
  return [
    { id: "offer", target: "#mapbox .token", enter: guideToPlayer,
      buttons: [["Show me around", next, true], ["Skip the introduction", skip]] },
    { id: "goal", target: ".gb-ready", also: ".gb-clock" },
    { id: "starter", target: ".gb-squad" },
    { id: "walk", target: "#mapbox" },
    { id: "prompt", target: "#walk-prompt" },
    { id: "lead", target: `.room-label[data-room="${S.room}"]`, wait: "room", enter: leadTheWay,
      buttons: [["Take me there", () => deps.walkToRoom(S.room), true]] },
    { id: "meet", target: `.spot[data-key="p:${S.problem}"]`, enter: () => walkGuide(beside()),
      buttons: [["Start the practice round", practice, true]] },
  ];
}

const BATTLE = [
  { id: "morale", target: "#panel .bar-morale" },
  { id: "scepticism", target: "#problem-card .bar" },
  { id: "strong", target: '#panel .move[data-hint="strong"]', wait: "turn" },
  { id: "hit_back", target: "#panel .bar-morale" },
  { id: "coffee", target: '#panel .move[data-id="coffee_break"]', wait: "battle", buttons: [["Got it", hideCard, true]] },
];

const AFTER = [
  { id: "won", target: "#mapbox .token" },
  { id: "recruit", target: "#mapbox" },
  { id: "notebook", target: TEAM },
  { id: "team", target: TEAM },
  { id: "tired", target: TEAM },
  { id: "bye", target: "#mapbox .token", buttons: [["Start playing", () => end("done"), true]] },
];

function buildCard() {
  card = h("div.intro-card", { role: "dialog", "aria-modal": "false", "aria-labelledby": "intro-who", "aria-live": "polite" });
  ring = h("div.intro-ring", { "aria-hidden": "true" });
  document.body.append(ring, card);
}

function render() {
  const step = steps[at];
  const total = mapSteps().length + BATTLE.length + AFTER.length;
  const n = Math.min(total, at + 1 + (steps === BATTLE ? mapSteps().length : steps === AFTER ? mapSteps().length + BATTLE.length : 0));
  const buttons = step.buttons ?? (step.wait ? [] : [[at === steps.length - 1 ? "Done" : "Next", next, true]]);
  fill(card,
    h("div.intro-head", {}, img(S.guide.portrait, "", "intro-face"),
      h("p.intro-who", { id: "intro-who" }, S.guide.name, h("span.intro-count", {}, ` · ${n} of ${total}`))),
    h("p.intro-text", {}, S.steps[step.id] ?? ""),
    h("div.intro-actions", {},
      buttons.map(([label, fn, primary]) => h(`button.${primary ? "primary" : "secondary"}`, { type: "button", onclick: fn }, label,
        primary && !step.wait ? h("kbd", { "aria-hidden": "true" }, "Enter") : null)),
      step.id === "offer" ? null : h("button.ghost.intro-skip", { type: "button", onclick: skip }, "Skip", h("kbd", { "aria-hidden": "true" }, "Esc"))));
  card.hidden = false;
  card.querySelector(".intro-actions .primary")?.focus({ preventScroll: true });
  position();
}

function hideCard() {
  card.hidden = true;
  ring.hidden = true;
}

/** Put the ring around the step's target and the card beside it. */
function position() {
  if (!card || card.hidden || at < 0) return;
  const step = steps[at];
  const el = [step.target, step.also].map((s) => s && document.querySelector(s)).find((e) => e && e.offsetParent !== null);
  const r = el?.getBoundingClientRect();
  ring.hidden = !r;
  const vw = innerWidth, vh = innerHeight, pad = 8;
  if (r) Object.assign(ring.style, { left: `${r.left - pad}px`, top: `${r.top - pad}px`, width: `${r.width + pad * 2}px`, height: `${r.height + pad * 2}px` });
  if (vw < 700 || !r) { card.classList.add("docked"); card.style.left = card.style.top = ""; return; }
  card.classList.remove("docked");
  const cw = card.offsetWidth, ch = card.offsetHeight;
  const big = r.height > vh * 0.5;
  let top = big ? r.bottom - ch - 24 : r.bottom + pad + 14 + ch < vh ? r.bottom + pad + 14 : r.top - pad - 14 - ch;
  top = Math.max(12, Math.min(vh - ch - 12, top));
  const left = Math.max(12, Math.min(vw - cw - 12, big ? r.left + 24 : r.left + r.width / 2 - cw / 2));
  Object.assign(card.style, { left: `${left}px`, top: `${top}px` });
}

async function show(i) {
  at = i;
  const step = steps[at];
  waiting = step.wait ?? null;
  turned = false;
  render();
  await step.enter?.();
  position();
}

function next() {
  if (at < 0) return;
  if (at + 1 < steps.length) show(at + 1);
  else if (steps === AFTER) end("done");
}

/** Called often: keep the callout on its target and notice what the player did. */
function tick() {
  position();
  if (waiting === "room" && deps.state()?.here === S.room) { waiting = null; next(); }
  const busy = $("encounter").hasAttribute("aria-busy");
  if (waiting === "turn" && turned && !busy) { waiting = null; next(); }
  if (steps === BATTLE && at < 2 && turned && !busy) show(3); // they played before reading
}

// -- the practice round ----------------------------------------------------------

function practice() {
  const out = deps.engine.intro.start();
  if (out.error) { end("skipped"); return; }
  hideCard();
  deps.runEncounter({
    state: out.state, known: out.known,
    ctx: { headName: "", headPortrait: "", place: out.context.place },
    act: (a) => {
      const r = deps.engine.intro.act(a);
      if (r.save) deps.save(r.save);
      if (r.steps) S.steps = { ...S.steps, ...r.steps };
      turned = true;
      return { state: r.turn?.state, events: r.turn?.events || [], lines: r.turn?.lines || [], error: r.error, raw: r };
    },
    done: () => afterBattle(),
  });
  $("gamebar").hidden = true;
  steps = BATTLE;
  setTimeout(() => show(0), reducedMotion() ? 0 : 400);
}

async function afterBattle() {
  waiting = null;
  hideCard();
  await sleep(900);
  deps.go("map");
  steps = AFTER;
  showGuide();
  if (guide) placeGuide(beside());
  show(0);
}

// -- starting and ending -----------------------------------------------------------

async function end(how) {
  if (at < 0) return;
  at = -1;
  waiting = null;
  clearInterval(loop);
  card?.remove(); ring?.remove();
  card = ring = null;
  const out = deps.engine.intro.finish(how);
  if (out.save) deps.save(out.save);
  remember();
  document.documentElement.classList.remove("intro-on");
  if (!$("encounter").hidden) deps.go("map");
  if (guide) {
    const g = guide;
    if (how === "done") await walkGuide({ x: g.x, y: g.y + 120 }, 1).catch(() => {});
    dropGuide();
  }
  if (!$("map").hidden) $("mapbox").focus({ preventScroll: true });
}

/** Leave the introduction now (Esc, the Skip button, or the Menu). */
export function skip() {
  end("skipped");
}

function onKey(e) {
  if (at < 0 || !card) return;
  if (e.key === "Escape") { e.preventDefault(); e.stopImmediatePropagation(); skip(); return; }
  if (card.hidden || (e.key !== "Enter" && e.key !== " ")) return;
  const focus = document.activeElement;
  if (focus && card.contains(focus) && focus.matches("button:not(.primary)")) return; // that button's own click
  const primary = card.querySelector(".intro-actions .primary");
  if (!primary || steps[at].wait === "turn") return;
  e.preventDefault();
  e.stopImmediatePropagation();
  primary.click();
}

/** Start the introduction on the map. ``d`` has engine, state, go, save,
 *  runEncounter and walkToRoom. */
export async function startIntro(d) {
  if (at >= 0) return;
  deps = d;
  S = deps.engine.intro.script();
  if (S.error) return;
  P ??= prepare(await (await fetch("floorplan.json")).json());
  document.documentElement.classList.add("intro-on");
  buildCard();
  steps = mapSteps();
  loop = setInterval(tick, 200);
  show(0);
}

document.addEventListener("keydown", onKey, true);
addEventListener("resize", () => position());
