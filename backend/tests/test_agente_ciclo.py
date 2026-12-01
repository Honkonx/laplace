"""El ciclo autónomo del agente: etapas, tope de IA, vigilancia, memoria, recorrido por el orquestador y avisos del coordinador."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

from backend.api.core.config import settings
from backend.api.models.agent_runtime import AgentEvent, AgentMemory, AgentTask
from backend.api.models.partidos import PartidoDia
from backend.api.models.predicciones import PronosticoExperimental
from backend.api.services import agente_ciclo as ac, laboratorio_pronosticos as lab, ops_coordinador as oc, ops_senales, task_orchestrator as to

AHORA = datetime(2026, 11, 17, 15, 0)     # 12:00 en Chile


@pytest.fixture(autouse=True)
def _ia_del_ciclo_activa(monkeypatch):
    """La etapa de IA se omite si estas dos banderas valen falso, y salen del `.env` de cada máquina: en un Debian recién instalado estas pruebas daban 0 hipótesis (plan A, DEB-3).
    Aquí se activan a propósito; la prueba que quiere la IA apagada las baja ella misma."""
    monkeypatch.setattr(settings, "LAB_IA_SIMPLE_ACTIVA", True)
    monkeypatch.setattr(settings, "AGENT_IA_ACTIVA", True)


@pytest.fixture()
def fabrica(base_migrada):
    return base_migrada("head")


@pytest.fixture()
def db(fabrica):
    s = fabrica()
    lab.asegurar_experimentos_base(s)
    s.commit()
    yield s
    s.close()


def _modelo(db, pid, local="A", visita="B", fecha=None):
    fecha = fecha or (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%d")      # siempre futuro: con una fecha fija la prueba falla en cuanto pasa la hora del partido
    lab.registrar_pronostico(db, experimento_codigo="laplace_modelo", partido_id=pid, fecha_partido=fecha, local=local, visitante=visita, liga="Chile", fuente="t", variante="laplace_modelo",
                             corte_datos_en="2026-11-17T00:00:00", hora_kickoff=f"{fecha}T21:00:00", prob_local=0.5, prob_empate=0.3, prob_visitante=0.2)
    db.commit()


def _fake_ia(llamadas):
    async def generar(local, visitante, liga):
        llamadas.append((local, visitante))
        return {"pick": "local", "prob_local": 0.5, "prob_empate": 0.3, "prob_visitante": 0.2}, "{}", "proveedor-x", "modelo-x"
    return generar


# ───────────────────────────────────────── vigilancia (función pura)
def test_un_ciclo_sin_problemas_sale_ok():
    r = ac.evaluar_ciclo({"descubrir": {"manana": 5, "sin_partidos_manana": False}, "verificar": {"atrasadas": 0}, "analizar_ia": {"generadas": 2, "errores": 0}})
    assert r == {"estado": "ok", "problemas": []}


def test_si_falta_mañana_o_hay_verificaciones_atrasadas_o_la_ia_no_responde_es_parcial():
    assert ac.evaluar_ciclo({"descubrir": {"sin_partidos_manana": True}})["estado"] == "parcial"
    r = ac.evaluar_ciclo({"verificar": {"atrasadas": settings.OPS_ATRASADAS_AVISO}})
    assert r["estado"] == "parcial" and "verificaciones atrasadas" in r["problemas"][0]
    assert ac.evaluar_ciclo({"analizar_ia": {"errores": 2, "generadas": 0}})["estado"] == "parcial"
    assert ac.evaluar_ciclo({"analizar_ia": {"errores": 1, "generadas": 1}})["estado"] == "ok"      # una falla suelta con otra hipótesis buena no alarma


def test_una_etapa_que_falla_hace_fallar_el_ciclo():
    r = ac.evaluar_ciclo({"verificar": {"error": "RuntimeError: sin red"}, "descubrir": {}})
    assert r["estado"] == "fallo" and "verificar: falló" in r["problemas"][0]


# ───────────────────────────────────────── etapas
def test_descubrir_cuenta_lo_que_el_bot_ya_conoce_sin_gastar_cuota(db):
    for i, (fecha, liga) in enumerate([("2026-11-17", "L1"), ("2026-11-17", "L1"), ("2026-11-18", "L2"), ("2026-11-25", "L3")]):
        db.add(PartidoDia(fecha=fecha, match_id=f"M{i}", liga_nombre=liga, local="A", visitante="B", status="scheduled"))
    db.add(PartidoDia(fecha="2026-11-17", match_id="X", liga_nombre="L9", status="finished"))
    db.commit()
    r = asyncio.run(ac.etapa_descubrir(db, AHORA))
    assert r == {"partidos": 3, "ligas": 2, "hoy": 2, "manana": 1, "sin_partidos_manana": False}


def test_descubrir_avisa_si_no_hay_nada_para_mañana(db):
    db.add(PartidoDia(fecha="2026-11-17", match_id="M1", liga_nombre="L1", local="A", visitante="B", status="scheduled"))
    db.commit()
    assert asyncio.run(ac.etapa_descubrir(db, AHORA))["sin_partidos_manana"] is True


def test_pronosticar_delega_en_el_laboratorio_y_devuelve_su_resumen(db, monkeypatch):
    monkeypatch.setattr(lab, "registrar_proximos", lambda d: {"candidatos": 4, "registrados": 3, "sin_cobertura": 1})
    assert asyncio.run(ac.etapa_pronosticar(db)) == {"candidatos": 4, "registrados": 3, "sin_cobertura": 1}


def test_la_ia_analiza_solo_lo_que_el_modelo_cubre_y_respeta_el_tope_por_ciclo(db, monkeypatch):
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_CICLO", 2)
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_DIA", 12)
    for i in range(3):
        _modelo(db, f"P{i}", local=f"L{i}", visita=f"V{i}")
    llamadas: list = []
    r = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=AHORA))
    assert r["generadas"] == 2 and len(llamadas) == 2
    assert db.query(PronosticoExperimental).filter_by(variante="ia_simple").count() == 2
    # idempotente: la segunda pasada toma el que falta y no repite los ya analizados
    r2 = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=AHORA))
    assert r2["generadas"] == 1 and db.query(PronosticoExperimental).filter_by(variante="ia_simple").count() == 3
    assert asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=AHORA))["generadas"] == 0     # ya no queda ninguno


def test_la_ia_no_gasta_su_cupo_en_partidos_que_ya_empezaron(db, monkeypatch):
    """Día de prueba 2026-11-23: el ciclo elegía por fecha los partidos ya empezados; el laboratorio los rechazaba («el corte de datos debe ser anterior al inicio»), no se guardaban,
    volvían a elegirse en cada ciclo y le quitaban el cupo (2 por ciclo) a los que sí estaban por jugarse."""
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_CICLO", 2)
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_DIA", 12)
    ahora = datetime(2026, 11, 17, 15, 0)                      # 15:00 UTC
    _modelo(db, "EMPEZADO1", local="Ya1", visita="Ya1b", fecha="2026-11-17")      # su hora de inicio (21:00) es posterior...
    db.query(PronosticoExperimental).filter_by(partido_id="EMPEZADO1").update({"hora_kickoff": "2026-11-17T12:00:00"})     # ...pero este empezó a las 12:00 UTC
    _modelo(db, "EMPEZADO2", local="Ya2", visita="Ya2b", fecha="2026-11-17")
    db.query(PronosticoExperimental).filter_by(partido_id="EMPEZADO2").update({"hora_kickoff": "2026-11-17T13:30:00"})
    _modelo(db, "FUTURO1", local="Fu1", visita="Fu1b")                             # fecha futura real: falta mucho para su inicio
    db.commit()
    llamadas: list = []
    r = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=ahora))
    assert llamadas == [("Fu1", "Fu1b")] and r["generadas"] == 1 and r["errores"] == 0


def test_la_ia_respeta_el_tope_diario(db, monkeypatch):
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_CICLO", 5)
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_DIA", 1)
    for i in range(3):
        _modelo(db, f"P{i}")
    hoy = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d")
    llamadas: list = []
    r = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=datetime.now(timezone.utc).replace(tzinfo=None)))
    assert r["generadas"] == 1
    r2 = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=datetime.now(timezone.utc).replace(tzinfo=None)))
    assert r2["generadas"] == 0 and r2["cupo_agotado"] is True and len(llamadas) == 1 and hoy


def test_si_la_ia_esta_apagada_la_etapa_se_omite_y_no_llama_a_nadie(db, monkeypatch):
    monkeypatch.setattr(settings, "LAB_IA_SIMPLE_ACTIVA", False)
    _modelo(db, "P1")
    llamadas: list = []
    r = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=AHORA))
    assert r["omitida"] is True and llamadas == []


def test_si_la_ia_falla_se_cuenta_el_error_y_el_ciclo_sigue(db, monkeypatch):
    from backend.api.services.ai_client import AnalisisIAError

    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_CICLO", 2)
    _modelo(db, "P1")
    _modelo(db, "P2")

    async def cae(*a, **k):
        raise AnalisisIAError("ningún proveedor responde")

    r = asyncio.run(ac.etapa_analizar_ia(db, generar=cae, ahora=AHORA))
    assert r["generadas"] == 0 and r["errores"] == 2
    assert db.query(PronosticoExperimental).filter_by(variante="ia_simple").count() == 0


def test_una_hipotesis_invalida_no_se_guarda(db):
    _modelo(db, "P1")

    async def mala(*a, **k):
        return {"pick": "ganará el mejor"}, "{}", "p", "m"

    r = asyncio.run(ac.etapa_analizar_ia(db, generar=mala, ahora=AHORA))
    assert r["generadas"] == 0 and r["errores"] == 1


def test_seguir_reconstruye_cada_pocas_horas_y_no_en_cada_ciclo(db, monkeypatch):
    from backend.api.ml.laplace import estado_vivo

    monkeypatch.setattr(settings, "ESTADO_VIVO_AUTOMATICO", True)
    monkeypatch.setattr(settings, "AGENTE_CICLO_SEGUIR_HORAS", 6)
    veces = []
    monkeypatch.setattr(estado_vivo, "reconstruir", lambda d: veces.append(1) or {"equipos": 8})
    assert asyncio.run(ac.etapa_seguir(db, AHORA))["reconstruido"] is True
    assert asyncio.run(ac.etapa_seguir(db, AHORA + timedelta(hours=1)))["omitida"] is True
    assert asyncio.run(ac.etapa_seguir(db, AHORA + timedelta(hours=7)))["reconstruido"] is True
    assert len(veces) == 2


def test_seguir_se_omite_si_el_estado_vivo_automatico_esta_apagado(db, monkeypatch):
    monkeypatch.setattr(settings, "ESTADO_VIVO_AUTOMATICO", False)
    assert asyncio.run(ac.etapa_seguir(db, AHORA))["omitida"] is True


def test_una_etapa_desconocida_se_rechaza(db):
    with pytest.raises(ValueError):
        asyncio.run(ac.ejecutar_etapa(db, "borrar_todo"))


# ───────────────────────────────────────── memoria y estado
def test_la_memoria_guarda_un_registro_por_dia_y_acumula(db):
    res = {"descubrir": {"partidos": 11, "ligas": 6}, "pronosticar": {"registrados": 3}, "analizar_ia": {"generadas": 2}, "verificar": {"final": 4}}
    ev = {"estado": "ok", "problemas": []}
    ac.guardar_memoria(db, res, ev, AHORA)
    ac.guardar_memoria(db, {**res, "pronosticar": {"registrados": 1}}, {"estado": "parcial", "problemas": ["x"]}, AHORA + timedelta(minutes=30))
    filas = db.query(AgentMemory).filter_by(scope="sistema", kind="ciclo").all()
    assert len(filas) == 1 and filas[0].topic_key == "ciclo:2026-11-17" and filas[0].owner_id is None
    acum = json.loads(filas[0].metadata_json)
    assert acum == {"ciclos": 2, "pronosticos_nuevos": 4, "hipotesis_ia": 4, "verificados": 8, "ciclos_con_problemas": 1}
    assert "estado parcial" in filas[0].content and "11 partidos conocidos en 6 ligas" in filas[0].content


def test_cerrar_ciclo_deja_el_estado_que_lee_el_coordinador(db):
    r = ac.cerrar_ciclo(db, {"verificar": {"error": "boom"}}, AHORA)
    assert r["estado"] == "fallo"
    s = ops_senales._ciclo(db, AHORA + timedelta(minutes=45))
    assert s["estado"] == "fallo" and s["edad_min"] == 45 and "verificar: falló" in s["problemas"][0]
    assert ops_senales._ciclo(db, AHORA) is not None


def test_sin_ciclos_previos_la_señal_es_none(db):
    assert ops_senales._ciclo(db, AHORA) is None


# ───────────────────────────────────────── recorrido por el orquestador de tareas
def test_el_agente_reparte_las_cinco_etapas_como_tareas_y_una_que_falla_no_detiene_a_las_demas(fabrica, monkeypatch):
    monkeypatch.setattr(to, "SessionLocal", fabrica)
    ejecutadas: list[str] = []

    def etapa(nombre, salida):
        async def f(db, *a, **k):
            ejecutadas.append(nombre)
            return salida
        return f

    async def verificar_cae(db, *a, **k):
        ejecutadas.append("verificar")
        raise RuntimeError("la fuente no responde")

    monkeypatch.setattr(ac, "etapa_descubrir", etapa("descubrir", {"partidos": 9, "ligas": 3, "sin_partidos_manana": False}))
    monkeypatch.setattr(ac, "etapa_pronosticar", etapa("pronosticar", {"registrados": 2}))
    monkeypatch.setattr(ac, "etapa_bot", etapa("bot", {"analizados": 3, "errores": 0}))
    monkeypatch.setattr(ac, "etapa_analizar_ia", etapa("analizar_ia", {"generadas": 1, "errores": 0}))
    monkeypatch.setattr(ac, "etapa_verificar", verificar_cae)
    monkeypatch.setattr(ac, "etapa_seguir", etapa("seguir", {"omitida": True}))
    resumen = to.ciclo_agente()
    assert ejecutadas == ["descubrir", "pronosticar", "bot", "analizar_ia", "verificar", "seguir"]      # en orden y las seis, aunque una falle
    assert resumen["estado"] == "fallo" and "verificar: falló" in resumen["problemas"][0]
    with fabrica() as s:
        madre = s.query(AgentTask).filter_by(kind="agent.ciclo").one()
        hijos = s.query(AgentTask).filter_by(parent_id=madre.id).order_by(AgentTask.creado_en).all()
        assert madre.status == "failed" and [h.status for h in hijos].count("succeeded") == 5 and [h.status for h in hijos].count("failed") == 1
        tipos = [e.event_type for e in s.query(AgentEvent).all()]
        assert tipos.count("ciclo.delegada") == 6 and "ciclo.iniciado" in tipos and "ciclo.terminado" in tipos
        assert s.query(AgentMemory).filter_by(kind="ciclo").count() == 1


def test_un_ciclo_sano_termina_ok_y_la_tarea_madre_queda_succeeded(fabrica, monkeypatch):
    monkeypatch.setattr(to, "SessionLocal", fabrica)

    def fija(salida):
        async def f(db, *a, **k):
            return salida
        return f

    monkeypatch.setattr(ac, "etapa_descubrir", fija({"partidos": 9, "ligas": 3, "manana": 4, "sin_partidos_manana": False}))
    monkeypatch.setattr(ac, "etapa_pronosticar", fija({"registrados": 2}))
    monkeypatch.setattr(ac, "etapa_bot", fija({"analizados": 3, "errores": 0}))
    monkeypatch.setattr(ac, "etapa_analizar_ia", fija({"generadas": 2, "errores": 0}))
    monkeypatch.setattr(ac, "etapa_verificar", fija({"revisadas": 5, "final": 2, "atrasadas": 0}))
    monkeypatch.setattr(ac, "etapa_seguir", fija({"reconstruido": True}))
    assert to.ciclo_agente()["estado"] == "ok"
    with fabrica() as s:
        assert s.query(AgentTask).filter_by(kind="agent.ciclo").one().status == "succeeded"


def test_los_tipos_internos_del_ciclo_no_se_pueden_pedir_desde_fuera(fabrica, monkeypatch):
    monkeypatch.setattr(to, "SessionLocal", fabrica)
    monkeypatch.setattr(settings, "AGENT_LOCAL_EXECUTOR", False)
    for tipo in ("agent.ciclo", "ciclo.etapa"):
        with pytest.raises(ValueError, match="no permitido"):
            to.crear_tarea("u1", tipo, {"etapa": "verificar"})
    assert tipo in to.TASK_KINDS_INTERNOS and not (to.TASK_KINDS & to.TASK_KINDS_INTERNOS)
    with fabrica() as s:
        assert s.query(AgentTask).count() == 0            # ni se creó la tarea


def test_aunque_alguien_lograra_crear_una_etapa_solo_la_ejecuta_el_agente_del_sistema(fabrica, monkeypatch):
    monkeypatch.setattr(to, "SessionLocal", fabrica)
    llamadas = []

    async def etapa(db, *a, **k):
        llamadas.append(1)
        return {"ok": True}

    monkeypatch.setattr(ac, "etapa_verificar", etapa)
    with fabrica() as s:
        s.add(AgentTask(id="intruso", user_id="persona-cualquiera", kind="ciclo.etapa", status="queued", input_json=json.dumps({"etapa": "verificar"}), output_json="{}", creado_en="2026-11-17T12:00:00Z", max_attempts=1, timeout_seconds=60))
        s.commit()
    to._ejecutar("intruso")
    with fabrica() as s:
        fila = s.get(AgentTask, "intruso")
        assert fila.status == "failed" and "solo las ejecuta el agente del sistema" in fila.error
    assert llamadas == []                                   # la etapa nunca corrió


def test_la_tarea_madre_del_ciclo_no_se_ejecuta_desde_la_cola(fabrica, monkeypatch):
    monkeypatch.setattr(to, "SessionLocal", fabrica)
    with fabrica() as s:
        s.add(AgentTask(id="madre", user_id=ac.USUARIO, kind="agent.ciclo", status="queued", input_json="{}", output_json="{}", creado_en="2026-11-17T12:00:00Z", max_attempts=1, timeout_seconds=60))
        s.commit()
    to._ejecutar("madre")
    with fabrica() as s:
        fila = s.get(AgentTask, "madre")
        assert fila.status == "failed" and "trabajo programado" in fila.error


# ───────────────────────────────────────── el coordinador mira el ciclo
def _senales(ciclo, automatico=None):
    s = {"latido": {"edad_s": 5}, "esquema": {"al_dia": True}, "scheduler": {"corriendo": True, "trabajos": []}, "verificacion": {"atrasadas": 0}, "cuotas": {}, "fuentes": [], "breakers": {}, "ia": {"fuera": {}},
         "modelo": {"cadena": {"ok": True}, "deriva": {"alarma": False}}, "recursos": {"disco_libre_gb": 200}, "ciclo": ciclo}
    if automatico is not None:
        s["automatico"] = automatico
    return s


def test_el_coordinador_avisa_segun_como_salio_el_ciclo():
    claves = lambda c, a=None: {h.clave: h for h in oc.evaluar(_senales(c, a))}      # noqa: E731
    assert "ciclo_agente" not in claves({"estado": "ok", "edad_min": 10, "problemas": []})
    assert claves({"estado": "fallo", "edad_min": 10, "problemas": ["verificar: falló"]})["ciclo_agente"].nivel == "critico"
    assert claves({"estado": "parcial", "edad_min": 10, "problemas": ["sin partidos"]})["ciclo_agente"].nivel == "aviso"
    assert "ciclo_agente_parado" in claves({"estado": "ok", "edad_min": settings.AGENTE_CICLO_MAX_SIN_CICLO_MIN + 1, "problemas": []})
    assert "ciclo_agente" not in claves(None)                                           # nunca corrió: sin dato no se alarma
    assert "ciclo_agente" not in claves({"estado": "fallo", "edad_min": 10, "problemas": ["x"]}, {"activo": False})   # en pausa a propósito, no se avisa del ciclo


def test_el_estado_del_modo_automatico_incluye_la_etapa_del_agente_y_el_ultimo_ciclo(db):
    from backend.api.services import modo_automatico as ma

    ac.cerrar_ciclo(db, {"descubrir": {"partidos": 1}}, AHORA)
    e = ma.estado_completo(db)
    assert [x["codigo"] for x in e["etapas"]] == ["descubrir", "pronosticar", "verificar", "orquestar", "aprender"]
    assert e["ciclo"]["estado"] in ("ok", "parcial")


def test_por_la_api_no_se_aceptan_los_tipos_internos_del_ciclo(db):
    from fastapi.testclient import TestClient

    from backend.api.core.auth_deps import obtener_usuario_actual
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    app.dependency_overrides[obtener_usuario_actual] = lambda: {"sub": "persona", "rol": "admin", "plan": "max"}   # incluso un administrador
    try:
        c = TestClient(app)
        for tipo in ("agent.ciclo", "ciclo.etapa"):
            r = c.post("/api/v1/agent/tasks", json={"kind": tipo, "payload": {"etapa": "verificar"}})
            assert r.status_code == 400 and "Tipo no permitido" in r.text and "ciclo" not in r.text.split("Disponibles")[1]
    finally:
        app.dependency_overrides.clear()


def test_el_estado_del_ciclo_expone_lo_que_produjo_cada_etapa_solo_con_valores_simples(db):
    from backend.api.services import ops_senales

    ahora = datetime(2026, 11, 17, 12, 0)
    ac.cerrar_ciclo(db, {"descubrir": {"partidos": 11, "ligas": 6, "lista": [1, 2, 3], "nota": "x" * 400}, "verificar": {"error": "RuntimeError: sin red", "final": 0}}, ahora)
    c = ops_senales._ciclo(db, ahora)    # noqa: SLF001
    assert c["estado"] == "fallo" and c["etapas"]["descubrir"]["partidos"] == 11 and c["etapas"]["verificar"]["error"].startswith("RuntimeError")
    assert "lista" not in c["etapas"]["descubrir"]                 # una lista no es un valor simple: no sale
    assert len(c["etapas"]["descubrir"]["nota"]) == 160            # y los textos largos se recortan


# ───────────────────────────────────────── etapa del bot (AUT-6)
def test_la_etapa_del_bot_corre_el_analisis_completo_y_resume_lo_que_hizo(db):
    llamadas: list = []

    async def correr(d, client):
        llamadas.append(1)
        return {"analizados": 4, "errores": 1, "candidatos_liga_conocida": 9, "ya_existian": 3}

    r = asyncio.run(ac.etapa_bot(db, ahora=AHORA, correr=correr))
    assert r == {"analizados": 4, "errores": 1, "candidatos": 9, "ya_existian": 3} and len(llamadas) == 1


def test_la_etapa_del_bot_no_se_repite_antes_de_su_intervalo_y_vuelve_a_correr_despues(db):
    llamadas: list = []

    async def correr(d, client):
        llamadas.append(1)
        return {"analizados": 0, "errores": 0, "candidatos_liga_conocida": 0, "ya_existian": 0}

    asyncio.run(ac.etapa_bot(db, ahora=AHORA, correr=correr))
    r = asyncio.run(ac.etapa_bot(db, ahora=AHORA + timedelta(minutes=ac.BOT_CADA_MIN - 1), correr=correr))
    assert r.get("omitida") is True and len(llamadas) == 1
    asyncio.run(ac.etapa_bot(db, ahora=AHORA + timedelta(minutes=ac.BOT_CADA_MIN + 1), correr=correr))
    assert len(llamadas) == 2


def test_si_el_bot_no_puede_analizar_nada_el_ciclo_queda_parcial():
    assert ac.evaluar_ciclo({"bot": {"analizados": 0, "errores": 3}})["estado"] == "parcial"
    assert ac.evaluar_ciclo({"bot": {"analizados": 2, "errores": 1}})["estado"] == "ok"        # una falla suelta con otros análisis buenos no alarma
    assert ac.evaluar_ciclo({"bot": {"omitida": True}})["estado"] == "ok"


def test_el_resumen_del_ciclo_cuenta_los_analisis_del_bot():
    texto = ac.texto_resumen({"bot": {"analizados": 5}}, {"estado": "ok", "problemas": []}, "10:00")
    assert "5 análisis del bot" in texto


def test_la_etapa_del_bot_tiene_mas_tiempo_que_las_otras_porque_analiza_partidos_reales(fabrica, monkeypatch):
    """Con 120 s como el resto, el análisis de varios partidos con sus fuentes se cortaba a medias."""
    monkeypatch.setattr(to, "SessionLocal", fabrica)

    def fija(salida):
        async def f(db, *a, **k):
            return salida
        return f

    for nombre in ("descubrir", "pronosticar", "bot", "analizar_ia", "verificar", "seguir"):
        monkeypatch.setattr(ac, f"etapa_{nombre}", fija({"omitida": True}))
    to.ciclo_agente()
    with fabrica() as s:
        por_etapa = {json.loads(h.input_json)["etapa"]: h.timeout_seconds for h in s.query(AgentTask).filter_by(kind="ciclo.etapa")}
    assert por_etapa["bot"] == 600 and all(v == to.MAX_TIMEOUT_SEGUNDOS for k, v in por_etapa.items() if k != "bot")


def _partido_proximo(db, match_id, liga, local, visita, dias=1, hora="20:00"):
    fecha = (datetime.now(timezone.utc) + timedelta(days=dias)).astimezone(ac.TZ_CHILE).strftime("%Y-%m-%d")
    db.add(PartidoDia(fecha=fecha, match_id=match_id, liga_nombre=liga, local=local, visitante=visita, hora_chile=hora, status="scheduled"))
    db.commit()


def test_la_ia_pide_hipotesis_de_todos_los_partidos_proximos_y_no_solo_los_del_modelo(db, monkeypatch):
    """AUT-10: antes solo se pedía la IA para lo que el modelo ya cubría; ahora para todo partido próximo, con los mejor evaluados primero y respetando el tope por ciclo."""
    from backend.api.services import prioridad_evidencia

    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_CICLO", 2)
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_DIA", 12)
    _partido_proximo(db, "A1", "Liga Desconocida", "Dos", "Tres")
    _partido_proximo(db, "B1", "Liga Buena", "Uno", "Cuatro")
    _partido_proximo(db, "C1", "Liga Mala", "Cinco", "Seis")
    monkeypatch.setattr(prioridad_evidencia, "ranking", lambda _db: {
        "ligabuena": {"grupo": 0, "puntaje": 0.2, "n": 200, "origen": "en vivo", "log_loss": 0.9},
        "ligamala": {"grupo": 2, "puntaje": -0.2, "n": 200, "origen": "en vivo", "log_loss": 1.3}})
    llamadas: list = []
    r = asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=datetime.now(timezone.utc).replace(tzinfo=None)))
    assert llamadas == [("Uno", "Cuatro"), ("Dos", "Tres")] and r["generadas"] == 2        # la buena, luego la que aún no se conoce; la mala queda para el ciclo siguiente
    assert {f.partido_id for f in db.query(PronosticoExperimental).filter_by(variante="ia_simple")} == {"B1", "A1"}


def test_la_ia_no_toma_partidos_ya_empezados_ni_los_que_ya_tienen_su_hipotesis(db, monkeypatch):
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_CICLO", 5)
    monkeypatch.setattr(settings, "AGENTE_CICLO_IA_POR_DIA", 12)
    _partido_proximo(db, "OK1", "Liga X", "Local1", "Visita1")
    _partido_proximo(db, "YA", "Liga X", "LocalYa", "VisitaYa", dias=0, hora="00:01")        # hoy a las 00:01 de Chile: ya empezó
    llamadas: list = []
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=ahora))
    asyncio.run(ac.etapa_analizar_ia(db, generar=_fake_ia(llamadas), ahora=ahora))
    assert llamadas == [("Local1", "Visita1")]                                                # el empezado no se pide y el ya hecho no se repite


# ───────────────────────────────────────── referencia de API-Football (AUT-12)
def _con_id_de_api(db, match_id, liga, local, visita, fixture_id):
    _partido_proximo(db, match_id, liga, local, visita)
    db.query(PartidoDia).filter_by(match_id=match_id).update({"apifootball_fixture_id": fixture_id})
    db.commit()


def _respuesta_apif(local="Uno"):
    return {"predictions": {"winner": {"name": local}, "percent": {"home": "50%", "draw": "30%", "away": "20%"}}}


def test_la_referencia_de_api_football_se_pide_solo_con_id_conocido_con_su_tope_y_sin_peso(db, monkeypatch):
    monkeypatch.setattr(settings, "SPORTS_API_KEY", "clave-de-prueba")
    from backend.api.core import cuotas

    monkeypatch.setattr(cuotas, "_leer_ajustes", lambda: {"apif_referencia_dia": {"modo": "limite", "valor": 1}})
    _con_id_de_api(db, "R1", "Liga Buena", "Uno", "Dos", 101)
    _con_id_de_api(db, "R2", "Liga Buena", "Tres", "Cuatro", 102)
    _partido_proximo(db, "SINID", "Liga Buena", "Cinco", "Seis")                                  # sin id de API-Football: no se busca (no gasta)
    pedidos: list = []

    async def pedir(fixture_id):
        pedidos.append(fixture_id)
        return _respuesta_apif()

    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    r = asyncio.run(ac.etapa_referencia_api(db, ahora=ahora, pedir=pedir))
    assert pedidos == ["101"] and r["registradas"] == 1 and r["peticiones"] == 1               # el tope del día es 1
    fila = db.query(PronosticoExperimental).filter_by(variante="api_football_prediction").one()
    assert fila.partido_id == "R1" and fila.pick == "local" and (fila.prob_local, fila.prob_empate, fila.prob_visitante) == (0.5, 0.3, 0.2)
    r2 = asyncio.run(ac.etapa_referencia_api(db, ahora=ahora, pedir=pedir))                    # mismo día: el tope se agotó y nada se repite
    assert pedidos == ["101"] and r2["registradas"] == 0


def test_sin_clave_de_api_football_la_referencia_se_omite_y_lo_dice(db, monkeypatch):
    monkeypatch.setattr(settings, "SPORTS_API_KEY", "")
    _con_id_de_api(db, "R1", "Liga Buena", "Uno", "Dos", 101)

    async def pedir(fixture_id):
        raise AssertionError("no debía pedir nada")

    r = asyncio.run(ac.etapa_referencia_api(db, ahora=datetime.now(timezone.utc).replace(tzinfo=None), pedir=pedir))
    assert r["omitida"] is True and "clave" in r["motivo"]


def test_una_respuesta_vacia_cuenta_como_peticion_gastada_y_no_registra_nada(db, monkeypatch):
    monkeypatch.setattr(settings, "SPORTS_API_KEY", "clave-de-prueba")
    _con_id_de_api(db, "R1", "Liga Buena", "Uno", "Dos", 101)

    async def pedir(fixture_id):
        return None

    r = asyncio.run(ac.etapa_referencia_api(db, ahora=datetime.now(timezone.utc).replace(tzinfo=None), pedir=pedir))
    assert r["registradas"] == 0 and r["peticiones"] == 1 and db.query(PronosticoExperimental).filter_by(variante="api_football_prediction").count() == 0


def test_la_referencia_de_api_football_nunca_pesa_en_el_consenso():
    from backend.api.services import consenso

    assert "api_football_prediction" not in str(consenso.PESOS_BASE) and "ia_simple" not in str(consenso.PESOS_BASE)
