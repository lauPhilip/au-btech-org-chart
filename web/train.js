// Workshops at the meeting room whiteboard, the AGM rehearsal and calling the
// AGM early at the board table (org_chart/training.py, web/training.py). The
// dialogue panel for those two spots comes from here; the practice fight
// itself runs on the encounter screen (game.js ``practice``), and its result
// shows in the same dialog as any encounter.

import { sceneFor } from "./map.js";

function base(t, ctx) {
  const room = ctx.cat.rooms.find((r) => r.id === t.room);
  return { art: sceneFor(t.room, room?.scene), name: t.name, role: room?.name ?? "" };
}

function start(ctx, req) {
  const out = ctx.train.act(req);
  if (out.error) { ctx.train.toast(out.error); return; }
  ctx.train.practice(out);
}

function workshop(t, ctx, w) {
  const types = w.types || [];
  return { ...base(t, ctx), eyebrow: "A workshop at the whiteboard",
    lines: [{ text: t.text }, { text: w.blurb }],
    note: w.why || (w.mentors.length ? `${w.mentors.join(". ")}.` : "A Lead and a junior of the same discipline in the squad means mentoring."),
    choices: types.map((ty) => ({ label: `Practise ${ty.label}`, cost: w.cost, disabled: Boolean(ty.why),
      onclick: () => start(ctx, { action: "workshop", type: ty.id }) })) };
}

function board(t, ctx, tr) {
  const r = tr.rehearsal;
  const agenda = r.agenda ? `The board's agenda: ${r.agenda.map((a) => a.label).join(", then ")}.` : r.hidden;
  return { ...base(t, ctx), eyebrow: "The board table",
    lines: [{ text: t.text }, { text: r.blurb }, { text: agenda }], note: r.why || tr.early.why || "",
    choices: [{ label: "Rehearse with the board's agenda", cost: "half a day", disabled: Boolean(r.why),
      onclick: () => start(ctx, { action: "rehearse" }) },
    { label: "Call the AGM now", primary: true, disabled: Boolean(tr.early.why), onclick: () => confirm(t, ctx, tr) }] };
}

/** The confirm step: what calling early is worth, and that there is no way back. */
function confirm(t, ctx, tr) {
  ctx.train.open({ ...base(t, ctx), eyebrow: "Are you sure?", lines: [{ text: tr.early.confirm }],
    choices: [{ label: "Yes, call the AGM", primary: true, onclick: () => {
      const out = ctx.train.act({ action: "agm_early" });
      if (out.error) { ctx.train.toast(out.error); return; }
      ctx.agm();
    } }, { label: "Not yet", onclick: ctx.train.close }] });
}

/** The panel for a training spot, or null for any other thing. */
export function trainPanel(t, ctx) {
  const tr = ctx.gs.training;
  if (!tr?.workshop || !ctx.train) return null;
  if (t.train === "workshop") return workshop(t, ctx, tr.workshop);
  if (t.agm && ctx.gs.header.agm_open && !ctx.gs.header.agm_due) return board(t, ctx, tr);
  return null;
}
