"""Piezas puras de `agent_tools.py` (plan C, DT-6): políticas, filtros y resúmenes que no dependen del estado ni de la red del agente.

Se separaron para que `agent_tools.py` baje de 400 líneas; `agent_tools` las vuelve a exponer con los mismos nombres, así que quien las importa (o las parchea) desde allí no cambia.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Any

from backend.api.services import conocimiento_equipos, conocimiento_referencia, conocimiento_texto


def _politica_publicacion(resultado: dict) -> dict:
    """Decisión de `agent_politica_publicacion` sobre la vista previa de Top Picks. Nunca rompe la herramienta: ante un fallo devuelve el caso conservador."""
    import os

    from backend.api.services import agent_politica_publicacion as politica

    try:
        from sqlalchemy import func

        from backend.api.db.session import SessionLocal
        from backend.api.models.predicciones import PronosticoExperimental as Obs

        with SessionLocal() as db:
            evidencia = int(db.query(func.count(Obs.id)).filter(Obs.variante == "python_baseline", Obs.log_loss.is_not(None)).scalar() or 0)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).debug("no se pudo contar la evidencia del laboratorio", exc_info=True)
        evidencia = 0
    habilitado = os.getenv("AGENTE_PUBLICA_SOLO", "0").strip().lower() in {"1", "true", "si", "sí", "on"}
    return politica.evaluar((resultado.get("resultado") or resultado) if isinstance(resultado, dict) else {}, evidencia, habilitado)


def _texto_argumento(argumentos: dict[str, Any], *claves: str, requerido: bool = True) -> str | None:
    """Primer argumento de texto presente entre `claves`; valida tipo y largo (≤ 200)."""
    for clave in claves:
        valor = argumentos.get(clave)
        if valor is None or valor == "":
            continue
        if not isinstance(valor, str):
            raise ValueError(f"{clave} debe ser texto")
        valor = valor.strip()
        if len(valor) > 200:
            raise ValueError(f"{clave} es demasiado largo (máximo 200 caracteres)")
        if valor:
            return valor
    if requerido:
        raise ValueError(f"Falta el argumento {claves[0]}")
    return None


def _ejecutar_conocimiento(nombre: str, argumentos: dict[str, Any]) -> dict:
    """Herramientas `knowledge.*`: respuesta determinista desde `knowledge/`, sin red ni IA.

    Devuelve `data` (estructura para pintar), `texto` (mensaje listo para chat) y `estado`."""
    if nombre == "knowledge.compare_teams":
        from backend.api.services import agent_tools_extra

        return agent_tools_extra.comparar_perfiles(_texto_argumento(argumentos, "team_a") or "", _texto_argumento(argumentos, "team_b") or "")
    if nombre == "knowledge.team_profile":
        data = conocimiento_equipos.perfil_equipo(_texto_argumento(argumentos, "team", "equipo") or "", _texto_argumento(argumentos, "league", "liga", requerido=False))
        texto = conocimiento_texto.texto_equipo(data)
    elif nombre == "knowledge.league_profile":
        data = conocimiento_referencia.perfil_liga(_texto_argumento(argumentos, "league", "liga") or "")
        texto = conocimiento_texto.texto_liga(data)
    else:
        data = conocimiento_referencia.buscar_glosario(_texto_argumento(argumentos, "term", "termino") or "")
        texto = conocimiento_texto.texto_glosario(data)
    return {"ok": True, "tool": nombre, "estado": data["estado"], "data": data, "texto": texto}


def _fecha(valor: str | None) -> str:
    raw = (valor or "").strip()
    if not raw:
        return date.today().strftime("%Y%m%d")
    if len(raw) == 8 and raw.isdigit():
        return raw
    try:
        return date.fromisoformat(raw).strftime("%Y%m%d")
    except ValueError as exc:
        raise ValueError("La fecha debe usar YYYY-MM-DD o YYYYMMDD") from exc


def _filtrar_partidos(data: dict, args: dict[str, Any]) -> list[dict]:
    partidos = data.get("partidos", data.get("fixtures", []))
    if not partidos and isinstance(data.get("Stages"), list):
        partidos = []
        for stage in data["Stages"]:
            if not isinstance(stage, dict):
                continue
            liga = stage.get("Snm") or stage.get("CompN") or ""
            for event in stage.get("Events", []):
                if not isinstance(event, dict):
                    continue
                local = (event.get("T1") or [{}])[0]
                visitante = (event.get("T2") or [{}])[0]
                partidos.append({"match_id": str(event.get("Eid", "")), "local": local.get("Nm", ""), "visitante": visitante.get("Nm", ""), "liga": liga, "fecha": event.get("Esd"), "status": event.get("Eps"), "raw": event})
    if not isinstance(partidos, list):
        return []
    liga = str(args.get("league", args.get("liga", ""))).strip().casefold()
    equipo = str(args.get("team", args.get("equipo", ""))).strip().casefold()
    resultado = []
    for partido in partidos:
        if not isinstance(partido, dict):
            continue
        texto_liga = str(partido.get("liga", partido.get("league", ""))).casefold()
        texto_equipos = " ".join(str(partido.get(key, "")) for key in ("local", "visitante", "home", "away")).casefold()
        if liga and liga not in texto_liga:
            continue
        if equipo and equipo not in texto_equipos:
            continue
        resultado.append(partido)
    limit = min(max(int(args.get("limit", 50)), 1), 200)
    return resultado[:limit]


def _porcentajes(probabilidades: Any) -> dict[str, float] | None:
    if not isinstance(probabilidades, dict):
        return None
    try:
        return {clave: round(float(probabilidades[clave]) * 100, 1) for clave in ("local", "empate", "visitante")}
    except (KeyError, TypeError, ValueError):
        return None


def _tasa_base(partido: dict[str, Any]) -> dict | None:
    """Tasas históricas reales de la liga (solo si ambos equipos están cubiertos); nunca inventa."""
    try:
        from backend.api.services import modelo_historico

        meta = modelo_historico.tasas_base_liga(partido)
    except Exception:
        logging.getLogger(__name__).debug("no se pudieron leer las tasas base de la liga", exc_info=True)
        return None
    if not meta:
        return None
    return {
        "liga_codigo": meta.get("liga_codigo"), "partidos": meta.get("partidos"), "temporadas": meta.get("temporadas"),
        "pct_local": meta.get("pct_local"), "pct_empate": meta.get("pct_empate"), "pct_visitante": meta.get("pct_visitante"),
        "goles_por_partido": meta.get("goles_por_partido"), "fuente": "football-data.co.uk (histórico medido)",
    }


def resumir_prediccion(data: dict, partido: dict[str, Any]) -> dict:
    """Extrae del análisis completo solo hechos verificables: probabilidades que deciden el pick,
    tasa base de la liga, módulos usados, nivel/confianza y procedencia. Es la ÚNICA fuente de
    cifras que el agente (o un LLM redactor) puede citar."""
    consenso = data.get("consenso", {}) if isinstance(data, dict) else {}
    consenso = consenso if isinstance(consenso, dict) else {}
    modulos = [str(m) for m in consenso.get("modulos_en_consenso", [])] + [str(m) for m in consenso.get("modulos_disidentes", [])]
    sin_pronostico = str(consenso.get("pick_final", "")).startswith("Sin pronóstico") or not consenso.get("pick_final")
    return {
        "pick": None if sin_pronostico else consenso.get("pick_final"),
        "confianza": consenso.get("confianza_final"),
        "nivel": consenso.get("nivel"),
        "prob_ponderada_pct": _porcentajes(consenso.get("prob_ponderada")),
        "modulos_usados": modulos,
        "modulos_a_favor": len(consenso.get("modulos_en_consenso", [])),
        "total_modulos": consenso.get("total_modulos", len(modulos)),
        "tasa_base_liga": _tasa_base(partido),
        # Con "sin pronóstico": por qué y la frecuencia histórica como REFERENCIA (nunca un pick). Los calcula el backend.
        "motivos_sin_pronostico": [str(m) for m in (data.get("motivos_sin_pronostico") or [])][:3] if isinstance(data, dict) else [],
        "referencia_tasa_base": data.get("referencia_tasa_base") if isinstance(data, dict) else None,
        "procedencia": "Consenso ponderado de modelos estadísticos del bot; estimación, no certeza. "
        f"Criterio del pick: {consenso.get('criterio_pick', 'no informado')}.",
    }
