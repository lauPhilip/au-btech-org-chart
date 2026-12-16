// Battle feedback: plays a turn's events one after another with a floating
// number, a stamp, a shake and a sound for each, then draws the final state.
// A tap, a click or Space skips to the end; with reduced motion the turn is
// drawn at once. The turn log text is kept as before.

import { h, reducedMotion } from "./ui.js";
import { renderEncounter, renderLog } from "./encounter.js";
import { frames, cue } from "./sequence.js";
import { learn, labels, describe } from "./hints.js";
import { play } from "./sound.js";

const $ = (id) => document.getElementById(id);
let skipping = false;
let wake = null;

function layer() {
  let el = $("fx-layer");
  if (!el) {
    el = h("div.fx-layer", { id: "fx-layer", "aria-hidden": "true" });
    document.body.append(el);
  }
  return el;
}

function toastRegion() {
  let el = $("fx-toast");
  if (!el) {
    el = h("div.fx-toast", { id: "fx-toast", role: "status", "aria-live": "polite" });
    document.body.append(el);
  }
  return el;
}

/** Put a short-lived label over an element, in a layer that survives redraws. */
function over(el, cls, text, tone) {
  if (!el) return;
  const r = el.getBoundingClientRect();
  if (!r.width) return;
  // Numbers rise from the right of the card's bar, below the name and clear of the
  // stamp, which sits on the middle.
  const bar = cls === "fx-float" ? el.querySelector(".bar")?.getBoundingClientRect() : null;
  const at = bar?.width ? { left: bar.left + bar.width * 0.85, top: bar.bottom + 6 }
    : { left: r.left + r.width * (cls === "fx-float" ? 0.7 : 0.5), top: r.top + r.height * (cls === "fx-float" ? 0.6 : 0.55) };
  const node = h(`div.${cls}.tone-${tone || "plain"}`, {
    style: { left: `${at.left}px`, top: `${at.top}px` },
  }, text);
  layer().append(node);
  setTimeout(() => node.remove(), 1600);
}

function retrigger(el, cls) {
  if (!el || reducedMotion()) return;
  el.classList.remove(cls);
  void el.offsetWidth;
  el.classList.add(cls);
}

// -- bars: keep the old width for a moment so the drain is visible ----------------

function bars() {
  const map = new Map();
  const add = (key, el) => el && map.set(key, el);
  add("problem", document.querySelector("#problem-card .bar-fill"));
  const name = document.querySelector("#panel .active-name")?.textContent;
  add(`panel:${name}`, document.querySelector("#panel .bar-fill"));
  document.querySelectorAll("#bench .member").forEach((m, i) => add(`bench:${i}`, m.querySelector(".bar-fill")));
  return map;
}

function captureBars() {
  return new Map([...bars()].map(([k, el]) => [k, el.style.width]));
}

function tweenBars(before) {
  for (const [key, el] of bars()) {
    const from = before.get(key);
    const to = el.style.width;
    if (!from || from === to) continue;
    el.style.transition = "none";
    el.style.width = from;
    void el.offsetWidth;
    el.style.transition = "";
    el.style.width = to;
  }
}

// -- where a cue lands -----------------------------------------------------------

function targets(c, s) {
  if (c.target === "problem") return [$("problem-card")];
  if (c.target === "stage") return [$("stage")];
  if (c.target === "bench") return [$("bench")];
  if (c.target === "panel") return [document.querySelector("#panel .active")];
  if (c.target === "move") {
    const btn = [...document.querySelectorAll("#panel .move")]
      .find((b) => b.querySelector(".move-name")?.textContent === c.move);
    return [btn || document.querySelector("#panel .moves")];
  }
  if (c.target === "member") {
    const i = s.squad.findIndex((m) => m.name === c.who);
    const out = [document.querySelectorAll("#bench .member")[i]];
    if (i === s.active) out.unshift(document.querySelector("#panel .active"));
    return out.filter(Boolean);
  }
  return [];
}

function showCue(c, s) {
  const els = targets(c, s);
  const main = els[0];
  for (const el of els) {
    if (c.shake) retrigger(el, "fx-shake");
    if (c.flash) retrigger(el, "fx-flash");
  }
  if (c.float) over(main, "fx-float", c.float, c.tone);
  if (c.stamp) over(main, "fx-stamp", c.stamp, c.tone);
  if (c.banner) over(main, "fx-banner", c.banner, c.tone);
  if (c.target === "move" && c.tone === "ice") retrigger(main, "fx-freeze");
  play(c.sound);
}

// -- skipping --------------------------------------------------------------------

function skip(e) {
  if (e?.type === "keydown") {
    if (![" ", "Enter", "Escape"].includes(e.key)) return;
    e.preventDefault();
  }
  skipping = true;
  if (wake) wake();
}

function wait(ms) {
  if (skipping) return Promise.resolve();
  return new Promise((done) => {
    const t = setTimeout(done, ms);
    wake = () => { clearTimeout(t); done(); };
  });
}

function arm(on) {
  const stage = $("encounter");
  const btn = $("fx-skip");
  if (on) {
    document.addEventListener("keydown", skip, true);
    stage.addEventListener("pointerdown", skip, true);
    if (!btn) $("stage").append(h("button.fx-skip", { id: "fx-skip", type: "button", onclick: skip }, "Skip"));
  } else {
    document.removeEventListener("keydown", skip, true);
    stage.removeEventListener("pointerdown", skip, true);
    btn?.remove();
    wake = null;
  }
}

/** Show a toast for new notebook cells. */
function announce(fresh, names) {
  if (!fresh.length) return;
  const region = toastRegion();
  const text = `New in your notebook: ${fresh.map((f) => describe(f, names)).join("; ")}`;
  const node = h("p.fx-toast-line", {}, text);
  region.append(node);
  setTimeout(() => node.remove(), 4200);
}

/** Play one turn. ``t`` has prev, final, events, entries ({kind, text} per
 * event), ctx, error and learned (the chart cells the turn showed). */
export async function animateTurn(t) {
  const { prev, final, events, entries, ctx } = t;
  const focusId = document.activeElement?.closest?.("#panel .move")?.dataset.id;
  const log = $("log");
  $("fx-toast")?.replaceChildren(); // the last turn's news makes way for this one
  skipping = reducedMotion() || !events.length || !prev;
  const steps = prev ? frames(prev, events, final) : [];
  log.setAttribute("aria-busy", "true");
  arm(!skipping);
  let sounded = null;
  for (let i = 0; i < events.length && !skipping; i++) {
    const before = captureBars();
    renderEncounter(steps[i], ctx);
    tweenBars(before);
    renderLog(final.turn, entries.slice(0, i + 1).filter((e) => e.text));
    const c = cue(events[i]);
    showCue(c, steps[i]);
    if (c.sound) sounded = c.sound;
    await wait(c.hold);
  }
  arm(false);
  const fresh = learn(t.learned);
  renderEncounter(final, ctx);
  renderLog(final.turn, entries.filter((e) => e.text), t.error);
  log.removeAttribute("aria-busy");
  announce(fresh, { ...(prev ? labels(prev) : {}), ...labels(final) });
  if (focusId) document.querySelector(`#panel .move[data-id="${focusId}"]`)?.focus();
  if (final.result) {
    // A short moment on the result before the overlay, even after a skip.
    const won = final.result === "won";
    const end = cue({ kind: won ? "won" : "lost" });
    if (sounded !== end.sound) {
      over($("stage"), "fx-banner", end.banner, end.tone);
      play(end.sound);
      skipping = false;
      await wait(800);
    }
  }
  layer().replaceChildren();
}
