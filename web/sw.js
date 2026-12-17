// Service worker for Org Chart: fast repeat visits and play without a network.
//
// The app shell, the bundled game files (game.zip) and the art are cached when
// the worker installs, under a name that carries the build stamp from
// web/build.sh. Pyodide from the CDN and the Google Fonts files are cached the
// first time they are used, Pyodide under its version. Everything is served
// cache first. A new deploy installs beside the running one and waits; the page
// offers a reload (web/loading.js) instead of swapping files mid-game.
//
// Only GET requests to this site, the Pyodide CDN and Google Fonts are
// handled. The voice Worker and every other host go straight to the network,
// and saves in localStorage are never touched.

const BUILD = "__BUILD__";
const SHELL = `oc-shell-${BUILD}`;
const FONTS = "oc-fonts";
const PYODIDE_PREFIX = "oc-pyodide-";
const PYODIDE_FILES = ["pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm",
  "python_stdlib.zip", "pyodide-lock.json"];
const PACKAGES = ["pyyaml"];
const FONT_HOSTS = new Set(["fonts.googleapis.com", "fonts.gstatic.com"]);

/** The Pyodide cache for a CDN URL, keyed by Pyodide version, or null. */
function pyodideCache(url) {
  const m = /^https:\/\/cdn\.jsdelivr\.net\/pyodide\/v([^/]+)\//.exec(url);
  return m ? PYODIDE_PREFIX + m[1] : null;
}

/** Which cache serves a request: "shell", "pyodide", "fonts" or null (network only). */
function route(url, method, scope) {
  if (method !== "GET") return null;
  if (url.startsWith(scope)) return "shell";
  if (pyodideCache(url)) return "pyodide";
  try {
    if (FONT_HOSTS.has(new URL(url).hostname)) return "fonts";
  } catch { /* not a URL */ }
  return null;
}

/** Whether a Pyodide request should skip this worker (see the fetch handler). */
function passThrough(url, online) {
  return online !== false && url.split("?")[0].endsWith(".wasm");
}

/** Caches left over from earlier builds or other Pyodide versions. */
function staleCaches(names, shell, pyodideVersion) {
  return names.filter((n) => (n.startsWith("oc-shell-") && n !== shell)
    || (n.startsWith(PYODIDE_PREFIX) && pyodideVersion && n !== PYODIDE_PREFIX + pyodideVersion));
}

const fresh = (url) => new Request(url, { cache: "no-cache" });

async function readManifest() {
  const res = await (await caches.open(SHELL)).match("manifest.json");
  return res ? res.json() : null;
}

async function precachePyodide(version) {
  const base = `https://cdn.jsdelivr.net/pyodide/v${version}/full/`;
  const cache = await caches.open(PYODIDE_PREFIX + version);
  const files = [...PYODIDE_FILES];
  try {
    const lock = await (await fetch(base + "pyodide-lock.json")).json();
    for (const name of PACKAGES) if (lock.packages?.[name]) files.push(lock.packages[name].file_name);
  } catch { /* cached on first use instead */ }
  await Promise.allSettled(files.map(async (f) => {
    if (await cache.match(base + f)) return;
    const res = await fetch(base + f);
    if (res.ok) await cache.put(base + f, res);
  }));
}

async function install() {
  const cache = await caches.open(SHELL);
  const res = await fetch(fresh(`manifest.json?v=${BUILD}`));
  if (!res.ok) throw new Error(`manifest.json: ${res.status}`);
  const manifest = await res.json();
  await cache.addAll([...manifest.shell, manifest.archive].map(fresh));
  await cache.put("manifest.json", new Response(JSON.stringify(manifest),
    { headers: { "content-type": "application/json" } }));
  // Art and Pyodide are best effort: whatever is missing is cached on use.
  await Promise.allSettled(manifest.art.map((a) => cache.add(fresh(a))));
  if (manifest.pyodide) await precachePyodide(manifest.pyodide).catch(() => {});
}

async function activate() {
  const manifest = await readManifest().catch(() => null);
  const names = await caches.keys();
  await Promise.all(staleCaches(names, SHELL, manifest?.pyodide).map((n) => caches.delete(n)));
  await self.clients.claim();
}

async function fromShell(request) {
  const cache = await caches.open(SHELL);
  const hit = await cache.match(request, { ignoreSearch: true })
    || (request.mode === "navigate" ? await cache.match("./") : undefined);
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) cache.put(request, res.clone()).catch(() => {});
  return res;
}

async function cacheFirst(request, name) {
  const cache = await caches.open(name);
  const hit = await cache.match(request, { ignoreVary: true });
  if (hit) return hit;
  const res = await fetch(request);
  if (res.ok) cache.put(request, res.clone()).catch(() => {});
  return res;
}

self.addEventListener("install", (e) => e.waitUntil(install()));
self.addEventListener("activate", (e) => e.waitUntil(activate()));
/** Keep CDN files the page loaded before this worker controlled it (the first
 * visit), so the next visit works offline. Only Pyodide and font URLs count. */
async function keep(urls) {
  await Promise.allSettled(urls.map(async (url) => {
    const kind = route(url, "GET", self.registration.scope);
    const name = kind === "fonts" ? FONTS : kind === "pyodide" ? pyodideCache(url) : null;
    if (!name) return;
    const cache = await caches.open(name);
    if (await cache.match(url, { ignoreVary: true })) return;
    const res = await fetch(url, { mode: "cors" });
    if (res.ok) await cache.put(url, res);
  }));
}

self.addEventListener("message", (e) => {
  if (e.data?.type === "skip-waiting") self.skipWaiting();
  if (e.data?.type === "keep" && Array.isArray(e.data.urls)) e.waitUntil(keep(e.data.urls));
});
self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.cache === "only-if-cached" && req.mode !== "same-origin") return;
  const kind = route(req.url, req.method, self.registration.scope);
  if (kind === "shell") e.respondWith(fromShell(req));
  else if (kind === "pyodide") {
    // Chrome reuses compiled WebAssembly only for files from its own HTTP cache,
    // which saves seconds on every start, so online the engine's .wasm goes past
    // this worker. The copy here is for offline play.
    if (passThrough(req.url, self.navigator.onLine)) {
      e.respondWith(fetch(req).catch(() => cacheFirst(req, pyodideCache(req.url))));
    } else e.respondWith(cacheFirst(req, pyodideCache(req.url)));
  }
  else if (kind === "fonts") e.respondWith(cacheFirst(req, FONTS));
});
