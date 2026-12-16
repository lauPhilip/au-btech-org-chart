// Live character lines for Org Chart, with the written line as a safety net.
//
//   import { voice } from "./voice.js";
//   const text = await voice(event, line(event), { squad: ["kasper", "priya"] });
//
// voice() never throws and never waits much more than TIMEOUT_MS. It returns
// the written fallback whenever the Worker is not set up, slow, over its
// allowance, past this game's cap, or gives an answer that failed its checks.

// Set this to your deployed Worker, e.g. https://org-chart-voice.<you>.workers.dev
export const config = {
  url: "https://org-chart-voice.<account>.workers.dev",
  timeoutMs: 2500,
  enabled: true,
};

// The moments that may use a live line. Everything else uses the written line.
export const LIVE_KINDS = new Set([
  "rival_mock", "undercut", "recruit_reply", "agm_comment",
  "attack", "misfire", "solved", "won", "lost",
]);

const SESSION_KEY = "org-chart-voice-session";
let memorySession = null;

function randomId() {
  try {
    const bytes = new Uint8Array(16);
    globalThis.crypto.getRandomValues(bytes);
    return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  } catch {
    return `s${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`;
  }
}

/** One random id per browser tab, so the Worker can cap live lines per game. */
export function sessionId() {
  try {
    let id = globalThis.sessionStorage.getItem(SESSION_KEY);
    if (!id) {
      id = randomId();
      globalThis.sessionStorage.setItem(SESSION_KEY, id);
    }
    return id;
  } catch {
    memorySession ??= randomId();
    return memorySession;
  }
}

/** Start a new game: forget the old session so the cap starts again. */
export function newSession() {
  memorySession = null;
  try { globalThis.sessionStorage.removeItem(SESSION_KEY); } catch { /* private mode */ }
}

/** Map an engine event plus front-end context to the Worker's structured fields. */
export function request(event, context = {}) {
  const e = event ?? {};
  const fields = { kind: e.kind };
  switch (e.kind) {
    case "attack":
      Object.assign(fields, { speaker: e.problem, attack: e.attack, target: e.who, morale: e.morale });
      break;
    case "misfire":
      Object.assign(fields, { speaker: e.who, move: e.move, target: e.victim });
      break;
    case "solved":
      fields.speaker = e.problem;
      break;
    case "undercut":
      fields.speaker = "rival_pitch";
      break;
    case "won":
      fields.speaker = context.squad?.[0];
      fields.problem = context.problem;
      break;
    case "lost":
      fields.speaker = context.problem;
      break;
    case "rival_mock":
      fields.speaker = "rival_pitch";
      break;
    case "agm_comment":
      fields.speaker = "agm";
      break;
    default:
      break;
  }
  for (const key of ["speaker", "squad", "value", "outcome", "mood", "round", "problem"]) {
    if (context[key] !== undefined) fields[key] = context[key];
  }
  for (const key of ["squad", "value", "outcome", "round"]) {
    if (fields[key] === undefined && e[key] !== undefined) fields[key] = e[key];
  }
  if (e.kind === "recruit_reply" && fields.speaker === undefined) fields.speaker = e.who;
  return fields;
}

export async function voice(event, fallback, context = {}) {
  let timer;
  try {
    if (!config.enabled || !LIVE_KINDS.has(event?.kind)) return fallback;
    if (!/^https:\/\/[^<>]+$/.test(config.url) && !/^http:\/\/(localhost|127\.0\.0\.1)/.test(config.url)) {
      return fallback; // not deployed yet
    }
    const controller = new AbortController();
    timer = setTimeout(() => controller.abort(), config.timeoutMs);
    const res = await fetch(`${config.url.replace(/\/$/, "")}/line`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session: sessionId(), ...request(event, context) }),
      signal: controller.signal,
    });
    if (!res.ok) return fallback;
    const data = await res.json();
    if (data?.fallback || typeof data?.line !== "string" || !data.line.trim()) return fallback;
    return data.line;
  } catch {
    return fallback;
  } finally {
    clearTimeout(timer);
  }
}
