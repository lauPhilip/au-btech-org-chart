// The canteen's scenes (org_chart/canteen.py, canteen_social.py through
// web/canteen.py): lunch at the tables, the coffee machine, the Friday bar,
// and the frame the noticeboard (canteen_board.js) and table football
// (canteen_games.js) are drawn in. Like the desk (desk.js), a scene covers
// the map: the art fills the window and a panel holds the words and buttons.
// Every change goes through ``act`` (game.js: play.do with the state applied).

import { h, fill, show, reducedMotion } from "./ui.js";
import { sfx } from "./walker.js";
import { drawBoard } from "./canteen_board.js";
import { drawFootball } from "./canteen_games.js";

const $ = (id) => document.getElementById(id);

export const ART = {
  lunch: "art/scenes/canteen-lunch.jpg", friday: "art/scenes/canteen-friday-bar.jpg",
  coffee: "art/scenes/coffee-machine.jpg", broken: "art/scenes/coffee-machine-broken.jpg",
  board: "art/scenes/noticeboard.jpg", football: "art/scenes/table-football.jpg",
};
// Where the four tables stand in canteen-lunch.jpg (1600 x 900), as fractions:
// front left by the windows, back left under the lamp, back right, front right by the sofa.
export const TABLES = [{ x: 0.206, y: 0.67 }, { x: 0.351, y: 0.545 }, { x: 0.616, y: 0.545 }, { x: 0.694, y: 0.67 }];

/** The largest box of ``ratio`` that fits ``w`` x ``h``, centred. Pure, for the tests. */
export function fitArt(w, h, ratio = 16 / 9) {
  const width = Math.max(0, Math.min(w, h * ratio));
  const height = width / ratio;
  return { width, height, left: (w - width) / 2, top: (h - height) / 2 };
}

/** The Friday bar's picture: its own art once it is in the build, else the
 *  lunch art with an evening treatment. ``art`` is the manifest's art list. */
export function fridayArt(art) {
  const own = (art || []).includes(ART.friday);
  return { src: own ? ART.friday : ART.lunch, evening: !own };
}

/** Which canteen scene a thing on the map opens, or null (floorplan.json "canteen"). */
export const canteenKind = (P, spot) =>
  (spot.kind === "thing" ? P.things.find((t) => t.id === spot.id)?.canteen ?? null : null);

let run = null; // { act, more, state, after, kind, locked }
let manifest = null;
let watch = null; // keeps the art stage fitted to the space above the panel

function artList() {
  manifest ??= fetch("manifest.json", { cache: "no-cache" }).then((r) => r.json()).then((m) => m.art || []).catch(() => []);
  return manifest;
}

function root() {
  let el = $("canteen");
  if (!el) {
    el = h("section.cn", { id: "canteen", "data-screen": "", hidden: true, "aria-labelledby": "cn-title" });
    $("main").append(el);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && run && !el.hidden && !run.locked) { e.preventDefault(); close(); }
    });
    window.addEventListener("resize", () => run && layout());
  }
  return el;
}

/** Size the art stage (lunch, noticeboard) so the whole picture shows. */
function layout() {
  const view = root().querySelector(".cn-view");
  const stage = root().querySelector(".cn-stage");
  if (!view || !stage) return;
  const f = fitArt(view.clientWidth, view.clientHeight);
  Object.assign(stage.style, { width: `${f.width}px`, height: `${f.height}px`, left: `${f.left}px`, top: `${f.top}px` });
}

/** Draw a scene: the art (a whole-picture stage, or a backdrop) and the panel. */
function frame(kind, { art, stage = false, evening = false, eyebrow = "", title }) {
  const el = root();
  el.dataset.kind = kind;
  el.classList.toggle("evening", evening);
  el.classList.toggle("staged", stage);
  const panel = h("div.cn-panel", { role: "region", "aria-labelledby": "cn-title" },
    h("div.cn-head", {}, h("div", {}, eyebrow ? h("p.eyebrow", {}, eyebrow) : null,
      h("h2", { id: "cn-title", tabindex: "-1" }, title)),
    h("button.secondary.cn-close", { type: "button", onclick: close }, "Back to the site", h("kbd", {}, "Esc"))),
    h("div.cn-body", { "aria-live": "polite" }));
  const stageEl = stage ? h("div.cn-stage", {}, h("img.cn-art", { src: art, alt: "" })) : null;
  const view = h("div.cn-view", {}, stageEl);
  fill(el, h("img.cn-bg", { src: art, alt: "" }), evening ? h("div.cn-lights", { "aria-hidden": "true" }) : null, view, panel);
  watch?.disconnect(); // the panel's words change the room left for the art
  watch = globalThis.ResizeObserver ? new ResizeObserver(() => layout()) : null;
  watch?.observe(view);
  $("gamebar").hidden = true;
  show("canteen");
  layout();
  return { stage: stageEl, body: panel.querySelector(".cn-body") };
}

const btn = (label, onclick, { primary = false, cost = "", disabled = false } = {}) =>
  h(`button.${primary ? "primary" : "choice"}.cn-btn`, { type: "button", onclick, disabled },
    label, cost ? h("span.cost", {}, ` · ${cost}`) : null);

/** What happened, and the way back to the site. */
function result(body, lines, lead = "") {
  run.locked = false;
  fill(body, lead ? h("p.cn-lead", {}, lead) : null,
    h("ul.cn-lines", {}, (lines || []).map((l) => h("li", {}, l))),
    h("div.cn-actions", {}, btn("Back to the site", close, { primary: true })));
  body.closest(".cn-panel").scrollTop = 0;
  body.querySelector(".cn-btn")?.focus({ preventScroll: true });
}

function failed(body, out) {
  fill(body, h("p.cn-why", {}, out.error || "Not right now."), h("div.cn-actions", {}, btn("Back to the site", close, { primary: true })));
  body.querySelector(".cn-btn")?.focus();
}

const person = (p, size = "") => h(`span.cn-person${size}`, { dataset: { disc: p.discipline?.id ?? "" } },
  h("img", { src: p.portrait, alt: "" }), h("span.cn-name", {}, p.name.split(",")[0]));

// -- lunch at the tables ------------------------------------------------------------

function lunch() {
  const out = run.act({ action: "lunch_tables" });
  const why = run.state().canteen?.lunch?.why || out.error || "";
  const { stage, body } = frame("lunch", { art: ART.lunch, stage: true, eyebrow: "Lunch", title: "Where do you sit?" });
  if (!out.tables) { failed(body, out); return; }
  const pairs = (out.frictions || []).filter((ids) => out.tables.some((t) => ids.every((id) => t.people.some((p) => p.id === id))));
  out.tables.forEach((t, i) => {
    const spot = TABLES[i] || TABLES[0];
    const free = !t.people.length;
    stage.append(h("div.cn-table", { style: { left: `${spot.x * 100}%`, top: `${spot.y * 100}%` }, dataset: { free: String(free) } },
      h("div.cn-seats", {}, free ? h("span.cn-empty", {}, "Free table") : t.people.map((p) => person(p))),
      tableButton(t, free, () => sit(t, body), Boolean(why))));
  });
  const names = (ids) => ids.map((id) => out.tables.flatMap((t) => t.people).find((p) => p.id === id)?.name.split(",")[0]).join(" and ");
  fill(body, h("p.cn-lead", {}, why || "Pick a table. Lunch takes a point of tiredness off the team and a slot of the day."),
    pairs.map((ids) => h("p.cn-note", {}, `${names(ids)} are at the same table. Sit with them and it is likelier they get on.`)));
  stage.querySelector(".cn-btn:not(:disabled)")?.focus();
}

/** "Sit by the window", shortened to "Sit here" when the picture is small (canteen.css). */
function tableButton(t, free, onclick, disabled) {
  const label = free ? `Sit ${t.name} alone` : `Sit ${t.name}`;
  return h(`button.${free ? "choice" : "primary"}.cn-btn`, { type: "button", onclick, disabled, "aria-label": label },
    h("span.cn-long", {}, label), h("span.cn-short", { "aria-hidden": "true" }, free ? "Sit alone" : "Sit here"));
}

function sit(table, body) {
  run.locked = true;
  const out = run.act({ action: "lunch_sit", table: table.id });
  if (out.error) { run.locked = false; failed(body, out); return; }
  sfx("recruit");
  root().querySelectorAll(".cn-table").forEach((el, i) => el.classList.toggle("mine", i === table.id));
  root().querySelectorAll(".cn-table .cn-btn").forEach((b) => b.remove());
  result(body, out.notes, `You sit ${table.name}.`);
}

// -- the coffee machine --------------------------------------------------------------

function coffee() {
  const c = run.state().canteen?.coffee || {};
  const who = (id) => run.more.colleagues.find((x) => x.id === id);
  const { body } = frame("coffee", { art: c.broken ? ART.broken : ART.coffee, eyebrow: "The side counter",
    title: c.broken ? "The coffee machine is broken" : "The coffee machine" });
  const go = (req) => {
    const out = run.act({ action: "coffee", ...req });
    if (out.error) { failed(body, out); return; }
    sfx(req.choice === "leave" ? "door" : "recruit");
    result(body, out.notes);
  };
  if (!c.broken) {
    fill(body, h("p.cn-lead", {}, c.why || "It grinds, hisses and works. For now."),
      h("div.cn-actions", {}, btn("Grab a coffee", () => go({ choice: "grab" }), { primary: true, disabled: Boolean(c.why) })));
  } else {
    fill(body, h("p.cn-lead", {}, "The side panel is open, there is a puddle on the counter and a small queue of sad people."),
      c.why ? h("p.cn-why", {}, c.why) : null,
      h("div.cn-actions", {},
        (c.fixers || []).map((id) => btn(`Ask ${who(id)?.name ?? id} to fix it`, () => go({ choice: "fix", who: id }), { primary: true, cost: "1 slot" })),
        (c.call || []).map((id) => btn(`Call ${who(id)?.name ?? id} over to fix it`, () => go({ choice: "fix", who: id }), { cost: "1 slot" })),
        btn("Leave it", () => go({ choice: "leave" }))),
      h("p.cn-note", {}, "Left broken, the squad starts this week's encounter a little grumpy."));
  }
  body.querySelector(".cn-btn:not(:disabled)")?.focus();
}

// -- the Friday bar ---------------------------------------------------------------------

async function friday() {
  const look = fridayArt(await artList());
  const out = run.act({ action: "friday" });
  // Its own art leaves the four tables free: the people telling their week sit there.
  const { stage, body } = frame("friday", { art: look.src, stage: !look.evening, evening: look.evening, eyebrow: "Friday evening", title: "The Friday bar" });
  if (!out.friday) { failed(body, out); return; }
  run.locked = false;
  const people = out.friday.people;
  people.forEach((p, i) => stage?.append(h("div.cn-table", { "aria-hidden": "true", style: { left: `${TABLES[i].x * 100}%`, top: `${TABLES[i].y * 100}%` } },
    h("div.cn-seats", {}, person(p)))));
  fill(body, h("p.cn-lead", {}, "Someone has found a speaker. The team tells you how the week went."),
    h("ul.cn-week", {}, people.map((p) => h(`li.cn-teller${p.band === "low" ? ".low" : ""}`, {},
      person(p, ".big"), h("div.cn-said", {}, p.lines.map((l) => h("p", {}, `“${l}”`)), p.note ? h("p.cn-warn", {}, p.note) : null),
      btn(`Buy ${p.name.split(",")[0]} a drink`, () => {
        const done = run.act({ action: "drink", who: p.id });
        if (done.error) { failed(body, done); return; }
        sfx("recruit");
        result(body, done.notes);
      }, { primary: true })))),
    h("p.cn-note", {}, "You can buy one person a drink this week."));
  body.querySelector(".cn-btn")?.focus();
}

// -- opening and closing ------------------------------------------------------------------

function close() {
  const r = run;
  if (!r) return;
  run = null;
  const el = root();
  el.classList.add("leaving");
  setTimeout(() => { el.hidden = true; el.classList.remove("leaving"); r.after(); }, reducedMotion() ? 0 : 240);
}

/** Open a canteen scene. ``d`` has act, more (the catalog), state() and after(). */
export function openCanteen(d, kind) {
  run = { ...d, kind, locked: false };
  sfx("step");
  if (kind === "lunch") lunch();
  else if (kind === "coffee") coffee();
  else if (kind === "friday") friday();
  else if (kind === "board") drawBoard(frame("board", { art: ART.board, stage: true, eyebrow: "On the wall", title: "The noticeboard" }), run, { result, failed });
  else if (kind === "football") drawFootball(frame("football", { art: ART.football, eyebrow: "By the window", title: "Table football" }), run, { result, failed, btn, person });
  if (!root().contains(document.activeElement)) root().querySelector("#cn-title")?.focus({ preventScroll: true });
}

export const inCanteen = () => Boolean(run);
