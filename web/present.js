// Presentations at the lectern (web/present.py, org_chart/presentations.py):
// the meeting room for training talks and the boardroom for the AGM opening.
// The scene is seen from the lectern; it crossfades between neutral, engaged
// and sceptical as the audience mood moves. Each round the player picks an
// argument card; named people interrupt with a hard question. The engine is
// the source of truth: this module only draws its replies and sends choices.

import { h, img, fill, show, reducedMotion } from "./ui.js";
import { resultSummary } from "./words.js";
import { sfx } from "./walker.js";

const $ = (id) => document.getElementById(id);
const MOODS = ["neutral", "engaged", "sceptical"];
const moodScene = (m) => (m >= 1 ? "engaged" : m <= -1 ? "sceptical" : "neutral");
const MOOD_WORD = { "-2": "Sceptical", "-1": "Doubtful", 0: "Neutral", 1: "Warm", 2: "Engaged" };

let run = null; // { bridge, opts, talk, said, presenter, done, after, leave }

function root() {
  let el = $("present");
  if (!el) {
    el = h("section.present", { id: "present", "data-screen": "", hidden: true, role: "region",
      "aria-labelledby": "pr-title" });
    $("main").append(el);
    document.addEventListener("keydown", onKey);
  }
  return el;
}

function onKey(e) {
  if (e.key !== "Escape" || !run || $("present").hidden) return;
  e.preventDefault();
  if (run.talk && !run.talk.done) confirmLeave(); else finish();
}

/** The audience, three moods stacked; only the current one is opaque. */
function scenes(base, mood) {
  return h("div.pr-scene", { "aria-hidden": "true" }, MOODS.map((m) =>
    h(`img.pr-mood${m === moodScene(mood) ? ".on" : ""}`, { src: `${base}-${m}.jpg`, alt: "", dataset: { mood: m } })));
}

function setMood(mood) {
  const want = moodScene(mood);
  for (const im of document.querySelectorAll("#present .pr-mood")) im.classList.toggle("on", im.dataset.mood === want);
  const meter = document.querySelector("#present .pr-meter");
  if (!meter) return;
  meter.setAttribute("aria-valuenow", String(mood));
  meter.setAttribute("aria-valuetext", MOOD_WORD[mood]);
  meter.querySelectorAll(".pr-pip").forEach((p, i) => p.classList.toggle("on", i - 2 === mood));
  meter.querySelector(".pr-mood-word").textContent = MOOD_WORD[mood];
}

function meter(mood) {
  return h("div.pr-meter", { role: "meter", "aria-label": "How the room feels", "aria-valuemin": "-2",
    "aria-valuemax": "2", "aria-valuenow": String(mood), "aria-valuetext": MOOD_WORD[mood] },
  h("span.pr-meter-label", {}, "The room"),
  h("span.pr-pips", {}, [-2, -1, 0, 1, 2].map((m) => h(`span.pr-pip.m${m + 2}${m === mood ? ".on" : ""}`))),
  h("span.pr-mood-word", {}, MOOD_WORD[mood]));
}

function speaker(q) {
  const face = q.portrait ? img(q.portrait, "", "pr-face")
    : h("span.pr-face.pr-crop", { style: { backgroundImage: `url(${run.talk.scene}-neutral.jpg)`, backgroundPosition: q.crop || "50% 50%" } });
  return h("div.pr-speech", { role: "note", "aria-label": `${q.speaker} asks` },
    face, h("div.pr-speech-body", {},
      h("p.pr-speech-who", {}, q.speaker, q.role ? h("span", {}, ` · ${q.role}`) : null),
      h("p.pr-speech-text", {}, `“${q.text}”`)));
}

/** The whole lectern view for the current reply. */
function draw() {
  const t = run.talk;
  const p = run.opts.presenters.find((x) => x.id === run.presenter) || run.opts.presenters[0];
  const last = run.said.filter((l) => !(t.question && l.kind === "present_question")).slice(-3);
  const choices = t.question
    ? t.question.answers.map((a) => h("button.pr-card.pr-answer", { type: "button", onclick: () => step("answer", { index: a.index }) },
      h("span.pr-card-label", {}, a.text)))
    : t.cards.map((c) => h(`button.pr-card${c.unlocked_by ? ".special" : ""}`, { type: "button", onclick: () => step("play_card", { card: c.id }) },
      c.unlocked_by ? h("span.pr-unlock", {}, c.product ? c.unlocked_by : `${c.unlocked_by} in the squad`) : null,
      h("span.pr-card-label", {}, c.label)));
  fill(root(),
    h("div.pr-view", { dataset: { audience: t.audience } },
      scenes(t.scene, t.mood),
      h("header.pr-top", {},
        h("div.pr-what", {}, h("p.eyebrow", {}, `${t.audience_name} · round ${t.round + 1} of ${t.rounds}`),
          h("h1", { id: "pr-title", tabindex: "-1" }, t.title)),
        meter(t.mood),
        h("button.ghost.pr-leave", { type: "button", onclick: confirmLeave }, "Leave the lectern", h("kbd", {}, "Esc"))),
      t.question ? speaker(t.question) : null,
      h("div.pr-said", { "aria-live": "polite" }, last.map((l) => h(`p.pr-line.${l.kind}`, {}, l.text))),
      h("div.pr-panel", {},
        p ? h("figure.pr-presenter", {}, img(p.portrait, ""), h("figcaption", {}, p.name)) : null,
        h("p.pr-stage", {}, t.question ? "Your answer" : t.stage),
        h("div.pr-cards", { role: "group", "aria-label": t.question ? "Your answer" : "Pick an argument" }, choices)),
      h("div.pr-confirm", { hidden: true, role: "alertdialog", "aria-label": "Leave the lectern?" },
        h("p", {}, run.opts.audience === "board" ? "Leave now and the board starts the AGM without your opening."
          : "Leave now and this week's talk is used up."),
        h("button.secondary", { type: "button", onclick: () => toggleConfirm(false) }, "Stay"),
        h("button.primary", { type: "button", onclick: forfeit }, "Leave the lectern"))));
  (root().querySelector(".pr-card") || root().querySelector("h1"))?.focus({ preventScroll: true });
}

function toggleConfirm(on) {
  const box = root().querySelector(".pr-confirm");
  if (!box) return;
  box.hidden = !on;
  (on ? box.querySelector(".secondary") : root().querySelector(".pr-card"))?.focus();
}

function confirmLeave() {
  if (run?.talk && !run.talk.done) toggleConfirm(true); else finish();
}

function forfeit() {
  run.bridge.abandon();
  finish();
}

async function step(name, arg) {
  if (run.busy) return;
  run.busy = true;
  sfx("click");
  const out = run.bridge[name](arg);
  run.busy = false;
  if (out.error) { run.said.push({ kind: "error", text: out.error }); draw(); return; }
  run.said.push(...out.lines);
  run.talk = out.talk;
  const react = out.lines.filter((l) => l.kind === "react").pop();
  if (react) sfx(react.fit >= 1 ? "recruit" : react.fit <= -1 ? "weak" : "click");
  setMood(out.talk.mood);
  if (out.talk.done) {
    if (out.state) run.apply({ state: out.state, save: out.save, lines: out.outcome?.lines || [] });
    await new Promise((r) => setTimeout(r, reducedMotion() ? 0 : 700));
    ending(out);
    return;
  }
  draw();
}

/** The result card: how the room ended up and what it gave. */
function ending(out) {
  const t = out.talk;
  const agm = t.audience === "board";
  sfx(t.mood >= 1 ? "win" : t.mood <= -1 ? "lose" : "click");
  run.done = true;
  const lines = [...(out.lines.filter((l) => l.kind === "present_end").map((l) => l.text)), ...(out.outcome?.lines || [])];
  const summary = resultSummary(lines.map((text) => ({ cls: "plain", text })));
  fill(root(),
    h("div.pr-view.pr-over", { dataset: { audience: t.audience } },
      scenes(t.scene, t.mood),
      h("div.pr-result", { role: "dialog", "aria-labelledby": "pr-title" },
        h("p.eyebrow", {}, agm ? "Your opening to the board" : t.title),
        h("h1", { id: "pr-title", tabindex: "-1" }, t.result.label),
        meter(t.mood),
        // The few lines that matter, short; every line in full on tap (words.js).
        h("ul.pr-outcome", {}, summary.shown.map((l) => h("li", {}, l.text))),
        summary.cut ? h("details.disclosure", {}, h("summary", {}, `Everything that happened (${lines.length})`),
          h("ul.pr-outcome.pr-full", {}, lines.map((l) => h("li", {}, l)))) : null,
        h("button.primary.pr-go", { type: "button", onclick: finish }, agm ? "Face the board" : "Back to the map"))));
  root().querySelector(".pr-go").focus();
}

function finish() {
  const r = run;
  run = null;
  if (!r) return;
  root().hidden = true;
  r.after(r.done);
}

/** The first card: the topic and who presents with you. */
function lobby() {
  const o = run.opts;
  const agm = o.audience === "board";
  run.presenter ??= o.presenters[0]?.id;
  fill(root(),
    h("div.pr-view.pr-over", { dataset: { audience: o.audience } },
      scenes(o.audience === "board" ? "art/scenes/present-boardroom" : "art/scenes/present-meeting-room", 0),
      h("div.pr-result.pr-lobby", { role: "dialog", "aria-labelledby": "pr-title" },
        h("p.eyebrow", {}, agm ? "The AGM opens with your presentation" : "A talk in the meeting room"),
        h("h1", { id: "pr-title", tabindex: "-1" }, o.title),
        h("p", {}, agm ? "The board listens first and asks hard questions. A good opening makes the AGM a little easier; a poor one makes it harder."
          : `${o.audience_name} have come to listen. A good talk gives your colleague experience and the team a lift.`),
        o.why ? h("p.pr-why", {}, o.why) : [
          h("p.pr-pick", { id: "pr-pick" }, "Who presents with you?"),
          h("div.pr-people", { role: "radiogroup", "aria-labelledby": "pr-pick" }, o.presenters.map((p) =>
            h("button.pr-person", { type: "button", role: "radio", "aria-checked": String(p.id === run.presenter),
              dataset: { disc: p.discipline.id }, onclick: () => { run.presenter = p.id; lobby(); } },
            img(p.portrait, ""), h("span", {}, h("strong", {}, p.name), h("small", {}, p.discipline.label)))))],
        h("div.pr-actions", {},
          o.why ? null : h("button.primary.pr-start", { type: "button", onclick: begin }, "Step up to the lectern"),
          h("button.secondary", { type: "button", onclick: finish }, agm ? "Skip the opening" : "Not now")))));
  (root().querySelector(".pr-person[aria-checked=true]") || root().querySelector(".pr-start") || root().querySelector("button"))?.focus();
}

function begin() {
  const out = run.bridge.start({ audience: run.opts.audience, presenter: run.presenter });
  if (out.error) { run.opts = { ...run.opts, why: out.error }; lobby(); return; }
  run.talk = out.talk;
  run.said = out.lines;
  sfx("door");
  draw();
}

/** Open the lectern. ``d`` has bridge (engine.present), apply (game.js),
 *  audience ("colleagues" or "board") and after(done), called on leaving. */
export function openPresentation(d) {
  const opts = d.bridge.options({ audience: d.audience });
  if (opts.error) { d.after(false); return; }
  run = { ...d, opts, talk: null, said: [], presenter: null, done: false, busy: false };
  $("gamebar").hidden = true;
  root();
  show("present");
  lobby();
}

export const presenting = () => Boolean(run);
