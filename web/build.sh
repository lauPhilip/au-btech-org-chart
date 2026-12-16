#!/usr/bin/env bash
# Assemble the static site for GitHub Pages: the web front end, the Python
# engine with its content files, the art, and a manifest of every file the
# browser must write into Pyodide's file system.
#   web/build.sh [output folder, default _site]
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="${1:-_site}"
rm -rf "$OUT"
mkdir -p "$OUT"
cp -r web/. "$OUT/"
rm -rf "$OUT/build.sh" "$OUT/__pycache__" "$OUT/test"
cp -r art "$OUT/art"
mkdir -p "$OUT/org_chart/content"
cp org_chart/*.py "$OUT/org_chart/"
cp org_chart/content/*.yaml "$OUT/org_chart/content/"
touch "$OUT/.nojekyll"
python3 - "$OUT" <<'PY'
import json, pathlib, sys
out = pathlib.Path(sys.argv[1])
files = sorted(str(p.relative_to(out)) for p in out.rglob("*")
               if p.suffix in {".py", ".yaml"})
(out / "manifest.json").write_text(json.dumps({"files": files}, indent=1))
print(f"{out}: {len(files)} Python and content files in the manifest")
PY
