// Table football in the canteen (web/canteen.py "football"): pick a partner
// in the canteen, and someone to play against if you like, then a short
// one-tap timing game. A ball runs along the pitch; shoot (tap, click or
// Space) while it crosses the highlighted zone. Three shots in twenty
// seconds; the goals go to the campaign, which turns them into trust.
// With reduced motion the ball is slower and the zone bigger.

import { h, fill, reducedMotion } from "./ui.js";
import { sfx } from "./walker.js";

export const ZONES = [0.68, 0.3, 0.8]; // where the zone sits for each shot, 0 to 1 along the pitch

/** How the game plays: seconds for the ball to cross once, and the zone's width. */
export const gameSpec = (reduced) => (reduced ? { period: 2.6, zone: 0.26 } : { period: 1.3, zone: 0.15 });

/** Where the ball is (0 to 1) ``t`` seconds into a shot: there and back again. */
export function ballAt(t, period) {
  const p = (Math.max(0, t) % (2 * period)) / period;
  return p <= 1 ? p : 2 - p;
}

export const inZone = (x, centre, width) => Math.abs(x - centre) <= width / 2;

function choose(body, run, tools, view) {
  let partner = null;
  let rival = "";
  const people = view.people;
  const pick = (list, current, onpick, allowNone) => h("div.fb-pick", { role: "radiogroup" },
    allowNone ? h("button.fb-who", { type: "button", role: "radio", "aria-checked": String(!current), onclick: () => onpick("") }, "Nobody, just us") : null,
    list.map((p) => h("button.fb-who", { type: "button", role: "radio", "aria-checked": String(current === p.id), onclick: () => onpick(p.id) },
      tools.person(p))));
  function draw() {
    const others = people.filter((p) => p.id !== partner);
    fill(body, h("p.cn-lead", {}, `Three shots in ${view.seconds} seconds. Shoot when the ball crosses the bright zone.`),
      h("h3.fb-q", {}, "Who plays with you?"), pick(people, partner, (id) => { partner = id; if (rival === id) rival = ""; draw(); }),
      partner && others.length ? h("h3.fb-q", {}, "Who plays against you?") : null,
      partner && others.length ? pick(others, rival, (id) => { rival = id; draw(); }, true) : null,
      h("div.cn-actions", {}, tools.btn("Start the match", () => game(body, run, tools, view, partner, rival),
        { primary: true, disabled: !partner, cost: "1 slot" })));
    body.querySelector(".fb-who[aria-checked='true'], .fb-who")?.focus({ preventScroll: true });
  }
  draw();
}

function game(body, run, tools, view, partner, rival) {
  const spec = gameSpec(reducedMotion());
  const total = view.shots;
  let goals = 0;
  let shot = 0;
  let start = performance.now();
  let shotAt = start;
  let x = 0;
  let over = false;
  run.locked = true;
  const zone = h("span.fb-zone");
  const ball = h("span.fb-ball");
  const status = h("p.fb-status", {});
  const said = h("p.fb-said", { role: "status" }, "");
  const shoot = h("button.primary.fb-shoot", { type: "button", onclick: () => fire() }, "Shoot", h("kbd", {}, "Space"));
  fill(body, status, h("div.fb-pitch", { role: "img", "aria-label": "The pitch: the ball runs left and right; shoot when it is in the bright zone." }, zone, ball), said,
    h("div.cn-actions", {}, shoot));
  const place = () => {
    const c = ZONES[shot % ZONES.length];
    Object.assign(zone.style, { left: `${(c - spec.zone / 2) * 100}%`, width: `${spec.zone * 100}%` });
  };
  const left = () => Math.max(0, Math.ceil(view.seconds - (performance.now() - start) / 1000));
  const show = () => { status.textContent = `Shot ${Math.min(shot + 1, total)} of ${total} · ${left()} s left · Goals: ${goals}`; };
  function fire() {
    if (over) return;
    const hit = inZone(x, ZONES[shot % ZONES.length], spec.zone);
    goals += hit ? 1 : 0;
    said.textContent = hit ? "Goal!" : "Saved.";
    sfx(hit ? "recruit" : "click");
    shot += 1;
    shotAt = performance.now();
    if (shot >= total) { finish(); return; }
    place();
    show();
  }
  const key = (e) => {
    if (e.code !== "Space" || over || document.activeElement === shoot) return;
    e.preventDefault();
    fire();
  };
  document.addEventListener("keydown", key);
  function frame(now) {
    if (over) return;
    if ((now - start) / 1000 >= view.seconds) { finish(); return; }
    x = ballAt((now - shotAt) / 1000, spec.period);
    ball.style.left = `${x * 100}%`;
    show();
    requestAnimationFrame(frame);
  }
  function finish() {
    over = true;
    document.removeEventListener("keydown", key);
    const out = run.act({ action: "football", partner, rival, score: goals });
    if (out.error) { run.locked = false; tools.failed(body, out); return; }
    tools.result(body, out.notes, `Final score: ${goals} of ${total}.`);
  }
  place();
  show();
  shoot.focus();
  start = shotAt = performance.now();
  requestAnimationFrame(frame);
}

/** Draw table football into a canteen scene frame (canteen_scene.js). */
export function drawFootball({ body }, run, tools) {
  const view = run.state().canteen?.football;
  if (!view || view.why) { tools.failed(body, { error: view?.why || "Not right now." }); return; }
  choose(body, run, tools, view);
}
