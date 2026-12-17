// Dialogue at a readable pace. New lines in the dialogue panel appear a few
// letters at a time, with a short pause on "..." and after a sentence; a tap
// or click on the lines, or Space, shows everything at once, and reduced
// motion shows it straight away. Number keys 1 to 9 pick the choices in order.

import { reducedMotion } from "./ui.js";

const PER_CHAR = 22; // ms a letter: about 45 letters a second
const PAUSE = { "…": 420, ".": 160, "?": 160, "!": 160, ",": 60, "—": 200 };
let run = null; // { lines: [{el, text}], timer, done }

/** Keep the newest line and the choices in view in a panel that scrolls. */
const follow = (box) => { const pane = box?.closest(".dialogue"); if (pane) pane.scrollTop = pane.scrollHeight; };

/** Delay after ``text[i]``: longer on an ellipsis and at the end of a sentence. */
export function delayAfter(text, i) {
  if (i >= 2 && text.startsWith("...", i - 2)) return PAUSE["…"];
  if (text[i] === "." && text[i + 1] === ".") return PER_CHAR;
  const p = PAUSE[text[i]];
  return p && (i + 1 >= text.length || text[i + 1] === " ") ? p : PER_CHAR;
}

function finish() {
  if (!run) return false;
  clearTimeout(run.timer);
  run.lines.forEach(({ el, text }) => { el.textContent = text; el.classList.remove("typing"); });
  run.box?.classList.remove("revealing");
  follow(run.box);
  run = null;
  return true;
}

/** Reveal every ``.dlg-line.fresh`` inside ``box`` one after the other. */
export function reveal(box) {
  finish();
  const els = [...box.querySelectorAll(".dlg-line.fresh")];
  if (!els.length) return; // nothing new: a redrawn board or card keeps its scroll
  follow(box);
  if (reducedMotion()) return;
  const lines = els.map((el) => ({ el, text: el.textContent }));
  lines.forEach(({ el }) => { el.textContent = ""; });
  run = { lines, box, timer: null };
  box.classList.add("revealing");
  let n = 0;
  let i = 0;
  const tick = () => {
    if (!run) return;
    const { el, text } = lines[n];
    el.classList.add("typing");
    el.textContent = text.slice(0, i + 1);
    const wait = delayAfter(text, i);
    i += 1;
    if (i >= text.length) { el.classList.remove("typing"); n += 1; i = 0; follow(box); }
    if (n >= lines.length) { run.box.classList.remove("revealing"); run = null; return; }
    run.timer = setTimeout(tick, i === 0 ? 260 : wait);
  };
  tick();
}

export const revealing = () => Boolean(run);

/** Click or tap on the lines to skip; Space skips; 1-9 picks a choice. */
export function setupPace(panel) {
  panel.addEventListener("click", (e) => { if (e.target.closest(".dlg-lines")) finish(); });
  document.addEventListener("keydown", (e) => {
    if (panel.hidden || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.("input, textarea")) return;
    if (e.key === " " && run) { e.preventDefault(); finish(); return; }
    const n = Number(e.key);
    if (!Number.isInteger(n) || n < 1 || n > 9) return;
    const buttons = [...panel.querySelectorAll(".dlg-choices button:not(:disabled)")];
    if (buttons[n - 1]) { e.preventDefault(); finish(); buttons[n - 1].click(); }
  });
}
