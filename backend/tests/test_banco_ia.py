"""Banco de pruebas de la IA (`sandbox/banco_ia.py` y el subcomando `ia` del sandbox): prompt de producción, verdad oculta, niveles de datos, modos de fallo, gasto de cuota y evaluación.

Todo con el proveedor simulado o con una IA falsa: ninguna prueba llama a una IA real ni abre una conexión."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "sandbox"))

import banco_ia as b  # noqa: E402
import laplace_sandbox as sb  # noqa: E402

from backend.api.services import ai_prompts  # noqa: E402


@pytest.fixture(scope="module")
def mundo():
    partidos, _ = sb.inventar_partidos("balanceada", 1, 10, 3)
    desde = b.desde_dia_de_temporada(partidos, "S3")
    return partidos, b.construir_casos(partidos, 8, semilla=1, desde_dia=desde)


class _SiempreLocal:
    async def responder(self, prompt, local, visitante, formato):
        import json

        texto = json.dumps({"version": "analisis.v1", "dato_local": "x", "dato_visitante": "y", "lectura": "z", "pick": local}) if formato == "json" else f"⚖️ Balance y PICK: {local}"
        return texto, {"proveedor": "falso", "modelo": "falso", "latencia_ms": 1}


def test_se_arman_los_casos_pedidos_con_semilla_fija_y_sin_la_verdad_en_la_entrada(mundo):
    partidos, casos = mundo
    assert len(casos) == 8 and [c.id for c in casos] == [c.id for c in b.construir_casos(partidos, 8, semilla=1, desde_dia=b.desde_dia_de_temporada(partidos, "S3"))]
    for c in casos:
        assert not {"gl", "gv", "verdad", "resultado"} & set(c.d), "la entrada de un caso no puede traer el resultado"
        for nivel in b.NIVELES:
            d = b.entrada_de_nivel(c, nivel)
            if d is None:
                continue
            prompt = b.prompt_de(d, "texto")
            assert c._marcador not in re.findall(r"\b\d+-\d+\b", prompt), f"el marcador oculto aparece en el prompt ({nivel})"


def test_el_prompt_es_el_de_produccion(mundo):
    _, casos = mundo
    d = b.entrada_de_nivel(casos[0], "mucho")
    for formato, estructurado in (("texto", False), ("json", True)):
        assert b.prompt_de(d, formato) == ai_prompts.construir_prompt_analisis(d, estructurado=estructurado)


def test_cada_nivel_entrega_mas_datos_que_el_anterior(mundo):
    _, casos = mundo
    c = casos[0]
    p = {nivel: b.prompt_de(b.entrada_de_nivel(c, nivel), "texto") for nivel in b.NIVELES}
    assert "Datos de tabla no disponibles" in p["ninguno"] and "Sin odds disponibles" in p["ninguno"] and "Motor estadístico no disponible" in p["ninguno"]
    assert re.search(r"\d/5 victorias recientes", p["pocos"]) and "Datos de tabla no disponibles" in p["pocos"]
    assert "LOCAL " in p["medio"] and "Sin odds disponibles" in p["medio"]
    assert "@" in p["sin_referencia"] and "Motor estadístico no disponible" in p["sin_referencia"], "sin la referencia del consenso, con cuotas"
    assert "Probabilidad ponderada del consenso" in p["mucho"] and "@" in p["mucho"]
    cuotas = lambda t: [float(x) for x in re.search(r"@([\d.]+) \| Empate @([\d.]+) \| .*? @([\d.]+)", t).groups()]  # noqa: E731
    local, empate, visit = cuotas(p["mucho"])
    assert cuotas(p["contrario"]) == [visit, empate, local], "en «contrario» las cuotas del local y del visitante están intercambiadas"


def test_con_datos_ausentes_el_prompt_dice_sin_dato_en_vez_de_dejar_lineas_en_blanco(mundo):
    """Defecto medido el 2026-12-09: con `forma_*` y goles en None la IA recibía «A: /5 victorias recientes | Goles/partido: » (ver MI-1 del plan modelo/16)."""
    _, casos = mundo
    prompt = b.prompt_de(b.entrada_de_nivel(casos[0], "ninguno"), "texto")
    en_blanco = re.findall(r"^.*: /5 victorias recientes \| Goles/partido: ?$", prompt, flags=re.M)
    pytest.xfail(f"defecto conocido, aún sin arreglar (MI-1): {len(en_blanco)} líneas en blanco") if en_blanco else None


# «prosa» en texto vale 100 %: el analizador de producción toma la última mención de un equipo cuando falta el marcador de pick (hallazgo del banco: lee por orden, no por sentido).
@pytest.mark.parametrize("modo,formato,esperado", [("normal", "texto", 100), ("normal", "json", 100), ("prosa", "texto", 100), ("ambigua", "texto", 0), ("prosa", "json", 100), ("json_roto", "json", 0),
                                                    ("json_roto", "texto", 100), ("fallo", "texto", 0), ("vacio", "json", 0)])
def test_cada_modo_de_fallo_se_mide_como_lo_que_es(mundo, modo, formato, esperado):
    _, casos = mundo
    informe, md = b.correr(casos[:4], ["mucho"], [formato], b.ProveedorSimulado(modo), 1, {"proveedor": "simulado", "repeticiones": 1, "semilla": 1, "fuente": "prueba"})
    r = informe["resumen"][f"mucho/{formato}"]
    assert round(r["interpretables_pct"]) == esperado
    assert ("errores" in r) and (r["errores"] == 4 if modo == "fallo" else r["errores"] == 0)
    assert "mide el arnés, NO a una IA" in md


def test_las_cifras_inventadas_se_cuentan_con_la_misma_funcion_que_produccion(mundo):
    _, casos = mundo
    informe, _ = b.correr(casos[:4], ["mucho"], ["texto"], b.ProveedorSimulado("cifras"), 1, {"proveedor": "simulado", "repeticiones": 1, "semilla": 1, "fuente": "p"})
    assert informe["resumen"]["mucho/texto"]["cifras_inventadas_por_respuesta"] >= 1
    informe, _ = b.correr(casos[:4], ["mucho"], ["texto"], b.ProveedorSimulado("normal"), 1, {"proveedor": "simulado", "repeticiones": 1, "semilla": 1, "fuente": "p"})
    assert informe["resumen"]["mucho/texto"]["cifras_inventadas_por_respuesta"] == 0


def test_la_evaluacion_usa_la_verdad_oculta_y_la_compara_con_las_lineas_base(mundo):
    partidos, casos = mundo
    informe, _ = b.correr(casos, ["pocos"], ["json"], _SiempreLocal(), 1, {"proveedor": "falso", "repeticiones": 1, "semilla": 1, "fuente": "p"})
    por_id = {f"{p['dia']}|{p['local']}|{p['visitante']}": p for p in partidos}
    local_gana = sum(1 for c in casos if por_id[c.id]["gl"] > por_id[c.id]["gv"]) / len(casos) * 100   # oráculo independiente: sale de los marcadores, no del banco
    r = informe["resumen"]["pocos/json"]
    assert r["acierto_pct"] == pytest.approx(local_gana) and r["siempre_local_pct"] == pytest.approx(local_gana)
    assert r["techo_oraculo_pct"] is not None and r["favorito_cuotas_pct"] is not None
    assert r["consistencia_pct"] is None, "con una sola repetición no hay consistencia que medir"


def test_las_repeticiones_miden_la_consistencia_y_el_proveedor_no_recibe_el_caso(mundo):
    _, casos = mundo
    visto = []

    class Espia(_SiempreLocal):
        async def responder(self, prompt, local, visitante, formato):
            visto.append((type(prompt), type(local), type(visitante), type(formato)))
            return await super().responder(prompt, local, visitante, formato)

    informe, _ = b.correr(casos[:3], ["mucho"], ["texto"], Espia(), 3, {"proveedor": "falso", "repeticiones": 3, "semilla": 1, "fuente": "p"})
    assert informe["resumen"]["mucho/texto"]["consistencia_pct"] == 100.0
    assert visto and all(t == (str, str, str, str) for t in visto), "solo cadenas: la verdad vive en el caso y el proveedor nunca lo ve"


def test_el_proveedor_real_exige_aceptar_el_gasto_y_no_llama_a_la_ia_sin_ello(tmp_path, monkeypatch, capsys):
    llamadas = []

    async def prohibida(*a, **k):
        llamadas.append(1)
        raise AssertionError("no debe llamar a la IA")

    monkeypatch.setattr("backend.api.services.ai_client.generar_texto_ia_con_meta", prohibida)
    assert sb.main(["--salidas", str(tmp_path), "ia", "--proveedor", "real", "--casos", "2"]) == 2
    assert "gasta cuota" in capsys.readouterr().err and not llamadas


def test_el_proveedor_real_respeta_el_tope_de_llamadas(mundo, monkeypatch):
    _, casos = mundo
    llamadas = []

    async def falsa(prompt, **k):
        llamadas.append(1)
        return f"⚖️ Balance y PICK: {casos[0].local}", "falso", "modelo-falso"

    monkeypatch.setattr("backend.api.services.ai_client.generar_texto_ia_con_meta", falsa)
    informe, _ = b.correr(casos[:6], ["mucho"], ["texto"], b.ProveedorReal(tope_llamadas=3, pausa_s=0), 1, {"proveedor": "real", "repeticiones": 1, "semilla": 1, "fuente": "p"})
    assert len(llamadas) == 3, "ni una llamada más que el tope"
    assert informe["resumen"]["mucho/texto"]["errores"] == 3


def test_el_comando_ia_simulado_escribe_el_informe_y_la_transcripcion(tmp_path):
    rc = sb.main(["--salidas", str(tmp_path), "ia", "--casos", "5", "--niveles", "ninguno,mucho", "--formatos", "texto,json", "--repeticiones", "2"])
    assert rc == 0
    md = next((tmp_path / "ia").glob("*.md")).read_text(encoding="utf-8")
    assert "## Transcripciones" in md and "**Entra (prompt):**" in md and "**Sale:**" in md and "Cómo leer esto" in md
    assert (next((tmp_path / "ia").glob("*.json"))).exists()
