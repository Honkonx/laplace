"""validar_catalogo_apis.py — comprueba la estructura del catálogo oficial de las APIs (`docs/backend/apis_de_datos/`).

Qué comprueba (no que lo escrito sea cierto: eso lo contrasta quien lo lee con la fuente y con el código):
- existen los siete catálogos, `INDEX.md` y `OPORTUNIDADES.md`;
- cada catálogo trae `**Fecha de lectura:** AAAA-MM-DD`, la sección `## Endpoints` con su tabla (cada fila con URL oficial, fecha, marca de lectura y clasificación frente al
  código), la sección `## Campos` con su clasificación y la sección `## Sin verificar`;
- `OPORTUNIDADES.md` tiene una sección por fuente con su tabla (dato, uso posible, cuota, riesgo, esfuerzo, estado);
- `INDEX.md` enlaza los siete catálogos.

Uso: `python backend/scripts/validar_catalogo_apis.py [carpeta]` → sale con 0 si todo está en orden y con 1 si falta algo (lista cada defecto).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

CARPETA_POR_DEFECTO = Path(__file__).resolve().parents[2] / "docs" / "backend" / "apis_de_datos"
FUENTES = {
    "api-football": "api-football.md",
    "football-data.org": "football-data-org.md",
    "football-data.co.uk": "football-data-co-uk.md",
    "livescore6": "livescore6.md",
    "bsd": "bsd.md",
    "the-odds-api": "the-odds-api.md",
    "oddspapi": "oddspapi.md",
}
CLASES = ("usado siempre", "usado poco", "guardado sin uso", "descartado al guardar", "no usado")
MARCAS = ("[C]", "[C~]", "[S]", "[?]")
COLUMNAS_ENDPOINTS = ("Endpoint", "URL oficial", "Fecha", "Marca", "Parámetros", "Campos", "Límite y coste", "Plan gratis", "Clasificación", "Destino")
COLUMNAS_CAMPOS = ("Campo", "Endpoint", "Clasificación", "Destino")
COLUMNAS_OPORTUNIDADES = ("Dato", "Uso posible", "Cuota", "Riesgo", "Esfuerzo", "Estado")
_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _tabla(texto: str, seccion: str) -> tuple[list[str], list[list[str]]] | None:
    """(columnas, filas) de la primera tabla bajo `## seccion`; None si la sección no existe."""
    m = re.search(rf"^##\s+{re.escape(seccion)}\s*$", texto, re.M)
    if not m:
        return None
    resto = texto[m.end():]
    fin = re.search(r"^##\s", resto, re.M)
    cuerpo = resto[: fin.start()] if fin else resto
    lineas = [ln.strip() for ln in cuerpo.splitlines() if ln.strip().startswith("|")]
    if len(lineas) < 2:
        return [], []
    celdas = [[c.strip() for c in ln.strip("|").split("|")] for ln in lineas]
    columnas = celdas[0]
    filas = [f for f in celdas[2:] if any(f)]   # la fila 1 es la de guiones
    return columnas, filas


def _validar_fuente(nombre: str, ruta: Path) -> list[str]:
    errores: list[str] = []
    texto = ruta.read_text(encoding="utf-8")
    if not re.search(r"\*\*Fecha de lectura:\*\*\s*\d{4}-\d{2}-\d{2}", texto):
        errores.append(f"{ruta.name}: falta «**Fecha de lectura:** AAAA-MM-DD»")
    endpoints = _tabla(texto, "Endpoints")
    if endpoints is None:
        errores.append(f"{ruta.name}: falta la sección «## Endpoints»")
    else:
        columnas, filas = endpoints
        if tuple(columnas) != COLUMNAS_ENDPOINTS:
            errores.append(f"{ruta.name}: columnas de «Endpoints» = {columnas}; deben ser {list(COLUMNAS_ENDPOINTS)}")
        elif not filas:
            errores.append(f"{ruta.name}: la tabla «Endpoints» no tiene filas")
        for i, fila in enumerate(filas, 1):
            if len(fila) != len(COLUMNAS_ENDPOINTS):
                errores.append(f"{ruta.name}: Endpoints fila {i} tiene {len(fila)} celdas (¿un «|» dentro de una celda?)")
                continue
            d = dict(zip(COLUMNAS_ENDPOINTS, fila))
            if not d["URL oficial"].startswith("http"):
                errores.append(f"{ruta.name}: Endpoints fila {i} ({d['Endpoint']}): la URL oficial no empieza con http")
            if not _FECHA.match(d["Fecha"]):
                errores.append(f"{ruta.name}: Endpoints fila {i} ({d['Endpoint']}): fecha «{d['Fecha']}» no es AAAA-MM-DD")
            if d["Marca"] not in MARCAS:
                errores.append(f"{ruta.name}: Endpoints fila {i} ({d['Endpoint']}): marca «{d['Marca']}» no es una de {MARCAS}")
            if not d["Clasificación"].startswith(CLASES):
                errores.append(f"{ruta.name}: Endpoints fila {i} ({d['Endpoint']}): clasificación «{d['Clasificación']}» no empieza por {CLASES}")
            if not d["Destino"]:
                errores.append(f"{ruta.name}: Endpoints fila {i} ({d['Endpoint']}): falta el destino (variable, tabla.columna o caché con TTL; «ninguno» si no se guarda)")
    campos = _tabla(texto, "Campos")
    if campos is None:
        errores.append(f"{ruta.name}: falta la sección «## Campos»")
    else:
        columnas, filas = campos
        if tuple(columnas) != COLUMNAS_CAMPOS:
            errores.append(f"{ruta.name}: columnas de «Campos» = {columnas}; deben ser {list(COLUMNAS_CAMPOS)}")
        elif not filas:
            errores.append(f"{ruta.name}: la tabla «Campos» no tiene filas")
        for i, fila in enumerate(filas, 1):
            if len(fila) != len(COLUMNAS_CAMPOS):
                errores.append(f"{ruta.name}: Campos fila {i} tiene {len(fila)} celdas")
            elif not fila[2].startswith(CLASES):
                errores.append(f"{ruta.name}: Campos fila {i} ({fila[0]}): clasificación «{fila[2]}» no empieza por {CLASES}")
    if not re.search(r"^##\s+Sin verificar\s*$", texto, re.M):
        errores.append(f"{ruta.name}: falta la sección «## Sin verificar» (aunque diga «Nada»)")
    return errores


def _validar_oportunidades(ruta: Path) -> list[str]:
    errores: list[str] = []
    texto = ruta.read_text(encoding="utf-8")
    for nombre in FUENTES:
        tabla = _tabla(texto, nombre)
        if tabla is None:
            errores.append(f"OPORTUNIDADES.md: falta la sección «## {nombre}»")
            continue
        columnas, filas = tabla
        if tuple(columnas) != COLUMNAS_OPORTUNIDADES:
            errores.append(f"OPORTUNIDADES.md: columnas de «{nombre}» = {columnas}; deben ser {list(COLUMNAS_OPORTUNIDADES)}")
        elif not filas:
            errores.append(f"OPORTUNIDADES.md: la tabla de «{nombre}» no tiene filas")
        else:
            for i, fila in enumerate(filas, 1):
                if len(fila) != len(COLUMNAS_OPORTUNIDADES) or not all(fila):
                    errores.append(f"OPORTUNIDADES.md: «{nombre}» fila {i} incompleta (todas las celdas llevan texto)")
    return errores


def validar(carpeta: Path) -> list[str]:
    """Lista de defectos del catálogo; vacía si está en orden."""
    errores: list[str] = []
    if not carpeta.is_dir():
        return [f"no existe la carpeta {carpeta}"]
    for nombre, archivo in FUENTES.items():
        ruta = carpeta / archivo
        if not ruta.is_file():
            errores.append(f"falta el catálogo de {nombre}: {archivo}")
        else:
            errores.extend(_validar_fuente(nombre, ruta))
    indice = carpeta / "INDEX.md"
    if not indice.is_file():
        errores.append("falta INDEX.md")
    else:
        texto = indice.read_text(encoding="utf-8")
        errores.extend(f"INDEX.md no enlaza {archivo}" for archivo in FUENTES.values() if archivo not in texto)
    oportunidades = carpeta / "OPORTUNIDADES.md"
    if not oportunidades.is_file():
        errores.append("falta OPORTUNIDADES.md")
    else:
        errores.extend(_validar_oportunidades(oportunidades))
    return errores


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    carpeta = Path(argv[0]) if argv else CARPETA_POR_DEFECTO
    errores = validar(carpeta)
    if errores:
        print(f"CATÁLOGO CON {len(errores)} DEFECTO(S):")
        for e in errores:
            print(f"  - {e}")
        return 1
    print(f"CATÁLOGO EN ORDEN: {len(FUENTES)} fuentes, INDEX.md y OPORTUNIDADES.md ({carpeta})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
