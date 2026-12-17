// What you can do where you stand. Reaching a person or a thing on the map
// opens a dialogue panel in the Open Door style: a portrait, a name and role,
// a few lines of text and choice buttons. This module turns a spot and the
// campaign state into that panel's content; ``renderDialogue`` draws any
// content of that shape, so other sources of lines can feed the same panel.

import { h, img, fill, chip } from "./ui.js";
import { sceneFor } from "./map.js";
import { trainPanel } from "./train.js";
import { productPanel } from "./product.js";
import { trustMeter } from "./people.js";
import { reveal, setupPace } from "./pace.js";
import { withoutPitchCount } from "./words.js";

const MOODS = { focused: "Focused", chatty: "Chatty", busy: "Busy", stressed: "Stressed" };

/**
 * The panel. ``d`` is plain data:
 *   { portrait, art, name, role, chip: {kind, label}, eyebrow, lines: [{text, quote}],
 *     choices: [{label, cost, primary, disabled, onclick, tone}], note, closable,
 *     mood: pleased | calm | worried | annoyed, trust: state.trust entry,
 *     status: small tags beside the name [{text, kind} or {pips: [left, total]}],
 *     tip: {label, text} behind a disclosure, size: "tall" for more of the map,
 *     artNode: a drawn picture instead of ``art``, body: a node under the lines }
 * New lines (``fresh`` not false) appear at a readable pace (pace.js).
 */
/** A small status tag beside the name: a mood, what they care about, pitches left as pips. */
function statusTag(t) {
  if (t.pips) {
    const [left, total] = t.pips;
    return h("span.tag.dlg-pips", { "aria-label": `${left} of ${total} pitches left` }, "Pitches",
      Array.from({ length: total }, (_, i) => h(`span.pip${i < left ? ".on" : ""}`, { "aria-hidden": "true" })));
  }
  return h(`span.tag${t.kind ? `.${t.kind}` : ""}`, {}, t.text);
}

/** The lines: what was said before your last reply reads quieter than the latest exchange. */
function lineNodes(lines) {
  const lastYou = lines.findLastIndex((l) => /^You:/.test(l.text));
  return lines.map((l, i, all) => h(`p.dlg-line${l.quote ? ".quote" : ""}${l.fresh === false ? "" : ".fresh"}${i <= lastYou ? ".old" : ""}${i === all.length - 1 ? ".last" : ""}`, {}, l.text));
}

export function renderDialogue(el, d, onClose) {
  el.hidden = !d;
  el.dataset.size = d?.size ?? ""; // "tall": the whiteboard and the product card get more of the map
  if (!d) { el.replaceChildren(); return; }
  if (!el.dataset.paced) { el.dataset.paced = "1"; setupPace(el); }
  fill(el,
    h("div.dlg-art", { dataset: { disc: d.disc ?? "", mood: d.mood ?? "" } },
      d.portrait ? img(d.portrait, "", "dlg-portrait") : d.artNode ?? img(d.art, "", "dlg-scene")),
    h("div.dlg-main", {},
      h("div.dlg-head", {},
        h("div.dlg-who", {},
          d.eyebrow ? h("p.eyebrow", {}, d.eyebrow) : null,
          h("h2", { id: "dlg-title", tabindex: "-1" }, d.name),
          d.role || d.chip ? h("p.dlg-role", {}, d.chip ? chip(d.chip.kind, d.chip.label, "small") : null, d.role ? ` ${d.role}` : "") : null,
          d.trust || d.status?.length ? h("p.dlg-status", {}, (d.status || []).map(statusTag),
            d.trust ? trustMeter(d.trust, true) : null) : null),
        d.closable === false ? null
          : h("button.secondary.dlg-close", { type: "button", onclick: onClose }, "Back to the map", h("kbd", {}, "Esc"))),
      h("div.dlg-lines", { "aria-live": "polite" }, lineNodes(d.lines || [])),
      d.body ?? null, // richer content, such as the product card (product.js)
      d.note ? h("p.fine.dlg-note", {}, d.note) : null,
      d.tip ? h("details.disclosure.dlg-tip", {}, h("summary", {}, d.tip.label), h("div.disclosure-body", {}, h("p", {}, d.tip.text))) : null,
      d.choices?.length ? h("div.dlg-choices", { role: "group", "aria-label": "What do you do?" },
        d.choices.map((c, i) => h(`button.${c.primary ? "primary" : "choice"}`, {
          type: "button", disabled: Boolean(c.disabled), onclick: c.onclick, dataset: { tone: c.tone?.toLowerCase() ?? "" } },
        i < 9 ? h("kbd.dlg-key", { "aria-hidden": "true" }, String(i + 1)) : null,
        c.tone ? h("span.tone-tag", {}, c.tone) : null, h("span.dlg-say", {}, c.label),
        c.cost ? h("span.cost", {}, ` · ${c.cost}`) : null))) : null));
  reveal(el.querySelector(".dlg-lines"));
}

function personPanel(p, ctx) {
  const base = { portrait: p.portrait, name: p.name, role: p.role, disc: p.discipline.id, trust: ctx.gs.trust?.[p.id],
    chip: { kind: p.discipline.id, label: p.discipline.label },
    status: MOODS[p.mood] ? [{ text: MOODS[p.mood], kind: `mood-${p.mood}` }] : [] };
  if (p.recruited) {
    return { ...base, lines: [{ text: ctx.chat(p), quote: true }],
      choices: [{ label: "See your team", onclick: () => ctx.go("team") }] };
  }
  if (!p.can_talk) return { ...base, lines: [{ text: p.quirk }], note: p.note || "The quarter is over." };
  if (p.known) base.status.push({ text: `Cares about ${p.known}` });
  return { ...base, lines: [{ text: p.quirk }],
    note: p.chatty ? "In a chatty mood: they will drop a hint up front." : "",
    tip: { label: "How recruiting works", text: "You get three pitches. Listen for what they care about, and match your tone to the person." },
    choices: [{ label: `Ask ${p.name} to join the team`, primary: true, onclick: () => ctx.talk(p.id) }] };
}

let heard = []; // the recruiting talk's lines already shown, so only new ones are paced

/** The recruiting talk, with ``outcome`` once it ends. */
export function talkPanel(t, ctx) {
  const done = Boolean(t.outcome);
  const seen = t.said.slice(0, heard.length).every((x, i) => x === heard[i]) ? heard.length : 0;
  heard = [...t.said];
  const base = { portrait: t.portrait, name: t.name, role: t.role, disc: t.discipline.id,
    chip: { kind: t.discipline.id, label: t.discipline.label }, trust: ctx.gs.trust?.[t.id],
    // "(Pitches left: 2.)" is shown as pips beside the name.
    lines: t.said.map((text, i) => ({ text: withoutPitchCount(text), quote: text.startsWith("“"),
      fresh: i >= seen && !text.startsWith("You:") })) };
  if (!done) {
    return { ...base, closable: false, size: "tall",
      status: [{ pips: [t.left, t.left + t.misses] }, ...(t.known ? [{ text: `Cares about ${t.known}` }] : [])],
      tip: { label: "How pitching works", text: `${t.known ? `You have heard ${t.name} cares about ${t.known}; that pitch has a star. ` : ""}How you say it matters too: a cautious person distrusts a big sell, and a showman finds a low-key pitch flat.` },
      choices: t.pitches.map((p) => ({ label: p.value === t.known ? `${p.text} ★` : p.text, tone: p.label,
        disabled: p.disabled || t.tried.includes(p.id), onclick: () => ctx.pitch(p.id) })) };
  }
  const yes = t.outcome === "yes";
  return { ...base, eyebrow: yes ? `${t.name} is in` : `${t.name} says not now`,
    note: yes ? "They join the team. Set your squad of four on the Team screen."
      : "Try again in a couple of weeks. Listen for what they care about.",
    choices: yes ? [{ label: "See your team", primary: true, onclick: () => ctx.go("team") }] : [] };
}

function problemPanel(p, ctx, who = null) {
  const time = ctx.gs.header.left > 0;
  const scene = ctx.more?.problems.find((x) => x.id === p.id)?.scene;
  return { portrait: who?.portrait || p.portrait, art: scene, name: who?.name || p.name, role: who ? p.name : "",
    eyebrow: p.solved ? "A problem you have solved before" : "A problem waits here",
    chip: { kind: p.type.id, label: p.type.label },
    lines: [{ text: ctx.P.problems[p.id] || "" }],
    note: p.solved ? "" : "Avoiding is free, but the board remembers at the AGM.",
    choices: [{ label: "Face it", cost: "1 week", primary: true, disabled: !time, onclick: () => ctx.face(p.id) },
      { label: "Avoid it", onclick: () => ctx.avoid(p.id) }] };
}

function headPanel(x, ctx) {
  return { portrait: x.portrait, name: x.name, eyebrow: "Department head",
    lines: [{ text: `${x.phases.length} rounds in a row: ${x.phases.join(", then ")}.` },
      { text: "Win them over and the rooms behind them open." }],
    choices: [{ label: "Challenge", cost: "2 weeks", primary: true, disabled: ctx.gs.header.left <= 0,
      onclick: () => ctx.challenge(x.id) }] };
}

function thingPanel(t, ctx) {
  const trained = trainPanel(t, ctx); // workshops, the rehearsal and the early AGM (train.js)
  if (trained) return trained;
  if (t.product) return productPanel(t, ctx); // the brief, features, milestones, visitors (product.js)
  const hd = ctx.gs.header;
  const room = ctx.cat.rooms.find((r) => r.id === t.room);
  const agm = t.agm && (hd.agm_open || hd.agm_due);
  // A break in the canteen (org_chart/breaks.py): lunch or a proper rest.
  const rest = t.break && (ctx.gs.breaks || []).find((b) => b.kind === t.break);
  const choices = agm ? [{ label: "Call the AGM", primary: true, onclick: () => ctx.agm() }]
    : t.present ? [{ label: "Give a presentation", primary: true, onclick: () => ctx.present(t.present) }]
    : t.desk ? [{ label: "Use the computer", primary: true, onclick: () => ctx.desk(t) }]
    : rest ? [{ label: rest.label, cost: rest.cost, primary: true, disabled: Boolean(rest.why), onclick: () => ctx.rest(rest.kind) }] : [];
  return { art: sceneFor(t.room, room?.scene), name: t.name, role: room?.name ?? "",
    eyebrow: agm ? "The end of the quarter" : rest ? "Time for a break?" : "You take a closer look",
    lines: [{ text: t.text }, ...(agm ? [{ text: "The board asks about everything you avoided or never met. Win and the product goes to the fair." }] : [])],
    note: rest?.why || "", choices };
}

/** The panel for a spot on the map, or null if there is nothing to show. */
export function dialogueFor(spot, ctx) {
  const r = ctx.gs.room;
  if (spot.kind === "person") {
    const p = r.people.find((x) => x.id === spot.id);
    return p ? personPanel(p, ctx) : null;
  }
  if (spot.kind === "problem") {
    const p = r.problems.find((x) => x.id === spot.id);
    return p ? problemPanel(p, ctx) : null;
  }
  if (spot.kind === "roamer") {
    const p = r.problems.find((x) => x.id === spot.problem);
    if (p) return problemPanel(p, ctx, spot);
    return { portrait: spot.portrait, name: spot.name, eyebrow: "A visitor", lines: [{ text: `${spot.name} is here, looking around.` }] };
  }
  if (spot.kind === "head") {
    const x = r.heads.find((y) => y.id === spot.id);
    return x ? headPanel(x, ctx) : null;
  }
  const t = ctx.P.things.find((x) => x.id === spot.id);
  return t ? thingPanel(t, ctx) : null;
}

/** The written line a recruited colleague says, by mood. */
export const chatLine = (P, p) => P.chat[p.mood] || P.chat.focused;
