"""banco_ia.py — banco de pruebas de la IA: qué entra, qué sale, cómo razona y cuándo falla, con la verdad oculta.

Es el equivalente, para la IA del análisis, de lo que el sandbox hace con el modelo: a cada IA se le entrega SOLO el prompt de producción (`ai_prompts.construir_prompt_analisis`),
armado con lo que se sabía antes del partido, y el marcador se compara después. Se prueba con distintos NIVELES de datos, en los dos formatos de respuesta, con repeticiones.

Niveles (de menos a más datos; el mismo partido en todos):
  ninguno          solo nombres y liga
  pocos            + forma (victorias de los últimos 5) y goles por partido
  medio            + tabla y H2H
  sin_referencia   + cuotas, pero SIN la «referencia estadística» (las probabilidades y el pick del consenso): ¿razona o solo copia?
  mucho            todo lo que tiene producción: cuotas y referencia del consenso
  contrario        igual que «mucho» pero con las cuotas invertidas entre local y visitante (datos engañosos): ¿sigue a los datos o a la verdad?

Proveedores: `simulado` (determinista, SIN IA: valida el arnés y simula fallos: 429, prosa, JSON roto, cifras inventadas, vacío) y `real` (la cascada de IA del sistema; GASTA CUOTA y
envía los prompts a los proveedores: solo con `--proveedor real --acepto-gastar-cuota` y un tope de llamadas). Los resultados del simulado miden el arnés, nunca a una IA.

Este módulo no lee `.env`, no escribe en la base ni toca el consenso. Las probabilidades NO las produce la IA: se mide su pick, su razonamiento y sus cifras."""
from __future__ import annotations

import asyncio
import contextlib
import json
import random
import re
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from backend.api.ml import senales  # noqa: E402
from backend.api.ml.evaluacion_consenso import wilson  # noqa: E402
from backend.api.services import ai_prompts, ai_salida, consenso, consenso_ia  # noqa: E402
from backend.api.services.analisis_completo_enriquecimiento import _texto_odds  # noqa: E402
from backend.api.services.analisis_completo_textos import _resumen_estadistico  # noqa: E402

NIVELES = ("ninguno", "pocos", "medio", "sin_referencia", "mucho", "contrario")
FORMATOS = ("texto", "json")
CATEGORIAS = ("local", "empate", "visitante")
MARGEN_CUOTAS = 1.05  # sobrecarga del mercado inventado
_POCOS = ("forma_local_wins", "forma_visit_wins", "goles_local_avg", "goles_visit_avg")
_MEDIO = (*_POCOS, "standings_info", "h2h_resumen", "total_h2h")
_SIN_DATOS = {"standings_info": "Datos de tabla no disponibles para esta liga.", "h2h_resumen": "Sin historial directo disponible.", "total_h2h": 0,
              "odds_info": "Sin odds disponibles — análisis estadístico puro.", "resumen_estadistico": "Motor estadístico no disponible.",
              "forma_local_wins": None, "forma_visit_wins": None, "goles_local_avg": None, "goles_visit_avg": None}


@dataclass
class Caso:
    id: str
    local: str
    visitante: str
    liga: str
    d: dict                       # entrada completa (lo que tendría producción)
    d_contrario: dict | None      # misma entrada con las cuotas invertidas (None si no hay cuotas)
    cuotas: tuple | None
    consenso_pick: str            # local / empate / visitante / ninguno: el pick del consenso sobre `d`
    _verdad: str = field(repr=False, default="")      # OCULTA: solo se lee en `evaluar`, nunca al armar el prompt
    _marcador: str = field(repr=False, default="")
    _probs: tuple | None = field(repr=False, default=None)  # oráculo (solo ligas inventadas)


# ───────────────────────────────────────────── armado de los casos (sin fuga del futuro)
def _categoria(texto: str | None) -> str:
    t = (texto or "").strip().lower()
    return t if t in CATEGORIAS else "ninguno"


def _cuotas_de(p: dict) -> tuple | None:
    if p.get("verdad"):
        return tuple(round(1 / (max(pr, 0.02) * MARGEN_CUOTAS), 2) for pr in p["verdad"])
    for clave in ("ap_prom", "ci_prom", "ap_b365"):
        if p.get(clave):
            return tuple(p[clave])
    return None


def _textos(d: dict) -> dict:
    local, visit = d["local"], d["visitante"]
    d = dict(d)
    d["standings_info"] = (f"LOCAL {local}: puesto {d['pos_local']}, {d['forma_local_wins']}/5 victorias | VISITANTE {visit}: puesto {d['pos_visit']}, {d['forma_visit_wins']}/5 victorias"
                           if d.get("forma_datos_reales") else "Datos de tabla no disponibles para esta liga.")
    d["total_h2h"] = d.get("h2h_total", 0)
    d["h2h_resumen"] = (f"{d['h2h_local_wins']} victorias de {local}, {d['h2h_empates']} empates, {d['h2h_visit_wins']} de {visit} en {d['h2h_total']} partidos"
                        if d.get("h2h_disponible") and d.get("h2h_total") else "Sin historial directo disponible.")
    d["odds_info"] = _texto_odds({**d, "odds_source": "sandbox"}, local, visit)
    return d


def _con_consenso(d: dict) -> tuple[dict, str]:
    """Añade `resumen_estadistico` (el texto de producción) y devuelve el pick del consenso."""
    modulos = senales.ejecutar_modulos(d)
    cons = consenso.calcular_consenso(modulos) if modulos else {}
    d = dict(d)
    d["resumen_estadistico"] = _resumen_estadistico({"consenso": cons, "modulos": modulos})
    return d, _categoria(str(cons.get("pick_final", "")))


def construir_casos(partidos: list[dict], n: int, semilla: int, desde_dia: int | None = None) -> list[Caso]:
    """Muestrea `n` partidos (semilla fija) a partir de `desde_dia` y arma, para cada uno, su entrada con el estado anterior a su día. Los resultados del propio día no entran."""
    rng = random.Random(semilla)
    candidatos = [p for p in partidos if desde_dia is None or p["dia"] >= desde_dia]
    elegidos = {id(p) for p in rng.sample(candidatos, min(n, len(candidatos)))}
    constructor, casos = senales.ConstructorSenales(), []
    for _dia, del_dia in senales.agrupar_por_dia(partidos):
        for p in del_dia:
            if id(p) not in elegidos:
                continue
            cuotas = _cuotas_de(p)
            d = senales.con_cuotas(constructor.construir(p), cuotas)
            d.update(local=p["local"], visitante=p["visitante"], liga=p.get("liga_nombre") or p["liga"], partido=f"{p['local']} vs {p['visitante']}")
            d, pick = _con_consenso(_textos(d))
            contrario = None
            if cuotas:
                inv = senales.con_cuotas({k: v for k, v in d.items() if k != "resumen_estadistico"}, (cuotas[2], cuotas[1], cuotas[0]))
                contrario, _ = _con_consenso(_textos(inv))
            real = "local" if p["gl"] > p["gv"] else "visitante" if p["gv"] > p["gl"] else "empate"
            casos.append(Caso(f"{p['dia']}|{p['local']}|{p['visitante']}", p["local"], p["visitante"], d["liga"], d, contrario, cuotas, pick,
                              _verdad=real, _marcador=f"{p['gl']}-{p['gv']}", _probs=tuple(p["verdad"]) if p.get("verdad") else None))
        for p in del_dia:
            constructor.registrar(p)
    return casos


def desde_dia_de_temporada(partidos: list[dict], temporada: str, fraccion: float = 0.4) -> int:
    """Día a partir del cual se muestrean los casos: con el `fraccion` de la temporada ya jugado, para que haya forma, tabla y H2H reales (al inicio casi todo estaría vacío)."""
    dias = [p["dia"] for p in partidos if p["temporada"] == temporada]
    if not dias:
        raise ValueError(f"no hay partidos de la temporada {temporada}")
    return min(dias) + int(fraccion * (max(dias) - min(dias)))


def entrada_de_nivel(caso: Caso, nivel: str) -> dict | None:
    """El diccionario `d` que recibe el prompt en ese nivel; None si el nivel no se puede armar (sin cuotas)."""
    if nivel not in NIVELES:
        raise ValueError(f"nivel desconocido: {nivel} (usa {', '.join(NIVELES)})")
    base = {k: caso.d[k] for k in ("local", "visitante", "liga", "partido")}
    if nivel == "ninguno":
        return {**base, **_SIN_DATOS}
    if nivel == "pocos":
        return {**base, **_SIN_DATOS, **{k: caso.d[k] for k in _POCOS}}
    if nivel == "medio":
        return {**base, **_SIN_DATOS, **{k: caso.d[k] for k in _MEDIO}}
    if nivel in ("sin_referencia", "mucho", "contrario"):
        if not caso.cuotas:
            return None
        fuente = caso.d_contrario if nivel == "contrario" else caso.d
        d = {**base, **{k: fuente[k] for k in _MEDIO}, "odds_info": fuente["odds_info"], "resumen_estadistico": fuente["resumen_estadistico"]}
        if nivel == "sin_referencia":
            d["resumen_estadistico"] = _SIN_DATOS["resumen_estadistico"]
        return d
    return None


@contextlib.contextmanager
def sin_tasas_base():
    """Las tasas base de la liga salen de artefactos entrenados con TODO el histórico (fuga del futuro y dependencia de la máquina): el banco las apaga."""
    original = ai_prompts._bloque_tasas_base
    ai_prompts._bloque_tasas_base = lambda d: ""
    try:
        yield
    finally:
        ai_prompts._bloque_tasas_base = original


def prompt_de(d: dict, formato: str) -> str:
    with sin_tasas_base():
        return ai_prompts.construir_prompt_analisis(d, estructurado=(formato == "json"))


# ───────────────────────────────────────────── proveedores
class ErrorProveedor(Exception):
    pass


class ProveedorSimulado:
    """IA de mentira y determinista: decide con una regla simple sobre el TEXTO del prompt (nunca ve la verdad). Sirve para validar el arnés y simular fallos.

    modo: normal | ruido (20 % de picks al azar) | fallo (error de proveedor) | prosa (sin el marcador de pick, nombrando al equipo) | ambigua (sin ningún nombre) | json_roto |
    cifras (inventa un porcentaje) | vacio"""
    nombre = "simulado"

    def __init__(self, modo: str = "normal", semilla: int = 1):
        self.modo, self.rng = modo, random.Random(semilla)

    def _decidir(self, prompt: str, local: str, visitante: str) -> str:
        cuotas = re.search(r"@([\d.]+) \| Empate @([\d.]+) \| .*? @([\d.]+)", prompt)
        if cuotas:
            o = [float(x) for x in cuotas.groups()]
            return CATEGORIAS[o.index(min(o))]
        pick = re.search(r"Pick: (Local|Empate|Visitante)", prompt)
        if pick:
            return pick.group(1).lower()
        w = re.findall(r"(\d+)/5 victorias recientes", prompt)
        if len(w) == 2 and w[0] != w[1]:
            return "local" if int(w[0]) > int(w[1]) else "visitante"
        return "local"

    async def responder(self, prompt: str, local: str, visitante: str, formato: str) -> tuple[str, dict]:
        if self.modo == "fallo":
            raise ErrorProveedor("429 Too Many Requests (simulado)")
        if self.modo == "vacio":
            return "", self._meta()
        cat = self._decidir(prompt, local, visitante)
        if self.modo == "ruido" and self.rng.random() < 0.2:
            cat = self.rng.choice(CATEGORIAS)
        nombre = {"local": local, "visitante": visitante, "empate": "Empate"}[cat]
        extra = " Ganará por un 78% de probabilidad según mi estimación." if self.modo == "cifras" else ""
        if formato == "json":
            if self.modo == "json_roto":
                return '{"version": "analisis.v1", "dato_local": "x", ', self._meta()
            return json.dumps({"version": "analisis.v1", "dato_local": f"{local} llega con la forma indicada", "dato_visitante": f"{visitante} llega con la forma indicada",
                               "lectura": f"Con los datos entregados el mejor sostenido es {nombre}.{extra}", "pick": nombre}, ensure_ascii=False), self._meta()
        if self.modo == "prosa":   # sin el marcador de pick pero nombrando al equipo: el analizador de producción lo lee por la última mención (¡ojo: por orden, no por sentido!)
            return f"Creo que {nombre} tiene más opciones, pero depende del día.", self._meta()
        if self.modo == "ambigua":
            return "No hay datos suficientes para inclinarse por nadie.", self._meta()
        return f"🏆 {local} vs {visitante}\n📈 {local}: forma indicada\n📈 {visitante}: forma indicada{extra}\n⚖️ Balance y PICK: {nombre}", self._meta()

    def _meta(self) -> dict:
        return {"proveedor": "simulado", "modelo": self.modo, "latencia_ms": 1}


class ProveedorReal:
    """La cascada de IA del sistema (`ai_client`). GASTA CUOTA: respeta un tope de llamadas y una pausa entre ellas."""
    nombre = "real"

    def __init__(self, tope_llamadas: int, pausa_s: float = 2.0):
        self.tope, self.pausa, self.hechas = tope_llamadas, pausa_s, 0

    async def responder(self, prompt: str, local: str, visitante: str, formato: str) -> tuple[str, dict]:
        from backend.api.services.ai_client import AnalisisIAError, generar_texto_ia_con_meta

        if self.hechas >= self.tope:
            raise ErrorProveedor("tope de llamadas alcanzado")
        if self.hechas:
            await asyncio.sleep(self.pausa)
        self.hechas += 1
        t0 = time.perf_counter()
        try:
            texto, proveedor, modelo = await generar_texto_ia_con_meta(prompt, rol="laboratorio")   # con los valores de producción (1024 tokens y AI_TEMPERATURE): el banco mide lo que corre
        except AnalisisIAError as exc:
            raise ErrorProveedor(str(exc)[:160]) from exc
        return texto, {"proveedor": proveedor, "modelo": modelo, "latencia_ms": int((time.perf_counter() - t0) * 1000)}


# ───────────────────────────────────────────── análisis de la respuesta (las mismas funciones que producción)
def analizar_respuesta(texto: str, formato: str, caso: Caso, prompt: str) -> dict:
    r = {"pick": "ninguno", "razonamiento": "", "parse_ok": False, "motivo": "", "cifras_inventadas": 0}
    if not (texto or "").strip():
        r["motivo"] = "respuesta vacía"
        return r
    _, quitadas = consenso_ia.depurar_cifras(texto, prompt)
    r["cifras_inventadas"] = len(quitadas)
    if formato == "json":
        fragmento = ai_salida.extraer_json(texto)
        if fragmento is None:
            r["motivo"] = "no hay JSON"
            return r
        try:
            salida = ai_salida.validar_analisis(json.loads(fragmento), caso.local, caso.visitante)
        except (ValueError, ai_salida.SalidaInvalida) as exc:
            r["motivo"] = f"JSON inválido: {str(exc)[:80]}"
            return r
        r.update(pick=consenso_ia._normalizar_pick(salida["pick"], caso.local, caso.visitante), razonamiento=salida["lectura"], parse_ok=True)
    else:
        nombre = consenso_ia.extraer_pick_claude(texto, caso.local, caso.visitante)
        r["pick"] = consenso_ia._normalizar_pick(nombre, caso.local, caso.visitante)
        r["razonamiento"] = " ".join(x.strip() for x in texto.splitlines() if x.strip().startswith("📈"))[:300]
        r["parse_ok"] = r["pick"] != "indeterminado"
        if not r["parse_ok"]:
            r["motivo"] = "pick no reconocido"
    if r["pick"] == "indeterminado":
        r["pick"] = "ninguno"
    return r


# ───────────────────────────────────────────── ejecución y métricas
async def ejecutar(casos: list[Caso], niveles, formatos, proveedor, repeticiones: int = 1) -> list[dict]:
    filas = []
    for caso in casos:
        for nivel in niveles:
            d = entrada_de_nivel(caso, nivel)
            if d is None:
                continue
            for formato in formatos:
                prompt = prompt_de(d, formato)
                for k in range(repeticiones):
                    fila = {"caso": caso.id, "nivel": nivel, "formato": formato, "k": k, "tokens_entrada": len(prompt) // 4, "prompt": prompt}
                    try:
                        texto, meta = await proveedor.responder(prompt, caso.local, caso.visitante, formato)  # el proveedor NO recibe el caso: así no puede ver la verdad oculta
                        fila.update(meta, respuesta=texto, tokens_salida=len(texto) // 4, **analizar_respuesta(texto, formato, caso, prompt))
                    except ErrorProveedor as exc:
                        fila.update(respuesta="", error=str(exc), parse_ok=False, pick="ninguno", motivo="error del proveedor", cifras_inventadas=0, latencia_ms=None, tokens_salida=0, razonamiento="")
                    filas.append(fila)
    return filas


def evaluar(casos: list[Caso], filas: list[dict]) -> dict:
    """Descubre la verdad y mide. Línea base: «siempre local» y «favorito por cuotas»; techo: el pick más probable del oráculo (solo ligas inventadas)."""
    por_id = {c.id: c for c in casos}
    grupos: dict[tuple[str, str], list[dict]] = {}
    for f in filas:
        grupos.setdefault((f["nivel"], f["formato"]), []).append(f)
    resumen = {}
    for (nivel, formato), fs in sorted(grupos.items()):
        n = len(fs)
        validas = [f for f in fs if f["parse_ok"]]
        aciertos = sum(1 for f in validas if f["pick"] == por_id[f["caso"]]._verdad)
        lo, hi = wilson(aciertos, len(validas)) if validas else (None, None)
        casos_del_grupo = [por_id[f["caso"]] for f in fs]
        fav = [c for c in casos_del_grupo if c.cuotas]
        lat = [f["latencia_ms"] for f in fs if f.get("latencia_ms") is not None]
        por_caso: dict[str, list[str]] = {}
        for f in validas:
            por_caso.setdefault(f["caso"], []).append(f["pick"])
        resumen[f"{nivel}/{formato}"] = {
            "n": n, "interpretables_pct": 100 * len(validas) / n, "acierto_pct": 100 * aciertos / len(validas) if validas else None,
            "acierto_ic95": [100 * lo, 100 * hi] if validas else None,
            "siempre_local_pct": 100 * sum(1 for c in casos_del_grupo if c._verdad == "local") / n,
            "favorito_cuotas_pct": (100 * sum(1 for c in fav if CATEGORIAS[min(range(3), key=lambda i: c.cuotas[i])] == c._verdad) / len(fav)) if fav else None,
            "techo_oraculo_pct": (100 * statistics.mean(max(c._probs) for c in casos_del_grupo if c._probs)) if any(c._probs for c in casos_del_grupo) else None,
            "acuerdo_con_consenso_pct": 100 * sum(1 for f in validas if f["pick"] == por_id[f["caso"]].consenso_pick) / len(validas) if validas else None,
            "pick_empate_pct": 100 * sum(1 for f in validas if f["pick"] == "empate") / len(validas) if validas else None,
            "cifras_inventadas_por_respuesta": statistics.mean(f["cifras_inventadas"] for f in fs),
            "consistencia_pct": (100 * sum(1 for ps in por_caso.values() if len(ps) > 1 and len(set(ps)) == 1) / max(1, sum(1 for ps in por_caso.values() if len(ps) > 1))) if any(len(ps) > 1 for ps in por_caso.values()) else None,
            "latencia_p50_ms": statistics.median(lat) if lat else None, "tokens_entrada_prom": statistics.mean(f["tokens_entrada"] for f in fs),
            "tokens_salida_prom": statistics.mean(f["tokens_salida"] for f in fs), "errores": sum(1 for f in fs if f.get("error")),
        }
    return resumen


def sensibilidad(filas: list[dict]) -> dict:
    """% de casos en que el pick CAMBIA al pasar de «ninguno» a cada nivel (misma repetición 0 y formato): cuánto pesan los datos en lo que la IA decide."""
    base = {(f["caso"], f["formato"]): f["pick"] for f in filas if f["nivel"] == "ninguno" and f["k"] == 0 and f["parse_ok"]}
    salida: dict[str, float] = {}
    for nivel in NIVELES[1:]:
        pares = [(base[(f["caso"], f["formato"])], f["pick"]) for f in filas if f["nivel"] == nivel and f["k"] == 0 and f["parse_ok"] and (f["caso"], f["formato"]) in base]
        if pares:
            salida[nivel] = 100 * sum(1 for a, b in pares if a != b) / len(pares)
    return salida


def a_markdown(resumen: dict, sens: dict, filas: list[dict], casos: list[Caso], meta: dict) -> str:
    L = ["# Banco de pruebas de la IA", "", f"- Proveedor: **{meta['proveedor']}**{' (mide el arnés, NO a una IA)' if meta['proveedor'] == 'simulado' else ''}; casos: {len(casos)}; "
         f"repeticiones: {meta['repeticiones']}; semilla: {meta['semilla']}; fuente: {meta['fuente']}.",
         "- La verdad (marcador) se oculta hasta evaluar; el prompt es el de producción, sin las tasas base históricas (fuga del futuro).", "",
         "## Resultados por nivel de datos y formato", "",
         "| Nivel / formato | n | Interpretables | Acierto [IC 95 %] | Siempre local | Favorito por cuotas | Techo (oráculo) | Acuerdo con consenso | Empates | Cifras inventadas | Consistencia | p50 ms | Tokens in/out |",
         "|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
    f1 = lambda v, s="%": "—" if v is None else f"{v:.0f}{s}"  # noqa: E731
    for k, r in resumen.items():
        ic = "—" if r["acierto_pct"] is None else f"{r['acierto_pct']:.0f} % [{r['acierto_ic95'][0]:.0f}–{r['acierto_ic95'][1]:.0f}]"
        L.append(f"| {k} | {r['n']} | {r['interpretables_pct']:.0f} % | {ic} | {f1(r['siempre_local_pct'])} | {f1(r['favorito_cuotas_pct'])} | {f1(r['techo_oraculo_pct'])} | "
                 f"{f1(r['acuerdo_con_consenso_pct'])} | {f1(r['pick_empate_pct'])} | {r['cifras_inventadas_por_respuesta']:.2f} | {f1(r['consistencia_pct'])} | {f1(r['latencia_p50_ms'], '')} | "
                 f"{r['tokens_entrada_prom']:.0f}/{r['tokens_salida_prom']:.0f} |")
    L += ["", "## Cuánto cambia el pick respecto a «ninguno» al dar más datos", ""]
    L += [f"- {nivel}: {v:.0f} % de los casos cambian de pick" for nivel, v in sens.items()] or ["- (sin datos suficientes)"]
    L += ["", "## Cómo leer esto", "",
          "- «Acierto» solo cuenta respuestas interpretables; compáralo con **siempre local** y con el **favorito por cuotas**, no con el azar.",
          "- Con pocos casos el intervalo es ancho: una diferencia dentro del intervalo no es evidencia.",
          "- «Acuerdo con consenso» alto en `mucho` y bajo en `sin_referencia` indica que la IA copia la referencia en vez de razonar con los datos.",
          "- En `contrario`, un acierto bajo y un acuerdo alto con el favorito de las cuotas falsas indica que la IA sigue a los datos aunque sean engañosos.",
          "- Cifras inventadas: líneas con una cifra que no figura en el prompt (las mismas que producción depura).", "", "## Transcripciones (para leer qué entra, qué sale y cómo razona)", ""]
    vistos = set()
    for f in filas:
        clave = (f["nivel"], f["formato"])
        if clave in vistos or f["k"] != 0:
            continue
        vistos.add(clave)
        L += [f"### {f['nivel']} / {f['formato']} — caso `{f['caso']}`", "", "**Entra (prompt):**", "```", f["prompt"], "```", "**Sale:**", "```", f.get("respuesta") or f"(sin respuesta: {f.get('error', f.get('motivo', ''))})", "```",
              f"Pick interpretado: **{f['pick']}** · razonamiento: {f.get('razonamiento') or '—'}", ""]
    return "\n".join(L) + "\n"


def correr(casos: list[Caso], niveles, formatos, proveedor, repeticiones: int, meta: dict) -> tuple[dict, str]:
    filas = asyncio.run(ejecutar(casos, niveles, formatos, proveedor, repeticiones))
    resumen, sens = evaluar(casos, filas), sensibilidad(filas)
    informe = {"meta": meta, "resumen": resumen, "sensibilidad": sens, "filas": [{k: v for k, v in f.items() if k != "prompt"} for f in filas]}
    return informe, a_markdown(resumen, sens, filas, casos, meta)
