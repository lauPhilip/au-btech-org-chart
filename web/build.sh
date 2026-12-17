#!/usr/bin/env bash
# Assemble the static site for GitHub Pages: the web front end, the Python
# engine with its content files bundled into one zip, the art, and a manifest
# the browser and the service worker (web/sw.js) read to load and cache it all.
#   web/build.sh [output folder, default _site]
# BUILD_STAMP names this build; by default the commit and the time. A new stamp
# gives the service worker a new cache, so players get a clean update.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-_site}"
STAMP="${BUILD_STAMP:-$(git rev-parse --short HEAD 2>/dev/null || echo dev)-$(date -u +%Y%m%d%H%M%S)}"
rm -rf "$OUT"
mkdir -p "$OUT"
cp -r web/. "$OUT/"
rm -rf "$OUT/build.sh" "$OUT/__pycache__" "$OUT/test"
cp -r art "$OUT/art"
mkdir -p "$OUT/org_chart/content"
cp org_chart/*.py "$OUT/org_chart/"
cp org_chart/content/*.yaml "$OUT/org_chart/content/"
touch "$OUT/.nojekyll"
# Stamp the service worker, and the page's own scripts and styles, so a new
# deploy never mixes with files a browser kept from the last one.
sed -i "s/__BUILD__/$STAMP/g" "$OUT/sw.js"
sed -i -E "s#(href|src)=\"([a-z_]+\.(css|js))\"#\1=\"\2?v=$STAMP\"#g" "$OUT/index.html"
python3 - "$OUT" "$STAMP" <<'PY'
import json, pathlib, re, sys, zipfile
out, stamp = pathlib.Path(sys.argv[1]), sys.argv[2]
game = sorted(p for p in out.rglob("*") if p.suffix in {".py", ".yaml"})
files = [str(p.relative_to(out)) for p in game]
# One zip instead of dozens of requests; Pyodide unpacks it into its file system.
with zipfile.ZipFile(out / "game.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for p, name in zip(game, files):
        z.writestr(zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0)), p.read_bytes(),
                   zipfile.ZIP_DEFLATED)
art = sorted(str(p.relative_to(out)) for p in (out / "art").rglob("*") if p.is_file())
# The first screen after loading: the cover and the starters' portraits.
camp = (out / "org_chart/content/campaign.yaml").read_text()
starters = re.search(r"^starters:\s*\[([^\]]*)\]", camp, re.M)
first = ["art/scenes/cover-exterior.jpg"] + [
    f"art/portraits/{s.strip()}.jpg" for s in (starters.group(1).split(",") if starters else [])]
first = [a for a in first if a in art]
pyodide = re.search(r'PYODIDE_VERSION = "([^"]+)"', (out / "python.js").read_text()).group(1)
# Every front-end file in the build, found here so new modules are cached too.
SHELL_TYPES = {".html", ".js", ".mjs", ".css", ".json", ".svg", ".png", ".webp", ".woff2", ".mp3", ".ogg"}
shell = sorted(str(p.relative_to(out)) for p in out.rglob("*")
               if p.is_file() and p.suffix in SHELL_TYPES
               and p.parts[len(out.parts)] not in {"art", "org_chart"}
               and p.name not in {"sw.js", "manifest.json"})
manifest = {"version": stamp, "pyodide": pyodide, "archive": f"game.zip?v={stamp}",
            "files": files, "shell": ["./"] + shell, "art": art, "firstArt": first}
(out / "manifest.json").write_text(json.dumps(manifest, indent=1))
kb = (out / "game.zip").stat().st_size // 1024
print(f"{out}: build {stamp}, {len(files)} game files in game.zip ({kb} KB), {len(art)} art files")
PY
