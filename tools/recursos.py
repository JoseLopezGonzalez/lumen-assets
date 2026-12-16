#!/usr/bin/env python3
"""La copia de trabajo de lumen-assets, sincronizada con Recursos del servidor de Lumen.

El catálogo gráfico vive en el servidor (Recursos, en el portal), pero se sigue trabajando
también desde la terminal: buscar el original, dejarlo en fuentes/, tocar entradas.json,
regenerar con tools/build.py para verlo en local y subirlo. Este script hace de puente:

    recursos.py estado              qué hay en el borrador del servidor y qué tienes tú sin subir
    recursos.py pull [--forzar]     baja fuentes/ y entradas.json del servidor (con lo del portal)
    recursos.py push [--forzar] [--esperar]
                                    sube al borrador sólo las entradas y originales cambiados;
                                    el servidor los regenera con su build.py
    recursos.py publicar ["nota"]   publica el borrador como vN+1

Nada se pisa en silencio: si una entrada o un original ha cambiado en los dos sitios desde el
último pull, pull lo avisa y deja tu versión, y push no la sube hasta que lo resuelvas (con
--forzar, gana el lado que manda la orden).

La carpeta de trabajo es la del repositorio (la de encima de tools/) o --carpeta. Lo que vio en el
último pull se guarda en .recursos/ (fuera de git). El servidor, de LUMEN_SERVER (de serie, el de
producción). El token, de LUMEN_ASSETS_TOKEN_FILE o ~/.lumen-signing/assets-token (permisos 600):
nunca se escribe en pantalla ni en .recursos/.

Sólo biblioteca estándar: vale `python3 -I tools/recursos.py …` sin el entorno de build.py.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SERVER = "https://lumen.94.143.137.84.sslip.io"
API = "/api/v1/admin/recursos"
SOURCE_PATH = re.compile(r"^(svg|png|fotos)/[A-Za-z0-9._/-]{1,160}\.(svg|png|jpe?g)$")
TYPES = {"svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


class Fallo(Exception):
    pass


# --- El servidor -----------------------------------------------------------------------------

class Servidor:
    def __init__(self, base: str, token: str):
        self.base = base.rstrip("/")
        self.token = token

    def pedir(self, method: str, path: str, body=None, ctype: str | None = None, raw: bool = False):
        data = None
        headers = {"Authorization": f"Bearer {self.token}", "Accept-Encoding": "gzip", "User-Agent": "lumen-recursos/1"}
        if body is not None:
            if isinstance(body, (bytes, bytearray)):
                data = bytes(body)
                headers["Content-Type"] = ctype or "application/octet-stream"
            else:
                data = json.dumps(body, ensure_ascii=False).encode()
                headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + API + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=300) as res:
                payload = res.read()
                if res.headers.get("Content-Encoding") == "gzip":
                    payload = gzip.decompress(payload)
                return payload if raw else json.loads(payload or b"null")
        except urllib.error.HTTPError as err:
            payload = err.read()
            if err.headers.get("Content-Encoding") == "gzip":
                payload = gzip.decompress(payload)
            try:
                info = json.loads(payload)
            except ValueError:
                info = {"message": payload[:200].decode("utf8", "replace")}
            if err.code == 401:
                raise Fallo("El servidor no acepta el token (¿ASSETS_TOKEN distinto?).") from None
            e = Fallo(info.get("message") or info.get("error") or f"HTTP {err.code}")
            e.status = err.code
            e.info = info
            raise e from None
        except urllib.error.URLError as err:
            raise Fallo(f"No se puede conectar con {self.base}: {err.reason}") from None


def leer_token() -> str:
    path = Path(os.environ.get("LUMEN_ASSETS_TOKEN_FILE") or Path.home() / ".lumen-signing" / "assets-token")
    if not path.exists():
        raise Fallo(f"Falta el token de Recursos en {path} (el mismo que ASSETS_TOKEN del servidor, permisos 600).")
    if path.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        print(f"Aviso: {path} lo pueden leer otros usuarios; chmod 600 {path}", file=sys.stderr)
    token = path.read_text().strip()
    if len(token) < 24:
        raise Fallo(f"El token de {path} es demasiado corto.")
    return token


# --- La copia local --------------------------------------------------------------------------

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def clave(e: dict) -> str:
    return f"{e['tipo']}/{e['id']}"


def normal(v):
    """0.0 y 0 son lo mismo (el servidor escribe los números como JavaScript)."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, list):
        return [normal(x) for x in v]
    if isinstance(v, dict):
        return {k: normal(x) for k, x in v.items()}
    return v


def huella(e: dict | None) -> str | None:
    """Huella local de una entrada (claves ordenadas): sólo para comparar con lo del último pull."""
    if e is None:
        return None
    return sha256(json.dumps(normal(e), sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())[:20]


class Copia:
    def __init__(self, root: Path):
        self.root = root
        self.fuentes = root / "fuentes"
        self.estado_path = root / ".recursos" / "estado.json"
        if not (self.fuentes / "entradas.json").exists():
            raise Fallo(f"{root} no es una copia de lumen-assets (falta fuentes/entradas.json).")

    def entradas(self) -> list[dict]:
        return json.loads((self.fuentes / "entradas.json").read_text())

    def guardar_entradas(self, entries: list[dict]):
        tmp = self.fuentes / "entradas.json.tmp"
        tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=1))
        tmp.replace(self.fuentes / "entradas.json")

    def ficheros(self) -> dict[str, str]:
        """Los originales (`fuentes/<ruta>` → sha256), sin entradas.json."""
        out = {}
        for p in sorted(self.fuentes.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(self.fuentes).as_posix()
            if rel == "entradas.json" or rel.endswith(".tmp") or not SOURCE_PATH.match(rel):
                continue
            out[f"fuentes/{rel}"] = sha256(p.read_bytes())
        return out

    def estado(self) -> dict | None:
        try:
            return json.loads(self.estado_path.read_text())
        except (OSError, ValueError):
            return None

    def guardar_estado(self, st: dict):
        self.estado_path.parent.mkdir(exist_ok=True)
        tmp = self.estado_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False))
        tmp.replace(self.estado_path)

    def git_sucio(self) -> list[str]:
        try:
            out = subprocess.run(["git", "status", "--porcelain", "--", "fuentes"], cwd=self.root, capture_output=True, text=True, check=True).stdout
        except (OSError, subprocess.CalledProcessError):
            return []
        return [line[3:] for line in out.splitlines() if line.strip()]


def cambios_locales(copia: Copia, st: dict):
    """Lo que tienes tú distinto de lo que viste en el último pull: (entradas, ficheros)."""
    local = {clave(e): e for e in copia.entradas()}
    base = st["entradas"]
    ent = {}
    for k in set(local) | set(base):
        if huella(local.get(k)) != (base.get(k) or {}).get("local"):
            ent[k] = local.get(k)
    files = copia.ficheros()
    fil = {}
    for p in set(files) | set(st["ficheros"]):
        if files.get(p) != st["ficheros"].get(p):
            fil[p] = files.get(p)
    return ent, fil, local, files


def originales(manifest: dict) -> dict[str, str]:
    """Los originales del servidor que se sincronizan (otros ficheros de fuentes/, como una
    LICENSE.md, se quedan donde están)."""
    return {p: h for p, h in manifest["files"].items() if SOURCE_PATH.match(p[len("fuentes/"):])}


def base_de(manifest: dict) -> dict:
    return {
        "entradas": {clave(e): {"servidor": manifest["hashes"][clave(e)], "local": huella(e)} for e in manifest["entries"]},
        "ficheros": originales(manifest),
    }


# --- Órdenes ---------------------------------------------------------------------------------

def bajar(srv: Servidor, copia: Copia, path: str, h: str):
    ext = path.rsplit(".", 1)[-1].lower()
    data = srv.pedir("GET", f"/objeto/{h}.{ext}", raw=True)
    if sha256(data) != h:
        raise Fallo(f"{path}: llegó otra cosa (hash distinto).")
    dest = copia.root / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)


def orden_pull(srv: Servidor, copia: Copia, forzar: bool):
    m = srv.pedir("GET", "/manifiesto")
    m["files"] = originales(m)
    st = copia.estado()
    srv_entries = {clave(e): e for e in m["entries"]}
    if st is None:
        # La primera vez no se sabe qué tocaste tú: con cambios sin commit en fuentes/, se para.
        sucio = copia.git_sucio()
        if sucio and not forzar:
            raise Fallo("Es el primer pull y tienes cambios sin commit en fuentes/ ("
                        + ", ".join(sucio[:5]) + ("…" if len(sucio) > 5 else "")
                        + "). Haz commit o guárdalos aparte, o --forzar para quedarte con lo del servidor.")
        st = {"entradas": {}, "ficheros": {}}
        ent_local, fil_local = {}, {}
        local = {clave(e): e for e in copia.entradas()}
        files = copia.ficheros()
    else:
        ent_local, fil_local, local, files = cambios_locales(copia, st)
    nueva_base = base_de(m)
    conflictos = []
    # Entradas: lo del servidor, salvo lo que tú has cambiado (y lo que chocó, que se queda tuyo).
    final = []
    for k, e in srv_entries.items():
        srv_cambio = (st["entradas"].get(k) or {}).get("servidor") != m["hashes"][k]
        if k in ent_local:
            if srv_cambio and huella(ent_local[k]) != huella(e):
                if forzar:
                    final.append(e)
                    continue
                conflictos.append(k)
                nueva_base["entradas"][k] = st["entradas"].get(k) or {"servidor": None, "local": None}
            if ent_local[k] is not None:
                final.append(ent_local[k])
            continue
        final.append(e)
    for k, e in local.items():
        if k not in srv_entries and k in ent_local and e is not None:
            if k in st["entradas"] and not forzar:
                # La borraron en el servidor y tú la cambiaste.
                conflictos.append(k)
                nueva_base["entradas"][k] = st["entradas"][k]
                final.append(e)
            elif k not in st["entradas"]:
                final.append(e)  # nueva tuya, sin subir
    # Ficheros.
    bajados = 0
    borrados = 0
    for p, h in m["files"].items():
        if p in fil_local:
            if st["ficheros"].get(p) != h and fil_local[p] != h:
                if forzar:
                    bajar(srv, copia, p, h)
                    bajados += 1
                else:
                    conflictos.append(p)
                    if p in st["ficheros"]:
                        nueva_base["ficheros"][p] = st["ficheros"][p]
                    else:
                        nueva_base["ficheros"].pop(p, None)
            continue
        if files.get(p) != h:
            bajar(srv, copia, p, h)
            bajados += 1
    for p in files:
        if p not in m["files"] and p not in fil_local:
            (copia.root / p).unlink()
            borrados += 1
    copia.guardar_entradas(final)
    nueva_base["servidor"] = srv.base
    nueva_base["publicada"] = m["published"]
    nueva_base["en"] = int(time.time())
    copia.guardar_estado(nueva_base)
    print(f"Bajado del servidor (publicada v{m['published']}{', con borrador' if m['draft'] else ''}): "
          f"{len(final)} entradas, {bajados} originales nuevos o cambiados, {borrados} quitados.")
    pendientes = len([k for k in ent_local if k not in conflictos]) + len([p for p in fil_local if p not in conflictos])
    if pendientes:
        print(f"Siguen tus cambios sin subir: {pendientes} (push para subirlos).")
    if conflictos:
        print("Cambiado en los dos sitios (se queda tu versión; push no la sube sin --forzar):", file=sys.stderr)
        for c in conflictos:
            print(f"  {c}", file=sys.stderr)
        sys.exit(2)


def orden_push(srv: Servidor, copia: Copia, forzar: bool, esperar: bool):
    st = copia.estado()
    if st is None:
        raise Fallo("Haz pull primero (no hay .recursos/estado.json).")
    ent, fil, _, files = cambios_locales(copia, st)
    if not ent and not fil:
        print("Nada que subir.")
        return
    for k, e in ent.items():
        if e is not None and clave(e) != k:
            raise Fallo(f"{k}: la entrada cambió de tipo o id; eso es otra entrada.")
    # Primero los originales que el servidor no tiene.
    hashes = sorted({h for h in fil.values() if h})
    faltan = set(srv.pedir("POST", "/objetos/faltan", {"hashes": hashes})["missing"]) if hashes else set()
    for p, h in fil.items():
        if h in faltan:
            data = (copia.root / p).read_bytes()
            ext = p.rsplit(".", 1)[-1].lower()
            r = srv.pedir("PUT", "/objeto", data, TYPES.get(ext))
            if r["hash"] != h:
                raise Fallo(f"{p}: el servidor guardó otra cosa.")
            faltan.discard(h)
    body = {
        "entries": {k: {"base": (st["entradas"].get(k) or {}).get("servidor"), "entry": e} for k, e in ent.items()},
        "files": {p: {"base": st["ficheros"].get(p), "hash": h} for p, h in fil.items()},
        "forzar": forzar,
    }
    try:
        r = srv.pedir("POST", "/sincronizar", body)
    except Fallo as err:
        if getattr(err, "status", 0) == 409 and "conflicts" in getattr(err, "info", {}):
            c = err.info["conflicts"]
            print("Esto ha cambiado en el servidor desde tu último pull (haz pull, o push --forzar para pisarlo):", file=sys.stderr)
            for x in c.get("entries", []) + c.get("files", []):
                print(f"  {x}", file=sys.stderr)
            sys.exit(2)
        raise
    m = r["manifest"]
    # Lo subido pasa a ser lo visto (lo demás del servidor, no: eso lo trae pull).
    local = {clave(e): e for e in copia.entradas()}
    for k in ent:
        if k in m["hashes"]:
            st["entradas"][k] = {"servidor": m["hashes"][k], "local": huella(local.get(k))}
        else:
            st["entradas"].pop(k, None)
    for p, h in fil.items():
        if h:
            st["ficheros"][p] = h
        else:
            st["ficheros"].pop(p, None)
    copia.guardar_estado(st)
    print(f"Subido al borrador: {len(ent)} entradas y {len([h for h in fil.values() if h])} originales"
          f"{f' ({len([h for h in fil.values() if not h])} borrados)' if any(h is None for h in fil.values()) else ''}.")
    if r["rebuild"]:
        print("Se regeneran en el servidor: " + ", ".join(r["rebuild"]))
        if esperar:
            esperar_cola(srv, r["rebuild"])


def esperar_cola(srv: Servidor, keys: list[str]):
    pendientes = list(keys)
    fallos = []
    t0 = time.time()
    while pendientes:
        time.sleep(1.5)
        for k in list(pendientes):
            d = srv.pedir("GET", f"/entradas/{k}")
            b = d.get("build") or {}
            if b.get("state") in ("ok", "error"):
                pendientes.remove(k)
                if b["state"] == "error":
                    fallos.append((k, (b.get("error") or "").strip().splitlines()[-1:]))
        if time.time() - t0 > 1800:
            raise Fallo("La cola lleva más de media hora: míralo en el portal.")
    if fallos:
        print("No se han podido generar:", file=sys.stderr)
        for k, err in fallos:
            print(f"  {k}: {' '.join(err)}", file=sys.stderr)
        sys.exit(3)
    print("Regenerado todo.")


def orden_publicar(srv: Servidor, copia: Copia, nota: str, forzar: bool):
    st = copia.estado()
    if st is not None:
        ent, fil, _, _ = cambios_locales(copia, st)
        if (ent or fil) and not forzar:
            raise Fallo(f"Tienes cambios sin subir ({len(ent)} entradas, {len(fil)} originales): push antes, o --forzar para publicar sin ellos.")
    r = srv.pedir("POST", "/publicar", {"nota": nota, "esperar": True})
    print(f"Publicada la v{r['version']} ({len(r['changes'])} {'cambio' if len(r['changes']) == 1 else 'cambios'}).")
    if st is not None:
        st["publicada"] = r["version"]
        copia.guardar_estado(st)


def orden_estado(srv: Servidor, copia: Copia):
    s = srv.pedir("GET", "")
    if not s.get("ready"):
        print("El servidor aún está importando el catálogo.")
        return
    print(f"Servidor: {srv.base} · publicada v{s['published']} · {s['total']} entradas")
    d = s.get("draft")
    if d:
        print(f"Borrador: {len(d['changes'])} cambios")
        for c in d["changes"]:
            print(f"  {c['kind']:<9} {c['key']}  ({c.get('by') or '¿?'})")
        for b in d.get("blockers") or []:
            if b != "No hay cambios en el borrador.":
                print(f"  ! {b}")
    else:
        print("Borrador: sin cambios")
    q = s.get("queue") or {}
    if q.get("current") or q.get("queue"):
        print(f"Generando: {q.get('current') or '—'}; en cola: {len(q.get('queue') or [])}")
    st = copia.estado()
    if st is None:
        print("Copia local: sin pull todavía.")
        return
    ent, fil, _, _ = cambios_locales(copia, st)
    m = srv.pedir("GET", "/manifiesto")
    m["files"] = originales(m)
    srv_ent = [k for k in set(m["hashes"]) | set(st["entradas"]) if m["hashes"].get(k) != (st["entradas"].get(k) or {}).get("servidor")]
    srv_fil = [p for p in set(m["files"]) | set(st["ficheros"]) if m["files"].get(p) != st["ficheros"].get(p)]
    print(f"Tuyo sin subir: {len(ent)} entradas, {len(fil)} originales")
    for k in sorted(ent):
        print(f"  {'borrada' if ent[k] is None else 'cambiada'} {k}")
    for p in sorted(fil):
        print(f"  {'quitado' if fil[p] is None else 'cambiado'} {p}")
    print(f"Del servidor sin bajar: {len(srv_ent)} entradas, {len(srv_fil)} originales")
    for k in sorted(srv_ent)[:30]:
        print(f"  {k}{'  (también tuya: conflicto)' if k in ent else ''}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Sincroniza la copia de lumen-assets con Recursos del servidor de Lumen.")
    ap.add_argument("--carpeta", type=Path, default=Path(__file__).resolve().parent.parent, help="la copia de lumen-assets")
    ap.add_argument("--servidor", default=os.environ.get("LUMEN_SERVER", SERVER))
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("estado")
    p = sub.add_parser("pull")
    p.add_argument("--forzar", action="store_true", help="lo del servidor gana también en los conflictos")
    p = sub.add_parser("push")
    p.add_argument("--forzar", action="store_true", help="lo tuyo gana también en los conflictos")
    p.add_argument("--esperar", action="store_true", help="espera a que el servidor regenere lo subido")
    p = sub.add_parser("publicar")
    p.add_argument("nota", nargs="?", default="")
    p.add_argument("--forzar", action="store_true", help="publicar aunque tengas cambios sin subir")
    a = ap.parse_args(argv)
    try:
        copia = Copia(a.carpeta.resolve())
        srv = Servidor(a.servidor, leer_token())
        if a.orden == "estado":
            orden_estado(srv, copia)
        elif a.orden == "pull":
            orden_pull(srv, copia, a.forzar)
        elif a.orden == "push":
            orden_push(srv, copia, a.forzar, a.esperar)
        elif a.orden == "publicar":
            orden_publicar(srv, copia, a.nota, a.forzar)
    except Fallo as err:
        print(f"Error: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
