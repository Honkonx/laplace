"""install/comun/configurar_pantalla.py — presentación de `configurar.py` (salida con color, glifos y la ficha de una conexión).

Sale de `configurar.py` (plan D, PEND-5, DT-013) para que ese archivo no pase de 400 líneas; `configurar.py` reimporta estos nombres.
"""
from __future__ import annotations

import os
import sys
from typing import Callable

from backend.api.core import conexiones as cx

_COLORES = {"ok": "32", "bad": "31", "warn": "33", "acc": "36", "dim": "2", "neg": "1"}

_GLIFOS = {cx.ESTADO_OK: "✓", cx.ESTADO_FALLA: "✗", cx.ESTADO_AVISO: "⚠"}

class Pantalla:
    """Salida con color solo si hay terminal; `color=False` en los tests y al redirigir."""

    def __init__(self, escribir: Callable[[str], None] = print, color: bool | None = None):
        self.escribir = escribir
        self.color = sys.stdout.isatty() and not os.environ.get("NO_COLOR") if color is None else color

    def c(self, clave: str, texto: str) -> str:
        return f"\033[{_COLORES[clave]}m{texto}\033[0m" if self.color else texto

    def linea(self, texto: str = "") -> None:
        self.escribir(texto)

    def glifo(self, estado: str) -> str:
        return self.c(estado, _GLIFOS[estado])

def texto_coste(c: cx.Conexion) -> str:
    return "1 llamada de tu cuota de RapidAPI" if c.prueba.cobra_por_llamada else c.prueba.cuesta or ""

def _relleno(texto: str, ancho: int) -> str:
    return texto + " " * max(1, ancho - len(texto))

def pintar_detalle(p: Pantalla, c: cx.Conexion, r: cx.Resultado) -> None:
    p.linea()
    p.linea(f"{p.c('acc', f'{c.numero} · {c.nombre.upper()}')}   {p.glifo(r.estado)} {r.detalle}")
    p.linea(p.c("dim", "─" * 62))
    filas = [("Para qué sirve", c.sirve), ("Plan gratis", c.plan), ("Conseguir clave", c.enlace), ("Se guarda como", f"{c.variable} (en .env; nunca se vuelve a mostrar)"),
             ("Se prueba contra", c.host + ("  (esta API cobra cada llamada: se prueba solo si lo pides)" if c.prueba.cobra_por_llamada else "")
              + (f"  (la prueba cuesta {c.prueba.cuesta})" if c.prueba.cuesta else ""))]
    if c.grupo == "partidos":
        filas.append(("Cambiar proveedor", "el calendario usa el primero con clave y datos; para cambiar, pon la clave del otro y borra esta"))
    for etiqueta, valor in filas:
        p.linea(f" {p.c('dim', _relleno(etiqueta, 18))}{valor}")
    p.linea()
    p.linea(p.c("dim", "p = pegar o cambiar la clave · t = probar ahora · a = abrir el enlace · b = borrar la clave · v = volver"))


def _activar_ansi_en_windows() -> None:
    """Enciende el modo de secuencias ANSI de la consola de Windows (colores) sin pasar por un shell."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
        salida = kernel.GetStdHandle(-11)
        modo = ctypes.c_ulong()
        if kernel.GetConsoleMode(salida, ctypes.byref(modo)):
            kernel.SetConsoleMode(salida, modo.value | 0x0004)
    except Exception:  # noqa: BLE001 — sin colores no pasa nada
        pass
