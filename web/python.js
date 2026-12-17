// Loads Pyodide, writes the Org Chart engine into its file system and exposes
// the JSON bridges as plain JavaScript functions: web/bridge.py for single
// encounters, web/play.py for the campaign, web/talk.py for dialogue and web/intro.py for
// the guided first encounter.

const PYODIDE_VERSION = "0.29.3";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const ROOT = "/home/pyodide/oc";

let bridge = null;

/** Tag an error with the load stage it came from, so the loading screen can
 * say what went wrong (web/loading.js). */
const tagged = (stage, promise) => promise.catch((err) => {
  if (err && typeof err === "object") err.stage ??= stage;
  throw err;
});

/** Fetch a file and report its download progress as a fraction. */
export async function fetchWithProgress(url, onFraction = () => {}, init = {}) {
  const res = await fetch(url, init);
  if (!res.ok) throw new Error(`Could not fetch ${url} (${res.status})`);
  const total = Number(res.headers.get("content-length")) || 0;
  if (!res.body || !total) { const buf = await res.arrayBuffer(); onFraction(1); return buf; }
  const reader = res.body.getReader();
  const parts = [];
  let got = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    parts.push(value);
    got += value.length;
    onFraction(Math.min(1, got / total));
  }
  const out = new Uint8Array(got);
  let at = 0;
  for (const part of parts) { out.set(part, at); at += part.length; }
  onFraction(1);
  return out.buffer;
}

/** The game files: one zip from web/build.sh, or the single files as before. */
async function gameFiles(manifest, report) {
  if (manifest.archive) return { zip: await fetchWithProgress(manifest.archive, (f) => report("files", f)) };
  let done = 0;
  const texts = await Promise.all(manifest.files.map(async (path) => {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(`Could not fetch ${path} (${res.status})`);
    const text = await res.text();
    report("files", ++done / manifest.files.length);
    return [path, text];
  }));
  return { texts };
}

function writeFiles(py, files) {
  if (files.zip) { py.unpackArchive(files.zip, "zip", { extractDir: ROOT }); return; }
  for (const [path, text] of files.texts) {
    const full = `${ROOT}/${path}`;
    py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
    py.FS.writeFile(full, text);
  }
}

/** Warm the cache with the art on the first screen after loading. Missing art
 * never stops the game: the images hide themselves. */
async function firstArt(list = [], report) {
  let done = 0;
  report("art", list.length ? 0 : 1);
  await Promise.all(list.map((src) => fetch(src).then((r) => r.blob()).catch(() => null)
    .finally(() => report("art", ++done / list.length))));
}

/** Start Pyodide and the engine. ``report(stage, fraction)`` hears progress for
 * the stages engine, packages, files and art; all four load in parallel. */
export async function boot(report = () => {}) {
  if (bridge) return bridge;
  const manifestP = tagged("files", fetch("manifest.json", { cache: "no-cache" }).then((r) => {
    if (!r.ok) throw new Error(`Could not fetch manifest.json (${r.status})`);
    return r.json();
  }));
  const engineP = tagged("engine", (async () => {
    report("engine", 0.05);
    const { loadPyodide } = await import(`${PYODIDE_URL}pyodide.mjs`);
    report("engine", 0.2);
    const py = await loadPyodide({ indexURL: PYODIDE_URL });
    report("engine", 1);
    return py;
  })());
  const packagesP = tagged("packages", engineP.then(async (py) => {
    report("packages", 0.1);
    await py.loadPackage("pyyaml", { messageCallback: () => {} });
    report("packages", 1);
  }));
  const filesP = tagged("files", manifestP.then((m) => gameFiles(m, report)));
  const artP = manifestP.then((m) => firstArt(m.firstArt, report)).catch(() => {});
  const [py, files] = await Promise.all([engineP, filesP, packagesP]);
  await artP;
  writeFiles(py, files);
  py.runPython(`
import sys
sys.path.insert(0, "${ROOT}")
import bridge
import play
import talk
import intro
import present
`);
  const caller = (mod) => (name, arg) => {
    const out = arg === undefined ? mod[name]() : mod[name](JSON.stringify(arg));
    return JSON.parse(out);
  };
  const call = caller(py.pyimport("bridge"));
  const game = caller(py.pyimport("play"));
  const talk = caller(py.pyimport("talk"));
  const intro = caller(py.pyimport("intro"));
  const present = caller(py.pyimport("present"));
  bridge = {
    catalog: () => call("catalog"),
    start: (request) => call("start", request),
    act: (request) => call("act", request),
    game: {
      catalog: () => game("catalog"),
      new: (request) => game("new", request),
      // A save is passed through as the JSON string it was stored as.
      load: (saved) => JSON.parse(py.pyimport("play").load(saved)),
      do: (request) => game("do", request),
    },
    // Dialogue, overheard bubbles and office events (web/talk.py, docs/dialogue.md).
    talk: {
      approach: (who) => talk("approach", { who }),
      greet: (who) => talk("greet", { who }),
      reply: (who, option) => talk("reply", { who, option }),
      overheard: () => talk("overheard", {}),
      office: () => talk("office", {}),
      memory: () => talk("memory"),
      restore: (memory) => talk("restore", memory ?? null),
    },
    // The guided first encounter and its practice round (web/intro.py).
    intro: {
      script: () => intro("script", {}),
      start: () => intro("start", {}),
      act: (request) => intro("act", request),
      finish: (how) => intro("finish", { how }),
    },
    // Presentations at the lectern (web/present.py).
    present: {
      options: (request) => present("options", request),
      start: (request) => present("start", request),
      play_card: (request) => present("play_card", request),
      answer: (request) => present("answer", request),
      abandon: () => present("abandon", {}),
    },
  };
  return bridge;
}
