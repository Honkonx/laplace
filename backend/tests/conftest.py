"""conftest.py — fixtures compartidas. BD en memoria por test, nunca toca
backend/db/bot_deportivo.db real."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# CORS_ORIGINS debe estar en el entorno ANTES de que `backend.api.core.config` (y por lo
# tanto `backend.api.main`, un singleton importado por varios módulos de test) se importe
# por primera vez en la sesión de pytest — CORSMiddleware queda "horneado" con la lista de
# orígenes al momento en que `main.py` arma la app, no se puede cambiar después. Se usa
# `setdefault` para no pisar un CORS_ORIGINS real si el entorno de CI ya lo trae seteado.
# Ver test_security_ops.py::test_cors_header_presente_para_origen_permitido.
os.environ.setdefault("CORS_ORIGINS", "http://localhost:4321")

# La suite NUNCA debe tocar la base real: se fuerza una base en memoria ANTES de importar `backend.api` (el `SessionLocal` global se crea al importar). Un test que olvide
# parchear `SessionLocal` falla con «no such table» en lugar de escribir en `backend/db/bot_deportivo.db` (incidente del 2026-11-10: una división de módulos dejó una prueba
# usando el `SessionLocal` real y escribió 3 códigos de acceso de prueba en la base real).
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
# El coordinador operativo corre en el servicio del agente y llama al backend y a Telegram: en las pruebas nunca arranca solo (cada prueba lo invoca con el exterior simulado).
os.environ["OPS_COORDINADOR"] = "false"

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

# `pytest.ini` fija `--basetemp=.qa/pytest` y `.qa/` está gitignorada: en un checkout limpio (CI) la
# carpeta padre no existe y pytest falla al crear su temporal (FileNotFoundError en TODOS los tests).
(REPO_ROOT / ".qa").mkdir(exist_ok=True)

from backend.api.db.session import Base  # noqa: E402
import backend.api.models  # noqa: E402,F401  (registra todos los modelos en Base.metadata)

# ── El modelo propio necesita numpy, scipy y scikit-learn (plan A, DEB-3, 2026-11-18) ──────────────────────────────────────────────────────
# En un Debian recién instalado sin `--con-ml` la suite daba 141 errores «No module named 'numpy'» (medido). Esas pruebas se OMITEN con el motivo y el comando para instalar
# lo que falta, en vez de fallar de forma críptica. Con las dependencias instaladas corren todas.
ARCHIVOS_QUE_NECESITAN_ML = frozenset({
    "test_ml_robustez.py", "test_ml_laplace.py", "test_maquina_del_tiempo.py", "test_ml_v11.py", "test_ml_laplace_metas.py", "test_ml_auditoria.py",
    "test_agente_ciclo.py", "test_modelo_cobertura_parcial.py", "test_ml_recencia_y_calibracion.py", "test_ml_estado_vivo.py", "test_ml_conexiones.py",
    "test_ml_laboratorio_vivo.py", "test_ml_estado_cli.py",
})


def _falta_ml() -> list[str]:
    import importlib.util

    return [m for m in ("numpy", "scipy", "sklearn") if importlib.util.find_spec(m) is None]


def pytest_collection_modifyitems(config, items):
    faltan = _falta_ml()
    if not faltan:
        return
    omitir = pytest.mark.skip(reason=f"necesita {', '.join(faltan)} (backend/requirements-ml.txt): ./instalar.sh --con-ml")
    for item in items:
        if Path(str(item.fspath)).name in ARCHIVOS_QUE_NECESITAN_ML:
            item.add_marker(omitir)


# ── Pruebas que miran SQLite por dentro (plan A, ING-3, 2026-11-18) ─────────────────────────────────────────────────────────────────────────
# Con LAPLACE_TEST_DATABASE_URL (PostgreSQL) 7 pruebas fallaron medido: usan `PRAGMA`, `sqlite_master` o abren su propio archivo SQLite. Se omiten SOLO en ese modo, con motivo.
SOLO_SQLITE = frozenset({
    "test_avisos_agente_e2e.py::test_con_el_esquema_atrasado_no_se_envia_nada_en_vez_de_repetir_avisos",
    "test_avisos_agente_e2e.py::test_la_migracion_real_crea_la_tabla_con_clave_unica",
    "test_e2e_bot_agente_telegram.py::test_lo_exclusivo_del_administrador_no_corre_para_los_demas[admin-cmd_panel-()]",
    "test_ligas_homonimas.py::test_con_aplicar_clasifica_solo_lo_resuelto_hace_copia_y_es_idempotente",
    "test_ligas_homonimas.py::test_el_reclasificador_por_defecto_solo_informa_y_no_cambia_nada",
    "test_ligas_homonimas.py::test_el_reclasificador_tambien_recalcula_el_identificador_de_filas_que_ya_tienen_pais",
    "test_ml_auditoria.py::test_la_migracion_real_crea_las_columnas_del_sello_y_la_tabla_de_errores",
})


def pytest_collection_finish(session):
    if not os.environ.get("LAPLACE_TEST_DATABASE_URL", "").strip():
        return
    omitir = pytest.mark.skip(reason="mira SQLite por dentro (PRAGMA, sqlite_master o su propio archivo): solo corre sin LAPLACE_TEST_DATABASE_URL")
    for item in session.items:
        nid = item.nodeid.replace("backend/tests/", "")
        if nid in SOLO_SQLITE:
            item.add_marker(omitir)


# ── Sin red real (plan A, QA-1, 2026-11-18) ─────────────────────────────────────────────────────────────────────────────────────────────
# Una prueba que pide una fecha sin filas en la caché disparó la cascada real y salió a internet (llegaron 26 partidos reales): gastó cuota y dependía de la
# máquina. Desde ahora toda conexión a un host que no sea local falla con `RedBloqueadaEnPruebas`; las pruebas simulan el exterior (httpx.MockTransport,
# monkeypatch). Una prueba que de verdad necesite red se marca `@pytest.mark.red_real` (hoy ninguna lo necesita).
import ipaddress  # noqa: E402
import socket  # noqa: E402


class RedBloqueadaEnPruebas(OSError):
    """La prueba intentó salir a internet. Se corrige simulando el exterior, no abriendo la red."""


_HOSTS_LOCALES = {"localhost", "testserver", "127.0.0.1", "::1", "0.0.0.0", "::"}


def _es_local(host) -> bool:
    if host is None or host == b"":
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    host = str(host).strip().lower().strip("[]")
    if host in _HOSTS_LOCALES or host == "":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _mensaje_red(host, puerto=None) -> str:
    destino = f"{host}:{puerto}" if puerto is not None else str(host)
    return (f"La prueba intentó salir a internet ({destino}). Las pruebas simulan el exterior (httpx.MockTransport o monkeypatch) para no gastar cuota "
            "ni depender de la máquina; si de verdad necesita red, márcala con @pytest.mark.red_real.")


def pytest_configure(config):
    config.addinivalue_line("markers", "red_real: la prueba necesita red real (excepción deliberada al bloqueo de red de las pruebas)")


@pytest.fixture(autouse=True)
def _sin_red_real(request, monkeypatch):
    if request.node.get_closest_marker("red_real"):
        yield
        return
    getaddrinfo_real, connect_real, connect_ex_real = socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex

    def _getaddrinfo_bloqueado(host, *args, **kwargs):
        if not _es_local(host):
            raise RedBloqueadaEnPruebas(_mensaje_red(host))
        return getaddrinfo_real(host, *args, **kwargs)

    def _connect_bloqueado(self, address):
        if isinstance(address, tuple) and address and not _es_local(address[0]):
            raise RedBloqueadaEnPruebas(_mensaje_red(address[0], address[1] if len(address) > 1 else None))
        return connect_real(self, address)

    def _connect_ex_bloqueado(self, address):
        if isinstance(address, tuple) and address and not _es_local(address[0]):
            raise RedBloqueadaEnPruebas(_mensaje_red(address[0], address[1] if len(address) > 1 else None))
        return connect_ex_real(self, address)

    monkeypatch.setattr(socket, "getaddrinfo", _getaddrinfo_bloqueado)
    monkeypatch.setattr(socket.socket, "connect", _connect_bloqueado)
    monkeypatch.setattr(socket.socket, "connect_ex", _connect_ex_bloqueado)
    yield


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def _alertas_sin_enfriamiento_previo():
    """El enfriamiento de alertas es estado global del proceso: cada prueba parte sin historial."""
    from backend.api.services import alerting

    alerting.resetear_enfriamiento()
    yield
    alerting.resetear_enfriamiento()


@pytest.fixture(autouse=True)
def _sin_claves_de_ia_reales(monkeypatch):
    """Ningún test usa claves de IA reales del `.env` (gastarían cuota o harían llamadas de red por accidente y
    cambiarían el resultado según la máquina). Los tests que necesitan un proveedor lo configuran ellos mismos."""
    from backend.api.core.config import settings

    for nombre in ("GROQ_API_KEY", "GOOGLE_API_KEY", "OPENROUTER_API_KEY", "ANTHROPIC_API_KEY", "OLLAMA_API_KEY"):
        if hasattr(settings, nombre):
            monkeypatch.setattr(settings, nombre, "")
    # Ni el backend ni el agente que estén corriendo en la máquina de quien corre las pruebas (9001, 9100) deben contestar a las pruebas: un servicio local vivo cambiaba el resultado
    # (2026-11-11: test_agent_dialogo pasaba con el backend apagado y fallaba con el backend encendido). Un puerto cerrado da «conexión rechazada», como un bot caído.
    monkeypatch.setattr(settings, "SPORTS_BACKEND_URL", "http://127.0.0.1:1")
    monkeypatch.setattr(settings, "AGENT_URL", "http://127.0.0.1:1")
    # Las migraciones automáticas del arranque no corren en las pruebas (alembic reconfigura el logging y apagaría los registros de otras pruebas)
    monkeypatch.setattr(settings, "ESQUEMA_AUTOMATICO", False)
    # El orden de la cascada también sale del `.env` (AI_ROUTING_*): sin vaciarlo, los tests dependen de la máquina
    # (2026-11-09: poner Ollama Cloud primero en el `.env` rompió un test que espera el orden por defecto).
    for rol in ("BOT", "CANAL", "AGENTE", "LABORATORIO"):
        monkeypatch.setattr(settings, f"AI_ROUTING_{rol}", "")
    # Canal y grupo de Telegram también salen del `.env` (sin valor por defecto desde 2026-11-09, repo público): los tests usan los suyos.
    monkeypatch.setattr(settings, "TELEGRAM_CANAL_ID", "@canal_de_prueba")
    monkeypatch.setattr(settings, "TELEGRAM_GRUPO_URL", "https://t.me/grupo_de_prueba")
    monkeypatch.setattr(settings, "TELEGRAM_GRUPO_NOMBRE", "Grupo de la comunidad")


@pytest.fixture(autouse=True)
def _puerto_muerto_rechaza_al_instante(monkeypatch):
    """«Conexión rechazada» inmediata para el puerto 1 que `_sin_claves_de_ia_reales` declara muerto.

    Medido el 2026-12-01: en Windows rechazar una conexión local tarda 2,03 s y `agent_tools._get_http` reintenta 3 veces, o sea ~6 s por cada prueba que pasa por el agente
    (las 260 de `test_e2e_bot_agente_telegram` y la matriz de `test_e2e_agente_y_api` sumaban ~25 min de espera). Se lanza el mismo `httpx.ConnectError` que da el rechazo real,
    solo que sin el temporizador del sistema; cualquier otro puerto o transporte (`MockTransport`, un servidor de prueba) queda igual."""
    import httpx

    def _muerto(solicitud) -> bool:
        return solicitud.url.host == "127.0.0.1" and solicitud.url.port == 1

    original_async = httpx.AsyncHTTPTransport.handle_async_request
    original_sync = httpx.HTTPTransport.handle_request

    async def async_rapido(self, solicitud):
        if _muerto(solicitud):
            raise httpx.ConnectError("conexión rechazada (puerto muerto de las pruebas)", request=solicitud)
        return await original_async(self, solicitud)

    def sync_rapido(self, solicitud):
        if _muerto(solicitud):
            raise httpx.ConnectError("conexión rechazada (puerto muerto de las pruebas)", request=solicitud)
        return original_sync(self, solicitud)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", async_rapido)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", sync_rapido)


@pytest.fixture(autouse=True)
def _artefactos_ml_aislados(tmp_path, monkeypatch):
    """Los tests nunca dependen de `ml/artefactos/` ni de `knowledge/` reales: se regeneran con
    cada evaluación y harían que un partido de prueba (ej. River-Boca en "Liga Profesional")
    sumara o no el módulo `historico` según cuándo se corrió el último entrenamiento. Los tests
    de `modelo_historico` pisan estas rutas con sus propios artefactos sintéticos."""
    from backend.api.services import modelo_historico

    monkeypatch.setattr(modelo_historico, "DIR_ARTEFACTOS", tmp_path / "sin_artefactos")
    monkeypatch.setattr(modelo_historico, "RUTA_TASAS", tmp_path / "sin_tasas.json")
    # El modelo Laplace tampoco se lee del disco real: sin un artefacto propio de la prueba no hay modelo activo (antes un test podía depender del último reentreno).
    from backend.api.ml.laplace import registro as registro_laplace

    monkeypatch.setattr(registro_laplace, "RUTA_ARTEFACTOS", tmp_path / "sin_laplace")
    registro_laplace._cache_puntero.clear()
    from backend.api.ml.laplace import liga as liga_laplace

    monkeypatch.setattr(liga_laplace, "RUTA_BACKTEST", tmp_path / "sin_backtest.json")
    monkeypatch.setenv("LAPLACE_MOTOR_SIM", "python")  # la suite no depende de que haya (o no) un binario de Go compilado; test_motor_go.py lo reactiva  # `validado` no depende de un backtest local
    modelo_historico._artefactos.cache_clear()
    modelo_historico._tasas_por_liga.cache_clear()
    yield
    registro_laplace._cache_puntero.clear()
    modelo_historico._artefactos.cache_clear()
    modelo_historico._tasas_por_liga.cache_clear()


@pytest.fixture(autouse=True)
def _resetear_estado_global_entre_tests(monkeypatch):
    """`services/circuit_breaker.py` y `services/ai_metrics.py` guardan estado in-memory en un
    dict a nivel de módulo (mismo criterio que `gateway._fixtures_locks`) — sin este reset, un
    test que abre un circuit breaker (o acumula métricas de IA) contaminaría el siguiente test
    que reusa el mismo nombre de fuente/proveedor, incluso sin relación entre ambos tests.

    También parchea `ai_metrics.SessionLocal` (2026-09-10, ver `models/metricas.py` — el INSERT
    real de `registrar_intento` abre su propia sesión corta vía `SessionLocal`, en vez de recibir
    `db` como parámetro, para no threadear una sesión a través de las 4 funciones de proveedor de
    `ai_client.py` y todos sus callers) hacia un engine en memoria dedicado — el docstring de
    este archivo promete "nunca toca backend/db/bot_deportivo.db real", y sin este parche
    cualquier test que dispare `ai_client.generar_texto_ia` (incluida la cascada real, mockeada
    o no) insertaría filas reales en la BD de producción."""
    from backend.api.services import _http_retry, agent_piezas, ai_client, ai_metrics, circuit_breaker, gateway

    engine_metricas = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine_metricas)
    monkeypatch.setattr(ai_metrics, "SessionLocal", sessionmaker(bind=engine_metricas))

    circuit_breaker.resetear_todos()
    agent_piezas.resetear_registro_global()
    ai_metrics.resetear()
    ai_client.reiniciar_enfriamientos()  # un proveedor apartado por un 402 en una prueba no debe saltarse en la siguiente
    gateway._fixtures_apif_dia.clear()  # caché en memoria de los partidos del día de api-football
    _http_retry._ventana_api_football.clear()
    from backend.api.services import team_stats_fetch
    team_stats_fetch._temporadas_sin_acceso.clear()
    monkeypatch.setattr(_http_retry, "LIMITE_API_FOOTBALL_POR_MINUTO", 10_000)  # los tests no esperan el límite real
    yield
    circuit_breaker.resetear_todos()
    ai_metrics.resetear()


_PLANTILLA_HEAD: list = []  # una por proceso (con xdist, una por trabajador): la base migrada a `head` que se copia en vez de volver a migrar


def _copiar_plantilla_head(tmp_path_factory, migrar, destino) -> None:
    """Deja en `destino` una base SQLite migrada a `head`. Las migraciones reales corren UNA vez por proceso (la primera prueba que lo pide); las demás copian ese resultado.

    Medido el 2026-12-01: migrar a `head` cuesta ~1,3 s y 45 archivos de prueba lo hacen en cada prueba (la matriz de Telegram y del agente suma cientos). La copia usa la API de respaldo de
    SQLite, que es consistente aunque la plantilla use WAL. Una prueba que necesita otra revisión (`base_migrada("rev")`) sigue migrando de verdad."""
    import sqlite3

    if not _PLANTILLA_HEAD:
        plantilla = tmp_path_factory.mktemp("plantilla_head") / "head.db"
        migrar(f"sqlite:///{plantilla.as_posix()}", "head")
        _PLANTILLA_HEAD.append(plantilla)
    origen = sqlite3.connect(_PLANTILLA_HEAD[0])
    copia = sqlite3.connect(destino)
    try:
        origen.backup(copia)
    finally:
        copia.close()
        origen.close()


@pytest.fixture()
def base_migrada(tmp_path, tmp_path_factory, monkeypatch):
    """Fábrica de sesiones sobre una base SQLite construida con las MIGRACIONES REALES (no con `create_all`): así una tabla o columna sin migrar falla en la prueba, no en producción.

    PostgreSQL (plan A, ING-3): con `LAPLACE_TEST_DATABASE_URL` (por ejemplo `postgresql+psycopg://usuario@127.0.0.1:55432/base`) cada base se construye con las mismas
    migraciones en un ESQUEMA propio de ese servidor (`t_…`) y se borra al terminar la prueba; así la suite de acceso a datos corre contra el motor real y no solo contra SQLite."""
    import logging
    import uuid

    from alembic import command
    from alembic.config import Config

    from backend.api.core.config import settings
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker

    url_pg = os.environ.get("LAPLACE_TEST_DATABASE_URL", "").strip()
    esquemas: list[str] = []

    def _migrar(url: str, revision: str) -> None:
        estado = {n: lg.disabled for n, lg in logging.root.manager.loggerDict.items() if isinstance(lg, logging.Logger)}
        monkeypatch.setattr(settings, "DATABASE_URL", url)
        try:
            command.upgrade(Config("backend/api/alembic.ini"), revision)
        finally:
            for nombre, desactivado in estado.items():
                logging.getLogger(nombre).disabled = desactivado

    def crear(revision: str = "head"):
        if url_pg:
            esquema = f"t_{uuid.uuid4().hex[:12]}"
            admin = create_engine(url_pg, isolation_level="AUTOCOMMIT")
            with admin.connect() as con:
                con.execute(text(f'CREATE SCHEMA "{esquema}"'))
            admin.dispose()
            esquemas.append(esquema)
            url = f"{url_pg}{'&' if '?' in url_pg else '?'}options=-csearch_path={esquema}"
            _migrar(url, revision)
            return sessionmaker(bind=create_engine(url))
        ruta = tmp_path / f"migrada_{revision}.db"
        url_sqlite = f"sqlite:///{ruta.as_posix()}"
        if revision == "head":
            _copiar_plantilla_head(tmp_path_factory, _migrar, ruta)
            monkeypatch.setattr(settings, "DATABASE_URL", url_sqlite)  # igual que dejaba `_migrar`: el código bajo prueba apunta a esta base
        else:
            _migrar(url_sqlite, revision)
        return sessionmaker(bind=create_engine(url_sqlite, connect_args={"check_same_thread": False}))

    yield crear
    if esquemas:
        admin = create_engine(url_pg, isolation_level="AUTOCOMMIT")
        with admin.connect() as con:
            for esquema in esquemas:
                con.execute(text(f'DROP SCHEMA IF EXISTS "{esquema}" CASCADE'))
        admin.dispose()


@pytest.fixture()
def peticion(monkeypatch):
    """Un `Request` real para llamar directamente a la función de un endpoint con el limitador apagado (DT-14).
    Antes se saltaba el decorador del límite llamando a la función interna sin `Request`, lo que dependía de cómo está hecho ese decorador."""
    from starlette.requests import Request

    from backend.api.core.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"", "client": ("testclient", 50000), "server": ("testserver", 80), "scheme": "http"})


@pytest.fixture(autouse=True)
def _cache_de_health_limpio():
    """`/health` guarda 10 s la cola y el esquema (DT-8): cada prueba parte sin ese caché para no ver lo de la anterior."""
    from backend.api import main

    main.limpiar_cache_health()
    yield

