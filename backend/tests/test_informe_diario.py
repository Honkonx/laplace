"""Informe de fin de día (AUT-13): aciertos, log loss y RPS por fuente, referencias del día, acuerdos y desacuerdos entre fuentes y pendientes. Las cifras esperadas se calcularon a mano, aparte del código."""
from __future__ import annotations

import math

import pytest

from backend.api.db import analisis_repo
from backend.api.models.predicciones import AnalisisComparativo
from backend.api.services import informe_diario as inf
from backend.api.services import laboratorio_pronosticos as lab

FECHA = "2999-01-01"
# partido: (liga, local, visitante, goles reales)
PARTIDOS = {"P1": ("Liga Uno", "A1", "B1", (2, 0)), "P2": ("Liga Uno", "A2", "B2", (1, 1)), "P3": ("Liga Dos", "A3", "B3", (0, 1)), "P4": ("Liga Dos", "A4", "B4", (3, 1))}
PICKS_MODELO = {"P1": ("Local", (0.6, 0.2, 0.2)), "P2": ("Local", (0.5, 0.3, 0.2)), "P3": ("Visitante", (0.2, 0.2, 0.6)), "P4": ("Local", (0.5, 0.3, 0.2))}
PICKS_IA = {"P1": ("local", (0.4, 0.3, 0.3)), "P2": ("empate", (0.3, 0.4, 0.3)), "P3": ("local", (0.5, 0.3, 0.2)), "P4": ("visitante", (0.3, 0.3, 0.4))}


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


def _guardar(db, codigo, pid, pick, probs, fuente):
    liga, local, visita, _ = PARTIDOS[pid]
    lab.registrar_pronostico(db, experimento_codigo=codigo, partido_id=pid, fecha_partido=FECHA, local=local, visitante=visita, liga=liga, fuente=fuente, variante=codigo,
                             corte_datos_en="2026-11-01T00:00:00", hora_kickoff=f"{FECHA}T20:00:00", pick=pick, prob_local=probs[0], prob_empate=probs[1], prob_visitante=probs[2],
                             goles_local_esperados=1.4, goles_visitante_esperados=1.1)


@pytest.fixture()
def dia(db):
    for pid in PARTIDOS:
        _guardar(db, "laplace_modelo", pid, *PICKS_MODELO[pid], fuente="laplace")
        _guardar(db, "ia_simple", pid, *PICKS_IA[pid], fuente="ia:groq")
    for pid, (_l, _lo, _vi, (gl, gv)) in PARTIDOS.items():
        lab.evaluar_partido(db, partido_id=pid, goles_local=gl, goles_visitante=gv)
    for pid, pick in (("P1", "Local"), ("P2", "Local")):                       # el consenso del bot solo analizó dos
        liga, local, visita, _ = PARTIDOS[pid]
        analisis_repo.guardar_comparativo(db, partido_id=pid, local=local, visitante=visita, liga=liga, pick_final=pick, pick_python=pick)
    db.commit()
    return db


def test_los_aciertos_el_log_loss_y_el_rps_de_una_fuente_coinciden_con_el_calculo_a_mano(dia):
    r = inf.generar(dia, FECHA)["fuentes"]["laplace_modelo"]
    assert (r["cubiertos"], r["cerrados"], r["pendientes"], r["aciertos"]) == (4, 4, 0, 3)
    assert r["log_loss"] == pytest.approx((-math.log(0.6) - math.log(0.3) - math.log(0.6) - math.log(0.5)) / 4, abs=1e-4)
    assert r["rps"] == pytest.approx(0.1225, abs=1e-4)
    assert r["ic95_acierto"] is not None and r["goles"]["n"] == 4


def test_la_ia_se_rotula_como_referencia_y_se_mide_igual(dia):
    r = inf.generar(dia, FECHA)["fuentes"]["ia_simple"]
    assert "referencia" in r["nombre"].lower() and r["aciertos"] == 2 and r["cerrados"] == 4


def test_las_referencias_del_dia_son_siempre_local_y_la_tasa_base(dia):
    ref = inf.generar(dia, FECHA)["referencias"]
    assert ref["siempre_local"] == 2 and ref["partidos_cerrados"] == 4
    assert ref["tasa_base"] == {"local": 0.5, "empate": 0.25, "visitante": 0.25}
    assert ref["log_loss_tasa_base"] == pytest.approx((2 * -math.log(0.5) + 2 * -math.log(0.25)) / 4, abs=1e-4)


def test_los_acuerdos_dicen_cuando_coinciden_y_quien_acierta_cuando_difieren(dia):
    par = next(p for p in inf.generar(dia, FECHA)["acuerdos"] if (p["a"], p["b"]) == ("laplace_modelo", "ia_simple"))
    assert (par["en_comun"], par["coinciden"], par["difieren"], par["acierta_a"], par["acierta_b"], par["ninguno"]) == (4, 1, 3, 2, 1, 0)


def test_el_consenso_del_bot_entra_con_sus_dos_partidos(dia):
    r = inf.generar(dia, FECHA)["fuentes"]["consenso_bot"]
    assert (r["cubiertos"], r["cerrados"], r["aciertos"]) == (2, 2, 1) and r["log_loss"] is None      # sin probabilidades guardadas: solo aciertos


def test_un_partido_sin_resultado_queda_pendiente_y_no_cuenta_como_acierto_ni_fallo(db):
    _guardar(db, "laplace_modelo", "P1", "Local", (0.6, 0.2, 0.2), fuente="laplace")
    db.commit()
    informe = inf.generar(db, FECHA)
    f = informe["fuentes"]["laplace_modelo"]
    assert informe["partidos_pendientes"] == 1 and f["cerrados"] == 0 and f["pendientes"] == 1 and f["acierto"] is None


def test_un_dia_sin_nada_devuelve_un_informe_vacio_que_lo_dice(db):
    informe = inf.generar(db, "2999-02-02")
    assert informe["partidos_con_pronostico"] == 0 and informe["fuentes"] == {} and "no hubo pronósticos" in inf.texto(informe)


def test_con_pocos_partidos_el_informe_no_concluye_nada(dia):
    assert "no se concluye" in inf.generar(dia, FECHA)["lectura"]


def test_el_texto_cabe_en_telegram_y_nombra_a_cada_fuente(dia):
    texto = inf.texto(inf.generar(dia, FECHA))
    assert len(texto) < 3500 and "Modelo propio Laplace" in texto and "Pronóstico simple API" in texto and "Difieren" in texto


# ───────────────────────────────────────── entrega (AUT-14)
def _preparar_job(monkeypatch, fabrica):
    import backend.api.jobs_programados as jp
    from backend.api.core.config import settings
    from backend.api.services import telegram_client

    enviados: list[str] = []

    async def enviar(client, chat_id, texto, **kw):
        enviados.append(texto)
        return True

    monkeypatch.setattr(jp, "SessionLocal", fabrica)
    monkeypatch.setattr(telegram_client, "enviar_mensaje", enviar)
    monkeypatch.setattr(settings, "SPORTS_ADMIN_ID", "1")
    return jp, enviados


def test_el_job_calcula_guarda_manda_y_registra_su_corrida(base_migrada, monkeypatch):
    import asyncio
    from datetime import datetime
    from zoneinfo import ZoneInfo

    fabrica = base_migrada("head")
    jp, enviados = _preparar_job(monkeypatch, fabrica)
    hoy = datetime.now(ZoneInfo("America/Santiago")).strftime("%Y-%m-%d")
    with fabrica() as s:
        lab.asegurar_experimentos_base(s)
        lab.registrar_pronostico(s, experimento_codigo="laplace_modelo", partido_id="J1", fecha_partido=hoy, local="X", visitante="Y", liga="L", fuente="laplace", variante="laplace_modelo",
                                 corte_datos_en="2026-11-01T00:00:00", hora_kickoff="2999-01-01T20:00:00", pick="Local", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2)
        s.commit()
    asyncio.run(jp._job_informe_diario(0))
    assert len(enviados) == 1 and "Informe del " + hoy in enviados[0]
    with fabrica() as s:
        from backend.api.models.scheduler import SchedulerRun

        run = s.query(SchedulerRun).filter_by(job_name="informe_diario").one()
        assert run.ok is True and hoy in (run.detalle or "")


def test_sin_pronosticos_ese_dia_no_se_manda_nada_pero_la_corrida_queda_registrada(base_migrada, monkeypatch):
    import asyncio

    fabrica = base_migrada("head")
    jp, enviados = _preparar_job(monkeypatch, fabrica)
    asyncio.run(jp._job_informe_diario(1))
    assert enviados == []
    with fabrica() as s:
        from backend.api.models.scheduler import SchedulerRun

        assert s.query(SchedulerRun).filter_by(job_name="informe_diario", ok=True).count() == 1


def test_el_endpoint_devuelve_el_informe_y_su_texto_y_valida_la_fecha(dia):
    from fastapi.testclient import TestClient

    from backend.api.core.auth_deps import requerir_admin
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield dia)
    app.dependency_overrides[requerir_admin] = lambda: {"rol": "admin", "sub": "carla"}
    try:
        c = TestClient(app)
        ok = c.get(f"/api/v1/ops/informe-diario?fecha={FECHA}").json()
        assert ok["informe"]["partidos_cerrados"] == 4 and "Informe del " + FECHA in ok["texto"]
        assert c.get("/api/v1/ops/informe-diario?fecha=ayer").status_code == 422
    finally:
        app.dependency_overrides.clear()


# ───────────────────────────────────────── cobertura del día (AUT-8)
def test_la_cobertura_dice_cuantos_partidos_del_dia_hay_y_cuantos_pronostico_cada_fuente(dia):
    from backend.api.models.partidos import PartidoDia

    for i, pid in enumerate(("P1", "P2", "P3", "P4", "P6", "P7")):
        dia.add(PartidoDia(fecha=FECHA, match_id=pid, liga_nombre="Liga Uno", local=f"L{i}", visitante=f"V{i}", hora_chile="20:00", status="scheduled"))
    dia.commit()
    informe = inf.generar(dia, FECHA)
    assert informe["partidos_del_dia"] == 6
    assert informe["fuentes"]["laplace_modelo"]["cobertura"] == pytest.approx(4 / 6, abs=1e-3)       # 4 de los 6 partidos del día
    assert informe["fuentes"]["consenso_bot"]["cobertura"] == pytest.approx(2 / 6, abs=1e-3)
    assert "pronosticó 4 de 6" in inf.texto(informe) or "4 de 6" in inf.texto(informe)


def test_sin_partidos_en_la_agenda_la_cobertura_no_inventa_un_porcentaje(dia):
    informe = inf.generar(dia, FECHA)
    assert informe["partidos_del_dia"] == 0 and informe["fuentes"]["laplace_modelo"]["cobertura"] is None


def test_el_consenso_del_bot_se_cruza_por_nombres_cuando_su_id_de_partido_es_otro(dia):
    """Ensayo del 2026-11-24: el análisis del bot usa el id de LiveScore y el laboratorio el de la agenda; con el cruce solo por id el bot cubría 1 de 36 partidos."""
    for pid, pick in (("P3", "Visitante"), ("P4", "Local")):
        liga, local, visita, _ = PARTIDOS[pid]
        analisis_repo.guardar_comparativo(dia, partido_id=f"otro-{pid}", local=local.upper(), visitante=f" {visita} ", liga=liga, pick_final=pick, pick_python=pick)
    dia.query(AnalisisComparativo).filter(AnalisisComparativo.partido_id.like("otro-%")).update({"fecha": FECHA})   # el día del análisis cae junto al del partido
    dia.commit()
    r = inf.generar(dia, FECHA)["fuentes"]["consenso_bot"]
    assert (r["cubiertos"], r["cerrados"], r["aciertos"]) == (4, 4, 3)   # P1 y P2 por id, P3 y P4 por nombres; a mano: acierta P1, P3 y P4, P2 fue empate
