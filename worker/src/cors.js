// CORS: only the game's own pages may call the Worker from a browser.
// ALLOWED_ORIGINS is a comma-separated list; ALLOW_LOCALHOST="true" also lets
// any localhost or 127.0.0.1 port in, for development.

export const DEFAULT_ORIGINS = "https://lauphilip.github.io";
const LOCAL = /^http:\/\/(localhost|127\.0\.0\.1)(:\d{1,5})?$/;

export function allowedOrigin(origin, env = {}) {
  if (typeof origin !== "string" || !origin) return null;
  const list = String(env.ALLOWED_ORIGINS ?? DEFAULT_ORIGINS)
    .split(",").map((o) => o.trim().replace(/\/$/, "")).filter(Boolean);
  if (list.includes(origin)) return origin;
  if (String(env.ALLOW_LOCALHOST ?? "true") === "true" && LOCAL.test(origin)) return origin;
  return null;
}

export function corsHeaders(origin) {
  const headers = { Vary: "Origin" };
  if (origin) {
    headers["Access-Control-Allow-Origin"] = origin;
    headers["Access-Control-Allow-Methods"] = "POST, OPTIONS";
    headers["Access-Control-Allow-Headers"] = "Content-Type";
    headers["Access-Control-Max-Age"] = "86400";
  }
  return headers;
}
