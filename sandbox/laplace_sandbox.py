"""laplace_sandbox.py — entorno simulado de Laplace: repetir el pasado y entrenar con datos propios o inventados, sin tocar nada del sistema.

  inventar   liga con verdad conocida (escenarios) en el formato canónico, con su oráculo aparte
  importar   CSV o JSON propio (canónico, football-data.co.uk u openfootball) validado, con informe de calidad
  ventana    repite un rango de fechas: entrena solo con lo anterior, pronostica y verifica con el marcador oculto
  calibrar   igual que `ventana`, más la tabla umbral de confianza × acierto × cobertura (¿las etiquetas BAJA, MEDIA y ALTA separan de verdad?)
  temporada  igual, sobre la última temporada completa de los datos (ciega: el modelo no ve sus resultados)
  entrenar   entrena con los datos hasta un corte, guarda el modelo en salidas/modelos/ y lo evalúa después del corte
  informe    vuelve a escribir el .md de un resultado
  comparar   diferencias entre dos resultados (dos corridas o dos plataformas)
  ia         banco de pruebas de la IA con la verdad oculta: qué entra, qué sale y cómo razona con pocos o muchos datos (`banco_ia.py`)

Todo corre sobre una base temporal con las migraciones reales y sin red; los resultados van a `sandbox/salidas/`. Nunca toca la base de datos, el `.env`, los artefactos ni el modelo vigente.
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import json
import socket
import sys
import tempfile
from dataclasses import replace
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend.api.ml import datos, sintetico  # noqa: E402
from backend.api.ml.laplace import VERSION_GENERADOR, repeticion as rep, simulacion  # noqa: E402
from backend.api.ml.laplace.simulacion import ErrorImportacion  # noqa: E402

VERSION_SANDBOX = "0.3.0"
SALIDAS = Path(__file__).resolve().parent / "salidas"
MAX_BYTES = 50 * 1024 * 1024
ESCENARIOS = ("balanceada", "dominante", "empates", "mucho_ruido", "cambio_de_forma", "ascendido")
COLUMNAS_CSV = (*simulacion.COLUMNAS, *simulacion.COLUMNAS_OPCIONALES, "procedencia")


# ───────────────────────────────────────────── aislamiento
@contextlib.contextmanager
def sin_red():
    """Mientras dura, conectarse a otra máquina falla: el sandbox no descarga nada ni habla con ningún servicio.

    El bucle local sí se permite: `asyncio` abre un socket interno de este equipo (en Windows) y el arnés lo usa."""
    local = {"127.0.0.1", "::1", "localhost"}

    def _es_local(direccion) -> bool:
        return isinstance(direccion, tuple) and str(direccion[0]) in local

    connect_original, crear_original = socket.socket.connect, socket.create_connection

    def _connect(self, direccion, *a, **k):
        if not _es_local(direccion):
            raise OSError(f"el sandbox no abre conexiones de red (intento: {direccion})")
        return connect_original(self, direccion, *a, **k)

    def _crear(direccion, *a, **k):
        if not _es_local(direccion):
            raise OSError(f"el sandbox no abre conexiones de red (intento: {direccion})")
        return crear_original(direccion, *a, **k)

    socket.socket.connect = _connect  # type: ignore[method-assign]
    socket.create_connection = _crear  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect, socket.create_connection = connect_original, crear_original  # type: ignore[method-assign]


def _ruta_segura(texto: str, *, debe_existir: bool = False) -> Path:
    if ".." in Path(texto).parts:
        raise ErrorImportacion(f"ruta no permitida (contiene ..): {texto}")
    ruta = Path(texto).expanduser()
    if debe_existir and not ruta.is_file():
        raise ErrorImportacion(f"no existe el archivo: {texto}")
    return ruta


def _sub(salidas: Path, nombre: str) -> Path:
    destino = salidas / nombre
    destino.mkdir(parents=True, exist_ok=True)
    return destino


def _base_temporal(salidas: Path):
    tmp = _sub(salidas, "tmp")
    return rep.crear_base_temporal(Path(tempfile.mkdtemp(prefix="sb_", dir=tmp)) / "repeticion.db")


# ───────────────────────────────────────────── datos canónicos (escribir y leer)
def escribir_csv(partidos: list[dict], ruta: Path, procedencia: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLUMNAS_CSV)
        for p in partidos:
            cuotas = p.get("cuotas") or p.get("ap_prom") or ("", "", "")
            if cuotas[0] != "":
                cuotas = tuple(max(float(c), 1.01) for c in cuotas)   # una cuota inventada puede redondearse a 1,00 con un favorito extremo; el importador exige > 1
            w.writerow([p["fecha"], p["liga"], p["local"], p["visitante"], p["gl"], p["gv"], *cuotas, procedencia])
    ruta.with_suffix(".meta.json").write_text(json.dumps({"procedencia": procedencia, "huella": simulacion.huella(partidos), "partidos": len(partidos)}), encoding="utf-8")


def cargar(ruta: Path) -> tuple[list[dict], str]:
    """Lee un CSV canónico del sandbox. La procedencia es obligatoria: sale del `.meta.json` que escribió `inventar` o `importar`."""
    meta = ruta.with_suffix(".meta.json")
    if not meta.is_file():
        raise ErrorImportacion(f"{ruta.name}: sin procedencia (falta {meta.name}); pásalo antes por `importar`")
    procedencia = json.loads(meta.read_text(encoding="utf-8"))["procedencia"]
    partidos = simulacion.importar(ruta, procedencia)
    for p in partidos:
        if p.get("cuotas"):
            p["ap_prom"] = p["cuotas"]
    return partidos, procedencia


# ───────────────────────────────────────────── inventar
def _liga_escenario(escenario: str, semilla: int, equipos: int) -> tuple[sintetico.LigaSintetica, sintetico.LigaSintetica]:
    """Devuelve (liga de las primeras temporadas, liga de la última): difieren solo en `ascendido`."""
    base = dict(codigo=f"SBX{semilla}", nombre=f"Sandbox {escenario} {semilla}")
    if escenario == "balanceada":
        liga = sintetico.generar_liga(semilla, equipos, sd_fuerza=0.12, **base)
    elif escenario == "mucho_ruido":
        liga = sintetico.generar_liga(semilla, equipos, sd_fuerza=0.04, **base)
    elif escenario == "empates":
        liga = sintetico.generar_liga(semilla, equipos, mu=-0.20, **base)
    elif escenario == "cambio_de_forma":
        liga = sintetico.generar_liga(semilla, equipos, deriva=0.30, **base)
    else:
        liga = sintetico.generar_liga(semilla, equipos, **base)
        if escenario == "dominante":
            lider = liga.equipos[0]
            liga = replace(liga, ataque={**liga.ataque, lider: liga.ataque[lider] + 0.6}, defensa={**liga.defensa, lider: liga.defensa[lider] + 0.6})
    if escenario == "ascendido":
        nuevo = liga.equipos[-1]
        liga = replace(liga, ataque={**liga.ataque, nuevo: -0.45}, defensa={**liga.defensa, nuevo: -0.45})
        return replace(liga, equipos=liga.equipos[:-1]), liga
    return liga, liga


def inventar_partidos(escenario: str, semilla: int, equipos: int = 16, temporadas: int = 3) -> tuple[list[dict], dict]:
    if escenario not in ESCENARIOS:
        raise ErrorImportacion(f"escenario desconocido: {escenario} (usa {', '.join(ESCENARIOS)})")
    if equipos < 4 or temporadas < 2:
        raise ErrorImportacion("se necesitan al menos 4 equipos y 2 temporadas (una para entrenar y otra para probar)")
    antes, ultima = _liga_escenario(escenario, semilla, equipos)
    inicio, partidos = date(2020, 8, 1), []
    for t in range(temporadas):
        liga = ultima if t == temporadas - 1 else antes
        partidos += sintetico.simular_temporada(liga, inicio, semilla * 1000 + t, f"S{t + 1}")
        inicio = date(inicio.year + 1, inicio.month, inicio.day)
    oraculo = {f"{p['dia']}|{p['local']}|{p['visitante']}": list(p["verdad"]) for p in partidos}
    return partidos, oraculo


def cmd_inventar(a, salidas: Path) -> dict:
    partidos, oraculo = inventar_partidos(a.escenario, a.semilla, a.equipos, a.temporadas)
    destino = _sub(salidas, "datos") / f"{a.escenario}_s{a.semilla}.csv"
    escribir_csv(partidos, destino, "sintetico")
    destino.with_suffix(".oraculo.json").write_text(json.dumps(oraculo), encoding="utf-8")   # la verdad queda aparte: el modelo no la ve
    h = simulacion.huella(partidos)
    print(f"inventada: {a.escenario} semilla {a.semilla}, {a.equipos} equipos, {a.temporadas} temporadas, {len(partidos)} partidos, procedencia sintetico, huella {h[:16]}")
    print(f"datos: {destino}  (el oráculo está en {destino.with_suffix('.oraculo.json').name})")
    return {"comando": "inventar", "archivo": destino.name, "huella": h, "partidos": len(partidos), "escenario": a.escenario, "semilla": a.semilla}


# ───────────────────────────────────────────── importar
def _numero_o_vacio(v):
    return "" if v in (None, "") else v


def _fecha_iso(texto: str) -> str:
    t = str(texto).strip()
    for sep in ("/", "-", "."):
        partes = t.split(sep)
        if len(partes) == 3:
            if len(partes[0]) == 4:
                return f"{int(partes[0]):04d}-{int(partes[1]):02d}-{int(partes[2]):02d}"
            dia, mes, anio = int(partes[0]), int(partes[1]), int(partes[2])
            return f"{(anio + (2000 if anio < 70 else 1900) if anio < 100 else anio):04d}-{mes:02d}-{dia:02d}"
    raise ValueError(f"fecha no reconocida: {texto}")


def _filas_crudas(ruta: Path) -> list[dict]:
    if ruta.stat().st_size > MAX_BYTES:
        raise ErrorImportacion(f"archivo demasiado grande (> {MAX_BYTES // (1024 * 1024)} MB)")
    if ruta.suffix.lower() == ".json":
        datos_json = json.loads(ruta.read_text(encoding="utf-8-sig"))
        if isinstance(datos_json, dict) and "matches" in datos_json:        # openfootball
            liga = str(datos_json.get("name", "OPENFOOTBALL")).strip() or "OPENFOOTBALL"
            filas = []
            for m in datos_json["matches"]:
                ft = (m.get("score") or {}).get("ft")
                if not ft or len(ft) != 2:
                    continue            # partido sin marcador final: no es un resultado
                filas.append({"fecha": m.get("date"), "liga": liga, "local": m.get("team1"), "visitante": m.get("team2"), "gl": ft[0], "gv": ft[1]})
            return filas
        return datos_json["partidos"] if isinstance(datos_json, dict) else datos_json
    if ruta.suffix.lower() != ".csv":
        raise ErrorImportacion("formato no soportado (usa .csv o .json)")
    texto = ruta.read_text(encoding="utf-8-sig")        # quita el BOM
    try:
        delim = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delim = ","
    filas = list(csv.DictReader(texto.splitlines(), delimiter=delim))
    if filas and {"HomeTeam", "AwayTeam", "FTHG", "FTAG"} <= set(filas[0]):          # football-data.co.uk
        salida = []
        for f in filas:
            if f.get("FTHG") in (None, "") or f.get("FTAG") in (None, ""):
                continue
            fila = {"fecha": _fecha_iso(f["Date"]), "liga": f.get("Div") or "FD", "local": f["HomeTeam"], "visitante": f["AwayTeam"], "gl": f["FTHG"], "gv": f["FTAG"]}
            for pref in ("PSC", "B365", "Avg", "PS"):
                if all(f.get(f"{pref}{x}") not in (None, "") for x in "HDA"):
                    fila.update(cuota_local=f[f"{pref}H"], cuota_empate=f[f"{pref}D"], cuota_visitante=f[f"{pref}A"])
                    break
            salida.append(fila)
        return salida
    return filas


def informe_de_calidad(partidos: list[dict]) -> dict:
    n = len(partidos)
    dias = sorted({p["dia"] for p in partidos})
    huecos = [(date.fromordinal(a).isoformat(), date.fromordinal(b).isoformat(), b - a) for a, b in zip(dias, dias[1:]) if b - a > 21]
    res = [p["resultado"] for p in partidos]
    return {"partidos": n, "ligas": sorted({p["liga"] for p in partidos}), "equipos": len({e for p in partidos for e in (p["local"], p["visitante"])}),
            "desde": date.fromordinal(dias[0]).isoformat(), "hasta": date.fromordinal(dias[-1]).isoformat(), "huecos_de_mas_de_21_dias": huecos,
            "con_cuotas": sum(1 for p in partidos if p.get("cuotas")), "reparto_1x2": {k: round(res.count(k) / n, 4) for k in "HDA"},
            "goles_medios": {"local": round(sum(p["gl"] for p in partidos) / n, 3), "visitante": round(sum(p["gv"] for p in partidos) / n, 3)}}


def cmd_importar(a, salidas: Path) -> dict:
    ruta = _ruta_segura(a.ruta, debe_existir=True)
    crudas = _filas_crudas(ruta)
    puente = _sub(salidas, "tmp") / "importando.json"
    puente.write_text(json.dumps([{k: _numero_o_vacio(v) for k, v in f.items()} for f in crudas]), encoding="utf-8")
    partidos = simulacion.importar(puente, a.procedencia)
    vistos: set[tuple] = set()
    for i, p in enumerate(partidos, start=1):
        clave = (p["dia"], p["liga"], p["local"], p["visitante"])
        if clave in vistos:
            raise ErrorImportacion(f"partido duplicado: {p['fecha']} {p['local']} - {p['visitante']}")
        vistos.add(clave)
    nombre = "".join(c if c.isalnum() or c in "-_" else "_" for c in ruta.stem)[:60] or "datos"
    destino = _sub(salidas, "datos") / f"{nombre}.csv"
    escribir_csv(partidos, destino, a.procedencia)
    calidad = informe_de_calidad(partidos)
    print(f"importado: {len(partidos)} partidos de {ruta.name} (procedencia {a.procedencia}) -> {destino}")
    print(f"calidad: ligas {calidad['ligas']}, equipos {calidad['equipos']}, {calidad['desde']}..{calidad['hasta']}, con cuotas {calidad['con_cuotas']}, "
          f"1X2 {calidad['reparto_1x2']}, huecos de más de 21 días: {len(calidad['huecos_de_mas_de_21_dias'])}")
    return {"comando": "importar", "archivo": destino.name, "calidad": calidad, "procedencia": a.procedencia}


# ───────────────────────────────────────────── repetir y entrenar
def _oraculo_de(ruta: Path):
    f = ruta.with_suffix(".oraculo.json")
    if not f.is_file():
        return None
    tabla = json.loads(f.read_text(encoding="utf-8"))
    return lambda p: tuple(tabla[f"{p['dia']}|{p['local']}|{p['visitante']}"])


def _resultado(comando: str, ruta: Path, procedencia: str, partidos: list[dict], ventana: tuple[date, date], res: dict, extra: dict | None = None) -> dict:
    return {"comando": comando, "version": {"sandbox": VERSION_SANDBOX, "generador": VERSION_GENERADOR}, "procedencia": procedencia,
            "datos": {"archivo": ruta.name, "huella": simulacion.huella(partidos), "partidos": len(partidos)}, "ventana": [ventana[0].isoformat(), ventana[1].isoformat()],
            "resumen": {k: res[k] for k in ("programados", "registrados", "verificados", "sin_modelo", "consultas_a_la_fuente")},
            "informe": res["informe"], "cero_fugas": res["fugas"]["cero_fugas"], "diferencia_con_calculo_independiente": res.get("diferencia_con_calculo_independiente"),
            "diferencia_con_recorrido_directo": res["diferencia_con_recorrido_directo"], **(extra or {})}


def _correr(comando: str, a, salidas: Path, desde: date, hasta: date, partidos: list[dict], procedencia: str, ruta: Path, artefacto=None, extra=None) -> dict:
    por_liga = datos.agrupar_por_liga(partidos)
    ligas = a.ligas or sorted(por_liga)
    res = rep.repetir(por_liga, ligas, desde, hasta, _base_temporal(salidas), paso_min=a.paso_min, oraculo_de=_oraculo_de(ruta), artefacto=artefacto)
    out = _resultado(comando, ruta, procedencia, partidos, (desde, hasta), res, extra)
    if comando == "calibrar":
        out["calibracion"] = tabla = rep.tabla_umbrales(res["casos"])
        print(" | ".join(f"{k}: n=0 (sin partidos)" if not v["n"] else f"{k}: n={v['n']} acierto={v['acierto']:.3f} IC95=[{v['ic95'][0]:.3f},{v['ic95'][1]:.3f}] prob={v['prob_media']:.3f} {v['veredicto']}"
                       for k, v in tabla["bandas"].items()) + f" | bandas separadas con IC95: {tabla['las_bandas_se_separan_con_ic95']}")
    print(f"{comando} {desde}..{hasta} procedencia={procedencia} ligas={ligas}: programados={res['programados']} verificados={res['verificados']} cero fugas={out['cero_fugas']}")
    inf = res["informe"]
    if inf.get("aviso"):
        print(inf["aviso"])
        return out
    print(f"acierto {inf['acierto_1x2']['valor']:.4f} (la tasa base siempre-el-más-común: {inf['acierto_1x2']['tasa_base_siempre_el_mas_comun']:.4f}) | "
          f"log loss {inf['log_loss']['modelo']:.5f} frente a {inf['log_loss']['tasa_base']:.5f} de la tasa base (mejora {inf['log_loss']['mejora_sobre_tasa_base']:+.5f}, "
          f"IC95 [{inf['log_loss']['ic95_mejora'][0]:+.5f},{inf['log_loss']['ic95_mejora'][1]:+.5f}])")
    m = inf.get("frente_al_mercado", {})
    print("mercado: " + (m["aviso"] if m.get("aviso") else f"el modelo queda {m['exceso_de_log_loss']:+.5f} de log loss respecto al mercado sin margen (n={m['n_con_cuotas']}; positivo = el mercado es mejor)"))
    if "frente_al_oraculo" in inf:
        o = inf["frente_al_oraculo"]
        print(f"oráculo (la verdad conocida): exceso de log loss del modelo {o['exceso_de_log_loss']:+.5f} IC95 [{o['ic95_exceso'][0]:+.5f},{o['ic95_exceso'][1]:+.5f}]")
    return out


def cmd_ventana(a, salidas: Path) -> dict:
    ruta = _ruta_segura(a.datos, debe_existir=True)
    partidos, procedencia = cargar(ruta)
    return _correr("ventana", a, salidas, a.desde, a.hasta, partidos, procedencia, ruta)


def cmd_calibrar(a, salidas: Path) -> dict:
    ruta = _ruta_segura(a.datos, debe_existir=True)
    partidos, procedencia = cargar(ruta)
    return _correr("calibrar", a, salidas, a.desde, a.hasta, partidos, procedencia, ruta)


def cmd_temporada(a, salidas: Path) -> dict:
    ruta = _ruta_segura(a.datos, debe_existir=True)
    partidos, procedencia = cargar(ruta)
    dias = sorted({p["dia"] for p in partidos})
    hasta, desde = dias[-1], max(dias[0] + 1, dias[-1] - a.dias)
    return _correr("temporada", a, salidas, date.fromordinal(desde), date.fromordinal(hasta), partidos, procedencia, ruta)


def cmd_entrenar(a, salidas: Path) -> dict:
    ruta = _ruta_segura(a.datos, debe_existir=True)
    partidos, procedencia = cargar(ruta)
    por_liga = datos.agrupar_por_liga(partidos)
    ligas = a.ligas or sorted(por_liga)
    art, ultimo = rep.entrenar_sin_fuga(por_liga, a.corte, ligas)
    modelo = _sub(salidas, "modelos") / f"{ruta.stem}_corte_{a.corte.isoformat()}.json"
    modelo.write_text(json.dumps(art, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"modelo entrenado con lo anterior a {a.corte} y guardado en {modelo}; NO es el modelo vigente: el sandbox nunca promueve ni toca el vigente")
    hasta = date.fromordinal(max(p["dia"] for p in partidos))
    return _correr("entrenar", a, salidas, a.corte, hasta, partidos, procedencia, ruta, artefacto=(art, ultimo), extra={"modelo": modelo.name, "corte": a.corte.isoformat()})


# ───────────────────────────────────────────── informe y comparación
METRICAS = (("acierto", ("acierto_1x2", "valor")), ("rps", ("rps", "modelo")), ("log_loss", ("log_loss", "modelo")), ("brier", ("brier", "modelo")),
            ("exceso_vs_mercado", ("frente_al_mercado", "exceso_de_log_loss")), ("exceso_vs_oraculo", ("frente_al_oraculo", "exceso_de_log_loss")))


def _valor(res: dict, ruta: tuple[str, str]):
    return (res.get("informe", {}).get(ruta[0]) or {}).get(ruta[1])


def comparar_resultados(a: dict, b: dict) -> dict:
    filas, maxima = {}, 0.0
    for nombre, ruta in METRICAS:
        va, vb = _valor(a, ruta), _valor(b, ruta)
        if va is None or vb is None:
            continue
        filas[nombre] = {"a": va, "b": vb, "diferencia": vb - va}
        maxima = max(maxima, abs(vb - va))
    return {"metricas": filas, "diferencia_maxima": maxima, "datos_iguales": a.get("datos", {}).get("huella") == b.get("datos", {}).get("huella"),
            "misma_ventana": a.get("ventana") == b.get("ventana"), "misma_version": a.get("version") == b.get("version")}


def cmd_comparar(a, salidas: Path) -> dict:
    ra = json.loads(_ruta_segura(a.a, debe_existir=True).read_text(encoding="utf-8"))
    rb = json.loads(_ruta_segura(a.b, debe_existir=True).read_text(encoding="utf-8"))
    c = comparar_resultados(ra, rb)
    for nombre, f in c["metricas"].items():
        print(f"{nombre}: A={f['a']:.6f} B={f['b']:.6f} diferencia={f['diferencia']:+.2e}")
    print(f"diferencia máxima: {c['diferencia_maxima']:.2e} | mismos datos: {c['datos_iguales']} | misma ventana: {c['misma_ventana']} | misma versión: {c['misma_version']}")
    return {"comando": "comparar", **c}


def escribir_md(res: dict, destino: Path) -> Path:
    inf = res.get("informe", {})
    lineas = [f"# Sandbox — {res.get('comando')}", "", f"- Procedencia de los datos: **{res.get('procedencia')}** (`{res.get('datos', {}).get('archivo')}`, huella `{res.get('datos', {}).get('huella', '')[:16]}`)",
              f"- Ventana: {res.get('ventana')} · versión sandbox {res.get('version', {}).get('sandbox')} · generador {res.get('version', {}).get('generador')}",
              f"- Cero fugas del futuro: **{res.get('cero_fugas')}**", ""]
    if inf.get("aviso"):
        lineas.append(inf["aviso"])
    else:
        a = inf["acierto_1x2"]
        lineas += ["| Métrica | Modelo | Tasa base |", "|---|---|---|", f"| Acierto 1X2 (n={inf['n']}) | {a['valor']:.4f} IC95 [{a['ic95'][0]:.4f}, {a['ic95'][1]:.4f}] | {a['tasa_base_siempre_el_mas_comun']:.4f} |"]
        for k, t in (("rps", "RPS"), ("log_loss", "Log loss"), ("brier", "Brier")):
            lineas.append(f"| {t} | {inf[k]['modelo']:.5f} | {inf[k]['tasa_base']:.5f} |")
        m = inf.get("frente_al_mercado", {})
        lineas += ["", "Mercado: " + (m["aviso"] if m.get("aviso") else f"exceso de log loss del modelo {m['exceso_de_log_loss']:+.5f} IC95 [{m['ic95_exceso_log_loss'][0]:+.5f}, {m['ic95_exceso_log_loss'][1]:+.5f}] (positivo = el mercado es mejor)")]
        if "frente_al_oraculo" in inf:
            o = inf["frente_al_oraculo"]
            lineas.append(f"Oráculo: exceso de log loss {o['exceso_de_log_loss']:+.5f} IC95 [{o['ic95_exceso'][0]:+.5f}, {o['ic95_exceso'][1]:+.5f}]")
    lineas += ["", "Estimaciones sobre partidos pasados con el marcador oculto; no son certezas ni consejos de apuesta."]
    destino.write_text("\n".join(lineas) + "\n", encoding="utf-8")
    return destino


def cmd_informe(a, salidas: Path) -> dict:
    ruta = _ruta_segura(a.resultado, debe_existir=True)
    res = json.loads(ruta.read_text(encoding="utf-8"))
    destino = escribir_md(res, ruta.with_suffix(".md"))
    print(f"informe escrito en {destino}")
    return {"comando": "informe", "archivo": destino.name}


# ───────────────────────────────────────────── línea de comandos
def _fecha(t: str) -> date:
    return date.fromisoformat(t)


def cmd_ia(a, salidas: Path) -> dict:
    """Banco de pruebas de la IA (`banco_ia.py`). El proveedor `simulado` corre sin red y mide el arnés; el `real` GASTA CUOTA y exige `--acepto-gastar-cuota`."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import banco_ia

    niveles = [x for x in a.niveles.split(",") if x]
    formatos = [x for x in a.formatos.split(",") if x]
    if a.proveedor == "real" and not a.acepto_gastar_cuota:
        raise ValueError("el proveedor real gasta cuota de las IA y envía los prompts a sus servicios: añade --acepto-gastar-cuota y un --tope-llamadas")
    if a.fuente == "inventada":
        partidos, _ = inventar_partidos(a.escenario, a.semilla, a.equipos, a.temporadas)
        ultima = f"S{a.temporadas}"
        desde_dia = banco_ia.desde_dia_de_temporada(partidos, ultima)   # con parte de la temporada ya jugada: hay forma, tabla y H2H reales
        origen = f"inventada ({a.escenario}, semilla {a.semilla})"
    else:
        todos = datos.cargar_partidos()
        partidos = [p for p in todos if p["liga"] == a.liga]
        if not partidos:
            raise ErrorImportacion(f"no hay partidos de la liga {a.liga} en los datos locales")
        desde_dia = a.desde.toordinal() if a.desde else partidos[-1]["dia"] - 365
        origen = f"histórica ({a.liga}, desde {date.fromordinal(desde_dia)})"
    casos = banco_ia.construir_casos(partidos, a.casos, a.semilla, desde_dia)
    if not casos:
        raise ErrorImportacion("no se pudo armar ningún caso con esos datos")
    proveedor = banco_ia.ProveedorSimulado(a.modo_simulado, a.semilla) if a.proveedor == "simulado" else banco_ia.ProveedorReal(a.tope_llamadas, a.pausa)
    meta = {"proveedor": a.proveedor, "repeticiones": a.repeticiones, "semilla": a.semilla, "fuente": origen, "niveles": niveles, "formatos": formatos}
    informe, md = banco_ia.correr(casos, niveles, formatos, proveedor, a.repeticiones, meta)
    base = _sub(salidas, "ia") / f"ia_{a.proveedor}_{hashlib.sha256(json.dumps(informe['resumen'], sort_keys=True, default=str).encode()).hexdigest()[:10]}"
    base.with_suffix(".json").write_text(json.dumps(informe, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    base.with_suffix(".md").write_text(md, encoding="utf-8")
    print(f"informe: {base.with_suffix('.md')}")
    for clave, r in informe["resumen"].items():
        print(f"  {clave:22s} n={r['n']:3d} interpretables={r['interpretables_pct']:3.0f}% acierto={'—' if r['acierto_pct'] is None else format(r['acierto_pct'], '.0f') + '%'}")
    return informe


def construir_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="laplace_sandbox", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--salidas", default=str(SALIDAS), help="carpeta donde se escribe todo (por defecto sandbox/salidas)")
    sub = ap.add_subparsers(dest="modo", required=True)
    s = sub.add_parser("inventar", help="liga con verdad conocida")
    s.add_argument("--semilla", type=int, required=True)
    s.add_argument("--escenario", choices=ESCENARIOS, default="balanceada")
    s.add_argument("--equipos", type=int, default=16)
    s.add_argument("--temporadas", type=int, default=3)
    s = sub.add_parser("importar", help="datos propios, validados")
    s.add_argument("ruta")
    s.add_argument("--procedencia", choices=simulacion.PROCEDENCIAS_VALIDAS, required=True)
    for nombre in ("ventana", "calibrar", "temporada", "entrenar"):
        s = sub.add_parser(nombre)
        s.add_argument("datos", help="CSV de `inventar` o `importar`")
        s.add_argument("--ligas", nargs="+")
        s.add_argument("--paso-min", type=int, default=120)
        if nombre in ("ventana", "calibrar"):
            s.add_argument("--desde", type=_fecha, required=True)
            s.add_argument("--hasta", type=_fecha, required=True)
        elif nombre == "temporada":
            s.add_argument("--dias", type=int, default=330, help="días finales de los datos que se tratan como la temporada ciega")
        else:
            s.add_argument("--corte", type=_fecha, required=True, help="el modelo solo ve partidos anteriores a esta fecha")
    s = sub.add_parser("ia", help="banco de pruebas de la IA con la verdad oculta")
    s.add_argument("--fuente", choices=("inventada", "historica"), default="inventada")
    s.add_argument("--semilla", type=int, default=1)
    s.add_argument("--escenario", choices=ESCENARIOS, default="balanceada")
    s.add_argument("--equipos", type=int, default=12)
    s.add_argument("--temporadas", type=int, default=3)
    s.add_argument("--liga", default="E0", help="con --fuente historica: código de la liga")
    s.add_argument("--desde", type=_fecha, help="con --fuente historica: fecha a partir de la cual se muestrean los casos")
    s.add_argument("--casos", type=int, default=20)
    s.add_argument("--niveles", default="ninguno,pocos,medio,sin_referencia,mucho,contrario")
    s.add_argument("--formatos", default="texto,json")
    s.add_argument("--repeticiones", type=int, default=1)
    s.add_argument("--proveedor", choices=("simulado", "real"), default="simulado")
    s.add_argument("--modo-simulado", choices=("normal", "ruido", "fallo", "prosa", "ambigua", "json_roto", "cifras", "vacio"), default="normal")
    s.add_argument("--acepto-gastar-cuota", action="store_true", help="obligatorio con --proveedor real")
    s.add_argument("--tope-llamadas", type=int, default=40, help="con --proveedor real: máximo de llamadas a la IA")
    s.add_argument("--pausa", type=float, default=2.0, help="con --proveedor real: segundos entre llamadas")
    s = sub.add_parser("informe")
    s.add_argument("resultado")
    s = sub.add_parser("comparar")
    s.add_argument("a")
    s.add_argument("b")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = construir_parser().parse_args(argv)
    salidas = Path(a.salidas)
    comandos = {"inventar": cmd_inventar, "importar": cmd_importar, "ventana": cmd_ventana, "calibrar": cmd_calibrar, "temporada": cmd_temporada, "entrenar": cmd_entrenar, "informe": cmd_informe, "comparar": cmd_comparar, "ia": cmd_ia}
    try:
        if a.modo == "ia" and a.proveedor == "real":
            return 0 if cmd_ia(a, salidas) else 1   # la IA real necesita red: único comando fuera de `sin_red`, y solo con --acepto-gastar-cuota
        with sin_red():
            resultado = comandos[a.modo](a, salidas)
    except (ErrorImportacion, ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if a.modo == "ia":
        return 0
    if a.modo in ("ventana", "calibrar", "temporada", "entrenar", "comparar"):
        base = _sub(salidas, "informes") / f"{a.modo}_{hashlib.sha256(json.dumps(resultado, sort_keys=True, default=str).encode()).hexdigest()[:10]}"
        base.with_suffix(".json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        if a.modo != "comparar":
            escribir_md(resultado, base.with_suffix(".md"))
        print(f"resultado: {base.with_suffix('.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
