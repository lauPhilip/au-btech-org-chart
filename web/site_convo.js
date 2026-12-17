// Conversations on the map (web/talk.py): someone greets you or comes over,
// you pick a reply, and the reply can hand back effects, start a recruiting
// talk, an encounter, a small task or a branching conversation. Kept apart
// from site.js, which owns the panel, the map and the token; ``site`` passes
// in what this module needs to open and close the panel.

import { dialogueFor } from "./room.js";

/** ``site`` has api, gs, ctx, open, close, drawWorld and toast. */
export function createConversations(site) {
  let convo = null; // { spot, base, lines, note, mood, decline }
  const { api } = site;

  const voiced = (lines) => Promise.all((lines || []).map(async (l) =>
    ({ quote: true, text: await api.speak(l.voice ?? { kind: l.kind }, l.text) })));

  /** Options the campaign can act on right now: no Join for someone who cannot
   *  be recruited, no Face it for a problem whose room is still locked. */
  function usable(options, spot) {
    const gs = site.gs();
    const p = gs.room.people.find((x) => x.id === spot.id);
    const faceable = spot.kind !== "roamer" || gs.room.problems.some((x) => x.id === spot.problem);
    return (options || []).filter((o) => (o.id !== "join" || p?.can_talk) && (faceable || !["face", "avoid"].includes(o.id)));
  }

  function show(options) {
    const d = { ...convo.base, lines: convo.lines, note: convo.note || convo.base.note, mood: convo.mood,
      trust: site.gs().trust?.[convo.spot.id] ?? convo.base.trust,
      choices: usable(options, convo.spot).map((o) => ({ label: o.text, tone: o.tone_label, primary: o.id === "join" || o.id === "face",
        onclick: () => reply(o.id, o.text) })) };
    if (convo.decline) d.choices.push({ label: "Not now", onclick: site.close });
    site.open(d, convo.spot.key);
  }

  /** Talk to someone with the dialogue lines; ``how`` is approach or greet. */
  async function converse(spot, how, extra = {}) {
    const res = api.talk ? api.talk[how](spot.id) : { error: "no dialogue" };
    const base = dialogueFor(spot, site.ctx()) || { portrait: spot.portrait, name: spot.name, lines: [] };
    if (res.error) { site.open({ ...base, ...extra, lines: [...(extra.lead || []), ...(base.lines || [])] }, spot.key); return; }
    if (spot.kind === "head") base.lines = [...(await voiced(res.lines)), ...base.lines];
    convo = { spot, base: { ...base, ...extra, choices: [] }, lines: [...(api.missed?.(spot.id) || []), ...(await voiced(res.lines))],
      decline: Boolean(extra.decline) && !(res.options || []).some((o) => o.id === "leave") };
    if (spot.kind === "head") { site.open({ ...base, ...extra }, spot.key); convo = null; return; }
    show(res.options);
  }

  async function reply(option, text) {
    const { spot } = convo;
    if (/^(task|convo):/.test(option)) {
      const [kind, id] = option.split(":");
      convo = null;
      api[kind](id, { open: (d) => site.open(d, spot.key), close: site.close, toast: site.toast, draw: site.drawWorld });
      return;
    }
    const res = api.talk.reply(spot.id, option);
    if (res.error) return;
    if (option === "leave") {
      const said = await voiced(res.lines);
      convo = null;
      site.close();
      if (said.length) site.toast(`${spot.name}: ${said.map((l) => l.text).join(" ")}`);
      return;
    }
    convo.lines = [...convo.lines.map((l) => ({ ...l, fresh: false })), { text: `You: ${text}`, fresh: false }, ...(await voiced(res.lines))];
    convo.decline = false; convo.mood = res.reaction; // the tone's effect on their face (dialogue_tone.py)
    const fx = res.effects || [];
    const kept = fx.filter((e) => ["morale", "matchup", "value", "trust"].includes(e.type));
    if (kept.length) {
      const out = api.act({ action: "effects", effects: kept });
      convo.note = (out.notes || []).join(" ");
    }
    const ctx = site.ctx();
    for (const e of fx) {
      if (e.type === "recruit") { convo = null; ctx.talk(e.who); return; }
      if (e.type === "face") { convo = null; ctx.face(e.problem); return; }
      if (e.type === "avoid") { convo = null; ctx.avoid(e.problem); return; }
    }
    show(res.done ? [] : res.options);
    if (kept.length) site.drawWorld();
  }

  return { converse, reset: () => { convo = null; } };
}
