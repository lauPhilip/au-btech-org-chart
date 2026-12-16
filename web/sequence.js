// A turn, one event at a time. The engine returns the whole turn at once;
// this module rebuilds the screen state after each event so the front end can
// show them in order: the hit, then the reply, then the burnout tick.
// Pure functions only, so web/test/feel.test.mjs can check them in Node.

const clone = (x) => JSON.parse(JSON.stringify(x));
const clamp = (n) => Math.max(0, Math.min(100, n));

function member(s, name) {
  return s.squad.find((c) => c.name === name);
}

/** The state just after ``e``, from the state before it and the final state. */
export function step(prev, e, final) {
  const s = clone(prev);
  const who = e.who ? member(s, e.who) : null;
  switch (e.kind) {
    case "move":
      s.problem.scepticism = e.scepticism;
      break;
    case "misfire": {
      const v = member(s, e.victim);
      if (v) v.morale = clamp(v.morale - e.morale);
      break;
    }
    case "attack":
    case "burnout_tick":
      if (who) who.morale = clamp(who.morale - e.morale);
      break;
    case "heal":
      if (who) who.morale = clamp(who.morale + e.morale);
      break;
    case "heal_squad":
      for (const c of s.squad) if (!c.fainted) c.morale = clamp(c.morale + e.morale);
      break;
    case "faint":
      if (who) { who.morale = 0; who.fainted = true; }
      break;
    case "swap": {
      const i = s.squad.findIndex((c) => c.name === e.who);
      if (i >= 0) s.active = i;
      if (i === final.active) s.moves = clone(final.moves);
      break;
    }
    case "outage":
      if (who) who.out_turns = e.turns;
      break;
    case "burnout":
      for (const c of s.squad) if (!c.fainted) c.burnout = true;
      break;
    case "cleanse":
      for (const c of s.squad) c.burnout = false;
      break;
    case "freeze":
      s.status.frozen = e.move;
      for (const m of s.moves) if (m.name === e.move) { m.frozen = true; m.available = false; }
      break;
    case "thaw":
      s.status.frozen = null;
      for (const m of s.moves) if (m.name === e.move) { m.frozen = false; m.available = m.uses_left !== 0; }
      break;
    case "backlog": s.status.backlog = e.backlog; break;
    case "backlog_cleared": s.status.backlog = 0; break;
    case "undercut": s.status.credibility = e.credibility; break;
    case "credibility_restored": s.status.credibility = 1; break;
    case "safeguard": s.status.safeguard = true; break;
    case "solved": s.problem.scepticism = 0; break;
    case "phase":
      s.problem = clone(final.problem);
      s.problem.scepticism = s.problem.max;
      s.phase = final.phase;
      s.status = clone(final.status);
      break;
    default:
      break;
  }
  return s;
}

/** Every in-between state of a turn: one per event, the last one is final. */
export function frames(prev, events, final) {
  const out = [];
  let s = prev;
  for (const e of events) {
    s = step(s, e, final);
    out.push(s);
  }
  if (out.length) out[out.length - 1] = final;
  return out;
}

const STRENGTH = {
  2: { stamp: "Landed hard", tone: "strong", sound: "strong" },
  0.5: { stamp: "Barely registered", tone: "weak", sound: "weak" },
  1: { stamp: null, tone: "plain", sound: "hit" },
};

/** What to show for one event: where, a floating number, a stamp, a sound
 * and how long to hold it (ms, before reduced motion or a skip). */
export function cue(e) {
  switch (e.kind) {
    case "move": {
      if (!e.damage) return { target: "panel", hold: 350 };
      const st = STRENGTH[e.effectiveness] || STRENGTH[1];
      return { target: "problem", float: `-${e.damage}`, stamp: st.stamp, tone: st.tone,
        sound: st.sound, shake: true, hold: 600 };
    }
    case "misfire":
      return { target: "member", who: e.victim, float: `-${e.morale}`, stamp: "Misfire",
        tone: "bad", sound: "misfire", flash: true, shake: true, hold: 650 };
    case "attack":
      return { target: "member", who: e.who, float: `-${e.morale}`, tone: "bad",
        stamp: e.weak ? "Hit a weak spot" : null, sound: "hit", shake: true, hold: 550 };
    case "burnout_tick":
      return { target: "member", who: e.who, float: `-${e.morale}`, tone: "burn", hold: 450 };
    case "heal":
      return { target: "member", who: e.who, float: `+${e.morale}`, tone: "good", hold: 450 };
    case "heal_squad":
      return { target: "bench", float: `+${e.morale}`, tone: "good", hold: 450 };
    case "faint":
      return { target: "member", who: e.who, stamp: "Out for today", tone: "bad", hold: 550 };
    case "freeze":
      return { target: "move", move: e.move, stamp: "Frozen", tone: "ice", hold: 600 };
    case "thaw":
      return { target: "move", move: e.move, stamp: "Thawed", tone: "good", hold: 450 };
    case "burnout":
      return { target: "bench", stamp: "Burnout spreads", tone: "burn", hold: 550 };
    case "solved":
      return { target: "problem", stamp: "Solved", tone: "strong", sound: "strong", hold: 700 };
    case "phase":
      return { target: "problem", stamp: "Next phase", tone: "plain", hold: 700 };
    case "won":
      return { target: "stage", banner: "Problem solved", tone: "strong", sound: "win", hold: 1300 };
    case "lost":
      return { target: "stage", banner: "Out of morale", tone: "bad", sound: "lose", hold: 1300 };
    default:
      return { target: "none", hold: 300 };
  }
}
