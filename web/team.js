// The team screen (roster, squad of four, the type-chart notebook) and the
// final screen at the end of the quarter.

import { h, img, fill, chip, bar } from "./ui.js";
import { personTag, trustMeter } from "./people.js";
import { fairCard } from "./product_end.js";

let picked = null;
let pickedFrom = "";

/** A colleague's card. The button picks them for the squad; the card shows
 *  what decides that (level, how tired, trust, what they want) and keeps the
 *  rest (experience, moves, traits, their battle quirk) under "More". */
function card(c, on, full, toggle, sq) {
  const sick = sq.sick?.[c.id];
  const span = c.to ? c.to - c.from : 0;
  const into = c.to ? c.xp - c.from : 0;
  const off = (full && !on) || Boolean(sick);
  return h("div.person.rcard", { dataset: { id: c.id, disc: c.discipline.id, on: String(on), off: String(off) } },
    h("button.rcard-pick", {
      type: "button", "aria-pressed": String(on), "aria-disabled": String(off),
      "aria-label": `${c.name}, ${c.discipline.label}, level ${c.level} ${c.rank}.${on ? " In the squad." : ""}${sick ? " Off sick." : ""}`,
      onclick: () => { if (!sick) toggle(c.id); },
    },
    h("span.person-photo", {}, img(c.portrait, ""),
      on ? h("span.person-slot", { "aria-hidden": "true" }, "✓") : null),
    h("span.person-head", {}, h("span.person-name", {}, c.name), chip(c.discipline.id, c.discipline.label)),
    h("span.person-role", {}, `Level ${c.level} · ${c.rank}`)),
    h("div.person-text", {},
      h("p.rc-status", {}, tiredTag(c.fatigue), trustMeter(c.trust, true)),
      c.leaving ? h("span.sick-tag", {}, "Thinking of leaving · talk to them") : null,
      sick ? h("span.sick-tag", {}, `Off sick · back in ${sick} week${sick === 1 ? "" : "s"}`) : null,
      storyTag(sq.stories?.[c.id]),
      h("details.disclosure.rc-more", {}, h("summary", {}, `More about ${c.name}`),
        h("div.disclosure-body", {},
          c.to ? bar(`${c.name}'s experience to level ${c.level + 1}`, into, span, "xp") : null,
          h("span.person-quirk", {}, c.to ? `${into} of ${span} xp to level ${c.level + 1}` : "Top level"),
          c.next_rank ? h("span.person-quirk", {}, `${c.next_rank} at level ${c.next_rank_level}: a new move`) : null,
          h("span.rc-moves", {}, `Moves: ${c.moves.join(", ")}`),
          c.fatigue ? h("span.person-quirk", {}, c.fatigue.note) : null,
          storyHow(sq.stories?.[c.id]),
          personTag(c.person)))));
}

/** A colleague's personal story: what they want, how far it has come, and how. */
function storyTag(st) {
  if (!st) return null;
  const done = st.stage === "done";
  const step = done ? (st.lead_early ? "Done · Lead move early" : "Done")
    : st.weeks_needed ? `${st.weeks} of ${st.weeks_needed} weeks` : `Beat ${st.beat} of ${st.beats}`;
  return h("p.story", { dataset: { stage: st.stage } },
    h("span.story-goal", {}, h("strong", {}, "Wants: "), st.goal, h("span.story-step", {}, step)));
}

/** How to move a colleague's story on, for the "More" disclosure. */
const storyHow = (st) => (st && st.stage !== "done" ? h("span.story-how", {}, h("strong", {}, "How: "), st.how) : null);

/** "Rested", "Tired" and so on, with dots for how tired and what it costs. */
function tiredTag(f) {
  if (!f) return null;
  return h("span.tired", { dataset: { tired: String(f.tired), points: String(f.points) } },
    h("span.tired-dots", { "aria-hidden": "true" },
      Array.from({ length: f.max }, (_, i) => h(`span.tired-dot${i < f.points ? ".on" : ""}`))),
    h("strong", {}, f.label));
}

/** The pairs that apply to a squad of ids, as the engine works them out. */
export function activePairs(sq, ids) {
  const disc = Object.fromEntries(sq.roster.map((c) => [c.id, c.discipline.id]));
  return (sq.pairs || []).filter((p) => {
    if (!p.members.every((m) => ids.includes(m))) return false;
    if (!p.partner) return true;
    const others = ids.filter((id) => !p.members.includes(id));
    return p.partner === "any" ? others.length > 0
      : others.some((id) => disc[id] === p.partner.discipline);
  });
}

function pairWho(p, sq, cat) {
  const name = (id) => sq.roster.find((c) => c.id === id)?.name || id;
  const who = p.members.map(name);
  if (p.partner === "any") who.push("anyone");
  else if (p.partner) {
    const d = cat.disciplines.find((x) => x.id === p.partner.discipline);
    who.push(`a ${d ? d.label : p.partner.discipline} colleague`);
  }
  return who.length === 1 ? who[0] : `${who.slice(0, -1).join(", ")} + ${who[who.length - 1]}`;
}

function pairsPanel(sq, picked, cat) {
  const on = activePairs(sq, picked);
  const ids = new Set(on.map((p) => p.id));
  const off = (sq.pairs || []).filter((p) => !ids.has(p.id));
  const item = (p, live) => h(`li.pair.${p.kind}${live ? ".on" : ""}`, {},
    h("span.pair-head", {}, h("strong", {}, p.name), h("span.pair-who", {}, pairWho(p, sq, cat))),
    h("span.pair-effect", {}, `${p.kind === "friction" ? "Friction" : "Works well"}: ${p.effect}.`));
  return h("div.pairs", {},
    h("h3", {}, "Pairs in this squad"),
    on.length ? h("ul.pair-list", {}, on.map((p) => item(p, true)))
      : h("p.fine", {}, "No pairs yet. Some colleagues work better together, and some clash."),
    off.length ? h("details.disclosure.pair-more", {}, h("summary", {}, `Other pairs on your team (${off.length})`),
      h("ul.pair-list", {}, off.map((p) => item(p, false)))) : null);
}

const CELL = { 2: ["Strong", "×2", "strong"], 1: ["Even", "×1", "even"], 0.5: ["Weak", "×½", "weak"] };

function notebook(nb, cat) {
  return h("section.notebook", { "aria-labelledby": "nb-title" },
    h("h2", { id: "nb-title" }, "Type chart notebook ", h("span.count", {}, `${nb.found} of ${nb.total} found`)),
    h("p.fine", {}, "Rows are your disciplines, columns are problem types. A cell fills in once you have seen it in an encounter."),
    h("div.nb-scroll", { tabindex: "0", role: "region", "aria-label": "Type chart notebook" },
      h("table.nb", {},
        h("thead", {}, h("tr", {}, h("th", { scope: "col" }, h("span.sr", {}, "Discipline")),
          cat.types.map((t) => h("th", { scope: "col" }, t.label)))),
        h("tbody", {}, cat.disciplines.map((d) => h("tr", {},
          h("th", { scope: "row" }, chip(d.id, d.label, "small")),
          cat.types.map((t) => {
            const v = nb.cells[`${d.id}|${t.id}`];
            const [word, sign, cls] = v === undefined ? ["Not seen yet", "?", "unknown"] : CELL[v];
            return h(`td.${cls}`, { "aria-label": `${d.label} against ${t.label}: ${word}` }, sign);
          })))))));
}

/** The team: tap colleagues to choose up to four, then use the squad. */
export function renderTeam(sq, cat, { save }) {
  const key = sq.squad.join(",");
  if (pickedFrom !== key || !picked) { picked = [...sq.squad]; pickedFrom = key; }
  const draw = () => renderTeam(sq, cat, { save });
  const toggle = (id) => {
    const at = picked.indexOf(id);
    if (at >= 0) picked.splice(at, 1);
    else if (picked.length < sq.max) picked.push(id);
    draw();
    document.querySelector(`.rcard[data-id="${id}"] .rcard-pick`)?.focus();
  };
  const full = picked.length >= sq.max;
  const covered = new Set(picked.map((id) => sq.roster.find((c) => c.id === id).discipline.id));
  const changed = picked.join(",") !== key;
  fill(document.getElementById("team-body"),
    h("div.team-roster", { role: "group", "aria-label": "Your colleagues" },
      sq.roster.map((c) => card(c, picked.includes(c.id), full, toggle, sq))),
    h("aside.team-side", {},
      h("h2", {}, "Squad ", h("span.count", {}, `${picked.length} of ${sq.max}`)),
      h("p.fine", {}, "Disciplines covered"),
      h("div.covered", {}, cat.disciplines.map((d) =>
        h(`span.cov${covered.has(d.id) ? ".on" : ""}`, { dataset: { disc: d.id } },
          covered.has(d.id) ? "✓ " : "", d.label))),
      h("button.primary.start", { type: "button", disabled: !picked.length || !changed,
        onclick: () => save([...picked]) },
      !picked.length ? "Pick at least one" : changed ? "Use this squad" : "This is your squad"),
      sq.roster.length < 2 ? h("p.fine", {}, "Win colleagues over in the rooms to grow the team.") : null,
      pairsPanel(sq, picked, cat),
      sq.fatigue_help ? h("p.fine.tired-help", {}, sq.fatigue_help) : null),
    notebook(sq.notebook, cat));
}

/** The end of the quarter. */
export function renderFinal(f, { newGame, debrief, again, replay }) {
  const won = f.result === "won";
  const r = f.readiness;
  fill(document.getElementById("final-body"),
    h("div.final-hero", { dataset: { result: f.result } },
      img(won ? "art/scenes/trade-fair.jpg" : "art/scenes/office-night.jpg", "", "final-art"),
      h("div.final-card", {},
        h("p.eyebrow", {}, "The AGM has spoken"),
        h("h1", { id: "final-title", tabindex: "-1", "data-focus": "" },
          won ? "Your product is going to the spring trade fair" : "The product misses the fair this year"),
        h("p", {}, won ? "The board signs off. The squad you built made the difference."
          : "The board is not convinced. Try a squad that covers more of the type chart."),
        r ? h("p.final-ready", {}, won ? `The product made the fair at ${r.value}% ready.`
          : `The product stalled at ${r.value}% ready.`) : null,
        h("div.wcard-actions", {},
          h("button.primary", { type: "button", onclick: again || newGame }, "Play again"),
          replay ? h("button.secondary", { type: "button", onclick: replay }, "Replay this quarter") : null,
          f.report && debrief ? h("button.secondary", { type: "button", onclick: debrief },
            "See your quarter debrief") : null),
        h("p.fine", {}, "Play again starts a fresh quarter with the same starter. Replay this quarter uses the same seed, so you can try different choices."))),
    fairCard(f.fair), // how the product sold at the spring trade fair (product_end.js)
    h("dl.stats", {},
      [["Department heads won over", `${f.heads} of ${f.heads_total}`],
        ["Weeks used", `${f.weeks} of ${f.weeks_total}`],
        ["Encounters won", String(f.wins)],
        ["Colleagues on the team", String(f.team)],
        ...(r ? [["Product readiness", `${r.value}%`]] : [])].map(([k, v]) =>
        h("div.stat", {}, h("dt", {}, k), h("dd", {}, v)))),
    f.debrief?.length ? h("section.final-debrief", {}, h("h2", {}, "How the team held up"),
      f.debrief.map((t) => h("p", {}, t))) : null,
    h("h2", {}, "The squad at the AGM"),
    h("div.final-squad", {}, f.squad.map((c) => h("div.fs", { dataset: { disc: c.discipline.id } },
      img(c.portrait, ""), h("span.fs-name", {}, c.name), h("span.fine", {}, `Level ${c.level}`)))),
    h("div.wcard-actions", {}, h("button.secondary", { type: "button", onclick: newGame }, "Choose a different starter")));
}
