// A room: who is there right now, the problem waiting, the department head,
// and the recruiting talk with a colleague.

import { h, img, fill, chip } from "./ui.js";
import { sceneFor } from "./map.js";

const MOODS = { focused: "Focused", chatty: "Chatty", busy: "Busy", stressed: "Stressed" };

function personCard(p, open, onTalk) {
  let action;
  if (p.can_talk && open) {
    action = h("button.primary", { type: "button", onclick: () => onTalk(p.id) }, `Talk to ${p.name}`);
  } else {
    action = h("p.person-note", {}, p.note || "The quarter is over");
  }
  return h("article.pcard", { dataset: { disc: p.discipline.id } },
    img(p.portrait, "", "pcard-photo"),
    h("div.pcard-text", {},
      h("div.pcard-head", {}, h("h3", {}, p.name), chip(p.discipline.id, p.discipline.label, "small")),
      h("p.pcard-role", {}, p.role),
      h("p.mood", { dataset: { mood: p.mood } }, MOODS[p.mood] || p.mood,
        p.chatty && p.can_talk ? " · will drop a hint up front" : ""),
      action));
}

function problemCard(p, hd, { face, avoid }) {
  const time = hd.left > 0;
  return h("article.wcard.problem", {},
    img(p.portrait, "", "wcard-photo"),
    h("div.wcard-text", {},
      h("p.eyebrow", {}, p.solved ? "A problem you have solved before" : "A problem waits here"),
      h("h3", {}, p.name),
      chip(p.type.id, p.type.label, "small"),
      h("div.wcard-actions", {},
        h("button.primary", { type: "button", disabled: !time, onclick: () => face(p.id) },
          "Face it", h("span.cost", {}, " · 1 week")),
        h("button.secondary", { type: "button", onclick: () => avoid(p.id) }, "Avoid it")),
      p.solved ? null : h("p.fine", {}, "Avoiding is free, but the board remembers at the AGM.")));
}

function headCard(hd0, hd, challenge) {
  return h("article.wcard.head", {},
    img(hd0.portrait, "", "wcard-photo"),
    h("div.wcard-text", {},
      h("p.eyebrow", {}, "Department head"),
      h("h3", {}, hd0.name),
      h("p", {}, `${hd0.phases.length} rounds in a row: ${hd0.phases.join(", then ")}.`),
      h("div.wcard-actions", {},
        h("button.primary", { type: "button", disabled: hd.left <= 0, onclick: () => challenge(hd0.id) },
          "Challenge", h("span.cost", {}, " · 2 weeks")))));
}

function agmCard(hd, agm) {
  return h("article.wcard.agm", {},
    img("art/scenes/agm-board.jpg", "", "wcard-photo"),
    h("div.wcard-text", {},
      h("p.eyebrow", {}, hd.agm_due ? "The quarter is over" : "The end of the quarter"),
      h("h3", {}, "The AGM"),
      h("p", {}, "The board asks about everything you avoided or never met. Win and the product goes to the fair."),
      h("div.wcard-actions", {},
        h("button.primary", { type: "button", onclick: () => agm() }, "Call the AGM"))));
}

/** The room screen. */
export function renderRoom(gs, handlers) {
  const r = gs.room;
  const hd = gs.header;
  const open = !hd.agm_due;
  const scene = document.getElementById("room-scene");
  scene.src = sceneFor(r.id, r.scene);
  document.getElementById("room-title").textContent = r.name;
  fill(document.getElementById("room-lines"), r.lines.map((t) => h("p", {}, t)));
  const waiting = [
    ...(hd.agm_due || (r.agm && hd.agm_open) ? [agmCard(hd, handlers.agm)] : []),
    ...r.heads.map((x) => headCard(x, hd, handlers.challenge)),
    ...r.problems.map((p) => problemCard(p, hd, handlers)),
  ];
  const usual = r.usual.length
    ? h("p.fine", {}, `${r.usual.map((c) => c.name).join(" and ")} usually ${r.usual.length > 1 ? "work" : "works"} here, but ${r.usual.length > 1 ? "are" : "is"} somewhere else right now.`)
    : null;
  fill(document.getElementById("room-body"),
    h("section.room-col", { "aria-labelledby": "who-here" },
      h("h2", { id: "who-here" }, "Who is here"),
      r.people.length ? h("div.pcards", {}, r.people.map((p) => personCard(p, open, handlers.talk)))
        : h("p.empty", {}, "Nobody is here right now. People move around as you walk the site."),
      r.roamer ? h("p.visitor-note", {}, `${r.roamer.name} is here too.`) : null,
      usual),
    h("section.room-col", { "aria-labelledby": "waits-here" },
      h("h2", { id: "waits-here" }, "What waits here"),
      waiting.length ? h("div.wcards", {}, waiting) : h("p.empty", {}, "Nothing needs you in this room right now.")));
}

/** The recruiting talk. ``t`` is the talk view, with ``outcome`` once it ends. */
export function renderTalk(t, { pitch, go }) {
  const done = Boolean(t.outcome);
  const pitches = h("div.pitches", { role: "group", "aria-label": "What do you talk about?" },
    t.pitches.map((p) => h("button.pitch", {
      type: "button", disabled: done || t.tried.includes(p.value),
      onclick: () => pitch(p.value) }, p.label)));
  const outcome = !done ? null : h(`div.outcome.${t.outcome}`, { role: "status" },
    h("h2", {}, t.outcome === "yes" ? `${t.name} is in` : `${t.name} says not now`),
    h("p", {}, t.outcome === "yes"
      ? "They join the team. Set your squad of four on the Team screen."
      : "Try again in a couple of weeks. Listen for what they care about."),
    h("div.wcard-actions", {},
      h("button.primary", { type: "button", onclick: () => go("room") }, "Back to the room"),
      h("button.secondary", { type: "button", onclick: () => go("team") }, "See your team")));
  fill(document.getElementById("talk-body"),
    h("aside.talk-who", { dataset: { disc: t.discipline.id } },
      img(t.portrait, "", "talk-photo"),
      h("div.talk-id", {},
        h("h1", { id: "talk-title", tabindex: "-1", "data-focus": "" }, t.name),
        h("p", {}, chip(t.discipline.id, t.discipline.label), " ", t.role),
        h("p.talk-quirk", {}, t.quirk))),
    h("div.talk-main", {},
      h("div.talk-log", { "aria-live": "polite" }, t.said.map((line, i) =>
        h(`p.talk-line${line.startsWith("“") ? ".quote" : ""}${i === t.said.length - 1 ? ".last" : ""}`, {}, line))),
      done ? outcome : h("div.talk-ask", {},
        h("p.talk-left", {}, `Pitches left: ${t.left} of ${t.left + t.misses}`),
        pitches)));
}
