// Session cap. Each game gets a fixed number of live lines, keyed by a random
// session id the browser makes. The counter lives in the isolate's memory,
// which is free and needs no storage, but it is best effort: Cloudflare may
// run several isolates or recycle one, so a session can sometimes get a few
// extra lines. The hard ceiling is the account's free daily Neuron allowance,
// after which Workers AI calls simply fail and the game falls back.
//
// If a KV namespace is bound as VOICE_KV the count is also kept there. KV's
// free tier allows 1,000 writes a day, so with KV on the Worker can serve at
// most about 1,000 live lines a day; that is why KV is optional.

export const DEFAULT_CAP = 12;
const MAX_SESSIONS = 5000;
const SESSION_TTL = 6 * 60 * 60; // seconds
const SESSION_ID = /^[A-Za-z0-9_-]{8,64}$/;

export function validSession(id) {
  return typeof id === "string" && SESSION_ID.test(id);
}

export function sessionCap(env) {
  const cap = Number.parseInt(env?.SESSION_CAP ?? "", 10);
  return Number.isInteger(cap) && cap >= 0 && cap <= 100 ? cap : DEFAULT_CAP;
}

export class SessionCounter {
  constructor(max = MAX_SESSIONS) {
    this.max = max;
    this.counts = new Map();
  }

  get(id) {
    return this.counts.get(id) ?? 0;
  }

  set(id, value) {
    this.counts.delete(id); // re-insert so the Map stays in age order
    this.counts.set(id, value);
    while (this.counts.size > this.max) {
      this.counts.delete(this.counts.keys().next().value);
    }
  }
}

/**
 * Take one line from the session's allowance. Returns true if allowed.
 * KV, when bound, is read first so a recycled isolate still knows the count.
 */
export async function take(counter, env, id) {
  const cap = sessionCap(env);
  let used = counter.get(id);
  const kv = env?.VOICE_KV;
  if (kv) {
    try {
      used = Math.max(used, Number.parseInt((await kv.get(`s:${id}`)) ?? "0", 10) || 0);
    } catch { /* KV is best effort too */ }
  }
  if (used >= cap) {
    counter.set(id, used);
    return false;
  }
  counter.set(id, used + 1);
  if (kv) {
    try {
      await kv.put(`s:${id}`, String(used + 1), { expirationTtl: SESSION_TTL });
    } catch { /* over the free write allowance: keep going on memory */ }
  }
  return true;
}
