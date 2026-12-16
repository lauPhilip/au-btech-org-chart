// The encounter screen: the scene, the problem card, the active colleague's
// panel with moves, the squad bench and the log of the last turn.

import { h, chip, bar, img, clear, fill, reducedMotion } from "./ui.js";

const PROBLEM_SIDE = new Set(["attack", "undercut", "outage", "freeze", "backlog",
  "burnout", "burnout_tick", "faint", "wait", "lost"]);
const GOOD = new Set(["solved", "won", "phase", "safeguard", "thaw", "cleanse",
  "backlog_cleared", "credibility_restored", "burnout_blocked", "heal", "heal_squad"]);

let handlers = { move: () => {}, swap: () => {}, wait: () => {} };
let busy = false;

export function setHandlers(next) {
  handlers = next;
}

export function setBusy(value) {
  busy = value;
  document.getElementById("encounter").toggleAttribute("aria-busy", value);
  for (const b of document.querySelectorAll("#panel .move, #panel .wait-btn, #bench .member")) {
    b.classList.toggle("waiting", value);
  }
}

export function isBusy() {
  return busy;
}

function statusNotes(s) {
  const notes = [];
  if (s.status.frozen) notes.push(`${s.status.frozen} is frozen until Finance answers it`);
  if (s.status.credibility < 1) notes.push(`Credibility ${Math.round(s.status.credibility * 100)}%`);
  if (s.status.backlog) notes.push(`Backlog +${s.status.backlog}`);
  if (s.status.shield) notes.push("Next hit is halved");
  notes.push(s.status.safeguard ? "Governance in place" : "No AI safeguard");
  return notes;
}

function renderProblem(s, ctx) {
  const p = s.problem;
  const card = document.getElementById("problem-card");
  const phase = s.phases > 1 ? `${ctx.headName}, phase ${s.phase + 1} of ${s.phases}` : ctx.place;
  fill(card, 
    h("div.problem-top", {},
      img(p.portrait || ctx.headPortrait, "", "problem-face"),
      h("div", {},
        phase ? h("p.eyebrow", {}, phase) : null,
        h("h1", { id: "problem-name", tabindex: "-1", "data-focus": "" }, p.name),
        chip(p.type.id, p.type.label))),
    h("div.meter-row", {},
      h("span", {}, "Scepticism"),
      h("span.meter-num", {}, `${p.scepticism} / ${p.max}`)),
    bar(`Scepticism ${p.scepticism} of ${p.max}`, p.scepticism, p.max, "scepticism"),
    h("ul.notes", {}, statusNotes(s).map((n) => h("li", {}, n))),
  );
  const scene = document.getElementById("scene");
  if (p.scene && scene.getAttribute("src") !== p.scene) scene.src = p.scene;
  scene.hidden = !p.scene;
}

function moveButton(m, i) {
  const bits = [m.discipline.label];
  if (m.power) bits.push(`power ${m.power}`);
  if (m.uses_left !== null) bits.push(`${m.uses_left} left`);
  if (m.risky) bits.push("may misfire");
  const why = m.frozen ? "Frozen" : m.uses_left === 0 ? "Used up" : "";
  return h("button.move", {
    type: "button", dataset: { disc: m.discipline.id, id: m.id },
    disabled: !m.available,
    "aria-keyshortcuts": String(i + 1),
    onclick: () => !busy && handlers.move(m.id),
  },
  h("span.key", { "aria-hidden": "true" }, String(i + 1)),
  h("span.move-text", {},
    h("span.move-name", {}, m.name),
    h("span.move-meta", {}, why ? `${why} · ${bits[0]}` : bits.join(" · "))),
  m.risky ? h("span.risk", { title: "Can misfire without a safeguard" }, "Risky") : null);
}

function renderPanel(s) {
  const c = s.squad[s.active];
  const panel = document.getElementById("panel");
  const flags = [];
  if (c.burnout) flags.push("Burning out");
  if (c.out_turns) flags.push(`In the outage for ${c.out_turns} more turn${c.out_turns > 1 ? "s" : ""}`);
  fill(panel, 
    h("div.active", { dataset: { disc: c.discipline.id } },
      img(c.portrait, "", "active-photo"),
      h("div.active-text", {},
        h("p.eyebrow", {}, `Turn ${s.turn + 1} · on the floor`),
        h("h2.active-name", {}, c.name),
        h("p.active-meta", {}, chip(c.discipline.id, c.discipline.label), ` Level ${c.level}`))),
    h("div.meter-row", {}, h("span", {}, "Morale"), h("span.meter-num", {}, `${c.morale} / 100`)),
    bar(`${c.name}'s morale ${c.morale} of 100`, c.morale, 100),
    flags.length ? h("p.flags", {}, flags.join(" · ")) : null,
    h("h3.moves-title", {}, "Moves"),
    h("div.moves", { role: "group", "aria-label": `${c.name}'s moves` }, s.moves.map(moveButton)),
    s.can_wait ? h("div.wait", {},
      h("p", {}, "Nobody in the squad can act this turn."),
      h("button.primary.wait-btn", { type: "button", "aria-keyshortcuts": "W",
        onclick: () => !busy && handlers.wait() }, "Wait a turn")) : null,
  );
}

function renderBench(s) {
  const bench = clear(document.getElementById("bench"));
  s.squad.forEach((c, i) => {
    const active = i === s.active;
    const state = c.fainted ? "Out for today" : active ? "On the floor"
      : c.out_turns ? `Stuck ${c.out_turns} turn${c.out_turns > 1 ? "s" : ""}` : "Tap to swap in";
    bench.append(h("button.member", {
      type: "button", dataset: { disc: c.discipline.id },
      "aria-current": active ? "true" : null,
      disabled: !c.can_swap,
      "aria-keyshortcuts": `Shift+${i + 1}`,
      "aria-label": `${c.name}, ${c.discipline.label}, level ${c.level}, morale ${c.morale}. ${state}.`,
      onclick: () => !busy && handlers.swap(i),
    },
    img(c.portrait, "", "member-photo"),
    h("span.member-text", {},
      h("span.member-name", {}, c.name, c.burnout ? h("span.burn", {}, " · burnout") : null),
      bar(`${c.name}'s morale`, c.morale, 100),
      h("span.member-state", {}, state))));
  });
}

/** Draw the whole encounter from a bridge state. */
export function renderEncounter(s, ctx) {
  renderProblem(s, ctx);
  renderPanel(s);
  renderBench(s);
}

/** Show the last turn's lines. ``entries`` are {kind, text}. */
export function renderLog(turn, entries, error) {
  const log = clear(document.getElementById("log"));
  if (error) {
    log.append(h("p.log-line.bad", {}, error));
    return;
  }
  if (!entries.length) {
    log.append(h("p.log-line.hint", {}, "Choose a move, or swap in a colleague whose discipline suits this problem."));
    return;
  }
  log.append(h("p.log-turn", {}, `Turn ${turn}`));
  for (const e of entries) {
    const side = PROBLEM_SIDE.has(e.kind) ? "them" : GOOD.has(e.kind) ? "good" : "us";
    log.append(h(`p.log-line.${side}`, {}, e.text));
  }
}

/** A short shake on the card that took the hit. */
export function pulse(events) {
  if (reducedMotion()) return;
  const hit = (sel) => {
    const el = document.querySelector(sel);
    if (!el) return;
    el.classList.remove("hit");
    void el.offsetWidth;
    el.classList.add("hit");
  };
  if (events.some((e) => e.kind === "move" && e.damage)) hit("#problem-card");
  if (events.some((e) => ["attack", "misfire", "burnout_tick"].includes(e.kind))) hit("#panel .active");
}
