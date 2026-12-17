// A desk computer on the map (Inspect: Use the computer). The token sits
// down, the desk close-up (art/scenes/desk-closeup.jpg) slides up and zooms
// in on the monitor, and a small work task is drawn in HTML inside the
// monitor's screen: an email, a spreadsheet, a chat, a code review or a
// planning board (web/desk_screens.js). The task and its outcome come from
// web/training.py through ``game.do``: "task" opens one for this room,
// "choose" applies the choice. A short result card shows what changed.

import { h, fill, show, reducedMotion } from "./ui.js";
import { sfx } from "./walker.js";
import { screenFor, SCREEN } from "./desk_screens.js";

const $ = (id) => document.getElementById(id);
const wait = (ms) => new Promise((r) => setTimeout(r, reducedMotion() ? 0 : ms));

// Where the monitor's blank screen sits in desk-closeup.jpg (1600 x 900),
// measured from the image: left, top, width and height as fractions.
export const SCREEN_RECT = { x: 469 / 1600, y: 175 / 900, w: 662 / 1600, h: 367 / 900 };
const ART_RATIO = 900 / 1600;

let run = null; // { act, after, fight, task, touched, done }

/** How large to draw the desk art so the monitor fills most of the window,
 *  and where to put it so the monitor is centred. Pure, for the tests. */
export function fitDesk(vw, vh, fill = { w: 0.94, h: 0.8 }) {
  const width = Math.min((vw * fill.w) / SCREEN_RECT.w, (vh * fill.h) / (SCREEN_RECT.h * ART_RATIO));
  const height = width * ART_RATIO;
  const cx = (SCREEN_RECT.x + SCREEN_RECT.w / 2) * width;
  const cy = (SCREEN_RECT.y + SCREEN_RECT.h / 2) * height;
  const whole = Math.min(vw / width, vh / height); // the whole desk in view, before the zoom
  return { width, height, left: vw / 2 - cx, top: vh / 2 - cy, whole };
}

function root() {
  let el = $("desk");
  if (!el) {
    el = h("section.desk", { id: "desk", "data-screen": "", hidden: true, "aria-labelledby": "dk-title" });
    $("main").append(el);
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && run && !el.hidden) { e.preventDefault(); leave(); }
    });
    window.addEventListener("resize", () => run && layout(false));
  }
  return el;
}

function layout(zoom) {
  const art = root().querySelector(".dk-art");
  if (!art) return;
  const f = fitDesk(window.innerWidth, window.innerHeight);
  Object.assign(art.style, { width: `${f.width}px`, height: `${f.height}px`, left: `${f.left}px`, top: `${f.top}px` });
  const framed = window.matchMedia("(orientation: portrait), (max-width: 760px), (max-height: 520px)").matches;
  if (zoom && !reducedMotion() && !framed) {
    const ox = (SCREEN_RECT.x + SCREEN_RECT.w / 2) * 100;
    const oy = (SCREEN_RECT.y + SCREEN_RECT.h / 2) * 100;
    art.style.transformOrigin = `${ox}% ${oy}%`;
    art.animate([{ transform: `scale(${f.whole})` }, { transform: "scale(1)" }],
      { duration: 900, delay: 350, easing: "cubic-bezier(.4,0,.2,1)", fill: "backwards" });
  }
}

/** The desktop inside the monitor: a top bar, one window and the dock. */
function desktop(title, app, ...body) {
  const now = new Date();
  return h("div.dk-desktop", {},
    h("div.dk-bar", {}, h("span.dk-brand", { "aria-hidden": "true" }, h("i"), h("i")), h("span", {}, "Klods & Co. workspace"),
      h("span.dk-clock", {}, `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`),
      h("button.dk-close", { type: "button", onclick: leave, "aria-label": "Stand up from the desk" }, "Stand up", h("kbd", {}, "Esc"))),
    h("div.dk-window", { role: "dialog", "aria-labelledby": "dk-title" },
      h("div.dk-titlebar", {}, h("span.dk-dots", { "aria-hidden": "true" }, h("i"), h("i"), h("i")),
        h("span.dk-app", {}, app), h("h2", { id: "dk-title", tabindex: "-1" }, title)),
      h("div.dk-body", {}, ...body)),
    h("div.dk-leave", { hidden: true, role: "alertdialog", "aria-label": "Stand up?" },
      h("p", {}, "Stand up now? Nothing changes, but you lose what you have done on this screen."),
      h("button.dk-btn", { type: "button", onclick: () => toggleLeave(false) }, "Keep working"),
      h("button.dk-btn.primary", { type: "button", onclick: finish }, "Stand up")));
}

function toggleLeave(on) {
  const box = root().querySelector(".dk-leave");
  box.hidden = !on;
  if (on) box.querySelector(".dk-btn")?.focus();
}

function leave() {
  if (run && run.touched && !run.done) toggleLeave(true); else finish();
}

function draw(body, title = "", app = "") {
  const screen = root().querySelector(".dk-screen");
  fill(screen, desktop(title, app, body));
}

/** The task: who it is from, the screen and the choices, which open once the
 *  player has done what the screen asks (or skips ahead). */
function drawTask(t) {
  const s = SCREEN[t.screen] || { app: "Desk", ask: "", choose: "What do you do?" };
  const choices = h("div.dk-choices", { hidden: true, role: "group", "aria-labelledby": "dk-choose" },
    h("p.dk-choose", { id: "dk-choose" }, s.choose),
    t.choices.map((c) => h(`button.dk-choice${t.helper && c.text.includes(t.helper) ? ".ask" : ""}`, { type: "button", onclick: () => choose(t, c) }, c.text)));
  const skip = h("button.dk-link.dk-skip", { type: "button", onclick: () => open(false) }, "Skip to the choices");
  const praise = h("p.dk-praise", { hidden: true, role: "status" });
  function open(earned) {
    if (!choices.hidden) return;
    choices.hidden = false;
    skip.hidden = true;
    if (earned && s.praise) { praise.hidden = false; praise.textContent = s.praise; sfx("recruit"); }
    choices.querySelector(".dk-choice")?.focus({ preventScroll: true });
    choices.scrollIntoView?.({ block: "nearest", behavior: reducedMotion() ? "auto" : "smooth" });
  }
  const hooks = { ready: (earned = false) => open(earned), touched: () => { run.touched = true; } };
  draw(h("div.dk-task", { dataset: { screen: t.screen } },
    h("aside.dk-from", {},
      h("img", { src: t.portrait, alt: "", decoding: "async" }),
      h("div", {}, h("p.dk-who", {}, t.name, h("small", {}, t.role)), h("p.dk-hook", {}, `“${t.hook}”`)),
      t.setup.map((l) => h("p.dk-setup", {}, l.replace("{who}", t.name))),
      h("p.dk-ask", {}, s.ask), t.helper ? h("p.dk-helper", {}, `${t.helper} is close by, if you want a second opinion.`) : null),
    h("div.dk-work", {}, screenFor(t, hooks), praise, skip, choices)), t.title, s.app);
  root().querySelector("#dk-title")?.focus({ preventScroll: true });
}

async function choose(t, c) {
  if (run.done) return;
  run.done = true;
  sfx("click");
  const out = run.act({ action: "choose", id: t.id, choice: c.id });
  if (out.error || !out.result) { run.done = false; return; }
  const r = out.result;
  const changed = (out.lines || []).filter((l) => l && !l.startsWith("Lesson:"));
  const queued = out.state?.training?.queued;
  if (r.good) sfx("recruit");
  draw(h("div.dk-result", { dataset: { good: String(Boolean(r.good)) } },
    h("p.dk-eyebrow", {}, r.good ? "A thoughtful call" : "Done, for better or worse"),
    h("p.dk-you", {}, `You: ${c.text}`),
    h("p.dk-reply", {}, r.reply),
    changed.length ? h("ul.dk-changed", {}, changed.map((l) => h("li", {}, l))) : null,
    h("p.dk-teaches", {}, h("strong", {}, "What this teaches: "), r.teaches),
    h("div.dk-actions", {},
      queued ? h("button.dk-btn.primary", { type: "button", onclick: () => finish(true) }, `Face ${queued.name} now`) : null,
      h(`button.dk-btn${queued ? "" : ".primary"}`, { type: "button", onclick: () => finish() }, queued ? "Later" : "Back to the site")),
    queued ? h("p.dk-later", {}, `Later keeps ${queued.name} waiting: you can face it from the map whenever you are ready.`) : null),
  t.title, "Done");
  await wait(50);
  root().querySelector(".dk-actions .dk-btn")?.focus();
}

function finish(fight = false) {
  const r = run;
  run = null;
  if (!r) return;
  const el = root();
  el.classList.add("leaving");
  document.querySelector(".token")?.classList.remove("sitting");
  setTimeout(() => {
    el.hidden = true;
    el.classList.remove("leaving");
    if (fight) r.fight(); else r.after();
  }, reducedMotion() ? 0 : 280);
}

/** Sit down at a desk. ``d`` has act (game.js: play.do with the state
 *  applied), room, screens (which screens this desk shows), name, after() to return to the map and
 *  fight() to start a fight the task queued. */
export async function openDesk(d) {
  run = { ...d, task: null, touched: false, done: false };
  const token = document.querySelector(".token");
  token?.classList.add("sitting");
  sfx("step");
  await wait(380);
  const el = root();
  fill(el, h("div.dk-art", {}, h("img.dk-photo", { src: "art/scenes/desk-closeup.jpg", alt: "" }),
    h("div.dk-screen", {})));
  $("gamebar").hidden = true;
  show("desk");
  layout(true);
  const out = d.act({ action: "task", room: d.room, ...(d.screens ? { screens: d.screens } : {}) });
  if (out.error || !out.task) {
    run.done = true;
    draw(h("div.dk-result", {}, h("p.dk-eyebrow", {}, d.name),
      h("p.dk-reply", {}, out.error || "Nothing needs you on this computer right now."),
      h("div.dk-actions", {}, h("button.dk-btn.primary", { type: "button", onclick: () => finish() }, "Back to the site"))), "All caught up", "Desk");
    root().querySelector(".dk-btn")?.focus();
    return;
  }
  run.task = out.task;
  drawTask(out.task);
}

export const atDesk = () => Boolean(run);
