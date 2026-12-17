// Small tasks in the dialogue panel (org_chart/tasks.py, web/training.py).
// A team member who comes over may bring a work dilemma: their setup lines,
// two or three choices (and an "ask" choice when the right colleague is
// near), then their reply, what the choice changed and what it teaches. A
// choice costs one slot of the office clock. If it lets a problem come to a
// head, the panel offers only to face it. Desk tasks with a screen are drawn
// by the desk scene; ``screenLines`` gives a plain text version of any screen.

const SAY = { inbox: "An email", sheet: "A spreadsheet", chat: "The team chat", code: "A code change", board: "The press schedule" };

/** A plain text version of a task's screen, for the panel and for screen readers. */
export function screenLines(t) {
  const c = t.content || {};
  if (t.screen === "inbox") return [`From ${c.from}: “${c.subject}”`, ...c.body];
  if (t.screen === "chat") return c.messages.map((m) => `${m.who}${m.time ? ` (${m.time})` : ""}: ${m.text}`);
  if (t.screen === "code") return [`${c.file}:`, ...c.diff.map((l) => l.trim()), c.note || ""].filter(Boolean);
  if (t.screen === "sheet") {
    const [r, col] = c.suspicious;
    return [`${c.title}:`, ...c.rows.map((row, i) => row.map((v, j) => (i === r && j === col ? `[${v}]` : v)).join(" · ")),
      c.note || ""].filter(Boolean);
  }
  if (t.screen === "board") {
    return [...c.jobs.map((j) => `${j.name}: ${j.hours} hours`),
      `${c.slots.map((s) => s.name).join(", ")}, ${c.slots[0]?.capacity ?? 0} hours each.`, c.note || ""].filter(Boolean);
  }
  return [];
}

function base(t) {
  return { portrait: t.portrait, name: t.name, role: t.role, disc: t.discipline,
    eyebrow: `A small task · ${t.title}` };
}

/** Open task ``id`` in the panel. ``api`` has act and queued; ``ui`` has
 *  open(d), close(), toast(text) and draw(animate). */
export function runTask(api, id, ui) {
  const out = api.act({ action: "task", id });
  if (out.error || !out.task) { ui.toast(out.error || "That can wait."); ui.close(); return; }
  const t = out.task;
  const shown = screenLines(t);
  const lines = [...t.setup.map((text) => ({ text, quote: text.startsWith("“") })),
    ...(shown.length ? [{ text: `${SAY[t.screen]}:` }, ...shown.map((text) => ({ text, quote: true }))] : [])];
  ui.open({ ...base(t), lines, closable: false,
    note: t.helper ? `${t.helper} is close by, if you want a second opinion.` : "This takes about an hour of the working day.",
    choices: t.choices.map((c) => ({ label: c.text, primary: c.id === "ask", onclick: () => choose(api, t, c, lines, ui) })) });
}

function choose(api, t, c, before, ui) {
  const out = api.act({ action: "choose", id: t.id, choice: c.id });
  if (out.error || !out.result) { ui.toast(out.error || "Something went wrong."); ui.close(); return; }
  const r = out.result;
  const changed = (out.lines || []).filter((l) => l && !l.startsWith("Lesson:"));
  const queued = out.state?.training?.queued;
  ui.open({ ...base(t), eyebrow: r.good ? "A thoughtful call" : "Done, for better or worse",
    lines: [...before.slice(0, t.setup.length), { text: `You: ${c.text}` }, { text: r.reply, quote: r.reply.startsWith("“") },
      ...changed.map((text) => ({ text }))],
    note: `What this teaches: ${r.teaches}`, closable: !queued,
    choices: queued ? [{ label: `Face ${queued.name} now`, cost: "1 week", primary: true, onclick: () => { ui.close(); api.queued(); } }]
      : [{ label: "Back to work", primary: true, onclick: ui.close }] });
  ui.draw(true);
}
