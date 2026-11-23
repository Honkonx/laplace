"""backend/scripts/prueba_larga.py — el mismo recorrido de comprobaciones en cualquier sistema (plan E, prueba larga en WSL y Windows).

  python backend/scripts/prueba_larga.py                          corre los pasos automáticos y escribe .qa/prueba_larga_<sistema>.json
  python backend/scripts/prueba_larga.py --url http://127.0.0.1:9001 --url-agente http://127.0.0.1:9100
  python backend/scripts/prueba_larga.py --anotar suite --resultado ok --detalle "4607 pasan" --medida '{"pasan": 4607}'
                                                                  agrega al mismo JSON un paso que se hace a mano (instalación, suite, navegador, Telegram…)

Cada paso queda con nombre, resultado (`ok`, `aviso`, `falla` u `omitido`), medida, detalle y duración, para que el informe de dos plataformas se compare paso a paso. Solo lee: no escribe en la base,
no gasta cuota de ninguna fuente y no imprime secretos. Sale con 1 si algún paso falla.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import platform
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

RESULTADOS = ("ok", "aviso", "falla", "omitido")
# Pasos que corre el script solo. Quitar uno rompe la prueba `test_prueba_larga.py` a propósito.
PASOS = ("doctor", "salud_backend", "salud_agente", "esquema_migraciones", "integridad_base", "claves_foraneas", "conteos", "modelo_artefactos", "cola_verificacion",
         "pronosticos_duplicados", "instantes_utc", "cuota_gastada")
# Pasos que se hacen a mano y se anotan con --anotar (el mismo nombre en las dos plataformas).
PASOS_MANUALES = ("instalacion", "suite", "arranque", "corte_y_recuperacion", "producto_navegador", "telegram", "pronosticos_reales", "respaldo_y_restauracion", "modelo_y_agente",
                  "maquina_del_tiempo")
PATRON_INSTANTE = re.compile(r"^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}")


def sistema_actual() -> str:
    if platform.system() == "Linux":
        try:
            return "wsl" if "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower() else "linux"
        except OSError:
            return "linux"
    return {"Windows": "windows", "Darwin": "macos"}.get(platform.system(), platform.system().lower())


def _tabla_existe(db: Session, nombre: str) -> bool:
    return bool(db.execute(text("SELECT 1 FROM sqlite_master WHERE type='table' AND name=:n"), {"n": nombre}).first())


def _es_sqlite(db: Session) -> bool:
    return db.get_bind().dialect.name == "sqlite"


# ---------------------------------------------------------------- pasos: cada uno devuelve (resultado, medida, detalle)
def paso_doctor(ctx: dict) -> tuple[str, object, str]:
    r = subprocess.run([sys.executable, str(RAIZ / "backend" / "scripts" / "doctor.py"), "--json"], capture_output=True, text=True, encoding="utf-8", timeout=180, cwd=RAIZ)
    revisiones = json.loads(r.stdout or "[]")
    cuenta = {e: sum(1 for x in revisiones if x["estado"] == e) for e in ("ok", "aviso", "fallo")}
    fallos = [x["revision"] for x in revisiones if x["estado"] == "fallo"]
    avisos = [x["revision"] for x in revisiones if x["estado"] == "aviso"]
    if cuenta["fallo"]:
        return "falla", {**cuenta, "fallos": fallos}, "doctor reporta fallos: " + ", ".join(fallos)
    return ("aviso" if cuenta["aviso"] else "ok"), {**cuenta, "avisos": avisos}, f"{cuenta['ok']} ok, {cuenta['aviso']} avisos, 0 fallos"


def _salud(url: str | None, ruta: str) -> tuple[str, object, str]:
    if not url:
        return "omitido", None, "sin URL (no se pidió comprobar el servicio vivo)"
    try:
        with urllib.request.urlopen(url.rstrip("/") + ruta, timeout=20) as r:  # noqa: S310
            cuerpo = json.loads(r.read().decode("utf-8") or "{}")
            return ("ok" if r.status == 200 else "falla"), {"http": r.status, "status": cuerpo.get("status"), "version": cuerpo.get("version")}, f"HTTP {r.status}"
    except Exception as exc:  # noqa: BLE001
        return "falla", {"error": type(exc).__name__}, f"no responde: {type(exc).__name__}"


def paso_salud_backend(ctx: dict) -> tuple[str, object, str]:
    return _salud(ctx.get("url_backend"), "/health")


def paso_salud_agente(ctx: dict) -> tuple[str, object, str]:
    return _salud(ctx.get("url_agente"), "/health")


def paso_esquema_migraciones(ctx: dict) -> tuple[str, object, str]:
    from backend.api.core import esquema

    e = esquema.estado_esquema(str(ctx["db"].get_bind().url.render_as_string(hide_password=False)))
    return ("ok" if e.get("al_dia") else "falla"), {k: e.get(k) for k in ("actual", "cabeza", "al_dia")}, "migraciones al día" if e.get("al_dia") else f"esquema atrasado: {e}"


def paso_integridad_base(ctx: dict) -> tuple[str, object, str]:
    db = ctx["db"]
    if not _es_sqlite(db):
        return "omitido", None, "la base no es SQLite"
    r = db.execute(text("PRAGMA integrity_check")).scalar()
    return ("ok" if r == "ok" else "falla"), {"integrity_check": r}, f"integrity_check = {r}"


def paso_claves_foraneas(ctx: dict) -> tuple[str, object, str]:
    db = ctx["db"]
    if not _es_sqlite(db):
        return "omitido", None, "la base no es SQLite"
    filas = db.execute(text("PRAGMA foreign_key_check")).all()
    return ("ok" if not filas else "aviso"), {"huerfanos": len(filas)}, "sin filas huérfanas" if not filas else f"{len(filas)} filas con clave foránea sin destino"


def paso_conteos(ctx: dict) -> tuple[str, object, str]:
    db = ctx["db"]
    tablas = [r[0] for r in db.execute(text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")).all()]
    cuentas = {t: db.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar_one() for t in tablas}
    return "ok", {"tablas": len(tablas), "filas": sum(cuentas.values()), "por_tabla": cuentas}, f"{len(tablas)} tablas, {sum(cuentas.values())} filas"


def paso_modelo_artefactos(ctx: dict) -> tuple[str, object, str]:
    spec = importlib.util.spec_from_file_location("doctor_laplace", RAIZ / "backend" / "scripts" / "doctor.py")
    doctor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(doctor)
    estado, detalle = doctor.revisar_modelo()
    return {"ok": "ok", "aviso": "aviso"}.get(estado, "falla"), {"estado": estado}, detalle


def paso_cola_verificacion(ctx: dict) -> tuple[str, object, str]:
    from backend.api.services import verificacion

    if not _tabla_existe(ctx["db"], "verificaciones"):
        return "falla", None, "no existe la tabla de la cola de verificación"
    e = verificacion.estado_cola(ctx["db"], ctx.get("ahora"))
    atrasadas = int(e.get("atrasadas", 0) or 0)
    return ("ok" if atrasadas == 0 else "aviso"), e, "sin verificaciones atrasadas" if atrasadas == 0 else f"{atrasadas} verificaciones atrasadas"


def paso_pronosticos_duplicados(ctx: dict) -> tuple[str, object, str]:
    db = ctx["db"]
    if not _tabla_existe(db, "pronosticos_experimentales"):
        return "falla", None, "no existe la tabla de pronósticos"
    n = db.execute(text("SELECT COUNT(*) FROM (SELECT 1 FROM pronosticos_experimentales GROUP BY experimento_codigo, partido_id, variante HAVING COUNT(*) > 1)")).scalar_one()
    return ("ok" if n == 0 else "aviso"), {"grupos_duplicados": n}, "sin pronósticos duplicados" if n == 0 else f"{n} grupos con más de un pronóstico del mismo partido y variante"


def paso_instantes_utc(ctx: dict) -> tuple[str, object, str]:
    db = ctx["db"]
    if not _tabla_existe(db, "pronosticos_experimentales"):
        return "falla", None, "no existe la tabla de pronósticos"
    filas = db.execute(text("SELECT creado_en, hora_kickoff FROM pronosticos_experimentales")).all()
    malos = sum(1 for creado, kick in filas if not PATRON_INSTANTE.match(str(creado or "")) or (kick and not PATRON_INSTANTE.match(str(kick))))
    return ("ok" if malos == 0 else "aviso"), {"filas": len(filas), "con_formato_raro": malos}, "todos los instantes tienen formato de fecha y hora" if malos == 0 else f"{malos} filas con un instante que no parece fecha y hora"


def paso_cuota_gastada(ctx: dict) -> tuple[str, object, str]:
    from backend.api.core.tiempo import utc_ahora
    from backend.api.services import colector_resultados as col

    hoy = (ctx.get("ahora") or utc_ahora()).strftime("%Y-%m-%d")
    c = col.consumo_colector_hoy(ctx["db"], hoy)
    gastadas, tope = int(c.get("peticiones", 0) or 0), col.tope_peticiones_dia()
    return ("ok" if gastadas <= tope else "aviso"), {"fecha": hoy, "peticiones": gastadas, "tope_por_dia": tope, "restante_api": c.get("restante_api")}, f"{gastadas} peticiones hoy de un tope de {tope}"


PASOS_FUNCIONES = {nombre: globals()[f"paso_{nombre}"] for nombre in PASOS}


def correr_paso(nombre: str, funcion, ctx: dict) -> dict:
    t0 = time.perf_counter()
    try:
        resultado, medida, detalle = funcion(ctx)
    except Exception as exc:  # noqa: BLE001 — un paso que se rompe es un resultado, no corta el recorrido
        resultado, medida, detalle = "falla", {"error": type(exc).__name__}, f"el paso se rompió: {type(exc).__name__}: {str(exc)[:160]}"
    return {"nombre": nombre, "resultado": resultado, "medida": medida, "detalle": detalle, "duracion_s": round(time.perf_counter() - t0, 3)}


def ejecutar(db: Session, url_backend: str | None = None, url_agente: str | None = None, sistema: str | None = None, ahora: datetime | None = None) -> dict:
    ctx = {"db": db, "url_backend": url_backend, "url_agente": url_agente, "ahora": ahora}
    pasos = [correr_paso(n, PASOS_FUNCIONES[n], ctx) for n in PASOS]
    return {"sistema": sistema or sistema_actual(), "python": sys.version.split()[0], "fecha": datetime.now().isoformat(timespec="seconds"), "pasos": pasos, "resumen": resumen(pasos)}


def resumen(pasos: list[dict]) -> dict:
    return {r: sum(1 for p in pasos if p["resultado"] == r) for r in RESULTADOS}


def anotar(ruta: Path, nombre: str, resultado: str, detalle: str, medida: object = None) -> dict:
    """Agrega (o reemplaza) un paso manual en el JSON de la plataforma."""
    if nombre not in PASOS_MANUALES:
        raise ValueError(f"paso manual desconocido: {nombre}. Los válidos: {', '.join(PASOS_MANUALES)}")
    if resultado not in RESULTADOS:
        raise ValueError(f"resultado inválido: {resultado}")
    datos = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {"sistema": sistema_actual(), "pasos": []}
    datos["pasos"] = [p for p in datos["pasos"] if p["nombre"] != nombre] + [{"nombre": nombre, "resultado": resultado, "medida": medida, "detalle": detalle, "duracion_s": None}]
    datos["resumen"] = resumen(datos["pasos"])
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, indent=1, ensure_ascii=False), encoding="utf-8")
    return datos


def leer_medida(texto: str | None) -> object:
    """La medida de un paso manual: JSON (`{"pasan": 4607}`) o, para shells que se comen las comillas (PowerShell), `pasan=4607,fallos=0`."""
    if not texto:
        return None
    try:
        return json.loads(texto)
    except json.JSONDecodeError:
        medida: dict[str, object] = {}
        for par in texto.split(","):
            clave, _, valor = par.partition("=")
            valor = valor.strip()
            medida[clave.strip()] = int(valor) if re.fullmatch(r"-?\d+", valor) else float(valor) if re.fullmatch(r"-?\d+\.\d+", valor) else valor
        return medida


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sistema", default=None, help="wsl, windows o linux (por defecto se detecta)")
    ap.add_argument("--url", default=None, help="URL del backend vivo (p. ej. http://127.0.0.1:9001)")
    ap.add_argument("--url-agente", default=None)
    ap.add_argument("--salida", default=None, help="por defecto .qa/prueba_larga_<sistema>.json")
    ap.add_argument("--anotar", default=None, choices=PASOS_MANUALES, help="agrega un paso manual al JSON en vez de correr los automáticos")
    ap.add_argument("--resultado", default="ok", choices=RESULTADOS)
    ap.add_argument("--detalle", default="")
    ap.add_argument("--medida", default=None, help='medida del paso manual: JSON o clave=valor,clave=valor (PowerShell se come las comillas del JSON)')
    args = ap.parse_args()
    sistema = args.sistema or sistema_actual()
    salida = Path(args.salida) if args.salida else RAIZ / ".qa" / f"prueba_larga_{sistema}.json"
    if args.anotar:
        d = anotar(salida, args.anotar, args.resultado, args.detalle, leer_medida(args.medida))
        print(f"paso «{args.anotar}» anotado ({args.resultado}) en {salida.name}: {d['resumen']}")
        return 0
    from backend.api.db.session import SessionLocal

    db = SessionLocal()
    try:
        informe = ejecutar(db, args.url, args.url_agente, sistema)
    finally:
        db.close()
    previos = json.loads(salida.read_text(encoding="utf-8"))["pasos"] if salida.exists() else []
    manuales = [p for p in previos if p["nombre"] in PASOS_MANUALES]
    informe["pasos"] += manuales
    informe["resumen"] = resumen(informe["pasos"])
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(informe, indent=1, ensure_ascii=False), encoding="utf-8")
    for p in informe["pasos"]:
        print(f"{p['resultado']:8} {p['nombre']:26} {p['detalle']}")
    print(f"\n{sistema}: {informe['resumen']}  ->  {salida}")
    return 1 if informe["resumen"]["falla"] else 0


if __name__ == "__main__":
    sys.exit(main())
