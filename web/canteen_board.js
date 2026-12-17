// The canteen noticeboard (web/canteen.py "noticeboard"): the blank cards and
// the lined sign-up sheet in art/scenes/noticeboard.jpg are filled in here
// with this week's office events, news from upstairs, rumours, the Friday bar
// sign-up and job ads. Tap a card to read it large; the panel can also show
// the whole board as plain text. Reading the board costs no time.

import { h, fill } from "./ui.js";

// Where the cards are in noticeboard.jpg (1600 x 900), as fractions: x, y, w, h.
export const CARDS = {
  week: [0.139, 0.178, 0.122, 0.22], news: [0.3, 0.2, 0.156, 0.187], weekno: [0.1375, 0.453, 0.075, 0.134],
  rumour0: [0.279, 0.461, 0.112, 0.25], rumour1: [0.4125, 0.353, 0.111, 0.194], ad2: [0.355, 0.653, 0.161, 0.197],
  signup: [0.5475, 0.187, 0.195, 0.471], ad0: [0.761, 0.269, 0.109, 0.259], ad1: [0.755, 0.6, 0.1125, 0.2],
};
const SHORT = { Monday: "Mon", Tuesday: "Tue", Wednesday: "Wed", Thursday: "Thu", Friday: "Fri" };

/** The cards' words from the board data: [{id, head, lines}]. Pure, for the tests. */
export function boardCards(b) {
  const L = b.labels;
  const cards = [
    { id: "week", head: L.events, lines: b.events.length ? b.events.map((e) => `${SHORT[e.day] ?? e.day}: ${e.name}`) : [b.quiet] },
    { id: "news", head: L.news, lines: b.news.length ? b.news : ["Nothing from upstairs this week."] },
    { id: "weekno", head: `Week ${b.week}`, lines: [] },
    ...b.rumours.map((r, i) => ({ id: `rumour${i}`, head: L.rumours, lines: [r] })),
    { id: "signup", head: L.signup, lines: b.signup.length ? b.signup : [b.signup_none], sheet: true },
    ...(b.ads.length ? b.ads : [b.ads_none]).map((a, i) => ({ id: `ad${i}`, head: L.ads, lines: [a] })),
  ];
  return cards.filter((c) => CARDS[c.id]);
}

function zoom(stage, card) {
  stage.querySelector(".nb-zoom")?.remove();
  const back = h("button.secondary.cn-btn", { type: "button", onclick: () => { box.remove(); stage.querySelector(`[data-card="${card.id}"]`)?.focus(); } }, "Back to the board");
  const box = h("div.nb-zoom", { role: "dialog", "aria-label": card.head },
    h("div.nb-zoomcard", { dataset: { card: card.id } }, h("h3", {}, card.head),
      card.sheet ? h("ol", {}, card.lines.map((l) => h("li", {}, l))) : card.lines.map((l) => h("p", {}, l)), back));
  stage.append(box);
  back.focus();
}

/** Draw the board into a canteen scene frame (canteen_scene.js). */
export function drawBoard({ stage, body }, run, { failed }) {
  const out = run.act({ action: "noticeboard" });
  if (!out.board) { failed(body, out); return; }
  const cards = boardCards(out.board);
  for (const c of cards) {
    const [x, y, w, hgt] = CARDS[c.id];
    stage.append(h(`button.nb-card${c.sheet ? ".sheet" : ""}`, {
      type: "button", dataset: { card: c.id },
      style: { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${hgt * 100}%` },
      "aria-label": `${c.head}: ${c.lines.join(". ")}`, onclick: () => zoom(stage, c) },
    h("span.nb-head", {}, c.head), c.sheet ? h("ol.nb-sheet", {}, c.lines.map((l) => h("li", {}, l)))
      : c.lines.map((l) => h("span.nb-line", {}, l))));
  }
  const all = h("div.nb-all", { hidden: true }, cards.filter((c) => c.lines.length).map((c) =>
    h("section", {}, h("h3", {}, c.head), h("ul", {}, c.lines.map((l) => h("li", {}, l))))));
  const toggle = h("button.choice.cn-btn", { type: "button", "aria-expanded": "false", onclick: () => {
    all.hidden = !all.hidden;
    toggle.setAttribute("aria-expanded", String(!all.hidden));
    toggle.textContent = all.hidden ? "Read the whole board" : "Hide the list";
  } }, "Read the whole board");
  fill(body, h("p.cn-lead", {}, "Tap a card to read it. Reading the board takes no time."), h("div.cn-actions", {}, toggle), all);
  stage.querySelector(".nb-card")?.focus({ preventScroll: true });
}
