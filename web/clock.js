// The office clock: time passes on the map by itself, not by walking.
//
// Every ``slot_seconds`` of active map time (web/floorplan.json "clock") the
// clock asks web/play.py to move the world on one slot ("advance"). It counts
// only while the map is in use: it waits while a dialogue panel, an
// encounter, the introduction, the result dialog or the team screen is open,
// and while the tab is hidden. It never ends the week: at Friday evening it
// stops until an encounter or a department head spends the week. Between
// slots it asks for a small idle step now and then (spots.js), which is only
// for show. For a quick look, ``?slot=3`` in the address makes a slot last
// three seconds.

import { today } from "./map.js";

const STEP = 0.25; // seconds between checks

/** One check of the clock, pure for the tests: how much active time has
 *  passed in this slot, and whether a slot is due. */
export function clockStep(elapsed, dt, { paused, stopped, seconds }) {
  if (stopped) return { elapsed: 0, fire: false };
  if (paused) return { elapsed, fire: false };
  const next = elapsed + dt;
  return next >= seconds ? { elapsed: 0, fire: true } : { elapsed: next, fire: false };
}

/** The thin line under the time of day in the bar (walk.css). */
function progress(done, stopped) {
  const bar = document.getElementById("gamebar");
  bar?.style.setProperty("--slot-done", done.toFixed(3));
  if (bar) bar.dataset.clock = stopped ? "stopped" : "";
}

/** Start the clock. ``hooks``: paused(), stopped(), tick() and idle(). */
export function createClock(config = {}, hooks) {
  const param = Number(new URLSearchParams(location.search).get("slot"));
  const seconds = param > 0 ? param : config.slot_seconds ?? 45;
  const idleEvery = config.idle_seconds ?? 5;
  let elapsed = 0;
  let sinceIdle = 0;
  const timer = setInterval(() => {
    const paused = Boolean(hooks.paused()) || document.hidden;
    const stopped = Boolean(hooks.stopped());
    const out = clockStep(elapsed, STEP, { paused, stopped, seconds });
    elapsed = out.elapsed;
    progress(elapsed / seconds, stopped);
    if (out.fire) hooks.tick();
    if (paused) return;
    sinceIdle += STEP;
    if (sinceIdle >= idleEvery) { sinceIdle = 0; hooks.idle?.(); }
  }, STEP * 1000);
  return { seconds, stop: () => clearInterval(timer), reset: () => { elapsed = 0; } };
}

let lastOffice = "";

/** After a slot: who is looking for you, overheard exchanges, office events.
 *  ``ctx`` has say (bubbles), talk (web/talk.py), toast and the header. */
export function chatter(out, { say, talk, toast, header }) {
  const seeking = (out.bubbles || []).filter((b) => b.kind === "seeking");
  const heard = talk ? talk.overheard().bubbles || [] : [];
  say(seeking);
  heard.slice(0, 2 - Math.min(2, seeking.length)).forEach((b, i) => {
    setTimeout(() => say([{ id: b.lines[0].speaker, text: b.lines[0].text }]), 300 + i * 2600);
    if (b.lines[1]) setTimeout(() => say([{ id: b.lines[1].speaker, text: b.lines[1].text }]), 1900 + i * 2600);
  });
  if (!seeking.length && !heard.length) say(out.bubbles);
  const now = talk ? talk.office().now : null;
  today(heard, now); // the strip under the map
  const key = now ? `${now.id}:${header.week}:${header.day}` : "";
  if (now && key !== lastOffice) toast(now.start || now.text || now.name);
  lastOffice = key;
}
