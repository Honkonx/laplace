"""Modo automático: el interruptor maestro, su puerta en el planificador, el aviso del coordinador y los endpoints de administrador."""
from __future__ import annotations

import asyncio
from datetime import datetime

import pytest

from backend.api.services import modo_automatico as ma, ops_coordinador as oc


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def test_sin_registro_el_sistema_esta_activo(db):
    e = ma.leer(db)
    assert e["activo"] is True and e["cambiado_por"] is None and ma.esta_activo(db) is True


def test_pausar_y_reanudar_quedan_guardados_con_quien_cuando_y_por_que(db):
    ma.fijar(db, False, "admin1", "mantenimiento", datetime(2026, 11, 17, 12, 0))
    db.commit()
    e = ma.leer(db)
    assert e == {"activo": False, "cambiado_en": "2026-11-17T12:00:00", "cambiado_por": "admin1", "motivo": "mantenimiento"} and ma.esta_activo(db) is False
    ma.fijar(db, True, "admin1")
    db.commit()
    assert ma.esta_activo(db) is True


def test_si_no_puede_leer_el_estado_sigue_activo_nunca_se_detiene_en_silencio(monkeypatch):
    def falla(*a, **k):
        raise RuntimeError("base caída")

    monkeypatch.setattr(ma, "leer", falla)
    assert ma.esta_activo() is True


def test_la_puerta_detiene_los_trabajos_en_pausa_y_deja_pasar_la_vigilancia(monkeypatch):
    from apscheduler.schedulers.asyncio import AsyncIOScheduler
    from apscheduler.triggers.cron import CronTrigger

    ejecutados: list[str] = []

    async def produce():
        ejecutados.append("produce")
        return "hecho"

    async def latido():
        ejecutados.append("latido")

    plan = AsyncIOScheduler()
    plan.add_job(produce, CronTrigger(minute="*"), id="verificar_partidos")
    plan.add_job(latido, CronTrigger(minute="*"), id="ops_latido")
    assert ma.instalar_compuerta(plan) == 1     # solo el que produce; el latido es exento
    estado = {"activo": False}
    monkeypatch.setattr(ma, "esta_activo", lambda db=None: estado["activo"])
    por_id = {j.id: j for j in plan.get_jobs()}

    assert asyncio.run(por_id["verificar_partidos"].func()) is None and ejecutados == []     # en pausa: no hace nada
    asyncio.run(por_id["ops_latido"].func())
    assert ejecutados == ["latido"]                                                         # la vigilancia sigue
    estado["activo"] = True
    assert asyncio.run(por_id["verificar_partidos"].func()) == "hecho" and ejecutados == ["latido", "produce"]


def _senales(automatico=None):
    s = {"latido": {"edad_s": 5}, "esquema": {"al_dia": True}, "scheduler": {"corriendo": True, "trabajos": [{"nombre": "verificar_partidos", "estado": "ok", "atrasado": True, "edad_minutos": 600}]},
         "verificacion": {"atrasadas": 30}, "cuotas": {}, "fuentes": [], "breakers": {}, "ia": {"fuera": {}}, "modelo": {"cadena": {"ok": True}, "deriva": {"alarma": False}}, "recursos": {"disco_libre_gb": 200}}
    if automatico is not None:
        s["automatico"] = automatico
    return s


def test_en_pausa_el_coordinador_avisa_de_la_pausa_y_no_de_trabajos_atrasados():
    claves = {h.clave for h in oc.evaluar(_senales({"activo": False, "cambiado_por": "admin1", "cambiado_en": "2026-11-17T12:00:00"}))}
    assert "automatico_pausado" in claves and "trabajo:verificar_partidos" not in claves and "verificacion_atrasada" not in claves


def test_activo_el_coordinador_si_avisa_de_lo_atrasado():
    claves = {h.clave for h in oc.evaluar(_senales({"activo": True}))}
    assert "automatico_pausado" not in claves and "trabajo:verificar_partidos" in claves and "verificacion_atrasada" in claves
    assert "trabajo:verificar_partidos" in {h.clave for h in oc.evaluar(_senales())}        # sin el bloque (backend viejo) también


def test_el_estado_completo_trae_las_cuatro_etapas_y_lo_guardado(db):
    e = ma.estado_completo(db)
    assert [x["codigo"] for x in e["etapas"]] == ["descubrir", "pronosticar", "verificar", "orquestar", "aprender"]
    assert set(e["guardado"]) == {"pronosticos_24h", "verificados_24h", "en_cola"} and e["activo"] is True
    assert "ops_latido" in e["exentos"]


def test_los_endpoints_exigen_administrador_y_cambian_el_modo(db):
    from fastapi.testclient import TestClient

    from backend.api.core.auth_deps import requerir_admin
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    try:
        c = TestClient(app)
        assert c.get("/api/v1/ops/automatico").status_code in (401, 403, 422)
        assert c.post("/api/v1/ops/automatico", json={"activo": False}).status_code in (401, 403, 422)
        app.dependency_overrides[requerir_admin] = lambda: {"rol": "admin", "sub": "carla"}
        assert c.get("/api/v1/ops/automatico").json()["activo"] is True
        r = c.post("/api/v1/ops/automatico", json={"activo": False, "motivo": "revisión"}).json()
        assert r["activo"] is False and r["cambiado_por"] == "carla" and r["motivo"] == "revisión"
        assert c.get("/api/v1/ops/senales").json()["automatico"]["activo"] is False          # lo ve el coordinador
        assert c.post("/api/v1/ops/automatico", json={"activo": True}).json()["activo"] is True
        assert c.post("/api/v1/ops/automatico", json={"activo": "quizá"}).status_code == 422
    finally:
        app.dependency_overrides.clear()
