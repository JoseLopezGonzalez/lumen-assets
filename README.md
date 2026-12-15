# lumen-assets

Material gráfico de [Lumen](https://github.com/JoseLopezGonzalez/lumen-apk): logos de canales,
competiciones y escudos, todos con el mismo estilo y las mismas proporciones. La app lo lee
por jsDelivr:

    https://cdn.jsdelivr.net/gh/JoseLopezGonzalez/lumen-assets@main/dist/catalogo.json

## Qué hay en `dist/`

- 298 canales (`canales/`): 252 de España y 46 internacionales (`pais: int`: CNN, Euronews, BBC, Fox Sports…).
- 73 escudos (`escudos/`): LaLiga, Segunda y los equipos de la Champions. Con el id de su
  escudo en ESPN (`espn`), para casarlos con el calendario.
- 35 competiciones (`competiciones/`): fútbol, F1, MotoGP, baloncesto, tenis, golf, ciclismo,
  UFC y las ligas de EE. UU.

`catalogo.json` lista cada entrada (id, tipo, nombre oficial, alias con los que sale en las
listas, país y estilos que tiene). Cada imagen está en `dist/<carpeta del tipo>/<id>/`:

| Estilo | Qué es | Existe |
|---|---|---|
| `color` | el original | siempre |
| `negativo` | la versión de la marca para fondo oscuro | si la hay |
| `blanco` | un solo color, con huecos (cada zona es tinta o hueco, nunca media opacidad) | siempre |
| `negro` | lo mismo en negro, de la misma máscara | siempre |

`<estilo>.png` es el grande y `<estilo>-p.png` el pequeño (la mitad). Todos los de un tipo
tienen el mismo lienzo (canales 512×256, escudos y competiciones 384×384) y los cuatro
estilos de una entrada, la misma posición y el mismo tamaño.

## Cómo se hace

Los originales están en `fuentes/svg/` (de Wikimedia) y `fuentes/png/` (canales de
[tv-logos](https://github.com/tv-logo/tv-logos) y escudos de ESPN, con su origen y licencia en
`fuentes/entradas.json`). `tools/build.py` genera todo:

    uv venv .venv && uv pip install --python .venv/bin/python resvg_py pillow numpy scipy
    .venv/bin/python tools/build.py          # todo
    .venv/bin/python tools/build.py dazn-1   # una entrada
    .venv/bin/python tools/revision.py       # página de revisión (revision/index.html)

**Tamaño aparente.** Cada logo se recorta y se escala para que todos pesen parecido en una
fila (`k` y `a` de cada tipo en `build.py`; `escala` en una entrada para retocar una).

**Tinta y huecos** (`mono` en una entrada):

- `auto` (de serie): zonas de color liso; la que toca el exterior es tinta, la encerrada por
  ella hueco, la encerrada por un hueco tinta otra vez. Dos vecinas que quedarían iguales (las
  franjas de un escudo) se separan con una línea fina. `tinta` y `hueco` fuerzan colores,
  `fondo` quita una placa, `linea` cambia el grosor de la separación.
- `silueta`: todo lo opaco es tinta, salvo los colores de `hueco` (La 1: halo con el «1»).
- `solo`: sólo los colores de `tinta`.

**Negativo**: `negativo` con un SVG oficial, o `negativo_desde` para pasar colores del
original (`{"#0a001e": "#ffffff"}`), como hace la marca en pantalla.
