// The product in the dialogue panel (web/product.py, org_chart/product.py):
// the whiteboard in the open office where the brief is picked and features
// are added or cut, the milestone objects that open the product card, the
// customer waiting in reception and the product decisions colleagues bring.
// ``ctx.product`` has act, open, close, toast, draw and again (reopen a thing).

import { h } from "./ui.js";
import { productArt } from "./product_art.js";
import { qualityBars, qualityPanel, featureCard, briefCard, productCard } from "./product_parts.js";

export { qualityBars, productCard }; // the header meter (meter.js) and the milestones use them

function pickBrief(b, ctx) {
  const out = ctx.product.act({ action: "brief", brief: b.id });
  if (out.error) return;
  ctx.product.toast(out.lines?.[0] ?? `The ${b.name} it is.`, { log: false });
  ctx.product.draw();
  ctx.product.again("product_board");
}

function featureRow(f, p, ctx) {
  const run = (action) => {
    const out = ctx.product.act({ action, id: f.id });
    if (out.error) return;
    ctx.product.toast(out.lines?.[0] ?? "", { log: false }); // the whole lines are in the news
    ctx.product.draw();
    ctx.product.again("product_board");
  };
  return featureCard(f, p, run);
}

function boardPanel(t, ctx) {
  const p = ctx.gs.product;
  const base = { artNode: productArt("board", p.brief ? p.features.filter((f) => f.on).map((f) => f.id) : [], Math.max(0, p.stage ?? 0)),
    name: t.name, role: "Open office", size: "tall" };
  if (!p.brief) {
    return { ...base, eyebrow: "What are we making?",
      lines: [{ text: "Jonas has cleared the whiteboard. Pick the product the team takes to the spring trade fair. Each brief values different things and invites different trouble.", fresh: false }],
      body: h("div.pd-briefs", {}, p.briefs.map((b) => briefCard(b, () => pickBrief(b, ctx)))) };
  }
  const on = p.features.filter((f) => f.on).length;
  return { ...base, eyebrow: `${p.brief.name}, ${on} of ${p.max_features} features in`,
    lines: [],
    body: h("div.pd-board", {}, qualityPanel(p.qualities, p.brief.board),
      h("h3.pd-features-title", {}, on >= p.max_features ? "Features: the product is full. Cut one to add another."
        : "Features: pick what goes in"),
      h("ul.pd-features", {}, p.features.map((f) => featureRow(f, p, ctx)))),
    choices: p.decision ? [{ label: `Decide: ${p.decision.title}`, primary: true, onclick: () => decisionPanel(ctx) }] : [] };
}

/** A product decision a colleague brings (product_events.yaml). */
export function decisionPanel(ctx) {
  const d = ctx.gs.product.decision;
  if (!d) return;
  const choose = (o) => {
    const out = ctx.product.act({ action: "decide", index: o.index });
    if (out.error) return;
    ctx.product.draw();
    ctx.product.open({ portrait: d.speaker.portrait, name: d.speaker.name, role: d.speaker.role, disc: d.speaker.discipline,
      eyebrow: "Decided", lines: (out.lines || []).map((text) => ({ text })), note: `What this teaches: ${d.teaches}`,
      choices: [{ label: "Back to work", primary: true, onclick: ctx.product.close }] });
  };
  ctx.product.open({ portrait: d.speaker.portrait, name: d.speaker.name, role: d.speaker.role, disc: d.speaker.discipline,
    eyebrow: `Product decision · ${d.title}`, lines: [{ text: d.text, quote: true }],
    note: `Leave it, and in week ${d.until + 1} it is decided for you.`,
    choices: d.options.map((o) => ({ label: o.open ? o.label : `${o.label} (needs ${o.needs})`, disabled: !o.open,
      onclick: () => choose(o) })) });
}

function customerPanel(t, ctx) {
  const p = ctx.gs.product, c = p.customer;
  const meet = (who) => {
    const out = ctx.product.act({ action: "customer", who: who.id });
    if (out.error) return;
    ctx.product.close();
    ctx.product.draw();
    ctx.product.toast(out.lines?.[0] ?? "", { log: false }); // the whole lines are in the news
  };
  return { artNode: productArt("customer"), name: c.name, role: c.role, eyebrow: "A customer is waiting",
    lines: [{ text: c.text, quote: true }],
    note: `Who meets them matters: ${c.good.join(" or ")} know this best, and someone who trusts you does better. It touches ${c.quality.toLowerCase()}.`,
    choices: p.team.map((w) => ({ label: `Send ${w.name}`, tone: w.discipline.label, onclick: () => meet(w) })) };
}

function milestonePanel(t, ctx) {
  const p = ctx.gs.product;
  const m = p.milestones.find((x) => `product_${x.id}` === t.id);
  const next = p.milestones.find((x) => !x.reached);
  return { artNode: productArt(t.product, p.features.filter((f) => f.on).map((f) => f.id)), name: m?.name ?? t.name,
    role: p.brief.name, size: "tall", eyebrow: "The product so far", lines: [{ text: m?.text ?? t.text, fresh: false }],
    body: productCard(p), note: next ? `Next milestone: ${next.name.toLowerCase()}.` : "Every milestone is reached. Now it has to convince the board." };
}

/** The panel for a product thing on the map (floorplan.json "product"). */
export function productPanel(t, ctx) {
  const p = ctx.gs.product;
  if (!p) return null;
  if (t.product === "board") return boardPanel(t, ctx);
  if (t.product === "customer") return p.customer ? customerPanel(t, ctx) : null;
  return p.brief ? milestonePanel(t, ctx) : null;
}
