// The end-of-quarter debrief: what the quarter looked like, panel by panel,
// with one sentence each that links it to real project work, reflection
// questions, and "Download my quarter" (a print sheet for PDF and a Markdown
// file). The report comes from the engine (org_chart/debrief.py) on the final
// state; this module only draws it. It adds its own screen and stylesheet, so
// index.html needs no changes.

import { h, fill } from "./ui.js";
import { CHARTS } from "./debrief_charts.js";
import { outcome, longDate, facts, markdown, fileName, download } from "./debrief_export.js";

const NAME_KEY = "oc-debrief-name";
const PRINT = { w: 330, fs: 11 };
let observer = null;

function readName() {
  try { return localStorage.getItem(NAME_KEY) || ""; } catch { return ""; }
}

function storeName(v) {
  try { localStorage.setItem(NAME_KEY, v); } catch { /* private mode */ }
}

/** The screen and its stylesheet, created once. */
function screen() {
  let el = document.getElementById("debrief");
  if (el) return el;
  if (!document.querySelector('link[href="debrief.css"]')) {
    document.head.append(h("link", { rel: "stylesheet", href: "debrief.css" }));
  }
  el = h("section", { id: "debrief", "data-screen": "", hidden: true, "aria-labelledby": "debrief-title" });
  document.getElementById("main").append(el);
  return el;
}

/** Draw a chart at the width its box has, and again whenever that changes. */
function live(box, panel) {
  box.dataset.panel = panel.id;
  box._panel = panel;
  observer ??= new ResizeObserver((entries) => {
    for (const e of entries) {
      const w = Math.floor(e.contentRect.width);
      if (!w || Number(e.target.dataset.w) === w) continue;
      e.target.dataset.w = String(w);
      const fs = parseFloat(getComputedStyle(e.target).fontSize) || 16;
      // The smallest chart labels are 0.78 of fs: keep them at 15px or more on screen.
      e.target.replaceChildren(CHARTS[e.target._panel.id](e.target._panel, { w, fs: Math.max(fs * 0.92, 15 / 0.78) }));
    }
  });
  observer.observe(box);
  return box;
}

function panelCard(p, i) {
  return h("article.dpanel", { "aria-labelledby": `dp-${p.id}`, dataset: { panel: p.id } },
    h("p.dpanel-num", { "aria-hidden": "true" }, String(i + 1).padStart(2, "0")),
    h("h2", { id: `dp-${p.id}` }, p.title),
    live(h("div.dchart-box"), p),
    h("p.dsentence", {}, p.sentence),
    h("details.dnumbers", {}, h("summary", {}, "The numbers in words"), h("p", {}, p.alt)));
}

function factList(r, cls) {
  return h(`dl.${cls}`, {}, facts(r).map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", {}, v))));
}

/** The one- to two-page sheet that window.print() turns into a PDF. */
function printSheet(r, name, date) {
  return h("div.dprint", { "aria-hidden": "true" },
    h("header.dprint-head", {},
      h("div", {}, h("p.dprint-brand", {}, "Org Chart · Klods & Co."), h("h1", {}, "My quarter debrief")),
      h("dl.dprint-meta", {},
        h("div", {}, h("dt", {}, "Name"), h("dd.dprint-name", {}, name || "—")),
        h("div", {}, h("dt", {}, "Date"), h("dd", {}, date)),
        h("div", {}, h("dt", {}, "Seed"), h("dd", {}, String(r.seed))))),
    h("p.dprint-outcome", {}, outcome(r)),
    factList(r, "dprint-facts"),
    h("div.dprint-grid", {}, r.panels.map((p) => h("section.dprint-panel", {},
      h("h2", {}, p.title), CHARTS[p.id](p, PRINT), h("p", {}, p.sentence)))),
    h("section.dprint-questions", {}, h("h2", {}, "Questions to reflect on"),
      h("ol", {}, r.questions.map((q) => h("li", {}, q, h("span.dprint-answer"))))),
    h("p.dprint-foot", {}, "Made with Org Chart, a teaching game from Aarhus University, BTECH."));
}

/** Draw the debrief from the final state. ``back`` returns to the final screen. */
export function renderDebrief(final, { back, newGame }) {
  const el = screen();
  const r = final?.report;
  if (!r) {
    fill(el, h("div.dhead", {}, h("h1", { id: "debrief-title", tabindex: "-1", "data-focus": "" }, "No debrief yet"),
      h("p", {}, "The debrief opens once the AGM is over."),
      h("button.primary", { type: "button", onclick: back }, "Back")));
    return;
  }
  const date = longDate();
  const nameInput = h("input", { id: "debrief-name", type: "text", autocomplete: "name", value: readName(),
    placeholder: "Optional, for the report", maxlength: "80",
    oninput: (e) => {
      storeName(e.target.value);
      el.querySelector(".dprint-name").textContent = e.target.value || "—";
    } });
  const won = r.result === "won";
  fill(el,
    h("header.dhead", { dataset: { result: r.result || "open" } },
      h("p.eyebrow", {}, `Quarter debrief · seed ${r.seed} · ${date}`),
      h("h1", { id: "debrief-title", tabindex: "-1", "data-focus": "" }, "How your quarter went"),
      h("p.dlead", {}, outcome(r), " ", won ? "Here is what got you there." : "Here is what the board saw."),
      r.partial ? h("p.fine", {}, "This quarter was saved before the debrief existed, so some charts are incomplete.") : null,
      factList(r, "dfacts")),
    h("div.dtools", { role: "group", "aria-label": "Download my quarter" },
      h("label.dname", {}, "Your name", nameInput),
      h("button.primary", { type: "button", onclick: () => window.print() }, "Print or save as PDF"),
      h("button.secondary", { type: "button",
        onclick: () => download(markdown(r, { name: nameInput.value, date }), fileName(r)) }, "Download as text"),
      h("span.dtools-gap"),
      h("button.secondary", { type: "button", onclick: back }, "Back to the results"),
      h("button.secondary", { type: "button", onclick: newGame }, "Play a new quarter")),
    h("div.dgrid", {}, r.panels.map(panelCard)),
    h("section.dquestions", { "aria-labelledby": "dq-title" },
      h("h2", { id: "dq-title" }, "Questions to reflect on"),
      h("ol", {}, r.questions.map((q) => h("li", {}, q)))),
    printSheet(r, nameInput.value, date));
}
