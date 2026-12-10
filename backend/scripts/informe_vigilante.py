"""Informe de una operación continua (días o un mes) a partir de lo que anota el vigilante de Termux (`termux/vigilar.sh`).

Uso (desde la raíz del repositorio, en el aparato donde corrió o con los archivos copiados):
    python backend/scripts/informe_vigilante.py
    python backend/scripts/informe_vigilante.py --csv RUTA/vigilante.csv --eventos RUTA/vigilante.log --salida informe.md

Lee `backend/logs/vigilante.csv` (una línea por vuelta: hora UTC, código y milisegundos del backend y del agente, memoria, disco libre, batería, reinicios) y, si existe,
`backend/logs/vigilante.log` (reinicios, límites, rotaciones). Solo biblioteca estándar; no toca la base ni la red.

Mide, contra criterios escritos: disponibilidad del backend y del agente, cobertura del propio vigilante (huecos = aparato apagado o sin energía), latencia, deriva de la
memoria, temperatura y carga de la batería, espacio libre y reinicios. La disponibilidad se calcula sobre el tiempo esperado, de modo que un hueco cuenta como caída."""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

# Criterios (docs/mejoras/infra/05_PLAN_OPERACION_MOVIL_24_7, meta MV-8 y MV-9)
DISPONIBILIDAD_MIN = 99.0
DERIVA_MEMORIA_MAX_PCT = 20.0
TEMP_AVISO_C = 40.0
TEMP_PARADA_C = 45.0
DISCO_MIN_MB = 500


def _ts(texto: str) -> datetime | None:
    try:
        return datetime.strptime(texto.strip(), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (ValueError, AttributeError):
        return None


def _num(texto: str | None) -> float | None:
    try:
        return float(texto) if texto not in (None, "") else None
    except ValueError:
        return None


def leer_csv(ruta: Path) -> list[dict]:
    filas: list[dict] = []
    with ruta.open(encoding="utf-8", newline="") as f:
        for fila in csv.DictReader(f):
            t = _ts(fila.get("ts_utc", ""))
            if t is not None:
                filas.append({**fila, "_t": t})
    filas.sort(key=lambda x: x["_t"])
    return filas


def _percentil(valores: list[float], p: float) -> float | None:
    if not valores:
        return None
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round((len(ordenados) - 1) * p)))]


def _fmt(v: float | None, sufijo: str = "", dec: int = 0) -> str:
    return "—" if v is None else f"{v:.{dec}f}{sufijo}"


def analizar(filas: list[dict], eventos: list[str]) -> dict:
    n = len(filas)
    r: dict = {"muestras": n}
    if n < 2:
        return r
    t0, t1 = filas[0]["_t"], filas[-1]["_t"]
    deltas = [(b["_t"] - a["_t"]).total_seconds() for a, b in zip(filas, filas[1:])]
    intervalo = statistics.median(deltas) or 60.0
    huecos = [d for d in deltas if d > 3 * intervalo]
    esperadas = max(1, int(round((t1 - t0).total_seconds() / intervalo)) + 1)
    r.update(inicio=t0, fin=t1, dias=(t1 - t0).total_seconds() / 86400, intervalo_s=intervalo, huecos=len(huecos), hueco_max_min=(max(huecos) / 60) if huecos else 0.0,
             cobertura_pct=min(100.0, 100.0 * n / esperadas))
    for nombre, col, colms in (("backend", "backend_http", "backend_ms"), ("agente", "agente_http", "agente_ms")):
        con_dato = [f for f in filas if f.get(col, "") != ""]
        if not con_dato:
            continue
        ok = [f for f in con_dato if f[col] == "200"]
        lat = [_num(f[colms]) for f in ok if _num(f[colms]) is not None]
        r[nombre] = {"vueltas": len(con_dato), "ok": len(ok), "disponibilidad_muestras_pct": 100.0 * len(ok) / len(con_dato),
                     "disponibilidad_tiempo_pct": min(100.0, 100.0 * len(ok) / esperadas), "p50_ms": _percentil(lat, 0.5), "p95_ms": _percentil(lat, 0.95), "max_ms": max(lat) if lat else None}
    rss = [_num(f.get("rss_backend_mb")) for f in filas if _num(f.get("rss_backend_mb")) is not None]
    if len(rss) >= 20:
        k = max(1, len(rss) // 10)
        ini, fin = statistics.median(rss[:k]), statistics.median(rss[-k:])
        r["memoria"] = {"min": min(rss), "max": max(rss), "inicio": ini, "fin": fin, "deriva_pct": 100.0 * (fin - ini) / ini if ini else None}
    disco = [_num(f.get("disco_libre_mb")) for f in filas if _num(f.get("disco_libre_mb")) is not None]
    if disco:
        r["disco_min_mb"] = min(disco)
    pct = [_num(f.get("bateria_pct")) for f in filas if _num(f.get("bateria_pct")) is not None]
    tmp = [_num(f.get("bateria_c")) for f in filas if _num(f.get("bateria_c")) is not None]
    if pct:
        r["bateria"] = {"min": min(pct), "max": max(pct), "prom": statistics.mean(pct)}
    if tmp:
        r["temperatura"] = {"max": max(tmp), "prom": statistics.mean(tmp), "min_sobre_aviso": sum(1 for v in tmp if v >= TEMP_AVISO_C) * intervalo / 60,
                            "min_sobre_parada": sum(1 for v in tmp if v >= TEMP_PARADA_C) * intervalo / 60}
    rein = [_num(f.get("reinicios_total")) for f in filas if _num(f.get("reinicios_total")) is not None]
    r["reinicios"] = int((max(rein) - min(rein))) if rein else 0
    r["eventos"] = Counter(linea.split()[1].split("=")[0] for linea in eventos if len(linea.split()) >= 2)
    return r


def veredicto(r: dict) -> list[tuple[str, str, str]]:
    """Filas (criterio, resultado, estado) con estado OK, AVISO o FALLO."""
    filas: list[tuple[str, str, str]] = []
    b = r.get("backend")
    if b:
        d = b["disponibilidad_tiempo_pct"]
        filas.append((f"Disponibilidad del backend ≥ {DISPONIBILIDAD_MIN:.0f} % (huecos cuentan como caída)", f"{d:.2f} %", "OK" if d >= DISPONIBILIDAD_MIN else "FALLO"))
    filas.append(("Cobertura del vigilante (aparato encendido y con energía)", _fmt(r.get("cobertura_pct"), " %", 2), "OK" if r.get("cobertura_pct", 0) >= DISPONIBILIDAD_MIN else "AVISO"))
    filas.append(("Reinicios del sistema por el vigilante", str(r.get("reinicios", 0)), "OK" if r.get("reinicios", 0) == 0 else "AVISO"))
    m = r.get("memoria")
    if m and m.get("deriva_pct") is not None:
        filas.append((f"Deriva de la memoria entre el inicio y el final ≤ {DERIVA_MEMORIA_MAX_PCT:.0f} %", f"{m['deriva_pct']:+.1f} % ({m['inicio']:.0f} → {m['fin']:.0f} MB)", "OK" if abs(m["deriva_pct"]) <= DERIVA_MEMORIA_MAX_PCT else "AVISO"))
    t = r.get("temperatura")
    if t:
        estado = "FALLO" if t["max"] >= TEMP_PARADA_C else "AVISO" if t["max"] >= TEMP_AVISO_C else "OK"
        filas.append((f"Temperatura de la batería (aviso {TEMP_AVISO_C:.0f} °C, parada {TEMP_PARADA_C:.0f} °C)", f"máx. {t['max']:.1f} °C, {t['min_sobre_aviso']:.0f} min sobre el aviso", estado))
    if "disco_min_mb" in r:
        filas.append((f"Espacio libre mínimo ≥ {DISCO_MIN_MB} MB", f"{r['disco_min_mb']:.0f} MB", "OK" if r["disco_min_mb"] >= DISCO_MIN_MB else "FALLO"))
    return filas


def a_markdown(r: dict) -> str:
    if r.get("muestras", 0) < 2:
        return "# Informe del vigilante\n\nNo hay suficientes vueltas anotadas (se necesitan al menos 2).\n"
    L = ["# Informe de operación continua", "",
         f"- Periodo: {r['inicio']:%Y-%m-%d %H:%M} a {r['fin']:%Y-%m-%d %H:%M} UTC ({r['dias']:.1f} días), {r['muestras']} vueltas cada ~{r['intervalo_s']:.0f} s.",
         f"- Huecos del vigilante (más de 3 intervalos sin vuelta): {r['huecos']}, el mayor de {r['hueco_max_min']:.0f} min.", "",
         "## Veredicto frente a los criterios", "", "| Criterio | Resultado | Estado |", "|---|---|---|"]
    L += [f"| {c} | {res} | {est} |" for c, res, est in veredicto(r)]
    for nombre in ("backend", "agente"):
        s = r.get(nombre)
        if s:
            L += ["", f"## {nombre.capitalize()}", "",
                  f"- Vueltas con respuesta 200: {s['ok']} de {s['vueltas']} ({s['disponibilidad_muestras_pct']:.2f} % de las vueltas; {s['disponibilidad_tiempo_pct']:.2f} % del tiempo esperado).",
                  f"- Latencia de /health: p50 {_fmt(s['p50_ms'], ' ms')}, p95 {_fmt(s['p95_ms'], ' ms')}, máx. {_fmt(s['max_ms'], ' ms')}."]
    b = r.get("bateria")
    if b:
        L += ["", "## Batería", "", f"- Carga: mínima {b['min']:.0f} %, máxima {b['max']:.0f} %, promedio {b['prom']:.0f} %."]
    ev = r.get("eventos")
    if ev:
        L += ["", "## Eventos del vigilante", "", ", ".join(f"{k}: {v}" for k, v in sorted(ev.items()))]
    L += ["", "## Lo que este informe no mide", "",
          "- Que los pronósticos sean buenos (eso lo miden el informe semanal y la verificación de resultados).", "- Intervenciones manuales que no pasaron por el vigilante.",
          "- Cortes de internet cuando el aparato siguió encendido: se ven como caídas del backend solo si dejó de responder `/health` (que es local); para eso sirve el latido externo (`OPS_LATIDO_EXTERNO_URL`)."]
    return "\n".join(L) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default=str(RAIZ / "backend" / "logs" / "vigilante.csv"))
    ap.add_argument("--eventos", default=str(RAIZ / "backend" / "logs" / "vigilante.log"))
    ap.add_argument("--salida", help="archivo .md de salida (por omisión, la pantalla)")
    args = ap.parse_args()
    ruta = Path(args.csv)
    if not ruta.is_file():
        print(f"No existe {ruta}: el vigilante (termux/vigilar.sh iniciar) no ha anotado nada todavía.", file=sys.stderr)
        return 1
    ev_ruta = Path(args.eventos)
    eventos = ev_ruta.read_text(encoding="utf-8", errors="replace").splitlines() if ev_ruta.is_file() else []
    texto = a_markdown(analizar(leer_csv(ruta), eventos))
    if args.salida:
        Path(args.salida).write_text(texto, encoding="utf-8")
        print(f"escrito: {args.salida}")
    else:
        print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
