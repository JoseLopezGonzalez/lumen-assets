#!/usr/bin/env bash
# Publica en el servidor de Lumen (Recursos) lo que has cambiado en esta copia: sube al borrador
# las entradas y los originales tocados, espera a que el servidor los regenere con su build.py y
# publica el borrador como vN+1. Ya no usa git ni GitHub: el catálogo vive en el servidor (este
# repositorio queda como archivo y como copia de trabajo). Ver «Trabajar desde la terminal» en el
# README. Uso: tools/publish.sh ["nota de la versión"]
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -I tools/recursos.py push --esperar
python3 -I tools/recursos.py publicar "${1:-}"
