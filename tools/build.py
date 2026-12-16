"""Genera los logos de Lumen en sus cuatro estilos a partir de los SVG de fuentes/.

Uso: .venv/bin/python tools/build.py [id ...]

La misma copia está en lumen-tv (server/assets-tools/build.py), que es la que usa el servidor de
Lumen para regenerar cada entrada: con ASSETS_ROOT lee `fuentes/` y escribe `dist/` en esa
carpeta (si no, en la de este repositorio), y deja en `resultado.json` lo generado y la memoria de
pico. Lo demás, igual que siempre: así cada estilo sale idéntico en local y en el servidor.

Por cada entrada de fuentes/entradas.json:
  color     el original
  negativo  la versión oficial para fondo oscuro (sólo si hay fuente)
  blanco    un solo color, con huecos: cada zona es tinta o hueco, nunca media opacidad
  negro     lo mismo en negro (sale de la misma máscara que el blanco)

Los cuatro tienen la misma geometría: mismo lienzo, mismo tamaño y misma posición.

Cómo se decide qué es tinta y qué es hueco (modo «auto"):
  1. Se dibuja el original muy grande y se separa en zonas de color liso.
  2. Una zona que toca el exterior transparente es tinta (profundidad 0); la que queda
     encerrada por ella, hueco (1); la encerrada por un hueco, tinta otra vez (2)...
  3. Dos zonas vecinas que quedan iguales (las franjas de un escudo) se separan con una
     línea fina del estado contrario, para que no se fundan.
Cada entrada puede cambiarlo (ver README).
"""

import json
import math
import os
import re
import resource
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import resvg_py
from PIL import Image
from scipy import ndimage

ROOT = Path(os.environ["ASSETS_ROOT"]) if os.environ.get("ASSETS_ROOT") else Path(__file__).resolve().parent.parent
SRC = ROOT / "fuentes"
DIST = ROOT / "dist"
BUILD = ROOT / "build"

# Lienzo, margen y tamaño aparente por tipo. «k» es la media geométrica (ancho × alto)
# que se busca para cada logo: los alargados ganan ancho y los cuadrados no llegan al
# borde, así todos pesan parecido en una fila.
TYPES = {
    "canal": {"dir": "canales", "canvas": (512, 256), "pad": 0.07, "k": 200, "a": 0.35},
    "escudo": {"dir": "escudos", "canvas": (384, 384), "pad": 0.06, "k": 300, "a": 0.5},
    "competicion": {"dir": "competiciones", "canvas": (384, 384), "pad": 0.06, "k": 290, "a": 0.5},
    # Banderas redondas: todas el lienzo entero, y sólo en color (en blanco serían un disco).
    "bandera": {"dir": "banderas", "canvas": (384, 384), "pad": 0.0, "k": 10000, "a": 0.5, "mono": False},
    # Circuitos: sólo una foto (`foto.jpg`, 16:9), de fondo en las miniaturas de motor. Su país
    # (`pais`, código ISO) da la bandera.
    # Plataformas de vídeo (Netflix, Prime Video…): la forma compacta de su icono (la «N», «prime
    # video» en dos líneas), sin la placa. La app pinta su blanco sobre el degradado de la marca.
    "plataforma": {"dir": "plataformas", "canvas": (384, 384), "pad": 0.06, "k": 290, "a": 0.5},
    # Y su logotipo entero, alargado («NETFLIX», «prime video» en una línea): las tarjetas de la
    # app. Mismos ids que `plataforma`.
    "logotipo": {"dir": "logotipos", "canvas": (512, 256), "pad": 0.07, "k": 200, "a": 0.35},
    "circuito": {"dir": "circuitos", "canvas": (960, 540), "pad": 0.0, "k": 0, "a": 0.5, "mono": False, "photo_only": True},
}
PHOTO = (960, 540)     # foto.jpg; foto-p.jpg a la mitad
SMALL = 0.5           # la versión pequeña, a la mitad
WORK = 2400           # lado largo del logo recortado al trabajar la máscara
INK = {"blanco": (255, 255, 255), "negro": (0, 0, 0)}
# Lo que pasa de cada entrada al catálogo. `espn_mas`: otros ids de ESPN con el mismo escudo
# (el equipo femenino); `espn_codigo`: el de una selección en las banderas de ESPN («esp»).
# Competiciones (v14): `textos`, cómo se reconoce en la guía o el calendario (expresiones
# regulares, casi siempre frases, enteras por palabras, sobre el texto en minúsculas y sin
# tildes; gana la coincidencia más larga); `deporte`, en el que vale («futbol», «baloncesto»,
# «tenis», «f1», «motos», o la pista: «voleibol», «golf»…; sin él, en cualquiera); `categoria`,
# «femenina» o «sub21» (las únicas que valen si el texto dice que es femenino o sub-21); y
# `fondo`, el color de la miniatura («#0A1A5C»). Una competición sin `color` (sin logo) sale
# igual en el catálogo, con `estilos` vacío: sirve para reconocerla y no darle el logo de otra.
KEEP = ("id", "tipo", "nombre", "alias", "pais", "colores", "espn", "espn_mas", "espn_codigo",
        "textos", "deporte", "categoria", "fondo")


def render(path: Path, long_side: int) -> np.ndarray:
    """Dibuja el logo (ya recortado) a `long_side` píxeles de lado largo. Un SVG se dibuja a
    ese tamaño; un PNG (tv-logos, 512 px) se amplía, y los bordes salen algo más blandos."""
    if path.suffix.lower() == ".png":
        img = np.array(Image.open(path).convert("RGBA"))
        x0, y0, x1, y1 = bbox(img[..., 3])
        img = img[y0:y1, x0:x1]
        f = long_side / max(img.shape[:2])
        im = Image.fromarray(img).resize((round(img.shape[1] * f), round(img.shape[0] * f)), Image.BICUBIC)
        out = np.zeros((im.height + 4, im.width + 4, 4), np.uint8)
        out[2:-2, 2:-2] = np.array(im)
        return out
    probe = rgba(resvg_py.svg_to_bytes(svg_path=str(path), width=1024, dpi=96))
    x0, y0, x1, y1 = bbox(probe[..., 3])
    frac = max((x1 - x0) / probe.shape[1], (y1 - y0) * 1.0 / probe.shape[1])
    width = int(min(16000, long_side / max(frac, 1e-3)))
    img = rgba(resvg_py.svg_to_bytes(svg_path=str(path), width=width, dpi=96))
    x0, y0, x1, y1 = bbox(img[..., 3])
    m = 2
    return img[max(0, y0 - m):y1 + m, max(0, x0 - m):x1 + m]


def rgba(png) -> np.ndarray:
    return np.array(Image.open(BytesIO(bytes(png))).convert("RGBA"))


def bbox(alpha: np.ndarray, threshold: int = 8):
    ys, xs = np.nonzero(alpha > threshold)
    if len(xs) == 0:
        raise ValueError("SVG vacío")
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


# ---------------------------------------------------------------- tinta y huecos

def palette(img: np.ndarray, merge: float = 30.0) -> np.ndarray:
    """Colores lisos del logo: los de píxeles rodeados de su mismo color (no los bordes
    suavizados), con un mínimo de superficie, juntando los muy parecidos."""
    rgb = img[..., :3].astype(np.int16)
    opaque = img[..., 3] > 200
    same = opaque.copy()
    for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        shifted = np.roll(rgb, (dy, dx), axis=(0, 1))
        same &= np.abs(shifted - rgb).sum(axis=2) < 12
    q = (rgb[same] // 8).astype(np.int32)
    keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    uniq, counts = np.unique(keys, return_counts=True)
    order = np.argsort(-counts)
    total = max(1, int(opaque.sum()))
    colors: list[np.ndarray] = []
    weights: list[int] = []
    for i in order:
        if counts[i] < total * 0.0008:
            break
        k = uniq[i]
        c = np.array([(k // 1024) * 8 + 4, (k // 32 % 32) * 8 + 4, (k % 32) * 8 + 4], float)
        for j, other in enumerate(colors):
            if np.linalg.norm(other - c) < merge:
                weights[j] += int(counts[i])
                break
        else:
            colors.append(c)
            weights.append(int(counts[i]))
    return np.array(colors) if colors else np.array([[0.0, 0.0, 0.0]])


def hexcolor(c) -> str:
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in c[:3])


def parse_hex(s: str) -> np.ndarray:
    s = s.lstrip("#")
    return np.array([int(s[i:i + 2], 16) for i in (0, 2, 4)], float)


def shifted_pairs(m: np.ndarray):
    """Cada píxel con su vecino de la derecha, de abajo y de las dos diagonales."""
    h, w = m.shape
    yield m[:, :w - 1], m[:, 1:]
    yield m[:h - 1, :], m[1:, :]
    yield m[:h - 1, :w - 1], m[1:, 1:]
    yield m[:h - 1, 1:], m[1:, :w - 1]


def mono_mask(img: np.ndarray, rule: dict) -> tuple[np.ndarray, dict]:
    """Máscara binaria (True = tinta) del logo, y lo que se decidió (para la revisión)."""
    mode = rule.get("modo", "auto")
    alpha = img[..., 3]
    opaque = alpha > 127
    if mode == "silueta":
        # Todo lo opaco es tinta, salvo los colores de «hueco» (el «1» blanco de La 1
        # sobre su halo degradado).
        ink = opaque.copy()
        rgb = img[..., :3].astype(np.float32)
        for c in rule.get("hueco", []):
            near = ((rgb - parse_hex(c).astype(np.float32)) ** 2).sum(axis=2) < rule.get("tolerancia", 60) ** 2
            ink &= ~(near & (alpha > 127))
        return ink, {"modo": "silueta", "hueco": rule.get("hueco", [])}
    if mode == "solo":
        # Sólo los colores dados son tinta; lo demás (un halo, un degradado) desaparece.
        rgb = img[..., :3].astype(np.float32)
        keep = np.zeros(alpha.shape, bool)
        for c in rule.get("tinta", []):
            keep |= ((rgb - parse_hex(c).astype(np.float32)) ** 2).sum(axis=2) < rule.get("tolerancia", 60) ** 2
        return keep & opaque, {"modo": "solo", "tinta": rule.get("tinta", [])}

    pal = palette(img)
    rgb = img[..., :3].astype(np.float32)
    best = np.full(alpha.shape, np.inf, np.float32)
    label = np.zeros(alpha.shape, np.int32)
    for j, c in enumerate(pal):
        d = ((rgb - c.astype(np.float32)) ** 2).sum(axis=2)
        closer = d < best
        best[closer] = d[closer]
        label[closer] = j
    label[~opaque] = -1

    # Colores que se tratan como fondo (una placa blanca detrás del logo): transparentes.
    for c in rule.get("fondo", []):
        j = int(np.argmin(((pal - parse_hex(c)) ** 2).sum(axis=1)))
        opaque &= label != j
        label[label == j] = -1

    regions = np.full(label.shape, -1, np.int32)
    region_color: list[int] = []
    n = 0
    eight = np.ones((3, 3), bool)
    for j in range(len(pal)):
        lab, k = ndimage.label(label == j, structure=eight)
        if k == 0:
            continue
        sel = lab > 0
        regions[sel] = lab[sel] - 1 + n
        region_color += [j] * k
        n += k
    region_color_arr = np.array(region_color, int)

    # Vecinos: pares de zonas que se tocan (y quién toca lo transparente).
    pairs = set()
    touches_out = np.zeros(n, bool)
    for a, b in shifted_pairs(regions):
        diff = a != b
        aa, bb = a[diff], b[diff]
        out = (aa == -1) | (bb == -1)
        touches_out[aa[out & (aa >= 0)]] = True
        touches_out[bb[out & (bb >= 0)]] = True
        both = ~out
        for p, q in set(zip(aa[both].tolist(), bb[both].tolist())):
            pairs.add((min(p, q), max(p, q)))
    # El borde del dibujo también es «fuera».
    for edge in (regions[0], regions[-1], regions[:, 0], regions[:, -1]):
        touches_out[edge[edge >= 0]] = True

    neighbors = [[] for _ in range(n)]
    for p, q in pairs:
        neighbors[p].append(q)
        neighbors[q].append(p)
    depth = np.full(n, 10 ** 6)
    frontier = [i for i in range(n) if touches_out[i]]
    depth[frontier] = 0
    while frontier:
        nxt = []
        for i in frontier:
            for j in neighbors[i]:
                if depth[j] > depth[i] + 1:
                    depth[j] = depth[i] + 1
                    nxt.append(j)
        frontier = nxt
    depth[depth >= 10 ** 6] = 0

    state = depth % 2 == 0  # True = tinta
    forced_ink = [int(np.argmin(((pal - parse_hex(c)) ** 2).sum(axis=1))) for c in rule.get("tinta", [])]
    forced_hole = [int(np.argmin(((pal - parse_hex(c)) ** 2).sum(axis=1))) for c in rule.get("hueco", [])]
    for j in forced_ink:
        state[region_color_arr == j] = True
    for j in forced_hole:
        state[region_color_arr == j] = False

    ink = np.zeros(label.shape, bool)
    sel = regions >= 0
    ink[sel] = state[regions[sel]]

    # Líneas entre vecinas iguales, del estado contrario.
    size = max(img.shape[:2])
    line_w = rule.get("linea", 0.011) * size
    if line_w > 0:
        same_ink = np.zeros(label.shape, bool)
        same_hole = np.zeros(label.shape, bool)
        for dy, dx in ((0, 1), (1, 0)):
            a = regions[:regions.shape[0] - dy, :regions.shape[1] - dx]
            b = regions[dy:, dx:]
            edge = (a != b) & (a >= 0) & (b >= 0)
            sa = np.zeros(a.shape, bool)
            sb = np.zeros(a.shape, bool)
            sa[edge] = state[a[edge]]
            sb[edge] = state[b[edge]]
            ii = edge & sa & sb
            hh = edge & ~sa & ~sb
            same_ink[:a.shape[0], :a.shape[1]] |= ii
            same_hole[:a.shape[0], :a.shape[1]] |= hh
        r = max(1, int(round(line_w / 2)))
        yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
        disk = xx * xx + yy * yy <= r * r
        if same_ink.any():
            grown = ndimage.binary_dilation(same_ink, structure=disk)
            ink &= ~(grown & ink)
        if same_hole.any():
            grown = ndimage.binary_dilation(same_hole, structure=disk)
            ink |= grown & opaque & ~ink

    info = {
        "modo": mode,
        "colores": [
            {"color": hexcolor(pal[j]),
             "tinta": bool(state[region_color_arr == j].mean() > 0.5) if (region_color_arr == j).any() else None}
            for j in range(len(pal))
        ],
    }
    return ink & opaque, info


# ---------------------------------------------------------------- lienzo

def place(img: Image.Image, canvas: tuple[int, int], pad: float, k: float, scale: float,
          box: tuple[float, float] | None = None, a: float = 0.5) -> tuple[Image.Image, tuple[float, float]]:
    """Pone el logo en el lienzo con su tamaño aparente. Devuelve también el tamaño usado,
    para dar exactamente el mismo a los demás estilos."""
    cw, ch = canvas
    if box is None:
        r = img.width / img.height
        # a = 0,5: misma superficie para todos. Menos de 0,5: los alargados ganan menos
        # ancho (en una fila de canales, un logo redondo se veía pequeño al lado de uno largo).
        w = k * scale * r ** (1 - a)
        h = k * scale * r ** (-a)
        fit = min(1.0, cw * (1 - 2 * pad) / w, ch * (1 - 2 * pad) / h)
        box = (w * fit, h * fit)
    w, h = box
    # Si el estilo tiene otra proporción (un negativo), cabe en la misma caja.
    f = min(w / img.width, h / img.height)
    tw, th = max(1, round(img.width * f)), max(1, round(img.height * f))
    small = img.resize((tw, th), Image.LANCZOS)
    out = Image.new("RGBA", canvas, (0, 0, 0, 0))
    out.alpha_composite(small, ((cw - tw) // 2, (ch - th) // 2))
    return out, box


def save(img: Image.Image, folder: Path, style: str):
    folder.mkdir(parents=True, exist_ok=True)
    img.save(folder / f"{style}.png", optimize=True)
    s = img.resize((round(img.width * SMALL), round(img.height * SMALL)), Image.LANCZOS)
    s.save(folder / f"{style}-p.png", optimize=True)


def mono_image(mask: np.ndarray, color) -> Image.Image:
    a = Image.fromarray((mask * 255).astype(np.uint8))
    out = Image.new("RGBA", a.size, color + (0,))
    out.putalpha(a)
    return out


def build_photo(entry: dict, folder: Path):
    """Una foto de fondo (un circuito, o la genérica de una competición de motor): recortada a
    16:9 alrededor de `encuadre` ([x, y], de 0 a 1; de serie el centro), en JPEG."""
    img = Image.open(SRC / entry["foto"]).convert("RGB")
    fx, fy = entry.get("encuadre", [0.5, 0.5])
    w, h = img.size
    ratio = PHOTO[0] / PHOTO[1]
    cw, ch = (w, round(w / ratio)) if w / h < ratio else (round(h * ratio), h)
    x0 = min(max(0, round(fx * w - cw / 2)), w - cw)
    y0 = min(max(0, round(fy * h - ch / 2)), h - ch)
    img = img.crop((x0, y0, x0 + cw, y0 + ch))
    folder.mkdir(parents=True, exist_ok=True)
    img.resize(PHOTO, Image.LANCZOS).save(folder / "foto.jpg", quality=82, optimize=True, progressive=True)
    img.resize((PHOTO[0] // 2, PHOTO[1] // 2), Image.LANCZOS).save(folder / "foto-p.jpg", quality=80, optimize=True, progressive=True)


def build(entry: dict) -> dict:
    t = TYPES[entry["tipo"]]
    folder = DIST / t["dir"] / entry["id"]
    if entry["tipo"] == "competicion" and not entry.get("color"):
        out = {k: v for k, v in entry.items() if k in KEEP}
        out["estilos"] = []
        out["lienzo"] = list(t["canvas"])
        out["_mono"] = None
        return out
    if t.get("photo_only"):
        build_photo(entry, folder)
        out = {k: v for k, v in entry.items() if k in KEEP}
        out["estilos"] = ["foto"]
        out["lienzo"] = list(PHOTO)
        out["_mono"] = None
        return out
    scale = entry.get("escala", 1.0)
    color = render(SRC / entry["color"], WORK)
    color_img = Image.fromarray(color)
    placed, box = place(color_img, t["canvas"], t["pad"], t["k"], scale, a=t["a"])
    save(placed, folder, "color")
    styles = ["color"]

    neg_path = None
    if entry.get("negativo"):
        neg_path = SRC / entry["negativo"]
    elif entry.get("negativo_desde"):
        # Negativo hecho como lo hace la marca: sus colores oscuros pasan a blanco.
        text = (SRC / entry["color"]).read_text()
        for old, new in entry["negativo_desde"].items():
            text = re.sub(re.escape(old), new, text, flags=re.IGNORECASE)
        neg_path = BUILD / f"{entry['id']}-negativo.svg"
        neg_path.parent.mkdir(exist_ok=True)
        neg_path.write_text(text)
    if neg_path:
        neg = Image.fromarray(render(neg_path, WORK))
        placed, _ = place(neg, t["canvas"], t["pad"], t["k"], scale, box)
        save(placed, folder, "negativo")
        styles.append("negativo")

    if not t.get("mono", True):
        out = {k: v for k, v in entry.items() if k in KEEP}
        out["estilos"] = styles
        out["lienzo"] = list(t["canvas"])
        out["_mono"] = None
        return out

    if entry.get("foto"):
        build_photo(entry, folder)

    mono_src = color
    if entry.get("mono_desde"):
        mono_src = render(SRC / entry["mono_desde"], WORK)
    mask, info = mono_mask(mono_src, entry.get("mono", {}))
    for style, ink in INK.items():
        placed, _ = place(mono_image(mask, ink), t["canvas"], t["pad"], t["k"], scale, box)
        save(placed, folder, style)
        styles.append(style)

    if entry.get("foto"):
        styles.append("foto")
    out = {k: v for k, v in entry.items() if k in KEEP}
    out["estilos"] = styles
    out["lienzo"] = list(t["canvas"])
    out["_mono"] = info
    return out


def main(only: list[str]):
    entries = json.loads((SRC / "entradas.json").read_text())
    built = []
    for e in entries:
        if only and e["id"] not in only:
            continue
        print("·", e["id"], flush=True)
        built.append(build(e))
    # Lo generado y la memoria de pico (en el servidor, para la cola y para no pasar de 512 MB).
    (ROOT / "resultado.json").write_text(json.dumps({
        "entradas": built,
        "maxrss_kb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }, ensure_ascii=False))
    if only:
        return
    catalog = {
        "formato": 1,
        "base": "https://cdn.jsdelivr.net/gh/JoseLopezGonzalez/lumen-assets@main/dist/",
        "tipos": {k: {"carpeta": v["dir"], "lienzo": list(v["canvas"])} for k, v in TYPES.items()},
        "entradas": [{k: v for k, v in b.items() if not k.startswith("_")} for b in built],
    }
    (DIST / "catalogo.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1))
    (ROOT / "revision" / "decisiones.json").parent.mkdir(exist_ok=True)
    (ROOT / "revision" / "decisiones.json").write_text(
        json.dumps({b["id"]: b["_mono"] for b in built}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
