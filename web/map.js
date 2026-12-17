// The hub: the bar with the week, the heads and the squad, and the panel
// beside the walkable map (web/walker.js): where you are, the news, the
// buttons for what is within reach and a list of every room, which is also
// the keyboard and screen-reader way to walk.

import { h, img, fill } from "./ui.js";

// Rooms without their own illustration borrow a fitting one.
const FALLBACK_SCENE = { open_office: "art/scenes/office-night.jpg",
  canteen: "art/scenes/cover-exterior.jpg" };

/** "The CTO" in the middle of a sentence reads "the CTO". */
export const inSentence = (name) => name.replace(/^The /, "the ");

export const sceneFor = (id, scene) => scene || FALLBACK_SCENE[id] || "art/scenes/cover-exterior.jpg";

const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The bar under the masthead: time, heads, squad and the two places to go. */
export function renderGamebar(hd, current, { go }) {
  const pct = Math.round(((hd.weeks - hd.left) / hd.weeks) * 100);
  const navs = current === "encounter" ? [] : [["map", "Site"], ["team", "Team"]];
  fill(document.getElementById("gamebar"),
    h("div.gb-clock", {},
      h("strong.gb-week", {}, `Week ${hd.week} of ${hd.weeks}`),
      h("span.gb-sub", {}, hd.left ? `${plural(hd.left, "week")} left · ${hd.day} ${hd.slot}`
        : "The quarter is over"),
      h("span.gb-track", { role: "meter", "aria-label": "Weeks used", "aria-valuemin": "0",
        "aria-valuemax": String(hd.weeks), "aria-valuenow": String(hd.weeks - hd.left) },
      h("span.gb-fill", { style: { width: `${pct}%` } }))),
    h("div.gb-heads", { "aria-label": `${hd.heads} of ${hd.heads_total} department heads won over` },
      h("span.gb-label", {}, "Heads"),
      h("span.gb-dots", { "aria-hidden": "true" },
        Array.from({ length: hd.heads_total }, (_, i) => h(`span.gb-dot${i < hd.heads ? ".on" : ""}`))),
      h("span.gb-count", {}, `${hd.heads}/${hd.heads_total}`)),
    h("div.gb-squad", { "aria-label": `Squad: ${hd.squad.map((c) => c.name).join(", ")}` },
      hd.squad.map((c) => h("span.gb-face", { dataset: { disc: c.discipline.id, tired: String(Boolean(c.tired)) },
        title: `${c.name}, level ${c.level}${c.tired ? ", tired" : ""}` },
        img(c.portrait, ""), h("span.gb-lvl", { "aria-hidden": "true" }, String(c.level))))),
    navs.length ? h("div.gb-nav", {}, navs.map(([id, label]) => h("button.gb-btn", {
      type: "button", "aria-current": current === id || (id === "map" && current === "room") ? "page" : null,
      onclick: () => go(id) }, label))) : null);
}

function status(info, r) {
  if (!r.open) return `Locked. Opens after ${inSentence(info.opens_name)}`;
  const bits = [];
  if (r.here) bits.push("You are here");
  bits.push(r.people.length ? plural(r.people.length, "person", "people") : "Nobody here");
  if (r.problems.length) bits.push(r.problems.length === 1 ? "a problem waits" : `${r.problems.length} problems`);
  if (r.heads.length) bits.push(r.heads.join(", "));
  if (r.visitors.length) bits.push(r.visitors.join(", "));
  return bits.join(" · ");
}

/** The list of rooms beside the map: the keyboard and screen-reader way to walk. */
function roomList(gs, cat, walkToRoom) {
  const byId = Object.fromEntries(gs.map.map((r) => [r.id, r]));
  return cat.rooms.map((info) => {
    const r = byId[info.id];
    return h("li", {}, h("button.room-row", {
      type: "button", dataset: { id: info.id, open: String(r.open) },
      "aria-disabled": r.open ? null : "true", "aria-current": r.here ? "location" : null,
      onclick: () => (r.open ? walkToRoom(info.id) : walkToRoom(info.id, true)),
    }, h("span.rr-name", {}, info.name), h("span.rr-sub", {}, status(info, r)),
    r.problems.length && r.open ? h("span.rr-dot", { "aria-hidden": "true" }) : null));
  });
}

/** The side of the map: where you are, the quarter's news and all the rooms. */
export function renderSide(gs, cat, { walkToRoom, agm, help, queued }) {
  const hd = gs.header;
  const r = gs.room;
  const info = cat.rooms.find((x) => x.id === r.id);
  document.getElementById("map-title").textContent = r.name;
  const scene = document.getElementById("here-scene");
  const src = sceneFor(r.id, r.scene || info?.scene);
  if (scene.getAttribute("src") !== src) scene.src = src;
  // Refill only when something changed, so a slot of the clock does not repeat
  // the same lines (and a screen reader does not read them out again).
  const lines = r.lines.slice(-3);
  const hereLines = document.getElementById("here-lines");
  if (hereLines.dataset.text !== lines.join("\n")) {
    hereLines.dataset.text = lines.join("\n");
    fill(hereLines, lines.map((t) => h("p", {}, t)));
  }
  headlines(gs.news);
  document.getElementById("walk-help").textContent = hd.agm_due ? "" : hd.agm_open
    ? "The boardroom is open. Call the AGM at the board table when you are ready, or keep building the team."
    : help;
  const banner = document.getElementById("agm-banner");
  const waiting = !hd.agm_due && gs.training?.queued; // a fight a task let come to a head, left for later
  banner.hidden = !hd.agm_due && !waiting;
  if (hd.agm_due) {
    fill(banner, h("p", {}, h("strong", {}, "The quarter is over. "), "The board is waiting for you."),
      h("button.primary", { type: "button", onclick: () => agm() }, "Go to the AGM"));
  } else if (waiting) {
    fill(banner, h("p", {}, h("strong", {}, `${waiting.name} is waiting. `), "It came to a head and will not go away."),
      h("button.primary", { type: "button", onclick: () => queued() }, `Face ${waiting.name}`, h("span.cost", {}, " · 1 week")));
  }
  fill(document.getElementById("rooms"), roomList(gs, cat, walkToRoom));
}

const VERB = { person: "Talk to", roamer: "Talk to", head: "Meet", problem: "Inspect", thing: "Look at" };

/** "Look at the finance PC": a thing's name that starts with The, A or An reads in lower case after the verb. Pure. */
export const promptLabel = (s) => `${VERB[s.kind]} ${s.name.split(",")[0].replace(/^(The|An|A) /, (w) => w.toLowerCase())}`;

/** The buttons for what is within reach, over the bottom of the map. */
export function renderPrompt(nearby, open) {
  const el = document.getElementById("walk-prompt");
  if (!nearby.length) {
    fill(el, h("span.quiet", {}, "Walk up to someone to talk, or to something to inspect it."));
    return;
  }
  fill(el, nearby.slice(0, 4).map((s, i) => h(`button.act${i ? "" : ".first"}`, { type: "button", onclick: () => open(s.key) },
    promptLabel(s), i ? null : h("kbd", { "aria-label": "or press E" }, "E"))));
}

/** On big screens the map takes the height left under the bars. */
export function fitChrome() {
  const walk = document.querySelector(".walk");
  if (!walk || document.getElementById("map").hidden) return;
  const gap = parseFloat(getComputedStyle(document.querySelector("main")).paddingBottom) || 16;
  const top = walk.getBoundingClientRect().top + window.scrollY;
  document.documentElement.style.setProperty("--chrome", `${Math.ceil(top + gap)}px`);
}

/** A news item is a line of text, or { text, kind } from the stories. */
/** A news item is a line of text, { text, kind }, or a shock in play from the
 *  campaign (org_chart/shocks.py view: title, text, weeks_left). */
const asItem = (n) => (typeof n === "string" ? { text: n }
  : { text: n?.text, kind: n?.kind ?? (n?.title ? "shock" : undefined), title: n?.title });
const landed = new Map(); // text -> until when it stands out (ms)
const isFresh = (f) => (landed.get(f.text) ?? 0) > Date.now();
const newsLine = (f) => h(`p.news-line${f.kind ? `.news-${f.kind}` : ""}${isFresh(f) ? ".fresh" : ""}`,
  { dataset: { kind: f.kind ?? "" } }, f.title ? h("strong", {}, `${f.title}. `) : null, f.text);

/** The latest lines from the campaign and the roaming colleagues. */
export function renderNews(lines) {
  const items = lines.map(asItem).filter((f) => f.text);
  const news = document.getElementById("news");
  if (news) fill(news, items.slice(-5).map(newsLine));
  feed = [...items.reverse(), ...feed];
  drawToday();
}

const shown = new Set(); // stories already in the strip

/** The campaign's own ``news`` list (colleague stories, mid-quarter shocks),
 *  when the state has one: new items go to the top of the strip and the
 *  side panel. Without it, nothing changes. */
export function headlines(list) {
  if (!Array.isArray(list) || !list.length) return;
  const fresh = list.map(asItem).filter((f) => f.text && !shown.has(f.text));
  if (!fresh.length) return;
  fresh.forEach((f) => { shown.add(f.text); if (f.kind === "shock") landed.set(f.text, Date.now() + 9000); });
  renderNews(fresh);
  setTimeout(drawToday, 9100); // a shock stands out when it lands, then settles
}

// -- "Today at Klods & Co.": the strip under the map on wide screens ----------------

let feed = []; // newest first: { text } or { who, text, where } for an overheard line
let office = null;

/** After each slot: the exchanges overheard across the site and the office event. */
export function today(heard = [], now = null) {
  const said = heard.flatMap((b) => b.lines.map((l) => ({ who: l.name, text: l.text, where: b.where })));
  feed = [...said.reverse(), ...feed];
  office = now;
  drawToday();
}

function drawToday() {
  const seen = new Set();
  feed = feed.filter((f) => !seen.has(f.text) && seen.add(f.text)).slice(0, 12);
  const el = document.getElementById("today-lines");
  if (!el) return;
  fill(el, office ? h("p.today-line.now", {}, h("strong", {}, office.name), ` ${office.where}`) : null,
    feed.map((f) => (f.who
      ? h("p.today-line.heard", {}, h("strong", {}, f.who), ` ${f.where}: “${f.text}”`)
      : h(`p.today-line${f.kind ? `.news-${f.kind}` : ""}${isFresh(f) ? ".fresh" : ""}`, { dataset: { kind: f.kind ?? "" } },
        f.title ? h("strong", {}, `${f.title}.`) : null, f.title ? ` ${f.text}` : f.text))));
}
