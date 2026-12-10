"""Recorridos de punta a punta de la web y la PWA en un navegador real (Edge sin ventana, Playwright), sobre el build de `frontend/dist` y `pwa/dist`.

Lo que prueban: que la aplicación COMPILADA arranca, navega, no lanza errores de JavaScript, no se desborda a lo ancho y (la PWA) abre sin conexión. El API se intercepta en el navegador con datos
inventados (`CATALOGO`), de modo que no hace falta backend, base ni red y el resultado es el mismo en cualquier máquina. Se omiten con motivo si falta el build, Playwright o Edge.

Se corren con `python backend/scripts/correr_e2e.py` (hace el build y los corre) o, con el build ya hecho, `pytest -m e2e backend/tests/e2e`. No forman parte de la suite del backend (`-m "not e2e"`).
Plan: FE-2. Recorridos: Inicio, Partidos (tira de días, filtros), navegación a Estadísticas y, en la PWA, sin conexión."""
from __future__ import annotations

import json
import re
import threading
from datetime import date, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e

RAIZ = Path(__file__).resolve().parents[3]
HOY = date(2026, 11, 16)
APPS = {"web": RAIZ / "frontend" / "dist", "pwa": RAIZ / "pwa" / "dist"}
PANTALLAS = [("web", 1280), ("web", 390), ("pwa", 390)]


class _Estatico(SimpleHTTPRequestHandler):
    """Sirve el build con la caída a `index.html` de una SPA y sin caché (cada prueba ve lo que hay en disco)."""

    def log_message(self, *args) -> None:  # silencio: pytest ya informa
        pass

    def send_head(self):
        ruta = Path(self.translate_path(self.path.split("?")[0]))
        if not ruta.exists() or ruta.is_dir() and not (ruta / "index.html").exists():
            self.path = "/index.html"
        return super().send_head()

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


@pytest.fixture(scope="module")
def navegador():
    sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright no está instalado (pip install -r backend/requirements-dev.txt)")
    with sync_api.sync_playwright() as pw:
        try:
            nav = pw.chromium.launch(channel="msedge", headless=True)
        except Exception as exc:  # noqa: BLE001 — sin Edge no hay recorrido; se dice por qué
            pytest.skip(f"Edge no se pudo abrir: {str(exc)[:90]}")
        yield nav
        nav.close()


@pytest.fixture(scope="module")
def servidores():
    """Una URL por aplicación compilada, o la prueba se omite diciendo qué falta."""
    abiertos, urls = [], {}
    for nombre, carpeta in APPS.items():
        if not (carpeta / "index.html").exists():
            continue
        srv = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Estatico, directory=str(carpeta)))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        abiertos.append(srv)
        urls[nombre] = f"http://127.0.0.1:{srv.server_address[1]}"
    yield urls
    for srv in abiertos:
        srv.shutdown()


# ---------------------------------------------------------------- el API inventado (solo lo que usan estos recorridos)
def _json(ruta: str, consulta: str) -> tuple[int, dict]:
    if ruta.endswith("/web/fixtures/conteo"):
        return 200, {"dias": [{"fecha": (HOY + timedelta(days=i)).isoformat(), "total": 5 + i, "relevantes": 2} for i in range(10)]}
    if ruta.endswith("/web/fixtures"):
        liga = {"id": "L1", "name": "Liga de Prueba", "logo": None, "country": "Chile"}
        partido = {"id": "P1", "date": HOY.isoformat(), "kickoff": "2026-11-16T21:00:00", "status": "NS", "score": {"home": None, "away": None}, "league": liga,
                   "home": {"name": "Equipo Uno", "logo": None}, "away": {"name": "Equipo Dos", "logo": None}, "pronosticable": True}
        return 200, {"fixtures": [partido], "leagues": [{**liga, "count": 1, "priority": True, "muestra": None}], "total": 1}
    if ruta.endswith("/track-record/por-dia"):
        return 200, {"origen": "en_vivo", "disponible": False, "motivo": "Todavía no hay pronósticos verificados", "ventana_dias": 30, "desde": "2026-10-18", "hasta": HOY.isoformat(), "dias": []}
    return 404, {"detail": "sin datos de prueba"}


def _abrir(navegador, servidores, app: str, ancho: int):
    if app not in servidores:
        pytest.skip(f"no hay build de {app} (corre `pnpm build` en {'frontend' if app == 'web' else 'pwa'}/)")
    ctx = navegador.new_context(viewport={"width": ancho, "height": 800}, is_mobile=ancho < 600, has_touch=ancho < 600, service_workers="allow")

    def responder(ruta, _peticion=None):
        url = ruta.request.url
        sin_origen = re.sub(r"^https?://[^/]+", "", url)
        camino, _, consulta = sin_origen.partition("?")
        estado, cuerpo = _json(camino, consulta)
        ruta.fulfill(status=estado, content_type="application/json", body=json.dumps(cuerpo))

    ctx.route(re.compile(r"^https?://[^/]+/(api/|health)"), responder)
    pagina = ctx.new_page()
    pagina.clock.set_fixed_time("2026-11-16T12:00:00")
    errores: list[str] = []
    pagina.on("pageerror", lambda e: errores.append(str(e)[:160]))
    pagina.on("console", lambda m: errores.append(m.text[:160]) if m.type == "error" and "Failed to load resource" not in m.text else None)
    return ctx, pagina, errores


def _esperar_titulo(pagina) -> None:
    """La app pintó: hay un título visible (el primer elemento de #root suele ser un lienzo de fondo oculto)."""
    pagina.locator("h1, h2").first.wait_for(state="visible", timeout=15000)


def _sin_desborde(pagina) -> bool:
    return pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")


# ---------------------------------------------------------------- recorridos
@pytest.mark.parametrize("app,ancho", PANTALLAS)
def test_inicio_abre_sin_errores_y_sin_desborde(navegador, servidores, app, ancho):
    ctx, pagina, errores = _abrir(navegador, servidores, app, ancho)
    try:
        pagina.goto(servidores[app] + "/")
        _esperar_titulo(pagina)
        pagina.wait_for_load_state("networkidle")
        assert pagina.locator("h1, h2").first.is_visible(), "Inicio quedó sin un título visible"
        assert _sin_desborde(pagina), f"{app} a {ancho} px se desborda a lo ancho"
        assert errores == [], f"errores de JavaScript en {app}: {errores}"
    finally:
        ctx.close()


@pytest.mark.parametrize("app,ancho", PANTALLAS)
def test_partidos_muestra_la_tira_de_dias_los_filtros_y_el_partido(navegador, servidores, app, ancho):
    ctx, pagina, errores = _abrir(navegador, servidores, app, ancho)
    try:
        pagina.goto(servidores[app] + "/partidos?fecha=2026-11-16")
        boton = pagina.get_by_role("button", name="Con pronóstico (1)")
        boton.wait_for(timeout=15000)
        assert boton.get_attribute("aria-pressed") == "true", "el filtro «Con pronóstico» debería partir activo"
        assert pagina.get_by_role("group", name="Elegir día").get_by_role("button").count() == 10, "la tira de días debe traer los 10 días del conteo"
        pagina.get_by_role("button", name=re.compile("Liga de Prueba")).first.wait_for()
        pagina.get_by_role("button", name="Todos (1)").click()
        assert pagina.get_by_role("button", name="Todos (1)").get_attribute("aria-pressed") == "true"
        assert pagina.get_by_text("Equipo Uno").first.is_visible() and pagina.get_by_text("Equipo Dos").first.is_visible()
        assert _sin_desborde(pagina), f"Partidos en {app} a {ancho} px se desborda a lo ancho"
        assert errores == [], f"errores de JavaScript en {app}: {errores}"
    finally:
        ctx.close()


@pytest.mark.parametrize("app,ancho", [("web", 1280), ("pwa", 390)])
def test_se_llega_a_estadisticas_desde_el_inicio_con_la_navegacion_de_cada_app(navegador, servidores, app, ancho):
    ctx, pagina, errores = _abrir(navegador, servidores, app, ancho)
    try:
        pagina.goto(servidores[app] + "/")
        _esperar_titulo(pagina)
        if app == "pwa":  # en el teléfono, Estadísticas vive en «Más»
            pagina.get_by_role("link", name="Más").first.click()
            pagina.wait_for_url(re.compile(r"/mas$"))
        pagina.get_by_role("link", name="Estadísticas").first.click()
        pagina.wait_for_url(re.compile(r"/estado$"), timeout=10000)
        assert pagina.locator("h1, h2").first.is_visible()
        assert errores == [], f"errores de JavaScript en {app}: {errores}"
    finally:
        ctx.close()


def test_la_pwa_abre_sin_conexion_incluidas_las_pantallas_perezosas_despues_de_la_primera_visita(navegador, servidores):
    ctx, pagina, errores = _abrir(navegador, servidores, "pwa", 390)
    try:
        pagina.goto(servidores["pwa"] + "/")
        _esperar_titulo(pagina)
        # Todo con tiempo límite: sin service worker esto debe FALLAR, no colgarse.
        pagina.wait_for_function("navigator.serviceWorker.getRegistration().then(r => !!r && !!r.active)", timeout=15000)
        pagina.reload()  # la segunda carga ya la controla el service worker
        pagina.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
        # La precarga en reposo guarda Temporadas, Administración y Agente aunque nadie los haya abierto.
        pagina.wait_for_function(
            "caches.open('laplace-pwa-v1-assets').then(c => c.keys()).then(ks => ['Simulador', 'Admin', 'Agente'].every(n => ks.some(r => r.url.includes('/assets/' + n))))", timeout=25000)
        ctx.set_offline(True)
        for ruta in ("/ligas", "/agente", "/temporadas", "/admin"):
            pagina.goto(servidores["pwa"] + ruta)
            _esperar_titulo(pagina)
        assert [e for e in errores if "pageerror" in e or "Uncaught" in e or "Failed to fetch dynamically" in e] == [], errores
    finally:
        ctx.close()
