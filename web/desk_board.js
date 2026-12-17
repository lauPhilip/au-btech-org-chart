// The planning board on the desk screen: jobs go onto presses (slots) by
// dragging with a finger or mouse, or by tapping a job and then a press; the
// keyboard does the same with Enter or Space. The sums are pure functions, so
// the node tests can check them without a browser.

import { h, fill } from "./ui.js";

const SAFETY = /maintenance|service|safety|guard|inspection|check/i;

/** Is this job the safety work the plan should keep? */
export const isSafety = (job) => Boolean(job.safety ?? SAFETY.test(`${job.id} ${job.name}`));

/** Hours planned on each slot, from ``plan`` (job id -> slot id). */
export function loads(plan, jobs, slots) {
  const out = Object.fromEntries(slots.map((s) => [s.id, 0]));
  for (const j of jobs) if (plan[j.id] in out) out[plan[j.id]] += Number(j.hours) || 0;
  return out;
}

/** How the plan stands: every job placed, any press over capacity, and
 *  whether the safety work is in. ``text`` says it in one sentence. */
export function status(plan, jobs, slots) {
  const load = loads(plan, jobs, slots);
  const over = slots.filter((s) => load[s.id] > s.capacity);
  const left = jobs.filter((j) => !(j.id in plan) || !slots.some((s) => s.id === plan[j.id]));
  const safety = jobs.filter(isSafety);
  const safe = safety.every((j) => !left.includes(j));
  let text = "Everything fits, safety work included.";
  if (over.length) text = `${over[0].name} is ${load[over[0].id] - over[0].capacity} hours over.`;
  else if (!safe) text = `${safety[0].name} is not planned yet.`;
  else if (left.length) text = `${left.length} job${left.length === 1 ? "" : "s"} still to place.`;
  return { load, over: over.map((s) => s.id), left: left.map((j) => j.id), safe, done: !left.length, fits: !over.length, text };
}

/** Move job ``id`` to ``slot`` (null takes it off the board). */
export const place = (plan, id, slot) => {
  const next = { ...plan };
  if (slot) next[id] = slot; else delete next[id];
  return next;
};

export function boardScreen(t, hooks) {
  const c = t.content;
  let plan = {};
  let picked = null;
  const root = h("div.dk-board");
  const say = h("p.dk-board-status", { role: "status" });

  function chipFor(j) {
    const el = h(`button.dk-job${isSafety(j) ? ".safety" : ""}`, { type: "button", "aria-pressed": String(picked === j.id),
      dataset: { job: j.id }, onclick: (e) => { if (!e.detail || !el.dragged) pick(j.id); el.dragged = false; } },
    h("span", {}, j.name), h("small", {}, `${j.hours} h`));
    el.addEventListener("pointerdown", (e) => drag(e, el, j.id));
    return el;
  }

  function drop(id, slot) {
    plan = place(plan, id, slot);
    picked = null;
    hooks.touched();
    draw();
    const st = status(plan, c.jobs, c.slots);
    if (st.done) hooks.ready(st.fits && st.safe);
  }

  function pick(id) {
    picked = picked === id ? null : id;
    draw();
    root.querySelector(picked ? ".dk-slot" : `[data-job="${id}"]`)?.focus();
  }

  /** Drag with pointer events; a press that barely moves is a tap (click). */
  function drag(e, el, id) {
    if (e.button > 0) return;
    const start = { x: e.clientX, y: e.clientY };
    let moved = false;
    el.setPointerCapture?.(e.pointerId);
    const move = (ev) => {
      const dx = ev.clientX - start.x;
      const dy = ev.clientY - start.y;
      if (!moved && Math.hypot(dx, dy) < 8) return;
      moved = true;
      el.classList.add("dragging");
      el.style.translate = `${dx}px ${dy}px`;
      ev.preventDefault();
    };
    const up = (ev) => {
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", up);
      el.removeEventListener("pointercancel", up);
      el.classList.remove("dragging");
      el.style.translate = "";
      if (!moved) return;
      el.dragged = true;
      el.style.visibility = "hidden";
      const under = document.elementFromPoint(ev.clientX, ev.clientY)?.closest("[data-slot]");
      el.style.visibility = "";
      if (under) drop(id, under.dataset.slot === "tray" ? null : under.dataset.slot);
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", up);
    el.addEventListener("pointercancel", up);
  }

  function draw() {
    const st = status(plan, c.jobs, c.slots);
    const tray = c.jobs.filter((j) => st.left.includes(j.id));
    fill(root,
      h("div.dk-tray", { dataset: { slot: "tray" }, role: "group", "aria-label": "Jobs to plan",
        onclick: (e) => { if (picked && e.target === e.currentTarget) drop(picked, null); } },
      tray.length ? tray.map(chipFor) : h("p.dk-empty", {}, "All jobs are on the board.")),
      h("div.dk-slots", {}, c.slots.map((s) => {
        const pct = Math.min(100, (st.load[s.id] / s.capacity) * 100);
        return h(`div.dk-slot${st.over.includes(s.id) ? ".over" : ""}`, { dataset: { slot: s.id }, tabindex: picked ? "0" : "-1",
          role: "group", "aria-label": `${s.name}: ${st.load[s.id]} of ${s.capacity} hours${picked ? ". Press Enter to place the job here" : ""}`,
          onclick: (e) => { if (picked && !e.target.closest(".dk-job")) drop(picked, s.id); },
          onkeydown: (e) => { if (picked && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); drop(picked, s.id); } } },
        h("p.dk-slot-name", {}, s.name, h("small", {}, `${st.load[s.id]} / ${s.capacity} h`)),
        h("span.dk-cap", { "aria-hidden": "true" }, h("span", { style: { width: `${pct}%` } })),
        c.jobs.filter((j) => plan[j.id] === s.id).map(chipFor));
      })),
      h("div.dk-board-foot", {}, say, c.note ? h("p.dk-board-note", {}, c.note) : null));
    say.textContent = picked ? "Now tap a press to put the job there." : st.text;
    root.classList.toggle("picking", Boolean(picked));
  }

  draw();
  return root;
}
