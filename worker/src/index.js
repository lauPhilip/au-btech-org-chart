// org-chart-voice: asks a small open model on Workers AI for one line of
// character dialogue, and answers { line } or { fallback: true }.
// Runs on the Cloudflare Workers Free plan; see worker/README.md.

import { checkAnswer } from "./check.js";
import { allowedOrigin, corsHeaders } from "./cors.js";
import { buildPrompt } from "./prompt.js";
import { SessionCounter, take, validSession } from "./limits.js";

export const DEFAULT_MODEL = "@cf/ibm-granite/granite-4.0-h-micro";
export const TIMEOUT_MS = 2000;
const MAX_BODY = 2048;

const sessions = new SessionCounter();

function json(data, status, origin) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...corsHeaders(origin) },
  });
}

/** Run the model, but give up after `ms` milliseconds. */
export async function runModel(env, messages, ms = TIMEOUT_MS) {
  let timer;
  const timeout = new Promise((resolve) => { timer = setTimeout(() => resolve(null), ms); });
  try {
    const call = env.AI.run(env.MODEL || DEFAULT_MODEL, {
      messages, max_tokens: 48, temperature: 0.8,
    });
    const result = await Promise.race([call, timeout]);
    return typeof result?.response === "string" ? result.response : null;
  } catch {
    return null; // over the daily allowance, model error, network
  } finally {
    clearTimeout(timer);
  }
}

export async function handle(request, env, counter = sessions) {
  const origin = allowedOrigin(request.headers.get("Origin"), env);
  const url = new URL(request.url);
  if (request.method === "OPTIONS") {
    return new Response(null, { status: origin ? 204 : 403, headers: corsHeaders(origin) });
  }
  if (url.pathname === "/health") return json({ ok: true }, 200, origin);
  if (url.pathname !== "/line") return json({ error: "not found" }, 404, origin);
  if (request.method !== "POST") return json({ error: "method" }, 405, origin);
  if (!origin) return json({ error: "origin" }, 403, null);

  const raw = await request.text();
  if (raw.length > MAX_BODY) return json({ error: "too large" }, 413, origin);
  let body;
  try { body = JSON.parse(raw); } catch { return json({ error: "json" }, 400, origin); }
  if (!validSession(body?.session)) return json({ error: "session" }, 400, origin);

  const prompt = buildPrompt(body);
  if (prompt.error) return json({ error: prompt.error }, 400, origin);
  if (!env.AI) return json({ fallback: true, reason: "no_ai" }, 200, origin);
  if (!(await take(counter, env, body.session))) {
    return json({ fallback: true, reason: "session_cap" }, 200, origin);
  }

  const answer = await runModel(env, prompt.messages, Number(env.TIMEOUT_MS) || TIMEOUT_MS);
  const line = answer === null ? null : checkAnswer(answer, prompt.numbers);
  if (!line) return json({ fallback: true, reason: answer === null ? "model" : "check" }, 200, origin);
  return json({ line, speaker: prompt.speaker }, 200, origin);
}

export default {
  async fetch(request, env) {
    try {
      return await handle(request, env);
    } catch {
      return json({ fallback: true, reason: "error" }, 200, null);
    }
  },
};
