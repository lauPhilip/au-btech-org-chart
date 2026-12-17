// The title screen: the Continue or Start button, the starter badges that hang
// from the org chart under the title, the class code and the confirmation
// before a new quarter replaces a running one. The markup is in index.html;
// game.js owns the game itself and calls in here. Words come from title_model.js.

import { h, img, fill } from "./ui.js";
import { savedQuarter, continueLabel, needsConfirm, confirmText, strongText, classCode, nextIndex }
  from "./title_model.js";

const $ = (id) => document.getElementById(id);

let cat = null;
let read = () => null;
let starter = null;
let entered = false;

export const getStarter = () => starter;
export function setStarter(id) { if (id) starter = id; }

/** The quarter in the save, as the title screen shows it (or null). */
export function currentSave() {
  return savedQuarter(read(), { weeks: cat?.weeks ?? 13, heads: cat?.heads?.length ?? 3 });
}

function pick(id, focus) {
  starter = id;
  for (const b of $("starters").children) {
    const on = b.dataset.id === id;
    b.setAttribute("aria-checked", String(on));
    b.tabIndex = on ? 0 : -1;
    if (on && focus) b.focus();
  }
  const who = cat.starters.find((c) => c.id === id);
  $("new-game-note").textContent = who ? `with ${who.name}, ${who.discipline.label}` : "";
}

function badge(c) {
  return h("button.tt-badge", {
    type: "button", role: "radio", "aria-checked": "false", tabIndex: -1,
    dataset: { id: c.id, disc: c.discipline.id },
    onclick: () => pick(c.id, true),
  },
  h("span.tt-clip", { "aria-hidden": "true" }),
  h("span.tt-face", {}, img(c.portrait, "")),
  h("span.tt-id", {},
    h("span.tt-name", {}, c.name),
    h(`span.chip.chip-${c.discipline.id}`, {}, c.discipline.label),
    h("span.tt-role", {}, c.role)),
  h("span.tt-quirk", {}, c.quirk),
  h("span.tt-strong", {}, strongText(c)),
  h("span.tt-check", { "aria-hidden": "true" }, "Starts with you"));
}

function renderStarters() {
  const box = $("starters");
  fill(box, cat.starters.map(badge));
  box.onkeydown = (e) => {
    const ids = cat.starters.map((c) => c.id);
    const i = nextIndex(ids.indexOf(starter), e.key, ids.length);
    if (ids[i] === starter && !["Home", "End"].includes(e.key)) return;
    e.preventDefault();
    pick(ids[i], true);
  };
  pick(starter ?? cat.starters[0].id, false);
}

function renderActions() {
  const q = currentSave();
  const label = continueLabel(q);
  const cont = $("continue");
  const fresh = $("new-game");
  cont.hidden = !label;
  $("replay-intro").hidden = !q || q.over;
  // One primary action: Continue when there is a quarter to go back to.
  fresh.classList.toggle("primary", !label);
  fresh.classList.toggle("secondary", Boolean(label));
  $("starter-hint").textContent = label ? "For a new quarter. Each is strong against different problems."
    : "Each is strong against different problems. You recruit the rest on site.";
  if (!label) return;
  $("continue-title").textContent = label.title;
  $("continue-note").textContent = label.detail;
  fill($("continue-pips"), q.over ? [] : Array.from({ length: q.headsTotal },
    (_, i) => h(`span.tt-pip${i < q.heads ? ".on" : ""}`)));
}

/** Draw the title screen from the latest save. */
export function refreshTitle() {
  renderStarters();
  renderActions();
  const s = $("title");
  // One entrance, the first time only: the badges drop onto their lanyards.
  if (!entered) { entered = true; s.classList.add("tt-enter"); setTimeout(() => s.classList.remove("tt-enter"), 1600); }
}

/** Start a new quarter, asking first if that would replace a running one. */
export function confirmStart(start) {
  const q = currentSave();
  if (!needsConfirm(q)) return start();
  const dlg = $("start-over");
  $("start-over-text").textContent = confirmText(q);
  dlg.returnValue = "";
  dlg.onclose = () => { if (dlg.returnValue === "start") start(); };
  dlg.showModal();
  $("start-over-keep").focus();
}

/** The class code field: whole numbers only, shown back as it is used. */
export function seedValue() {
  const v = classCode($("game-seed").value);
  $("game-seed").value = String(v);
  return v;
}

/** Mirror the masthead's sound and projector switches in the footer. */
function mirror(fromId, toId) {
  const from = $(fromId);
  const to = $(toId);
  if (!from || !to) return;
  const sync = () => {
    to.setAttribute("aria-pressed", from.getAttribute("aria-pressed") || "false");
    to.textContent = from.textContent;
  };
  to.addEventListener("click", () => { from.click(); sync(); });
  new MutationObserver(sync).observe(from, { attributes: true, childList: true, characterData: true, subtree: true });
  sync();
}

export function setupTitle(catalog, readSave) {
  cat = catalog;
  read = readSave;
  mirror("sound", "tt-sound");
  mirror("projector", "tt-projector");
  $("start-over").addEventListener("click", (e) => {
    const b = e.target.closest("button[value]");
    if (b) $("start-over").close(b.value);
  });
  // The teachers' note can open the class code field in the hero.
  $("tt-code-open").addEventListener("click", () => {
    $("tt-code").open = true;
    $("game-seed").focus();
  });
}
