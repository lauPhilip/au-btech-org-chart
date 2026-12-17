// Branching conversations in the dialogue panel (org_chart/conversations.py,
// web/convos.py). A team member at a moment that matters: their lines, two or
// three choices each said in a tone (a small tag), their answer, and at the
// end what the talk changed. The portrait shows how the last tone landed, and
// the trust meter moves with it. "Let's pick this up later" walks away.

function base(c, state) {
  const p = c.person;
  return { portrait: p.portrait, name: p.name, role: p.role, disc: p.discipline.id,
    chip: { kind: p.discipline.id, label: p.discipline.label }, eyebrow: "A proper talk",
    trust: state?.trust?.[c.who], mood: c.reaction, closable: false };
}

const said = (lines) => lines.map((text) => ({ text, quote: true }));

function show(api, c, before, ui, out) {
  ui.open({ ...base(c, out.state), lines: [...before, ...said(c.say)],
    note: (out.lines || []).filter(Boolean).join(" "),
    choices: [...c.choices.map((ch) => ({ label: ch.text, tone: ch.tone_label,
      onclick: () => pick(api, c, ch, [...before.map((l) => ({ ...l, fresh: false })), ...said(c.say).map((l) => ({ ...l, fresh: false }))], ui) })),
    { label: "Let's pick this up later.", onclick: () => { api.act({ action: "convo_leave" }); ui.close(); } }] });
}

/** Open conversation ``id``. ``api`` has act and queued; ``ui`` has open(d),
 *  close(), toast(text) and draw(animate), as for small tasks. */
export function runConvo(api, id, ui) {
  const out = api.act({ action: "convo", id });
  if (out.error || !out.convo) { ui.toast(out.error || "Maybe later."); ui.close(); return; }
  show(api, out.convo, [], ui, out);
}

function pick(api, c, ch, before, ui) {
  const out = api.act({ action: "convo_pick", choice: ch.index });
  if (out.error || !out.convo) { ui.toast(out.error || "Something went wrong."); ui.close(); return; }
  const next = out.convo;
  const you = [...before, { text: `You: ${ch.text}`, fresh: false }];
  if (!next.end) { show(api, next, you, ui, out); ui.draw(false); return; }
  const queued = out.state?.training?.queued;
  ui.open({ ...base(next, out.state), eyebrow: "A proper talk · done", lines: [...you, ...said(next.reply)],
    note: (out.lines || []).filter(Boolean).join(" "), closable: !queued,
    choices: queued ? [{ label: `Face ${queued.name} now`, cost: "1 week", primary: true, onclick: () => { ui.close(); api.queued(); } }]
      : [{ label: "Back to work", primary: true, onclick: ui.close }] });
  ui.draw(true);
}
