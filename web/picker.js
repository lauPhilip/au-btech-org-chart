// The squad picker: twelve colleague cards, the squad with levels, the
// problem or department head, the seed and the start button.

import { h, chip, img, clear, fill } from "./ui.js";

const MAX_SQUAD = 4;
const MIN_LEVEL = 1;
const MAX_LEVEL = 15;
export const DEFAULT_LEVEL = 6;

const RANKS = [["junior", 1], ["specialist", 5], ["lead", 10]];

let catalog = null;
let onStart = () => {};
const pick = { squad: [], target: { kind: "problem", id: "surprise_audit" }, seed: 1 };

export function setupPicker(data, start, previous) {
  catalog = data;
  onStart = start;
  if (previous) Object.assign(pick, structuredClone(previous));
  render();
}

export function currentRequest() {
  const req = { squad: pick.squad.map((m) => ({ ...m })), seed: pick.seed };
  if (pick.target.kind === "head") req.head = pick.target.id;
  else req.problem = pick.target.id;
  return req;
}

function colleague(id) {
  return catalog.colleagues.find((c) => c.id === id);
}

function render() {
  renderRoster();
  renderBrief();
}

function toggle(id) {
  const at = pick.squad.findIndex((m) => m.id === id);
  if (at >= 0) pick.squad.splice(at, 1);
  else if (pick.squad.length < MAX_SQUAD) pick.squad.push({ id, level: DEFAULT_LEVEL });
  render();
  document.querySelector(`.person[data-id="${id}"]`)?.focus();
}

function renderRoster() {
  const roster = clear(document.getElementById("roster"));
  const full = pick.squad.length >= MAX_SQUAD;
  for (const c of catalog.colleagues) {
    const slot = pick.squad.findIndex((m) => m.id === c.id);
    const chosen = slot >= 0;
    roster.append(h("button.person", {
      type: "button", dataset: { id: c.id, disc: c.discipline.id },
      "aria-pressed": String(chosen),
      "aria-disabled": String(full && !chosen),
      "aria-label": `${c.name}, ${c.discipline.label}, ${c.role}. ${c.quirk}`
        + (chosen ? ` In your squad, slot ${slot + 1}.` : full ? " Your squad is full." : ""),
      onclick: () => (full && !chosen ? flashFull() : toggle(c.id)),
    },
    h("span.person-photo", {}, img(c.portrait, ""),
      chosen ? h("span.person-slot", { "aria-hidden": "true" }, String(slot + 1)) : null),
    h("span.person-text", {},
      h("span.person-head", {}, h("span.person-name", {}, c.name), chip(c.discipline.id, c.discipline.label)),
      h("span.person-role", {}, c.role),
      h("span.person-quirk", {}, c.quirk))));
  }
}

function flashFull() {
  const note = document.getElementById("squad-note");
  if (!note) return;
  note.textContent = "Your squad is full. Remove someone first.";
  note.classList.remove("flash");
  void note.offsetWidth;
  note.classList.add("flash");
}

function rankOf(level) {
  return RANKS.filter(([, at]) => level >= at).pop()[0];
}

function stepper(member) {
  const c = colleague(member.id);
  const set = (level) => {
    member.level = Math.max(MIN_LEVEL, Math.min(MAX_LEVEL, level));
    renderBrief();
    document.querySelector(`.slot[data-id="${member.id}"] .level-value`)?.focus();
  };
  const known = RANKS.filter(([, at]) => member.level >= at).map(([r]) => c.moves[r]);
  return h("li.slot", { dataset: { id: c.id, disc: c.discipline.id } },
    h("span.slot-photo", {}, img(c.portrait, "")),
    h("span.slot-text", {},
      h("span.slot-name", {}, c.name, " ", chip(c.discipline.id, c.discipline.label, "small")),
      h("span.slot-moves", {}, `${rankOf(member.level)}: ${known.join(", ")}`)),
    h("span.level", { role: "group", "aria-label": `${c.name}'s level` },
      h("button.step", { type: "button", "aria-label": `Lower ${c.name}'s level`,
        disabled: member.level <= MIN_LEVEL, onclick: () => set(member.level - 1) }, "−"),
      h("output.level-value", { tabindex: "0", "aria-live": "polite" }, `Level ${member.level}`),
      h("button.step", { type: "button", "aria-label": `Raise ${c.name}'s level`,
        disabled: member.level >= MAX_LEVEL, onclick: () => set(member.level + 1) }, "+")),
    h("button.remove", { type: "button", "aria-label": `Remove ${c.name}`,
      onclick: () => toggle(c.id) }, "Remove"));
}

function option(kind, id, title, sub, chipEl) {
  const on = pick.target.kind === kind && pick.target.id === id;
  return h("label.target", { "data-on": String(on) },
    h("input", { type: "radio", name: "target", value: `${kind}:${id}`, checked: on,
      onchange: () => { pick.target = { kind, id }; renderBrief(); } }),
    h("span.target-text", {}, h("span.target-name", {}, title), h("span.target-sub", {}, sub)),
    chipEl);
}

function problemName(id) {
  return catalog.problems.find((p) => p.id === id)?.name ?? id;
}

function renderBrief() {
  const brief = document.getElementById("brief");
  const n = pick.squad.length;
  fill(brief, 
    h("h2", {}, "Your squad ", h("span.count", {}, `${n} of ${MAX_SQUAD}`)),
    n ? h("ol.slots", {}, pick.squad.map(stepper))
      : h("p.empty", {}, "Choose colleagues from the cards. Moves unlock at level 5 and level 10."),
    h("p.note", { id: "squad-note", role: "status" }),
    h("fieldset.targets", {},
      h("legend", {}, "Problem"),
      catalog.problems.map((p) => option("problem", p.id, p.name,
        `Scepticism ${p.scepticism}`, chip(p.type.id, p.type.label, "small")))),
    h("fieldset.targets", {},
      h("legend", {}, "Or a department head"),
      catalog.heads.map((hd) => option("head", hd.id, hd.name,
        `${hd.place}: ${hd.phases.map(problemName).join(", then ")}`, null))),
    h("div.start-row", {},
      h("label.seed", {}, "Seed",
        h("input", { type: "number", inputmode: "numeric", min: "0", value: String(pick.seed),
          oninput: (e) => { pick.seed = Math.max(0, parseInt(e.target.value, 10) || 0); } })),
      h("button.primary.start", { type: "button", disabled: !n,
        onclick: () => onStart(currentRequest()) },
      n ? "Start the encounter" : "Pick at least one colleague")),
  );
}
