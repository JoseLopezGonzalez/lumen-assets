"""Lámina de revisión en PNG: cada logo en sus estilos y sobre sus fondos."""
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
ROOT = Path(__file__).resolve().parent.parent
cat = json.loads((ROOT / "dist/catalogo.json").read_text())
DARK, LIGHT = (20, 22, 26), (230, 231, 234)
cols = [("color", DARK), ("color", LIGHT), ("negativo", DARK), ("blanco", DARK), ("negro", LIGHT)]
CW, CH = 256, 128
rows = cat["entradas"]
sheet = Image.new("RGB", (CW * len(cols), CH * len(rows)), (60, 60, 60))
for r, e in enumerate(rows):
    folder = ROOT / "dist" / cat["tipos"][e["tipo"]]["carpeta"] / e["id"]
    for c, (style, bg) in enumerate(cols):
        cell = Image.new("RGB", (CW, CH), bg)
        f = folder / f"{style}.png"
        if f.exists():
            im = Image.open(f).convert("RGBA")
            im.thumbnail((CW - 8, CH - 8), Image.LANCZOS)
            cell.paste(im, ((CW - im.width) // 2, (CH - im.height) // 2), im)
        sheet.paste(cell, (c * CW, r * CH))
    ImageDraw.Draw(sheet).text((4, r * CH + 2), e["id"], fill=(255, 0, 255))
sheet.save(sys.argv[1] if len(sys.argv) > 1 else "/tmp/sheet.png")
