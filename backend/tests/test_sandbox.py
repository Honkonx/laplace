"""El sandbox (`sandbox/laplace_sandbox.py`): reproducibilidad por semilla, importadores hostiles, aislamiento y recorrido de punta a punta (plan 14, SB-2 a SB-10).

El recorrido corre el comando real sobre una base temporal con las migraciones reales; lo único que se sustituye es el exterior (aquí ni existe: el sandbox no abre red)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import socket
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("laplace_sandbox", RAIZ / "sandbox" / "laplace_sandbox.py")
sb = importlib.util.module_from_spec(_spec)
sys.modules["laplace_sandbox"] = sb
_spec.loader.exec_module(sb)

from backend.api.ml.laplace import simulacion  # noqa: E402


def _sha(ruta: Path) -> str | None:
    return hashlib.sha256(ruta.read_bytes()).hexdigest() if ruta.is_file() else None


def _huella_del_sistema() -> dict:
    """Lo que el sandbox NUNCA debe cambiar: la base real, los artefactos del modelo y el puntero vigente (contenido), y el `.env` (tamaño y fecha: no se lee)."""
    artefactos = RAIZ / "backend" / "api" / "ml" / "artefactos"
    env = RAIZ / ".env"
    return {"base": _sha(RAIZ / "backend" / "db" / "bot_deportivo.db"), "vigente": _sha(artefactos / "laplace" / "vigente.json"),
            "artefactos": sorted((str(p.relative_to(artefactos)), p.stat().st_size, p.stat().st_mtime_ns) for p in artefactos.rglob("*") if p.is_file()),
            "env": (env.stat().st_size, env.stat().st_mtime_ns) if env.is_file() else None}


def _correr(argv: list[str], capsys) -> tuple[int, str]:
    codigo = sb.main(argv)
    salida = capsys.readouterr()
    return codigo, salida.out + salida.err


@pytest.fixture()
def salidas(tmp_path):
    return tmp_path / "salidas"


def _inventar(salidas, capsys, semilla=3, escenario="balanceada", equipos=10, temporadas=3) -> Path:
    codigo, _ = _correr(["--salidas", str(salidas), "inventar", "--semilla", str(semilla), "--escenario", escenario, "--equipos", str(equipos), "--temporadas", str(temporadas)], capsys)
    assert codigo == 0
    return salidas / "datos" / f"{escenario}_s{semilla}.csv"


# ---------------------------------------------------------------- SB-3: modo inventado
def test_la_misma_semilla_da_la_misma_huella_y_otra_semilla_otra(salidas, capsys):
    a = sb.inventar_partidos("balanceada", 5, 8, 2)[0]
    b = sb.inventar_partidos("balanceada", 5, 8, 2)[0]
    c = sb.inventar_partidos("balanceada", 6, 8, 2)[0]
    assert simulacion.huella(a) == simulacion.huella(b) != simulacion.huella(c)
    ruta1 = _inventar(salidas, capsys, semilla=5, equipos=8, temporadas=2)
    h1 = _sha(ruta1)
    ruta2 = _inventar(salidas, capsys, semilla=5, equipos=8, temporadas=2)
    assert _sha(ruta2) == h1                                     # el CSV es byte a byte el mismo
    assert json.loads(ruta1.with_suffix(".meta.json").read_text())["procedencia"] == "sintetico"
    assert ruta1.with_suffix(".oraculo.json").is_file()          # la verdad queda aparte


def test_cada_escenario_genera_un_mundo_distinto_y_valido():
    huellas = {}
    for esc in sb.ESCENARIOS:
        partidos, oraculo = sb.inventar_partidos(esc, 4, 10, 3)
        esperados = 2 * 72 + 90 if esc == "ascendido" else 3 * 90         # el ascendido: 9 equipos las dos primeras temporadas, 10 la última
        assert len(partidos) == esperados and len(oraculo) == len(partidos)
        assert all(p["gl"] >= 0 and p["gv"] >= 0 for p in partidos)
        huellas[esc] = simulacion.huella(partidos)
    assert len(set(huellas.values())) == len(huellas)


def test_los_escenarios_tienen_la_propiedad_que_dicen():
    def reparto(esc, semilla):
        ps = sb.inventar_partidos(esc, semilla, 12, 4)[0]
        return {k: sum(1 for p in ps if p["resultado"] == k) / len(ps) for k in "HDA"}, ps
    empates = sum(reparto("empates", s)[0]["D"] for s in range(1, 6)) / 5
    normal = sum(reparto("balanceada", s)[0]["D"] for s in range(1, 6)) / 5
    assert empates > normal + 0.02                               # «muchos empates» de verdad
    ps = reparto("dominante", 2)[1]
    liga_antes, _ = sb._liga_escenario("dominante", 2, 12)
    lider = liga_antes.equipos[0]
    puntos = {}
    for p in ps:
        for eq, gf, gc in ((p["local"], p["gl"], p["gv"]), (p["visitante"], p["gv"], p["gl"])):
            puntos[eq] = puntos.get(eq, 0) + (3 if gf > gc else 1 if gf == gc else 0)
    assert max(puntos, key=puntos.get) == lider                  # «un equipo dominante» gana la liga
    asc = sb.inventar_partidos("ascendido", 2, 10, 3)[0]
    equipos_por_temporada = {t: {e for p in asc if p["temporada"] == t for e in (p["local"], p["visitante"])} for t in ("S1", "S2", "S3")}
    assert len(equipos_por_temporada["S1"]) == 9 and len(equipos_por_temporada["S3"]) == 10   # el ascendido solo aparece en la última


def test_un_escenario_desconocido_o_un_mundo_demasiado_chico_se_rechaza(salidas, capsys):
    with pytest.raises(sb.ErrorImportacion):
        sb.inventar_partidos("no_existe", 1)
    with pytest.raises(sb.ErrorImportacion):
        sb.inventar_partidos("balanceada", 1, equipos=3)
    with pytest.raises(sb.ErrorImportacion):
        sb.inventar_partidos("balanceada", 1, temporadas=1)


# ---------------------------------------------------------------- SB-4: importadores y casos hostiles
CANON = "fecha,liga,local,visitante,gl,gv\n2024-08-10,L1,Alfa,Bravo,2,1\n2024-08-17,L1,Bravo,Alfa,0,0\n2024-08-24,L1,Alfa,Bravo,1,3\n"


def _importar(salidas, capsys, contenido, nombre="datos.csv", procedencia="real", tmp=None, binario=False):
    ruta = (tmp or salidas.parent) / nombre
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(contenido if binario else contenido.encode("utf-8"))
    return _correr(["--salidas", str(salidas), "importar", str(ruta), "--procedencia", procedencia], capsys)


def test_importa_el_formato_canonico_y_deja_procedencia_y_calidad(salidas, capsys):
    codigo, salida = _importar(salidas, capsys, CANON)
    assert codigo == 0 and "importado: 3 partidos" in salida and "procedencia real" in salida
    partidos, procedencia = sb.cargar(salidas / "datos" / "datos.csv")
    assert procedencia == "real" and len(partidos) == 3


def test_importa_football_data_con_bom_separador_punto_y_coma_y_fecha_corta(salidas, capsys):
    csv_fd = "﻿Div;Date;HomeTeam;AwayTeam;FTHG;FTAG;B365H;B365D;B365A\nE0;10/08/24;Árbol FC;Ñandú;2;1;1,9;3.4;4.1\nE0;17/08/2024;Ñandú;Árbol FC;0;0;2.1;3.3;3.6\n".replace("1,9", "1.9")
    codigo, salida = _importar(salidas, capsys, csv_fd, nombre="E0.csv")
    assert codigo == 0, salida
    partidos, _ = sb.cargar(salidas / "datos" / "E0.csv")
    assert partidos[0]["local"] == "Árbol FC" and partidos[0]["fecha"].isoformat() == "2024-08-10"      # tildes y año de dos cifras
    assert partidos[0]["ap_prom"] == (1.9, 3.4, 4.1)                                                    # las cuotas pasan al mercado del informe


def test_importa_openfootball_y_salta_los_partidos_sin_marcador(salidas, capsys):
    j = {"name": "Liga X 2024", "matches": [{"date": "2024-08-10", "team1": "A", "team2": "B", "score": {"ft": [2, 1]}},
                                            {"date": "2024-08-17", "team1": "B", "team2": "A"}]}
    codigo, salida = _importar(salidas, capsys, json.dumps(j), nombre="of.json")
    assert codigo == 0 and "importado: 1 partidos" in salida


@pytest.mark.parametrize("contenido,motivo", [
    ("fecha,liga,local,visitante,gl\n2024-08-10,L1,A,B,2\n", "faltan"),                                    # CSV roto: falta una columna
    ("fecha,liga,local,visitante,gl,gv\n2024-08-10,L1,A,B,-1,0\n", "goles fuera de rango"),                # goles negativos
    ("fecha,liga,local,visitante,gl,gv\n2024-08-10,L1,A,B,dos,0\n", "valor inválido"),                     # goles que no son enteros
    ("fecha,liga,local,visitante,gl,gv\n2024-13-45,L1,A,B,1,0\n", "valor inválido"),                       # fecha imposible
    ("fecha,liga,local,visitante,gl,gv\n2024-08-10,L1,A,A,1,0\n", "contra sí mismo"),                      # local igual a visitante
    ("fecha,liga,local,visitante,gl,gv\n2024-08-10,L1,A,B,1,0\n2024-08-10,L1,A,B,1,0\n", "duplicado"),   # partido duplicado
    ("fecha,liga,local,visitante,gl,gv,cuota_local,cuota_empate,cuota_visitante\n2024-08-10,L1,A,B,1,0,0.5,3,4\n", "cuotas"),   # cuota <= 1
])
def test_los_datos_hostiles_se_rechazan_enteros_con_un_motivo_claro(salidas, capsys, contenido, motivo):
    codigo, salida = _importar(salidas, capsys, contenido)
    assert codigo == 2 and motivo in salida
    assert not (salidas / "datos" / "datos.csv").exists()                 # un archivo con una fila mala no deja nada a medias


def test_un_formato_que_no_es_csv_ni_json_y_una_ruta_con_puntos_puntos_se_rechazan(salidas, capsys, tmp_path):
    codigo, salida = _importar(salidas, capsys, "x", nombre="datos.txt")
    assert codigo == 2 and "formato no soportado" in salida
    codigo, salida = _correr(["--salidas", str(salidas), "importar", str(tmp_path / ".." / "x.csv"), "--procedencia", "real"], capsys)
    assert codigo == 2 and "contiene .." in salida


def test_un_archivo_enorme_se_rechaza_por_el_limite(salidas, capsys, monkeypatch):
    monkeypatch.setattr(sb, "MAX_BYTES", 50)
    codigo, salida = _importar(salidas, capsys, CANON)
    assert codigo == 2 and "demasiado grande" in salida


def test_la_procedencia_es_obligatoria_y_solo_real_o_sintetico(salidas, tmp_path, capsys):
    ruta = tmp_path / "d.csv"
    ruta.write_text(CANON, encoding="utf-8")
    for argv in (["importar", str(ruta)], ["importar", str(ruta), "--procedencia", "inventado"]):
        with pytest.raises(SystemExit) as e:
            sb.main(["--salidas", str(salidas), *argv])
        assert e.value.code == 2
    capsys.readouterr()
    (salidas / "datos").mkdir(parents=True)
    (salidas / "datos" / "sin.csv").write_text(CANON, encoding="utf-8")       # un CSV sin su .meta.json no se usa
    codigo, salida = _correr(["--salidas", str(salidas), "ventana", str(salidas / "datos" / "sin.csv"), "--desde", "2024-08-10", "--hasta", "2024-08-24"], capsys)
    assert codigo == 2 and "sin procedencia" in salida


# ---------------------------------------------------------------- SB-2: aislamiento y sin red
def test_sin_red_bloquea_otras_maquinas_y_se_restablece_al_salir():
    original = socket.create_connection
    with sb.sin_red():
        with pytest.raises(OSError, match="no abre conexiones de red"):
            socket.create_connection(("93.184.216.34", 80), timeout=1)
        with pytest.raises(OSError, match="no abre conexiones de red"):
            socket.socket().connect(("93.184.216.34", 80))
    assert socket.create_connection is original


def test_ningun_subcomando_cambia_la_base_real_ni_el_env_ni_los_artefactos(salidas, capsys):
    antes = _huella_del_sistema()
    ruta = _inventar(salidas, capsys)
    codigo, _ = _correr(["--salidas", str(salidas), "ventana", str(ruta), "--desde", "2022-08-01", "--hasta", "2022-09-30"], capsys)
    assert codigo == 0
    codigo, _ = _correr(["--salidas", str(salidas), "entrenar", str(ruta), "--corte", "2022-08-01"], capsys)
    assert codigo == 0
    _importar(salidas, capsys, CANON)
    assert _huella_del_sistema() == antes
    assert (salidas / "modelos").is_dir() and not list((RAIZ / "backend" / "api" / "ml" / "artefactos").rglob("*corte_2022*"))   # el modelo va a salidas/, nunca al vigente


# ---------------------------------------------------------------- SB-5, SB-6, SB-8: recorrido de punta a punta
def test_ventana_temporada_y_entrenar_informan_con_cero_fugas_y_contra_las_tres_referencias(salidas, capsys):
    ruta = _inventar(salidas, capsys)
    for argv in (["ventana", str(ruta), "--desde", "2022-08-01", "--hasta", "2022-10-31"], ["temporada", str(ruta), "--dias", "90"], ["entrenar", str(ruta), "--corte", "2022-08-01"]):
        codigo, salida = _correr(["--salidas", str(salidas), *argv], capsys)
        assert codigo == 0, salida
        assert "cero fugas=True" in salida and "tasa base" in salida and "mercado:" in salida and "oráculo" in salida and "procedencia=sintetico" in salida
    resultados = sorted((salidas / "informes").glob("*.json"))
    r = json.loads(resultados[0].read_text(encoding="utf-8"))
    assert r["procedencia"] == "sintetico" and r["version"]["sandbox"] == sb.VERSION_SANDBOX and r["cero_fugas"] is True
    assert r["diferencia_con_calculo_independiente"] < 1e-9 and r["diferencia_con_recorrido_directo"] < 1e-9
    assert r["informe"]["frente_al_mercado"]["n_con_cuotas"] == r["resumen"]["verificados"]          # las cuotas inventadas llegan al informe
    assert resultados[0].with_suffix(".md").read_text(encoding="utf-8").startswith("# Sandbox")


def test_el_modelo_entrenado_solo_ve_lo_anterior_al_corte(salidas, capsys, tmp_path):
    """Cambiar los resultados POSTERIORES al corte no altera el modelo; cambiar los anteriores sí (oráculo de la fuga)."""
    ruta = _inventar(salidas, capsys)
    corte = "2022-08-01"
    lineas = ruta.read_text(encoding="utf-8").splitlines()

    def variante(nombre: str, cambiar: str | None) -> Path:
        """`cambiar`: None (los datos tal cual), «anterior» (cambia los marcadores antes del corte) o «posterior» (cambia los de después)."""
        filas = [lineas[0]]
        for ln in lineas[1:]:
            c = ln.split(",")
            if cambiar and (c[0] < corte) == (cambiar == "anterior"):
                c[4], c[5] = c[5], str(int(c[4]) + 3)             # otro marcador
            filas.append(",".join(c))
        destino = tmp_path / "v" / nombre / "datos" / "mundo.csv"
        destino.parent.mkdir(parents=True)
        destino.write_text("\n".join(filas) + "\n", encoding="utf-8")
        destino.with_suffix(".meta.json").write_text(ruta.with_suffix(".meta.json").read_text(encoding="utf-8"), encoding="utf-8")
        return destino

    def entrenar(destino: Path) -> bytes:
        carpeta = tmp_path / "s" / destino.parent.parent.name
        codigo, salida = _correr(["--salidas", str(carpeta), "entrenar", str(destino), "--corte", corte], capsys)
        assert codigo == 0 and "NO es el modelo vigente" in salida
        return next((carpeta / "modelos").glob("*.json")).read_bytes()
    base = entrenar(variante("base", None))
    assert entrenar(variante("cambia_lo_posterior", "posterior")) == base                           # lo posterior al corte no se ve
    assert entrenar(variante("cambia_lo_anterior", "anterior")) != base                             # lo anterior sí cuenta


def test_un_corte_anterior_a_todos_los_datos_da_un_error_claro(salidas, capsys):
    ruta = _inventar(salidas, capsys)
    codigo, salida = _correr(["--salidas", str(salidas), "entrenar", str(ruta), "--corte", "2020-01-01"], capsys)
    assert codigo == 2 and "ninguna liga tiene partidos suficientes" in salida


def test_comparar_dos_corridas_iguales_da_cero_y_dos_mundos_distintos_no(salidas, capsys):
    a = _inventar(salidas, capsys, semilla=3)
    b = _inventar(salidas, capsys, semilla=4)
    informes = {}
    for nombre, ruta in (("a", a), ("a2", a), ("b", b)):
        capsys.readouterr()
        sb.main(["--salidas", str(salidas / nombre), "ventana", str(ruta), "--desde", "2022-08-01", "--hasta", "2022-10-31"])
        informes[nombre] = next((salidas / nombre / "informes").glob("ventana_*.json"))
    capsys.readouterr()
    codigo, salida = _correr(["--salidas", str(salidas), "comparar", str(informes["a"]), str(informes["a2"])], capsys)
    assert codigo == 0 and "diferencia máxima: 0.00e+00" in salida and "mismos datos: True" in salida
    codigo, salida = _correr(["--salidas", str(salidas), "comparar", str(informes["a"]), str(informes["b"])], capsys)
    assert codigo == 0 and "mismos datos: False" in salida and "diferencia máxima: 0.00e+00" not in salida


def test_informe_vuelve_a_escribir_el_md(salidas, capsys):
    ruta = _inventar(salidas, capsys)
    _correr(["--salidas", str(salidas), "ventana", str(ruta), "--desde", "2022-08-01", "--hasta", "2022-09-30"], capsys)
    j = next((salidas / "informes").glob("ventana_*.json"))
    j.with_suffix(".md").unlink()
    codigo, salida = _correr(["--salidas", str(salidas), "informe", str(j)], capsys)
    assert codigo == 0 and j.with_suffix(".md").is_file()


# ---------------------------------------------------------------- SB-1 y SB-9: contrato y plantillas
@pytest.mark.parametrize("plantilla", ["canonico.csv", "football-data.csv", "openfootball.json"])
def test_cada_plantilla_publicada_se_importa_sin_errores(salidas, capsys, plantilla):
    codigo, salida = _correr(["--salidas", str(salidas), "importar", str(RAIZ / "sandbox" / "plantillas" / plantilla), "--procedencia", "sintetico"], capsys)
    assert codigo == 0 and "importado:" in salida, salida


def test_el_ayuda_lista_todos_los_subcomandos(capsys):
    with pytest.raises(SystemExit) as e:
        sb.main(["--help"])
    assert e.value.code == 0
    salida = capsys.readouterr().out
    for comando in ("inventar", "importar", "ventana", "calibrar", "temporada", "entrenar", "informe", "comparar"):
        assert comando in salida


def test_calibrar_escribe_la_tabla_de_bandas_con_cero_fugas(salidas, capsys):
    ruta = _inventar(salidas, capsys)
    codigo, salida = _correr(["--salidas", str(salidas), "calibrar", str(ruta), "--desde", "2022-08-01", "--hasta", "2022-12-31"], capsys)
    assert codigo == 0 and "cero fugas=True" in salida and "bandas separadas con IC95" in salida
    r = json.loads(next((salidas / "informes").glob("calibrar_*.json")).read_text(encoding="utf-8"))
    assert r["calibracion"]["n"] == r["resumen"]["verificados"] and set(r["calibracion"]["bandas"]) == {"BAJA", "MEDIA", "ALTA"}


@pytest.mark.parametrize("escenario", sb.ESCENARIOS)
def test_todo_lo_que_se_inventa_se_vuelve_a_cargar(tmp_path, escenario):
    """Un favorito extremo puede redondear una cuota inventada a 1,00; el escritor la acota para que el importador no rechace lo que el propio sandbox generó."""
    for semilla in range(1, 7):
        partidos, _ = sb.inventar_partidos(escenario, semilla, 8, 3)
        ruta = tmp_path / f"{escenario}_{semilla}.csv"
        sb.escribir_csv(partidos, ruta, "sintetico")
        cargados, procedencia = sb.cargar(ruta)
        assert len(cargados) == len(partidos) and procedencia == "sintetico"
