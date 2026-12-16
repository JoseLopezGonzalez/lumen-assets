# lumen-assets

Material gráfico de [Lumen](https://github.com/JoseLopezGonzalez/lumen-apk): logos de canales,
competiciones y escudos, todos con el mismo estilo y las mismas proporciones. La app lo lee
por jsDelivr:

    https://cdn.jsdelivr.net/gh/JoseLopezGonzalez/lumen-assets@main/dist/catalogo.json

## Qué hay en `dist/`

- 298 canales (`canales/`): 252 de España y 46 internacionales (`pais: int`: CNN, Euronews, BBC, Fox Sports…).
- 361 escudos (`escudos/`): LaLiga, Segunda, Primera y Segunda Federación, Premier, Serie A,
  Bundesliga, Ligue 1, las tres competiciones europeas, Liga F y la Champions femenina. Con el
  id de su escudo en ESPN (`espn`), para casarlos con el calendario, y en `espn_mas` los equipos
  femeninos que llevan el mismo escudo (los que tienen uno propio son entradas aparte).
  También los 18 de la liga de Emiratos (de TheSportsDB y Wikipedia; sin id de ESPN, que no la
  cubre: casan por nombre).
- 170 competiciones (`competiciones/`), 136 con logo: fútbol (también Supercopa, Primera Federación, Liga F,
  Copa de la Reina y la FIFA para los amistosos; copas, supercopas y segundas de Italia,
  Francia, Inglaterra, Escocia, Alemania y Portugal; Liga Saudí, Eredivisie, Süper Lig, Liga MX,
  Brasileirão, Argentina, Libertadores, Sudamericana, Copa América, Eurocopa, Supercopa de
  Europa y las continentales de Asia, África y la CONCACAF; liga, copas y supercopa de Emiratos,
  Qatar, Egipto, Champions de la CAF, J1, A-League, Grecia, Austria, Suiza y Dinamarca), motor (F1, MotoGP, Superbikes, Dakar,
  WRC, Le Mans…), baloncesto, balonmano, tenis, golf, ciclismo, atletismo, combate (UFC,
  WWE), snooker, dardos, Juegos Olímpicos y las ligas de EE. UU. 13 de motor llevan además
  una foto genérica (`foto`, 960×540) para el fondo de su miniatura.
- 8 plataformas (`plataformas/`): Netflix, Prime Video, Disney+, HBO Max, Movistar Plus+, Apple TV,
  SkyShowtime y Filmin, en la forma compacta de su icono (la «N», «prime video» en dos líneas,
  «sky SHO»), lienzo 384×384. Las que no tienen ese vector en Wikimedia salen del icono de TMDB
  sin su placa, vectorizado (potrace). La app pinta su `blanco` sobre el degradado de cada marca
  (al abrirla y en su menú).
- Y su logotipo entero, alargado (`logotipos/`, tipo `logotipo`, lienzo 512×256, mismos ids): el
  de la tarjeta de cada plataforma en la app. De Wikimedia (el de Filmin, CC BY-SA 4.0).
- 263 banderas (`banderas/`): redondas, de [circle-flags](https://github.com/HatScripts/circle-flags)
  (MIT). Id = código ISO (`gb-eng` para Inglaterra), con `espn` (id de la selección) y
  `espn_codigo` (el nombre de su bandera en ESPN). Sólo estilo `color`, lienzo 384×384.
- 41 circuitos (`circuitos/`) de F1 y MotoGP: sólo `foto` (960×540, de Wikimedia Commons con
  su licencia en `fuentes/entradas.json`), con el país (`pais`, para la bandera) y en `alias`
  los nombres con que lo dan los calendarios y `SERIE:GP DE …` (`F1:GP DE MALASIA`).

**Cómo se reconoce cada competición** (desde la v14; antes era una tabla dentro de la app). Cada
competición lleva:

- `textos`: con qué aparece en la guía o el calendario. Expresiones regulares (casi siempre
  frases tal cual) sobre el texto de la competición y el nombre del evento, en minúsculas y sin
  tildes, enteras por palabras. **Gana la coincidencia más larga**: «supercopa de italia» antes
  que «supercopa», «afc champions league» antes que «champions league»; a igual largo, la que
  tiene `deporte`. `alias` sigue siendo informativo (lleva siglas como «CAN» o «RSL» que, buscadas
  dentro de un texto, darían falsos aciertos).
- `deporte`: en qué deporte vale («futbol», «baloncesto», «tenis», «f1», «motos», o la pista que se
  deduce del texto: «voleibol», «golf»…). Sin él, en cualquiera.
- `categoria`: «femenina» o «sub21». Si el texto dice que es femenino o sub-21 (en fútbol
  «femenina», «women», «sub-21», «u21», «juvenil»…; en baloncesto «femenina», «women»), sólo valen
  las que la tienen: una «Premier League femenina» no lleva el logo de la Premier.
- `fondo`: el color de la miniatura («#0A1A5C»), oscuro para que el blanco se lea encima.

Una competición sin `color` en `fuentes/entradas.json` sale en el catálogo con `estilos` vacío:
no tiene logo, pero reconocerla evita darle el de otra (la «Supercopa de Arabia Saudí» no es la
de España, las ATP Finals no son el logo genérico de la ATP).

`catalogo.json` lista cada entrada (id, tipo, nombre oficial, alias con los que sale en las
listas, país y estilos que tiene). Cada imagen está en `dist/<carpeta del tipo>/<id>/`:

| Estilo | Qué es | Existe |
|---|---|---|
| `color` | el original | siempre |
| `negativo` | la versión de la marca para fondo oscuro | si la hay |
| `blanco` | un solo color, con huecos (cada zona es tinta o hueco, nunca media opacidad) | siempre (salvo banderas) |
| `negro` | lo mismo en negro, de la misma máscara | siempre (salvo banderas) |
| `foto` | una foto de fondo, `foto.jpg` (circuitos y algunas competiciones de motor) | si la hay |

`<estilo>.png` es el grande y `<estilo>-p.png` el pequeño (la mitad). Todos los de un tipo
tienen el mismo lienzo (canales 512×256, escudos, competiciones y banderas 384×384) y los cuatro
estilos de una entrada, la misma posición y el mismo tamaño.

## Cómo se hace

Los originales están en `fuentes/svg/` (de Wikimedia) y `fuentes/png/` (canales de
[tv-logos](https://github.com/tv-logo/tv-logos) y escudos de ESPN, con su origen y licencia en
`fuentes/entradas.json`). `tools/build.py` genera todo:

    uv venv .venv && uv pip install --python .venv/bin/python resvg_py pillow numpy scipy
    .venv/bin/python tools/build.py          # todo
    .venv/bin/python tools/build.py dazn-1   # una entrada
    .venv/bin/python tools/revision.py       # página de revisión (revision/index.html)
    (cd tools && ../.venv/bin/python catalog.py)  # sólo rehace dist/catalogo.json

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
