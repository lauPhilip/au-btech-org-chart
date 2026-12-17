// The loading screen: a progress bar tied to the real load stages in
// web/python.js (engine, packages, game files, art), rotating tips from
// web/tips.json, a clear message with "Try again" if loading fails, and the
// service worker (web/sw.js) with its "new version" toast.

export const STAGES = [
  { id: "engine", label: "Engine", weight: 55, doing: "Starting Python in your browser" },
  { id: "packages", label: "Packages", weight: 15, doing: "Adding the YAML reader" },
  { id: "files", label: "Game files", weight: 15, doing: "Unpacking the game files" },
  { id: "art", label: "Art", weight: 15, doing: "Hanging the pictures" },
];
const TOTAL = STAGES.reduce((sum, s) => sum + s.weight, 0);
const TIP_MS = 6000;

/** Overall progress from 0 to 1, given each stage's fraction. */
export function overall(progress) {
  const done = STAGES.reduce((sum, s) => sum + s.weight * clamp(progress[s.id] ?? 0), 0);
  return done / TOTAL;
}

/** The status line: the first stage still loading, or the final step. */
export function statusText(progress) {
  const open = STAGES.find((s) => clamp(progress[s.id] ?? 0) < 1);
  return open ? open.doing : "Opening the office";
}

/** A plain-English title and message for a failed load. */
export function explain(err, online = true) {
  const detail = String(err?.message || err || "Unknown error");
  if (!online) {
    return { title: "You seem to be offline",
      text: "The first visit needs an internet connection to download the game, about 6 MB. "
        + "After one full load it also works offline on this device.", detail };
  }
  if (err?.stage === "engine" || err?.stage === "packages") {
    return { title: "The Python engine did not download",
      text: "The game runs Python from cdn.jsdelivr.net, and it could not be reached. A school "
        + "network or a content blocker may be blocking it. Try again, try another network, "
        + "or ask IT to allow cdn.jsdelivr.net.", detail };
  }
  if (err?.stage === "files") {
    return { title: "The game files did not download",
      text: "The connection dropped while the game was loading. Check the connection and try again.",
      detail };
  }
  return { title: "The game could not start",
    text: "Something went wrong while starting the game. Try again, and if it keeps happening, "
      + "reload the page or try another browser.", detail };
}

/** The tip after ``i``, wrapping round. */
export const nextTip = (tips, i) => (tips.length ? (i + 1) % tips.length : 0);

const clamp = (x) => Math.max(0, Math.min(1, Number(x) || 0));
const reducedMotion = () => globalThis.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text) e.textContent = text;
  return e;
}

/** Build the loading screen inside ``root``. Returns report(stage, fraction),
 * fail(err) and finish(). */
export function createLoader(root) {
  const progress = {};
  const shown = {};
  const card = el("div", "loader-card");
  const bar = el("div", "loader-bar");
  const fill = el("span");
  bar.append(fill);
  bar.setAttribute("role", "progressbar");
  bar.setAttribute("aria-label", "Loading the game");
  bar.setAttribute("aria-valuemin", "0");
  bar.setAttribute("aria-valuemax", "100");
  const stages = el("ol", "loader-stages");
  const items = Object.fromEntries(STAGES.map((s) => {
    const li = el("li", "", s.label);
    li.dataset.stage = s.id;
    stages.append(li);
    return [s.id, li];
  }));
  const status = el("p", "loader-status");
  status.setAttribute("aria-live", "polite");
  const tip = el("figure", "loader-tip");
  const tipText = el("p", "", "");
  tip.append(el("figcaption", "eyebrow", "Tip"), tipText);
  const error = el("div", "loader-error");
  error.hidden = true;
  error.setAttribute("role", "alert");
  const h1 = root.querySelector("h1") || el("h1", "", "Getting the office ready");
  h1.tabIndex = -1;
  h1.dataset.focus = "";
  card.append(el("p", "eyebrow", "Klods & Co. · Org Chart"), h1, bar, stages, status, tip,
    el("p", "fine loader-fine", "The game runs entirely on this device. The first visit downloads "
      + "about 6 MB; after that it starts from this device and also works offline."), error);
  root.replaceChildren(card);

  let tips = [];
  let tipAt = 0;
  const showTip = () => {
    if (!tips.length) { tip.hidden = true; return; }
    tip.hidden = false;
    tip.classList.remove("in");
    tipText.textContent = tips[tipAt];
    void tip.offsetWidth; // restart the fade
    tip.classList.add("in");
  };
  fetch("tips.json").then((r) => r.json()).then((data) => {
    tips = (data.tips || []).filter(Boolean);
    tipAt = Math.floor(Math.random() * tips.length);
    showTip();
  }).catch(() => { tip.hidden = true; });
  const tipTimer = setInterval(() => { tipAt = nextTip(tips, tipAt); showTip(); },
    reducedMotion() ? TIP_MS * 1.5 : TIP_MS);

  let failed = false;
  const paint = () => {
    if (failed) return;
    for (const s of STAGES) {
      const p = clamp(shown[s.id] ?? 0);
      items[s.id].dataset.state = p >= 1 ? "done" : p > 0 ? "active" : "waiting";
    }
    const pct = Math.round(overall(shown) * 100);
    fill.style.width = `${pct}%`;
    bar.setAttribute("aria-valuenow", String(pct));
    bar.setAttribute("aria-valuetext", `${pct}%, ${statusText(progress).toLowerCase()}`);
    status.textContent = statusText(progress);
  };
  // Pyodide gives no byte progress while it starts, so an active stage creeps
  // towards 90% and only jumps to done when the stage really is done.
  const creep = setInterval(() => {
    for (const s of STAGES) {
      const real = clamp(progress[s.id] ?? 0);
      const now = shown[s.id] ?? 0;
      shown[s.id] = real >= 1 ? 1 : real > 0 ? Math.max(real, now + (0.9 - now) * 0.04) : 0;
    }
    paint();
  }, 120);
  paint();

  const stop = () => { clearInterval(tipTimer); clearInterval(creep); };
  return {
    report(stage, fraction) {
      progress[stage] = Math.max(progress[stage] ?? 0, clamp(fraction));
      shown[stage] = Math.max(shown[stage] ?? 0, progress[stage]);
      paint();
    },
    fail(err) {
      stop();
      failed = true;
      const { title, text, detail } = explain(err, navigator.onLine !== false);
      card.classList.add("failed");
      const again = el("button", "primary", "Try again");
      again.type = "button";
      again.addEventListener("click", () => location.reload());
      const more = el("details", "fine");
      more.append(el("summary", "", "Technical details"), el("code", "", detail));
      error.replaceChildren(el("h2", "", title), el("p", "", text), again, more);
      error.hidden = false;
      status.textContent = "";
      again.focus();
    },
    finish() {
      for (const s of STAGES) progress[s.id] = shown[s.id] = 1;
      paint();
      stop();
    },
  };
}

let wantReload = false;

/** Show the "new version" toast; its button activates the waiting worker. */
function offerUpdate(worker) {
  if (document.getElementById("update-toast")) return;
  const toast = el("div", "update-toast");
  toast.id = "update-toast";
  toast.setAttribute("role", "status");
  const reload = el("button", "primary", "Reload");
  reload.type = "button";
  reload.addEventListener("click", () => {
    reload.disabled = true;
    wantReload = true;
    worker.postMessage({ type: "skip-waiting" });
  });
  const later = el("button", "ghost", "Later");
  later.type = "button";
  later.addEventListener("click", () => toast.remove());
  toast.append(el("p", "", "A new version of the game is ready."), reload, later);
  document.body.append(toast);
}

/** Register web/sw.js on https or localhost, scoped to the site's folder. */
export function registerWorker() {
  const sw = navigator.serviceWorker;
  const local = ["localhost", "127.0.0.1", "[::1]"].includes(location.hostname);
  if (!sw || !(location.protocol === "https:" || local)) return;
  // The first install takes over quietly. An update reloads only the tab whose
  // player asked for it, so a game in another tab is never swapped mid-turn.
  sw.addEventListener("controllerchange", () => { if (wantReload) location.reload(); });
  sw.register("sw.js", { scope: "./" }).then((reg) => {
    const offer = (w) => { if (w && sw.controller) offerUpdate(w); };
    offer(reg.waiting);
    reg.addEventListener("updatefound", () => {
      const w = reg.installing;
      w?.addEventListener("statechange", () => { if (w.state === "installed") offer(w); });
    });
    // Hand over the fonts and engine files this visit loaded from the network.
    sw.ready.then((ready) => ready.active?.postMessage({ type: "keep",
      urls: performance.getEntriesByType("resource").map((r) => r.name)
        .filter((u) => /^https:\/\/(fonts\.(googleapis|gstatic)\.com|cdn\.jsdelivr\.net\/pyodide)\//.test(u)) }));
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") reg.update().catch(() => {});
    });
  }).catch(() => { /* the game still works without it */ });
}
