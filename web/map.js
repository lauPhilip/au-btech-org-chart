// The hub: the bar with the week, the heads and the squad, and the site map
// of room cards. Locked rooms show which department head opens them.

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
      hd.squad.map((c) => h("span.gb-face", { dataset: { disc: c.discipline.id }, title: `${c.name}, level ${c.level}` },
        img(c.portrait, ""), h("span.gb-lvl", { "aria-hidden": "true" }, String(c.level))))),
    navs.length ? h("div.gb-nav", {}, navs.map(([id, label]) => h("button.gb-btn", {
      type: "button", "aria-current": current === id || (id === "map" && current === "room") ? "page" : null,
      onclick: () => go(id) }, label))) : null);
}

function badges(r) {
  const out = [];
  if (r.agm) out.push(h("span.badge.agm", {}, "AGM"));
  for (const name of r.heads) out.push(h("span.badge.head", {}, name));
  if (r.problems.length) out.push(h("span.badge.problem", {}, r.problems.length === 1 ? "A problem waits" : `${r.problems.length} problems`));
  for (const v of r.visitors) out.push(h("span.badge.visitor", {}, v));
  return out;
}

function roomCard(info, r, onVisit) {
  const faces = r.people.slice(0, 4);
  const more = r.people.length - faces.length;
  const who = r.people.length ? r.people.map((p) => p.name).join(", ") : "nobody";
  const label = r.open
    ? `${info.name}. Here now: ${who}.${r.problems.length ? " A problem waits here." : ""}${r.heads.length ? ` ${r.heads.join(", ")} sits here.` : ""}`
    : `${info.name}, locked. Opens after you win over ${inSentence(info.opens_name)}.`;
  return h("button.roomcard", {
    type: "button", dataset: { id: info.id, open: String(r.open) },
    "aria-label": label, "aria-disabled": r.open ? null : "true",
    "aria-current": r.here ? "location" : null,
    onclick: () => r.open && onVisit(info.id),
  },
  h("span.rc-art", {}, img(sceneFor(info.id, info.scene), ""),
    r.open ? null : h("span.rc-lock", {}, h("strong", {}, "Locked"), `Opens after ${inSentence(info.opens_name)}`),
    r.here ? h("span.rc-here", {}, "You are here") : null),
  h("span.rc-text", {},
    h("span.rc-name", {}, info.name),
    h("span.rc-faces", {}, faces.map((p) => h(`span.rc-face${p.recruited ? ".mine" : ""}`,
      { dataset: { disc: p.discipline.id } }, img(p.portrait, ""))),
    more > 0 ? h("span.rc-more", {}, `+${more}`) : null,
    r.people.length ? null : h("span.rc-empty", {}, "Nobody here")),
    h("span.rc-badges", {}, badges(r))));
}

/** The site: one card per room, in the order of the floor plan. */
export function renderMap(gs, cat, { visit, agm }) {
  const hd = gs.header;
  const byId = Object.fromEntries(gs.map.map((r) => [r.id, r]));
  document.getElementById("map-sub").textContent = hd.agm_due ? "" : hd.agm_open
    ? "The boardroom is open. Call the AGM there when you are ready, or keep building the team."
    : "Walk into a room to see who is there. Walking is free; facing a problem takes a week.";
  const banner = document.getElementById("agm-banner");
  banner.hidden = !hd.agm_due;
  if (hd.agm_due) {
    fill(banner, h("p", {}, h("strong", {}, "The quarter is over. "), "The board is waiting for you."),
      h("button.primary", { type: "button", onclick: () => agm() }, "Go to the AGM"));
  }
  fill(document.getElementById("rooms"),
    cat.rooms.map((info) => roomCard(info, byId[info.id], visit)));
}

/** The latest lines from the campaign and the roaming colleagues. */
export function renderNews(lines) {
  const news = document.getElementById("news");
  if (!news) return;
  fill(news, lines.slice(-6).map((t) => h("p.news-line", {}, t)));
}
