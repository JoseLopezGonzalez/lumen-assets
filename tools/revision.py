"""Página de revisión (revision/index.html): cada logo en sus estilos y en fila."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
cat = json.loads((ROOT / "dist/catalogo.json").read_text())
src = {e["id"]: e for e in json.loads((ROOT / "fuentes/entradas.json").read_text())}
items = []
for e in cat["entradas"]:
    if not e["estilos"]:  # una competición sin logo: sólo sirve para reconocerla
        continue
    s = src[e["id"]]
    items.append({
        "id": e["id"], "nombre": e["nombre"], "tipo": e["tipo"],
        "dir": "dist/" + cat["tipos"][e["tipo"]]["carpeta"] + "/" + e["id"] + "/",
        "estilos": e["estilos"], "origen": s["origen"]["url"],
        "negDerivado": bool(s.get("negativo_desde")),
        "modo": s.get("mono", {}).get("modo", "auto"),
    })
html = (ROOT / "tools/revision.template.html").read_text().replace("/*DATA*/[]", json.dumps(items, ensure_ascii=False))
(ROOT / "revision/index.html").write_text(html)
print(len(items))
