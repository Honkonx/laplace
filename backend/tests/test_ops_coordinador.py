"""Coordinador operativo (plan agente/06, OP-1 a OP-8 y OP-11): reglas, eventos, avisos con horario silencioso, acciones seguras, permisos con botones y ensayo de fallos.

Sobre una base de las MIGRACIONES REALES; solo lo externo (el backend, Telegram, el reloj) es simulado, en el límite de las tres entradas del ciclo."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta

import pytest

from backend.api.models.ops import OpsEvento
from backend.api.services import ops_coordinador as oc, ops_senales

# 12:00 UTC = 09:00 en Chile (verano UTC−3): fuera del silencio. 06:00 UTC = 03:00 en Chile: dentro.
DIA = datetime(2026, 11, 14, 12, 0)
NOCHE = datetime(2026, 11, 14, 6, 0)


@pytest.fixture()
def db(base_migrada):
    s = base_migrada("head")()
    yield s
    s.close()


def sana(**cambios) -> dict:
    base = {"latido": {"en": "x", "edad_s": 20}, "esquema": {"al_dia": True}, "scheduler": {"corriendo": True, "trabajos": []}, "verificacion": {"atrasadas": 0},
            "cuotas": {}, "fuentes": [], "breakers": {}, "ia": {"fuera": {}}, "modelo": {"cadena": {"ok": True}, "deriva": {"alarma": False}}, "recursos": {"disco_libre_gb": 200}}
    base.update(cambios)
    return base


class Mundo:
    """El exterior: lo que dice el backend, lo que se envía por Telegram y las acciones pedidas."""

    def __init__(self):
        self.senales: dict | None = sana()
        self.enviados: list[tuple[str, list | None]] = []
        self.acciones: list[str] = []
        self.falla_accion = False

    async def pedir(self):
        return self.senales

    async def ejecutar(self, accion):
        self.acciones.append(accion)
        if self.falla_accion:
            raise RuntimeError("503")
        return {"ok": True}

    async def enviar(self, texto, botones):
        self.enviados.append((texto, botones))
        return True


def ciclo(db, mundo, ahora, con_resumen=False):
    """Un ciclo del coordinador con el exterior simulado. El resumen diario va aparte (sección 8): aquí no suma mensajes."""
    return asyncio.run(oc.ciclo(db, pedir_senales=mundo.pedir, ejecutar_accion=mundo.ejecutar, enviar=mundo.enviar, ahora=ahora, con_resumen=con_resumen))


def claves(senales) -> set[str]:
    return {h.clave for h in oc.evaluar(senales)}


# ---------------------------------------------------------------- 1. de las señales a los hallazgos
def test_un_sistema_sano_no_genera_ningun_hallazgo():
    assert oc.evaluar(sana()) == []


def test_el_backend_caido_o_sin_latido_es_critico():
    assert oc.evaluar(None)[0].clave == "backend_vivo" and oc.evaluar(None)[0].nivel == "critico"
    h = oc.evaluar(sana(latido={"en": "x", "edad_s": 900}))
    assert [(x.clave, x.nivel) for x in h] == [("backend_latido", "critico")]
    assert oc.evaluar({"_acceso": 403})[0].clave == "ops_acceso"


@pytest.mark.parametrize("restante, limite, esperado", [(500, 1000, None), (190, 1000, "aviso"), (50, 1000, "critico"), (0, 1000, "critico"), (30, None, None)])
def test_la_cuota_avisa_a_20_y_es_critica_a_5_por_ciento(restante, limite, esperado):
    c = {"restante": restante, "limite": limite, "agotada": restante == 0}
    h = [x for x in oc.evaluar(sana(cuotas={"livescore6": c})) if x.clave == "cuota:livescore6"]
    assert (h[0].nivel if h else None) == esperado


def test_una_cuota_en_429_es_critica_aunque_no_se_conozca_el_limite():
    h = oc.evaluar(sana(cuotas={"api-football": {"restante": 0, "limite": None, "agotada": True}}))
    assert [(x.clave, x.nivel) for x in h] == [("cuota:api-football", "critico")]


def test_un_trabajo_critico_atrasado_es_critico_y_uno_secundario_solo_aviso_y_nunca_ejecutado_se_ignora():
    trabajos = [{"nombre": "verificar_partidos", "atrasado": True, "estado": "atrasado", "edad_minutos": 70}, {"nombre": "informe_semanal", "atrasado": True, "estado": "atrasado", "edad_minutos": 99999},
                {"nombre": "reajuste_modelos", "atrasado": True, "estado": "nunca", "edad_minutos": None}]
    h = {x.clave: x for x in oc.evaluar(sana(scheduler={"corriendo": True, "trabajos": trabajos}))}
    assert h["trabajo:verificar_partidos"].nivel == "critico" and h["trabajo:verificar_partidos"].accion_segura == "reintentar-verificacion"
    assert h["trabajo:informe_semanal"].nivel == "aviso" and "trabajo:reajuste_modelos" not in h


def test_el_tiempo_sin_correr_se_lee_en_la_unidad_que_corresponde():
    assert [oc._hace(m) for m in (12, 150, 3000, 67905, None)] == ["hace 12 min", "hace 2 h", "hace 2 días", "hace 47 días", "nunca"]  # noqa: SLF001


def test_las_verificaciones_atrasadas_escalan_y_ofrecen_la_accion_que_gasta_cuota_solo_con_permiso():
    leve = {x.clave: x for x in oc.evaluar(sana(verificacion={"atrasadas": 6}))}["verificacion_atrasada"]
    grave = {x.clave: x for x in oc.evaluar(sana(verificacion={"atrasadas": 25}))}["verificacion_atrasada"]
    assert (leve.nivel, leve.accion_segura, leve.accion_con_permiso) == ("aviso", "reintentar-verificacion", None)
    assert (grave.nivel, grave.accion_con_permiso) == ("critico", "colectar-resultados")


def test_una_fuente_caida_es_aviso_y_todas_las_de_resultados_caidas_es_critico():
    una = oc.evaluar(sana(fuentes=[{"fuente": "bsd", "configurada": True, "saludable": False, "detalle": "HTTP 500"}, {"fuente": "livescore6", "configurada": True, "saludable": True}]))
    assert {x.clave: x.nivel for x in una} == {"fuente:bsd": "aviso"}
    todas = oc.evaluar(sana(fuentes=[{"fuente": f, "configurada": True, "saludable": False} for f in ("bsd", "livescore6", "api-football")]))
    assert "sin_fuentes_de_resultados" in {x.clave for x in todas} and {x.nivel for x in todas if x.clave == "sin_fuentes_de_resultados"} == {"critico"}
    assert claves(sana(fuentes=[{"fuente": "bsd", "configurada": False, "saludable": False}])) == set()    # sin credencial no es una falla


def test_ia_circuito_modelo_y_disco():
    h = {x.clave: x for x in oc.evaluar(sana(ia={"fuera": {"ollama_cloud": 540}}, breakers={"bsd": "open", "api": "closed"}, modelo={"cadena": {"ok": False, "detalle": "fila 9"}, "deriva": {"alarma": True, "psi": 0.4}},
                                               recursos={"disco_libre_gb": 1.5}))}
    assert set(h) == {"ia:ollama_cloud", "breaker:bsd", "modelo_cadena", "modelo_deriva", "disco"}
    assert h["modelo_cadena"].nivel == "critico" and h["modelo_deriva"].accion_con_permiso == "reajustar-modelos" and h["disco"].nivel == "critico"
    assert "4 GB" not in h["disco"].detalle and oc.evaluar(sana(recursos={"disco_libre_gb": 4.0}))[0].nivel == "aviso"


# ---------------------------------------------------------------- 2. eventos: abrir, repetir, no resolver por un parpadeo, resolver y reabrir
def test_un_evento_se_abre_se_cuenta_y_se_resuelve_solo_tras_dos_ciclos_sanos(db):
    m = Mundo()
    m.senales = sana(cuotas={"bsd": {"restante": 100, "limite": 1000}})
    ciclo(db, m, DIA)
    ciclo(db, m, DIA + timedelta(minutes=1))
    e = db.query(OpsEvento).one()
    assert (e.estado, e.veces, e.nivel) == ("abierto", 2, "aviso")
    m.senales = sana()
    ciclo(db, m, DIA + timedelta(minutes=2))
    assert db.query(OpsEvento).one().estado == "abierto"                         # un ciclo sano no basta: puede ser un parpadeo
    m.senales = sana(cuotas={"bsd": {"restante": 100, "limite": 1000}})
    ciclo(db, m, DIA + timedelta(minutes=3))
    assert db.query(OpsEvento).one().sanos == 0                                   # volvió: el contador de sanos se reinicia
    m.senales = sana()
    ciclo(db, m, DIA + timedelta(minutes=4))
    ciclo(db, m, DIA + timedelta(minutes=5))
    assert db.query(OpsEvento).one().estado == "resuelto"
    m.senales = sana(cuotas={"bsd": {"restante": 100, "limite": 1000}})
    ciclo(db, m, DIA + timedelta(minutes=6))
    assert db.query(OpsEvento).count() == 2                                       # la reapertura es un evento nuevo: el historial no se pisa


# ---------------------------------------------------------------- 3. avisos: nivel, horario silencioso, agrupación, sin repetir, recuperación
def test_un_critico_avisa_a_las_3_de_la_manana_y_un_aviso_espera_al_dia(db):
    m = Mundo()
    m.senales = sana(cuotas={"bsd": {"restante": 100, "limite": 1000}, "livescore6": {"restante": 10, "limite": 1000}})
    ciclo(db, m, NOCHE)
    assert len(m.enviados) == 1 and "livescore6" in m.enviados[0][0] and "🔴" in m.enviados[0][0]
    ciclo(db, m, NOCHE + timedelta(minutes=1))
    assert len(m.enviados) == 1                                                    # no se repite
    ciclo(db, m, NOCHE + timedelta(hours=5, minutes=30))                          # 08:30 en Chile: ya se puede avisar de día; el crítico aún no toca repetirse (cada 6 h)
    assert len(m.enviados) == 2 and "bsd" in m.enviados[1][0] and "1 aviso" in m.enviados[1][0]


def test_varios_avisos_van_en_un_solo_mensaje_y_no_se_repiten_hasta_pasar_24_horas(db):
    m = Mundo()
    m.senales = sana(fuentes=[{"fuente": "bsd", "configurada": True, "saludable": False}, {"fuente": "livescore6", "configurada": True, "saludable": True}], breakers={"x": "open"}, ia={"fuera": {"gemini": 60}})
    ciclo(db, m, DIA)
    assert len(m.enviados) == 1 and "3 aviso(s)" in m.enviados[0][0]
    ciclo(db, m, DIA + timedelta(hours=1))
    assert len(m.enviados) == 1
    ciclo(db, m, DIA + timedelta(hours=25))
    assert len(m.enviados) == 2


def test_un_aviso_que_escala_a_critico_se_vuelve_a_avisar_y_al_normalizarse_llega_el_volvio(db):
    m = Mundo()
    m.senales = sana(cuotas={"bsd": {"restante": 150, "limite": 1000}})
    ciclo(db, m, DIA)
    assert len(m.enviados) == 1
    m.senales = sana(cuotas={"bsd": {"restante": 20, "limite": 1000}})
    ciclo(db, m, DIA + timedelta(minutes=1))
    assert len(m.enviados) == 2 and "🔴" in m.enviados[1][0]
    m.senales = sana()
    ciclo(db, m, DIA + timedelta(minutes=2))
    ciclo(db, m, DIA + timedelta(minutes=3))
    assert len(m.enviados) == 3 and m.enviados[2][0].startswith("✅ Volvió a la normalidad")


def test_el_texto_del_aviso_es_corto_y_escapa_html(db):
    m = Mundo()
    m.senales = sana(fuentes=[{"fuente": "<b>x</b>", "configurada": True, "saludable": False, "detalle": "a&b"}])
    ciclo(db, m, DIA)
    texto = m.enviados[0][0]
    assert "<b>x</b>" not in texto.replace("<b>Fuente caída: &lt;b&gt;x&lt;/b&gt;</b>", "") and "&amp;" in texto and texto.count("\n") <= 6


# ---------------------------------------------------------------- 4. acciones seguras y permisos
def test_la_accion_segura_se_ejecuta_sola_una_vez_por_media_hora_y_su_falla_no_detiene_nada(db):
    m = Mundo()
    m.senales = sana(verificacion={"atrasadas": 6})
    ciclo(db, m, DIA)
    ciclo(db, m, DIA + timedelta(minutes=5))
    assert m.acciones == ["reintentar-verificacion"] and "ok" in db.query(OpsEvento).one().accion
    ciclo(db, m, DIA + timedelta(minutes=31))
    assert len(m.acciones) == 2
    m.falla_accion = True
    ciclo(db, m, DIA + timedelta(hours=2))
    assert "falló" in db.query(OpsEvento).one().accion and db.query(OpsEvento).one().estado == "abierto"


def test_lo_que_gasta_cuota_pide_permiso_con_botones_y_no_se_ejecuta_sin_el_si(db):
    m = Mundo()
    m.senales = sana(verificacion={"atrasadas": 30})
    ciclo(db, m, DIA)
    e = db.query(OpsEvento).one()
    assert e.pendiente == "colectar-resultados" and "colectar-resultados" not in m.acciones
    texto, botones = m.enviados[0]
    assert botones == [("Sí, hazlo", f"ops:si:{e.id}"), ("No", f"ops:no:{e.id}")] and "LiveScore" in texto


def test_el_si_ejecuta_una_sola_vez_aunque_se_pulse_dos_veces_y_el_no_no_ejecuta(db):
    m = Mundo()
    m.senales = sana(verificacion={"atrasadas": 30})
    ciclo(db, m, DIA)
    e = db.query(OpsEvento).one()
    r1 = asyncio.run(oc.decidir(db, e.id, "si", m.ejecutar, DIA))
    r2 = asyncio.run(oc.decidir(db, e.id, "si", m.ejecutar, DIA))
    assert m.acciones.count("colectar-resultados") == 1 and "Hecho" in r1 and "ya se tomó" in r2
    ciclo(db, m, DIA + timedelta(hours=7))
    assert db.query(OpsEvento).one().pendiente is None                          # ya decidido: no vuelve a preguntar
    m2 = Mundo()
    m2.senales = sana(modelo={"cadena": {"ok": True}, "deriva": {"alarma": True, "psi": 0.5}})
    ciclo(db, m2, DIA)
    e2 = db.query(OpsEvento).filter(OpsEvento.clave == "modelo_deriva").one()
    assert "no" in asyncio.run(oc.decidir(db, e2.id, "no", m2.ejecutar, DIA)).lower() and m2.acciones == [] and db.get(OpsEvento, e2.id).decision == "no"


def test_un_permiso_sin_respuesta_vence_a_las_12_horas(db):
    m = Mundo()
    m.senales = sana(verificacion={"atrasadas": 30})
    ciclo(db, m, DIA)
    ciclo(db, m, DIA + timedelta(hours=13))
    e = db.query(OpsEvento).one()
    assert e.pendiente is None and e.decision == "vencida"


# ---------------------------------------------------------------- 5. OP-11: ensayo de fallos de punta a punta (el exterior simulado)
def test_ensayo_de_fallos_cada_uno_avisa_una_sola_vez_y_su_recuperacion(db):
    m = Mundo()
    t = DIA
    escenarios = [
        ("backend caído", None),
        ("cuota en 0", sana(cuotas={"livescore6": {"restante": 0, "limite": 1000, "agotada": True}})),
        ("token inválido (el coordinador no puede leer)", {"_acceso": 401}),
        ("disco lleno", sana(recursos={"disco_libre_gb": 0.5})),
        ("cadena rota", sana(modelo={"cadena": {"ok": False}, "deriva": {}})),
    ]
    for nombre, senales in escenarios:
        antes = len(m.enviados)
        m.senales = senales
        for k in range(3):                                                         # sostenido: avisa una sola vez
            ciclo(db, m, t)
            t += timedelta(minutes=1)
        nuevos = len(m.enviados) - antes
        assert nuevos == (1 if nombre != "token inválido (el coordinador no puede leer)" else 1), nombre
        m.senales = sana()
        antes = len(m.enviados)
        for k in range(3):
            ciclo(db, m, t)
            t += timedelta(minutes=1)
        assert len(m.enviados) - antes == 1 and m.enviados[-1][0].startswith("✅"), nombre
    assert db.query(OpsEvento).filter(OpsEvento.estado == "abierto").count() == 0 and db.query(OpsEvento).count() == len(escenarios)


def test_el_resumen_de_sistema_dice_solo_lo_que_hay_y_es_corto(db):
    m = Mundo()
    assert "Todo en orden" in oc.resumen_texto(db)
    m.senales = sana(cuotas={"bsd": {"restante": 20, "limite": 1000}})
    ciclo(db, m, DIA)
    texto = oc.resumen_texto(db)
    assert "1 evento(s) abierto(s), 1 crítico(s)" in texto and "bsd" in texto


def test_el_horario_silencioso_usa_la_hora_de_chile_con_su_verano():
    assert oc.en_silencio(datetime(2026, 11, 14, 6, 0)) and not oc.en_silencio(datetime(2026, 11, 14, 12, 0))
    assert oc.en_silencio(datetime(2026, 11, 14, 2, 30))        # noviembre: 02:30 UTC = 23:30 en Chile (UTC−3) → silencio
    assert not oc.en_silencio(datetime(2026, 7, 14, 2, 30))     # julio: 02:30 UTC = 22:30 en Chile (UTC−4) → todavía no


# ---------------------------------------------------------------- 6. señales del backend (OP-1 y OP-2)
class Resp:
    def __init__(self, status=200, **cab):
        self.status_code, self.headers = status, cab


def test_la_cuota_se_lee_de_las_cabeceras_de_las_respuestas_que_ya_se_hacen_y_un_429_la_agota():
    ops_senales.reiniciar_cuotas()
    ops_senales.anotar_cuota_de_respuesta("livescore6-colector", Resp(**{"x-ratelimit-requests-remaining": "420", "x-ratelimit-requests-limit": "500"}))
    ops_senales.anotar_cuota_de_respuesta("the-odds-api", Resp(**{"x-requests-remaining": "90", "x-requests-used": "410"}))
    ops_senales.anotar_cuota_de_respuesta("api-football", Resp(status=429))
    ops_senales.anotar_cuota_de_respuesta("bsd", Resp())                                         # sin cabeceras: no inventa nada
    ops_senales.anotar_cuota_de_respuesta("raro", object())                                      # una respuesta rara nunca lanza
    c = ops_senales.instantanea_cuotas()
    assert c["livescore6"]["restante"] == 420 and c["livescore6"]["pct_restante"] == 0.84
    assert c["the-odds-api"]["limite"] == 500 and c["the-odds-api"]["pct_restante"] == 0.18
    assert c["api-football"]["agotada"] is True and "bsd" not in c
    ops_senales.reiniciar_cuotas()


def test_el_latido_y_las_cuotas_se_guardan_y_las_senales_los_traen_con_todo_lo_demas(db):
    ops_senales.reiniciar_cuotas()
    ops_senales.anotar_cuota("livescore6", 50, 500)
    ops_senales.latido(db, DIA)
    s = ops_senales.recoger_senales(db, scheduler_corriendo=True, ahora=DIA + timedelta(seconds=30))
    assert s["latido"]["edad_s"] == 30 and s["cuotas"]["livescore6"]["restante"] == 50 and s["scheduler"]["corriendo"] is True
    assert set(s) >= {"esquema", "verificacion", "fuentes", "breakers", "ia", "modelo", "recursos", "scheduler"} and s["recursos"]["disco_libre_gb"] > 0
    assert any(t["nombre"] == "verificar_partidos" for t in s["scheduler"]["trabajos"])
    ops_senales.reiniciar_cuotas()
    sin_memoria = ops_senales.recoger_senales(db, ahora=DIA + timedelta(minutes=10))
    assert sin_memoria["cuotas"]["livescore6"]["restante"] == 50 and sin_memoria["latido"]["edad_s"] == 600     # la cuota sobrevive a un reinicio y el latido envejece
    assert oc.evaluar({**sana(), **{k: sin_memoria[k] for k in ("latido",)}})[0].clave == "backend_latido"


def test_la_ia_apartada_se_ve_en_las_senales(db):
    from backend.api.services import ai_client

    ai_client.reiniciar_enfriamientos()
    ai_client._FUERA_HASTA["ollama_cloud"] = __import__("time").monotonic() + 300   # noqa: SLF001
    try:
        assert 0 < ops_senales.recoger_senales(db)["ia"]["fuera"]["ollama_cloud"] <= 300
    finally:
        ai_client.reiniciar_enfriamientos()


def test_los_endpoints_de_ops_exigen_administrador_y_las_acciones_seguras_son_solo_las_tres(db):
    from fastapi.testclient import TestClient

    from backend.api.core.auth_deps import requerir_admin
    from backend.api.db.session import get_db
    from backend.api.main import app

    app.dependency_overrides[get_db] = lambda: (yield db)
    try:
        c = TestClient(app)
        assert c.get("/api/v1/ops/senales").status_code in (401, 403, 422)
        assert c.get("/api/v1/ops/eventos").status_code in (401, 403, 422)
        assert c.post("/api/v1/ops/acciones/limpiar-enfriamiento-ia").status_code in (401, 403, 422)
        app.dependency_overrides[requerir_admin] = lambda: {"rol": "admin"}
        assert c.get("/api/v1/ops/senales").json()["esquema"]["al_dia"] is True
        assert c.post("/api/v1/ops/acciones/limpiar-enfriamiento-ia").json() == {"ok": True, "accion": "limpiar-enfriamiento-ia"}
        assert c.post("/api/v1/ops/acciones/colectar-resultados").status_code == 404          # lo que gasta cuota no es una acción segura
        m = Mundo()
        m.senales = sana(cuotas={"bsd": {"restante": 10, "limite": 1000}})
        ciclo(db, m, DIA)
        assert c.get("/api/v1/ops/eventos").json()["abiertos"][0]["clave"] == "cuota:bsd"
    finally:
        app.dependency_overrides.clear()


# ---------------------------------------------------------------- 7. «¿cómo va el sistema?» en el chat del agente (OP-8)
@pytest.mark.parametrize("frase, admin, responde", [
    ("como va el sistema", True, True), ("¿hay algún problema en el sistema?", True, True), ("como esta el bot", True, True), ("estado del sistema", True, True),
    ("como va el sistema", False, False), ("quien gana el barca contra el madrid", True, False), ("hola", True, False)])
def test_la_pregunta_por_el_sistema_solo_la_responde_el_coordinador_al_administrador(db, frase, admin, responde):
    from backend.api.services.agent_runtime_reglas import _texto_normalizado

    m = Mundo()
    m.senales = sana(cuotas={"bsd": {"restante": 20, "limite": 1000}})
    ciclo(db, m, DIA)
    r = oc.consulta_estado(db, admin, _texto_normalizado(frase))
    assert (r is not None) is responde
    if responde:
        assert "bsd" in r and "<b>" not in r


def test_el_agente_real_responde_el_estado_sin_ia_y_a_un_usuario_normal_no_le_muestra_nada(db, monkeypatch):
    from backend.api.core.config import settings
    from backend.api.services import agent_runtime

    monkeypatch.setattr(settings, "AGENT_IA_ACTIVA", False)
    m = Mundo()
    m.senales = sana(fuentes=[{"fuente": "bsd", "configurada": True, "saludable": False, "detalle": "HTTP 500"}, {"fuente": "livescore6", "configurada": True, "saludable": True}])
    ciclo(db, m, DIA)
    admin = asyncio.run(agent_runtime.procesar_mensaje(db, "telegram:1", "como va el sistema", None, "telegram", False, True))
    assert admin["herramienta"] == "ops.estado" and "Fuente caída: bsd" in admin["respuesta"]
    otro = asyncio.run(agent_runtime.procesar_mensaje(db, "telegram:2", "como va el sistema", None, "telegram", False, False))
    assert otro["herramienta"] != "ops.estado" and "Fuente caída" not in otro["respuesta"]


# ---------------------------------------------------------------- 8. resumen diario y de la semana (OP-10)
def test_el_resumen_diario_sale_una_vez_al_dia_solo_de_dia_y_dice_lo_medido(db):
    m = Mundo()
    m.senales = sana(verificacion={"atrasadas": 0, "por_estado": {"final": 12}}, cuotas={"livescore6": {"restante": 450, "limite": 500, "pct_restante": 0.9}})
    ciclo(db, m, NOCHE, True)
    assert m.enviados == []                                                    # de noche no
    ciclo(db, m, DIA, True)
    assert len(m.enviados) == 1 and "Resumen del día" in m.enviados[0][0] and "12 cerrada(s)" in m.enviados[0][0] and "livescore6 90 %" in m.enviados[0][0]
    ciclo(db, m, DIA + timedelta(minutes=1), True)
    ciclo(db, m, DIA + timedelta(hours=3), True)
    assert len(m.enviados) == 1                                                # una sola vez ese día
    ciclo(db, m, DIA + timedelta(days=1), True)
    assert len(m.enviados) == 2


def test_con_el_backend_caido_no_hay_resumen_diario_y_la_semana_cuenta_los_eventos_por_nivel(db):
    from backend.api.services import informe_semanal

    m = Mundo()
    m.senales = None
    ciclo(db, m, DIA, True)
    assert all("Resumen del día" not in t for t, _ in m.enviados)
    informe = informe_semanal.generar(db, dias=7, ahora=DIA + timedelta(hours=1))
    assert informe["operacion"] == {"eventos": 1, "por_nivel": {"critico": 1}, "resueltos": 0, "abiertos": 1}
    assert "Operación: 1 evento(s) (1 crítico(s))" in informe_semanal.texto(informe)
