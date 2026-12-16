// Loads Pyodide, writes the Org Chart engine into its file system and exposes
// the JSON bridge in web/bridge.py as plain async JavaScript functions.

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
`);
  const mod = py.pyimport("bridge");
  const call = (name, arg) => {
    const out = arg === undefined ? mod[name]() : mod[name](JSON.stringify(arg));
    return JSON.parse(out);
  };
  bridge = {
    catalog: () => call("catalog"),
    start: (request) => call("start", request),
    act: (request) => call("act", request),
  };
  return bridge;
}
