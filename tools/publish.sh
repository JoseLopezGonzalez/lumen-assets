#!/usr/bin/env bash
# Publica lo generado en dist/: commit, etiqueta vN y push. El catálogo apunta a las
# imágenes de esa etiqueta (jsDelivr guarda en caché lo de una rama durante días, lo de una
# etiqueta no cambia nunca) y se purga el de @main para que la app lo vea ya.
set -euo pipefail
cd "$(dirname "$0")/.."
last=$(git tag -l 'v*' | sed 's/^v//' | sort -n | tail -1)
n=$(( ${last:-0} + 1 ))
python3 -I - "$n" <<'PY'
import json, sys, pathlib
p = pathlib.Path("dist/catalogo.json"); c = json.loads(p.read_text())
c["version"] = int(sys.argv[1])
c["base"] = f"https://cdn.jsdelivr.net/gh/JoseLopezGonzalez/lumen-assets@v{sys.argv[1]}/dist/"
p.write_text(json.dumps(c, ensure_ascii=False, indent=1))
PY
git add -A
git commit -qm "${1:-Versión v$n}

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git tag "v$n"
git push -q origin main "v$n"
curl -s "https://purge.jsdelivr.net/gh/JoseLopezGonzalez/lumen-assets@main/dist/catalogo.json" >/dev/null || true
echo "Publicada v$n"
