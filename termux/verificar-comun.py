#!/usr/bin/env python3
"""verificar-comun.py — comprueba configuración y servicios de Laplace.

Se ejecuta dentro del entorno activo (nativo, proot o udocker). No inicia ni
detiene nada: solo lee archivos, consulta los puertos locales y, si se pide,
prueba los tokens de Telegram con getMe.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ENV = RAIZ / ".env"
DB = RAIZ / "backend" / "db" / "bot_deportivo.db"
DIST_WEB = RAIZ / "frontend" / "dist"
DIST_PWA = RAIZ / "pwa" / "dist"
PUERTO_BACKEND = int(os.getenv("LAPLACE_PUERTO_BACKEND", "9001"))
PUERTO_PWA = int(os.getenv("LAPLACE_PUERTO_PWA", "9004"))
PUERTO_AGENTE = int(os.getenv("LAPLACE_PUERTO_AGENTE", "9100"))

resultados: list[dict[str, str]] = []


def agregar(componente: str, estado: str, detalle: str) -> None:
    resultados.append({"componente": componente, "estado": estado, "detalle": detalle})


def leer_env() -> dict[str, str]:
    valores: dict[str, str] = {}
    if not ENV.exists():
        return valores
    for linea in ENV.read_text(encoding="utf-8", errors="replace").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        valores[clave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def http(url: str, timeout: float = 5.0) -> tuple[int, str, bytes]:
    with urllib.request.urlopen(url, timeout=timeout) as respuesta:  # noqa: S310
        return respuesta.status, respuesta.headers.get_content_type(), respuesta.read()


def revisar_doctor() -> None:
    doctor = RAIZ / "backend" / "scripts" / "doctor.py"
    if not doctor.is_file():
        agregar("Diagnóstico", "fallo", "no existe backend/scripts/doctor.py")
        return
    try:
        proceso = subprocess.run(  # noqa: S603
            [sys.executable, str(doctor), "--json"],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            timeout=180,
            check=False,
        )
    except Exception as exc:  # noqa: BLE001
        agregar("Diagnóstico", "fallo", f"no se pudo ejecutar doctor: {type(exc).__name__}")
        return
    if proceso.returncode != 0:
        agregar("Diagnóstico", "fallo", f"doctor terminó con código {proceso.returncode}")
        return
    try:
        datos = json.loads(proceso.stdout)
    except json.JSONDecodeError:
        agregar("Diagnóstico", "fallo", "doctor no devolvió JSON válido")
        return
    for item in datos:
        revision = str(item.get("revision", "?"))
        if revision in ("Backend", "Agente", "Base de datos", "Web"):
            continue
        estado = str(item.get("estado", "aviso"))
        detalle = str(item.get("detalle", ""))
        if estado == "ok":
            agregar(revision, "ok", detalle)
        elif estado == "fallo":
            agregar(revision, "fallo", detalle)
        else:
            agregar(revision, "aviso", detalle)


def revisar_archivos() -> None:
    if DB.is_file():
        agregar("Base de datos", "ok", f"{DB.name} ({DB.stat().st_size // (1024 * 1024)} MB)")
    else:
        agregar("Base de datos", "fallo", f"falta {DB.relative_to(RAIZ)}")

    web = DIST_WEB / "index.html"
    if web.is_file():
        agregar("Web", "ok", "frontend/dist/index.html")
    else:
        agregar("Web", "aviso", "falta frontend/dist/index.html; usa --con-web para compilarla")

    if DIST_PWA.is_dir():
        for nombre in ("index.html", "manifest.json", "sw.js"):
            ruta = DIST_PWA / nombre
            if ruta.is_file():
                agregar("PWA", "ok", f"pwa/dist/{nombre}")
            else:
                agregar("PWA", "aviso", f"falta pwa/dist/{nombre}")
    else:
        agregar("PWA", "aviso", "pwa/dist no está compilada; usa --con-web para compilarla")

    modelo = RAIZ / "modelo"
    if modelo.is_dir() and any(modelo.iterdir()):
        agregar("Modelo", "ok", "modelo/ presente")
    else:
        agregar("Modelo", "fallo", "falta modelo/")

def revisar_backend() -> None:
    try:
        estado, _, cuerpo = http(f"http://127.0.0.1:{PUERTO_BACKEND}/health")
        datos = json.loads(cuerpo)
        if estado == 200 and datos.get("status") == "ok":
            agregar("Backend", "ok", f"responde en {PUERTO_BACKEND} (versión {datos.get('version', '?')})")
        else:
            agregar("Backend", "fallo", f"health inesperado en {PUERTO_BACKEND}")
    except Exception as exc:  # noqa: BLE001
        agregar("Backend", "fallo", f"no responde en {PUERTO_BACKEND}: {type(exc).__name__}")


def revisar_agente() -> None:
    try:
        estado, _, cuerpo = http(f"http://127.0.0.1:{PUERTO_AGENTE}/health")
        datos = json.loads(cuerpo)
        if estado == 200 and datos.get("status") == "ok":
            agregar("Agente", "ok", f"responde en {PUERTO_AGENTE}")
        else:
            agregar("Agente", "fallo", f"health inesperado en {PUERTO_AGENTE}")
    except Exception as exc:  # noqa: BLE001
        agregar("Agente", "fallo", f"no responde en {PUERTO_AGENTE}: {type(exc).__name__}")


def revisar_web() -> None:
    try:
        estado, tipo, cuerpo = http(f"http://127.0.0.1:{PUERTO_BACKEND}/")
        if estado == 200 and tipo in ("text/html", "application/xhtml+xml") and b"<html" in cuerpo.lower():
            agregar("Página web", "ok", f"responde en {PUERTO_BACKEND}")
        else:
            agregar("Página web", "fallo", f"respuesta inesperada en {PUERTO_BACKEND}")
    except Exception as exc:  # noqa: BLE001
        agregar("Página web", "fallo", f"no responde en {PUERTO_BACKEND}: {type(exc).__name__}")

    if not DIST_PWA.is_dir():
        if not any(r["componente"] == "PWA" and r["estado"] == "aviso" for r in resultados):
            agregar("PWA", "aviso", "pwa/dist no está compilada; no se revisa el puerto 9004")
        return

    try:
        estado, tipo, cuerpo = http(f"http://127.0.0.1:{PUERTO_PWA}/")
        if estado == 200 and tipo in ("text/html", "application/xhtml+xml") and b"<html" in cuerpo.lower():
            agregar("PWA", "ok", f"responde en {PUERTO_PWA}")
        else:
            agregar("PWA", "fallo", f"respuesta inesperada en {PUERTO_PWA}")
    except Exception as exc:  # noqa: BLE001
        agregar("PWA", "fallo", f"no responde en {PUERTO_PWA}: {type(exc).__name__}")

    try:
        estado, _, cuerpo = http(f"http://127.0.0.1:{PUERTO_PWA}/manifest.json")
        datos = json.loads(cuerpo)
        if estado == 200 and datos.get("name"):
            agregar("PWA manifest", "ok", f"manifest.json válido ({datos.get('name')})")
        else:
            agregar("PWA manifest", "fallo", "manifest.json inválido")
    except Exception as exc:  # noqa: BLE001
        agregar("PWA manifest", "fallo", f"manifest.json no disponible: {type(exc).__name__}")

    try:
        estado, _, cuerpo = http(f"http://127.0.0.1:{PUERTO_PWA}/sw.js")
        if estado == 200 and (b"serviceWorker" in cuerpo or b"addEventListener" in cuerpo):
            agregar("Service Worker", "ok", "sw.js disponible")
        else:
            agregar("Service Worker", "aviso", "sw.js respondió, pero no parece un service worker")
    except Exception as exc:  # noqa: BLE001
        agregar("Service Worker", "fallo", f"sw.js no disponible: {type(exc).__name__}")


def revisar_telegram() -> None:
    env = leer_env()
    for componente, clave in (("Bot de Telegram", "TELEGRAM_BOT_TOKEN"), ("Bot del agente", "AGENT_TELEGRAM_BOT_TOKEN")):
        token = env.get(clave, "")
        if not token:
            agregar(componente, "fallo", f"falta {clave}")
            continue
        try:
            _, _, cuerpo = http(f"https://api.telegram.org/bot{token}/getMe", timeout=10.0)
            datos = json.loads(cuerpo)
            if datos.get("ok"):
                usuario = (datos.get("result") or {}).get("username", "?")
                agregar(componente, "ok", f"conecta como @{usuario}")
            else:
                agregar(componente, "fallo", f"Telegram rechazó el token: {datos.get('description', 'sin detalle')}")
        except Exception as exc:  # noqa: BLE001
            agregar(componente, "fallo", f"no se pudo consultar Telegram: {type(exc).__name__}")


def imprimir(json_salida: bool) -> int:
    fallos = sum(1 for r in resultados if r["estado"] == "fallo")
    avisos = sum(1 for r in resultados if r["estado"] == "aviso")
    if json_salida:
        print(json.dumps({"resultados": resultados, "fallos": fallos, "avisos": avisos}, ensure_ascii=False, indent=2))
    else:
        for r in resultados:
            marca = {"ok": "[OK]   ", "aviso": "[AVISO]", "fallo": "[FALLO]"}[r["estado"]]
            print(f"{marca} {r['componente']}: {r['detalle']}")
        print(f"\nResultado: {fallos} fallo(s), {avisos} aviso(s).")
    return 0 if fallos == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="Verifica configuración y servicios de Laplace.")
    ap.add_argument("--config", action="store_true", help="solo revisar archivos, .env y diagnóstico")
    ap.add_argument("--servicios", action="store_true", help="revisar backend, agente, web y PWA")
    ap.add_argument("--telegram", action="store_true", help="probar los tokens de Telegram con getMe")
    ap.add_argument("--sin-agente", action="store_true", help="no exigir que el agente esté encendido")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    args = ap.parse_args()

    if not args.config and not args.servicios:
        args.config = True
        args.servicios = True

    if args.config:
        revisar_doctor()
        revisar_archivos()
    if args.servicios:
        revisar_backend()
        if not args.sin_agente:
            revisar_agente()
        revisar_web()
    if args.telegram:
        revisar_telegram()

    return imprimir(args.json)


if __name__ == "__main__":
    sys.exit(main())
