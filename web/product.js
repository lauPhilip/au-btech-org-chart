// The product in the dialogue panel (web/product.py, org_chart/product.py):
// the whiteboard in the open office where the brief is picked and features
// are added or cut, the milestone objects that open the product card, the
// customer waiting in reception and the product decisions colleagues bring.
// ``ctx.product`` has act, open, close, toast, draw and again (reopen a thing).

import { h, chip } from "./ui.js";
import { productArt } from "./product_art.js";

const signed = (n) => (n > 0 ? `+${n}` : String(n));

/** Five small bars: each quality, how much the board values it, and weak spots. */
export function qualityBars(list, compact = false) {
  return h(`div.pd-bars${compact ? ".compact" : ""}`, { role: "list", "aria-label": "Product qualities" },
    list.map((q) => h("div.pd-bar", { role: "listitem", dataset: { q: q.id, weak: String(Boolean(q.weak)) },
      title: `${q.label}: ${q.meaning}. The board gives it ${q.weight}% of its view.` },
    h("span.pd-bar-name", {}, q.label, compact ? null : h("span.pd-bar-weight", {}, ` · ${q.weight}%`)),
    h("span.pd-bar-track", { role: "meter", "aria-label": `${q.label} ${q.value} of 100${q.weak ? ", a weak spot" : ""}`,
      "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(q.value) },
    h("span.pd-bar-fill", { style: { width: `${q.value}%` } })),
    h("span.pd-bar-value", {}, q.shown ?? String(q.value)))));
}

const deltas = (qs, labels) => h("span.pd-deltas", {}, Object.entries(qs).map(([k, v]) =>
  h(`span.pd-delta.${v >= 0 ? "up" : "down"}`, {}, `${labels[k] ?? k} ${signed(v)}`)));

/** The product card: qualities, features and their risks, and the milestones. */
export function productCard(p) {
  const on = p.features.filter((f) => f.on);
  return h("div.pd-card", {},
    h("p.pd-overall", {}, h("strong", {}, `${p.value}% ready`), ` · ${p.brief.name}, ${p.brief.short}`),
    qualityBars(p.qualities),
    h("div.pd-cols", {},
      h("div", {}, h("h3", {}, "Features"),
        on.length ? h("ul.pd-list", {}, on.map((f) => h("li", {}, f.name))) : h("p.fine", {}, "None yet. Add them at the whiteboard.")),
      h("div", {}, h("h3", {}, "Risks"),
        p.risks.length ? h("ul.pd-list.pd-risks", {}, p.risks.map((r) => h("li", {}, r))) : h("p.fine", {}, "Only the brief's own.")),
      h("div", {}, h("h3", {}, "Milestones"),
        h("ol.pd-steps", {}, p.milestones.map((m) => h(`li${m.reached ? ".done" : ""}`, {}, m.name))))));
}

function briefCard(b, ctx) {
  const pick = () => {
    const out = ctx.product.act({ action: "brief", brief: b.id });
    if (out.error) return;
    ctx.product.toast(out.lines?.[0] ?? `The ${b.name} it is.`, { log: false });
    ctx.product.draw();
    ctx.product.again("product_board");
  };
  return h("div.pd-brief", { dataset: { brief: b.id } },
    h("h3", {}, b.name), h("p", {}, b.pitch), h("p.fine", {}, b.board),
    qualityBars(Object.entries(b.weights).map(([id, w]) => ({ id, label: id[0].toUpperCase() + id.slice(1), value: w * 2.5,
      shown: `${w}%`, weight: w, meaning: "how much this brief values it" })), true),
    h("p.fine.pd-risk", {}, `Invites: ${b.risks.join("; ")}.`),
    h("button.primary", { type: "button", onclick: pick }, `Make the ${b.name}`));
}

function featureRow(f, p, ctx, labels) {
  const run = (action) => {
    const out = ctx.product.act({ action, id: f.id });
    if (out.error) return;
    ctx.product.toast(out.lines?.[0] ?? "", { log: false }); // the whole lines are in the news
    ctx.product.draw();
    ctx.product.again("product_board");
  };
  const button = f.on
    ? h("button.choice", { type: "button", onclick: () => run("cut") }, `Cut it`, h("span.cost", {}, ` · appeal ${p.cut_rule.appeal}, team rests`))
    : h("button.choice", { type: "button", disabled: Boolean(f.why), onclick: () => run("feature") }, "Add it", h("span.cost", {}, ` · ${f.cost}`));
  return h(`li.pd-feature${f.on ? ".on" : ""}`, {},
    h("div.pd-feature-head", {}, h("strong", {}, f.name), f.needs.map((n) => chip(n.toLowerCase().replace(" & ", "_"), n, "small"))),
    deltas(f.qualities, labels),
    h("p.fine", {}, f.on ? f.teaches : f.why || f.teaches),
    f.risks.length ? h("p.fine.pd-risk", {}, `Risk: ${f.risks.join("; ")}.`) : null,
    button);
}

function boardPanel(t, ctx) {
  const p = ctx.gs.product;
  const base = { artNode: productArt("board", p.brief ? p.features.filter((f) => f.on).map((f) => f.id) : [], Math.max(0, p.stage ?? 0)),
    name: t.name, role: "Open office" };
  if (!p.brief) {
    return { ...base, eyebrow: "What are we making?",
      lines: [{ text: "Jonas has cleared the whiteboard. Pick the product the team takes to the spring trade fair. Each brief values different things and invites different trouble." }],
      body: h("div.pd-briefs", {}, p.briefs.map((b) => briefCard(b, ctx))) };
  }
  const labels = Object.fromEntries(p.qualities.map((q) => [q.id, q.label]));
  const on = p.features.filter((f) => f.on).length;
  return { ...base, eyebrow: `${p.brief.name} · ${on} of ${p.max_features} features`,
    lines: [{ text: p.brief.board }],
    body: h("div.pd-board", {}, qualityBars(p.qualities, true),
      h("ul.pd-features", {}, p.features.map((f) => featureRow(f, p, ctx, labels)))),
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
    role: p.brief.name, eyebrow: "The product so far", lines: [{ text: m?.text ?? t.text }],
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
