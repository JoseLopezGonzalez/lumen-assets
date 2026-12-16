"""Rehace dist/catalogo.json con lo que ya está generado en dist/, sin volver a dibujar nada.
Uso: .venv/bin/python tools/catalog.py (tras `build.py <ids>`; `build.py` sin ids lo hace solo)."""
import json
from build import SRC, DIST, TYPES, KEEP

def main():
    old = json.loads((DIST / "catalogo.json").read_text())
    entries = []
    for e in json.loads((SRC / "entradas.json").read_text()):
        t = TYPES[e["tipo"]]
        folder = DIST / t["dir"] / e["id"]
        styles = [s for s in ("color", "negativo", "blanco", "negro") if (folder / f"{s}.png").exists()]
        if (folder / "foto.jpg").exists():
            styles.append("foto")
        logo_less = e["tipo"] == "competicion" and not e.get("color")
        if "color" not in styles and not t.get("photo_only") and not logo_less:
            raise SystemExit(f"falta generar {e['id']}")
        out = {k: v for k, v in e.items() if k in KEEP}
        out["estilos"] = styles
        out["lienzo"] = list(t["canvas"])
        if t.get("photo_only") and "foto" not in styles:
            raise SystemExit(f"falta generar {e['id']}")
        entries.append(out)
    catalog = {"formato": 1, "base": old["base"],
               "tipos": {k: {"carpeta": v["dir"], "lienzo": list(v["canvas"])} for k, v in TYPES.items()},
               "entradas": entries}
    if "version" in old: catalog = {"formato": 1, "version": old["version"], **{k: v for k, v in catalog.items() if k != "formato"}}
    (DIST / "catalogo.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1))
    print(len(entries), "entradas")

if __name__ == "__main__":
    main()
