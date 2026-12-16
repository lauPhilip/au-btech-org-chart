// Loads Pyodide, writes the Org Chart engine into its file system and exposes
// the JSON bridges as plain JavaScript functions: web/bridge.py for single
// encounters, web/play.py for the campaign, web/talk.py for dialogue and web/intro.py for
// the guided first encounter.

const PYODIDE_VERSION = "0.29.3";
const PYODIDE_URL = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const ROOT = "/home/pyodide/oc";

let bridge = null;

async function writeFiles(py, onStep) {
  const manifest = await (await fetch("manifest.json", { cache: "no-cache" })).json();
  let done = 0;
  await Promise.all(manifest.files.map(async (path) => {
    const res = await fetch(path, { cache: "no-cache" });
    if (!res.ok) throw new Error(`Could not fetch ${path} (${res.status})`);
    const text = await res.text();
    const full = `${ROOT}/${path}`;
    py.FS.mkdirTree(full.slice(0, full.lastIndexOf("/")));
    py.FS.writeFile(full, text);
    done += 1;
    onStep(`Loading the game files (${done} of ${manifest.files.length})`);
  }));
}

/** Start Pyodide and the engine. ``onStep`` receives short progress messages. */
export async function boot(onStep = () => {}) {
  if (bridge) return bridge;
  onStep("Loading Python in your browser");
  const { loadPyodide } = await import(`${PYODIDE_URL}pyodide.mjs`);
  const py = await loadPyodide({ indexURL: PYODIDE_URL });
  onStep("Loading PyYAML");
  await py.loadPackage("pyyaml");
  await writeFiles(py, onStep);
  onStep("Starting the engine");
  py.runPython(`
import sys
sys.path.insert(0, "${ROOT}")
import bridge
import play
import talk
import intro
`);
  const caller = (mod) => (name, arg) => {
    const out = arg === undefined ? mod[name]() : mod[name](JSON.stringify(arg));
    return JSON.parse(out);
  };
  const call = caller(py.pyimport("bridge"));
  const game = caller(py.pyimport("play"));
  const talk = caller(py.pyimport("talk"));
  const intro = caller(py.pyimport("intro"));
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
  };
  return bridge;
}
