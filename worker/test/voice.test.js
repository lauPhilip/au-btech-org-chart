// Tests for the browser client in web/voice.js, with fetch and storage mocked.
import test from "node:test";
import assert from "node:assert/strict";
import { config, newSession, request, sessionId, voice } from "../../web/voice.js";

const FALLBACK = "Ingrid uses Sample Testing. Amira loses 54 morale.";
const ATTACK = { kind: "attack", problem: "Ingrid, external auditor", attack: "Sample Testing",
  who: "Amira", morale: 54, weak: true };

function storage() {
  const map = new Map();
  return { getItem: (k) => map.get(k) ?? null, setItem: (k, v) => map.set(k, v), removeItem: (k) => map.delete(k) };
}

function mockFetch(reply) {
  const calls = [];
  globalThis.fetch = async (url, init) => {
    calls.push({ url, init, body: JSON.parse(init.body) });
    return reply(init);
  };
  return calls;
}

const ok = (data) => ({ ok: true, json: async () => data });

test.beforeEach(() => {
  config.url = "https://org-chart-voice.test.workers.dev";
  config.timeoutMs = 2500;
  config.enabled = true;
  globalThis.sessionStorage = storage();
});

test("a live line replaces the fallback", async () => {
  const calls = mockFetch(() => ok({ line: "One more sample, if you please." }));
  assert.equal(await voice(ATTACK, FALLBACK), "One more sample, if you please.");
  assert.equal(calls[0].url, "https://org-chart-voice.test.workers.dev/line");
  assert.deepEqual({ ...calls[0].body, session: undefined }, { session: undefined, kind: "attack",
    speaker: "Ingrid, external auditor", attack: "Sample Testing", target: "Amira", morale: 54 });
});

test("any failure returns the fallback and never throws", async () => {
  const replies = [
    () => ok({ fallback: true }),
    () => ({ ok: false, json: async () => ({}) }),
    () => ok({ line: "" }),
    () => { throw new TypeError("network"); },
    () => ({ ok: true, json: async () => { throw new SyntaxError("bad json"); } }),
  ];
  for (const reply of replies) {
    mockFetch(reply);
    assert.equal(await voice(ATTACK, FALLBACK), FALLBACK);
  }
});

test("a slow Worker is abandoned after the timeout", async () => {
  config.timeoutMs = 20;
  mockFetch((init) => new Promise((_, reject) => {
    init.signal.addEventListener("abort", () => reject(new Error("aborted")));
  }));
  assert.equal(await voice(ATTACK, FALLBACK), FALLBACK);
});

test("kinds outside the allow-list, a disabled voice and the placeholder URL skip the network", async () => {
  const calls = mockFetch(() => ok({ line: "Should not be used." }));
  assert.equal(await voice({ kind: "heal", who: "Nadia", morale: 30 }, "x"), "x");
  assert.equal(await voice(null, "y"), "y");
  config.enabled = false;
  assert.equal(await voice(ATTACK, FALLBACK), FALLBACK);
  config.enabled = true;
  config.url = "https://org-chart-voice.<account>.workers.dev";
  assert.equal(await voice(ATTACK, FALLBACK), FALLBACK);
  assert.equal(calls.length, 0);
});

test("the session id is stable per tab, survives no storage, and can be reset", () => {
  const first = sessionId();
  assert.match(first, /^[A-Za-z0-9_-]{8,64}$/);
  assert.equal(sessionId(), first);
  newSession();
  assert.notEqual(sessionId(), first);
  globalThis.sessionStorage = { getItem() { throw new Error("blocked"); } };
  const memory = sessionId();
  assert.equal(sessionId(), memory);
});

test("front-end moments map to structured fields", () => {
  assert.deepEqual(request({ kind: "rival_mock" }, { squad: ["kasper", "priya"], mood: "smug" }),
    { kind: "rival_mock", speaker: "rival_pitch", squad: ["kasper", "priya"], mood: "smug" });
  assert.deepEqual(request({ kind: "recruit_reply", who: "Nadia", value: "purpose", outcome: "yes" }),
    { kind: "recruit_reply", speaker: "Nadia", value: "purpose", outcome: "yes" });
  assert.deepEqual(request({ kind: "misfire", who: "Kasper", move: "Forecast", victim: "Jonas", morale: 20 }),
    { kind: "misfire", speaker: "Kasper", move: "Forecast", target: "Jonas" });
  assert.deepEqual(request({ kind: "won" }, { squad: ["mette"], problem: "surprise_audit" }),
    { kind: "won", speaker: "mette", problem: "surprise_audit", squad: ["mette"] });
});
