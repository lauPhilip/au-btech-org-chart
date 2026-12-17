// The five desk screens (web/desk.js): an inbox, a spreadsheet, a team chat,
// a code review and a planning board, drawn in HTML inside the monitor.
// Each takes a task from web/training.py (docs/training.md, "Small tasks")
// and ``hooks``: ready() once the player has done the small thing the screen
// asks (read the email, found the cell, read the thread), and touched() on any
// interaction. The choices themselves are drawn by desk.js.

import { h, reducedMotion } from "./ui.js";
import { boardScreen } from "./desk_board.js";

const wait = (ms) => new Promise((r) => setTimeout(r, reducedMotion() ? 0 : ms));

/** What each screen asks of the player before the choices open, and the
 *  heading over the choices. */
export const SCREEN = {
  inbox: { app: "Mail", ask: "Read the email, then pick a reply.", choose: "Your reply" },
  sheet: { app: "Sheets", ask: "One number does not add up. Tap it.", choose: "What do you do?", praise: "Well spotted." },
  chat: { app: "Team chat", ask: "Catch up on the thread.", choose: "Your answer" },
  code: { app: "Code review", ask: "Read the change, then give your review.", choose: "Your review" },
  board: { app: "Planner", ask: "Drag or tap each job onto a press. Keep the safety work in.", choose: "Your call",
    praise: "That plan works." },
};

function inbox(t, hooks) {
  const c = t.content;
  const open = h("button.dk-mail-row.unread", { type: "button", "aria-expanded": "false",
    onclick: () => {
      hooks.touched();
      open.classList.remove("unread");
      open.setAttribute("aria-expanded", "true");
      mail.hidden = false;
      mail.querySelector(".dk-mail-subject").focus();
      hooks.ready();
    } },
  h("span.dk-dot", { "aria-hidden": "true" }), h("strong", {}, c.from), h("span", {}, c.subject));
  const mail = h("article.dk-mail", { hidden: true },
    h("h3.dk-mail-subject", { tabindex: "-1" }, c.subject),
    h("p.dk-mail-from", {}, `From ${c.from}`),
    c.body.map((p) => h("p", {}, p)));
  return h("div.dk-inbox", {}, h("div.dk-mail-list", { role: "list" }, open,
    h("div.dk-mail-row.old", { role: "listitem" }, h("strong", {}, "Facilities"), h("span", {}, "Canteen menu, week by week"))), mail);
}

function sheet(t, hooks) {
  const c = t.content;
  const [sr, sc] = c.suspicious;
  let misses = 0;
  const note = h("p.dk-sheet-note", { hidden: true, role: "status" });
  const table = h("table.dk-sheet", {},
    h("caption", {}, c.title),
    h("thead", {}, h("tr", {}, h("th", { scope: "col" }, ""), c.columns.map((col) => h("th", { scope: "col" }, col)))),
    h("tbody", {}, c.rows.map((row, i) => h("tr", {}, h("th", { scope: "row" }, String(i + 1)),
      row.map((v, j) => h("td", {}, h(`button.dk-cell${j ? "" : ".dk-label"}`, { type: "button", "aria-label": `${c.columns[j]}, ${row[0]}: ${v}`,
        onclick: (e) => pick(e.currentTarget, i, j) }, v)))))));
  function pick(btn, i, j) {
    hooks.touched();
    if (table.classList.contains("found")) return;
    if (i === sr && j === sc) {
      btn.classList.add("bad");
      table.classList.add("found");
      note.hidden = false;
      note.textContent = c.note ? `Found it. ${c.note}` : "Found it. That number does not add up.";
      giveUp.hidden = true;
      hooks.ready(true);
      return;
    }
    misses += 1;
    btn.classList.remove("ok");
    void btn.offsetWidth; // restart the little shake
    btn.classList.add("ok");
    note.hidden = false;
    note.textContent = misses >= 3 ? `Look along row ${sr + 1}.` : "That one checks out.";
    if (misses >= 3) table.querySelectorAll("tbody tr")[sr].classList.add("dk-hint");
  }
  const giveUp = h("button.dk-link", { type: "button", onclick: () => {
    const btn = table.querySelectorAll("tbody tr")[sr].querySelectorAll(".dk-cell")[sc];
    pick(btn, sr, sc);
    giveUp.hidden = true;
  } }, "Show me");
  return h("div.dk-sheet-wrap", {}, h("div.dk-sheet-scroll", {}, table), h("div.dk-sheet-foot", {}, note, giveUp));
}

function chat(t, hooks) {
  const c = t.content;
  const list = h("ol.dk-chat-list", { "aria-live": "polite" });
  const typing = h("p.dk-typing", { "aria-hidden": "true" }, h("span"), h("span"), h("span"));
  (async () => {
    for (const m of c.messages) {
      list.append(typing);
      await wait(520);
      typing.remove();
      list.append(h("li.dk-msg", {}, h("span.dk-msg-who", {}, m.who, m.time ? h("time", {}, m.time) : null), h("span.dk-msg-text", {}, m.text)));
      list.scrollTop = list.scrollHeight;
    }
    hooks.ready();
  })();
  return h("div.dk-chat", {}, h("p.dk-channel", {}, c.channel), list);
}

function code(t, hooks) {
  const c = t.content;
  const sign = (l) => (l.startsWith("+") ? "add" : l.startsWith("-") ? "del" : "ctx");
  setTimeout(() => hooks.ready(), reducedMotion() ? 0 : 900);
  return h("div.dk-code", {},
    h("p.dk-file", {}, c.file),
    h("pre.dk-diff", { tabindex: "0", "aria-label": `The change to ${c.file}` },
      c.diff.map((l, i) => h(`code.dk-ln.${sign(l)}`, {}, h("span.dk-no", { "aria-hidden": "true" }, String(i + 1)),
        h("span.dk-sign", {}, l.slice(0, 1).trim() || " "), l.slice(1)))),
    c.note ? h("p.dk-code-note", {}, c.note) : null);
}

/** Draw the screen for ``t`` (``t.screen`` is one of SCREEN's keys). */
export function screenFor(t, hooks) {
  const draw = { inbox, sheet, chat, code, board: boardScreen }[t.screen];
  return draw ? draw(t, hooks) : h("p", {}, "Nothing to show.");
}
