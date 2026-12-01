"""AG-2 (AU-5): el autopiloto elige y registra TODOS los partidos de las ligas con cobertura y ninguno fuera de ellas, y es idempotente.

Base construida con las migraciones reales (`base_migrada`), un modelo sintetico activo de verdad (el servicio del modelo corre, no se sustituye) y fixtures de `partidos_dia`;
solo se fija el resolutor de ligas (que depende de los datos historicos locales) y el reloj. Sin salir a internet (la suite bloquea la red).
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

pytest.importorskip("numpy")
pytest.importorskip("hypothesis")

from test_ml_robustez import artefacto  # noqa: E402, F401  (fixture del modelo sintetico, de alcance de modulo)

from backend.api.ml.laplace import registro, servicio  # noqa: E402
from backend.api.models.ml_modelo import MlPrediccion  # noqa: E402
from backend.api.models.partidos import PartidoDia  # noqa: E402
from backend.api.models.predicciones import PronosticoExperimental  # noqa: E402
from backend.api.services import laboratorio_pronosticos as lab  # noqa: E402
from backend.api.services import modelo_historico  # noqa: E402

AHORA = datetime(2026, 11, 10, 12, 0, tzinfo=timezone.utc)            # 09:00 en Chile (UTC-3 en noviembre)
LIGA_CUBIERTA, LIGA_AJENA = "Liga Cubierta", "Liga Ajena"


@pytest.fixture()
def db(base_migrada, artefacto, tmp_path, monkeypatch):
    monkeypatch.setattr(registro, "RUTA_ARTEFACTOS", tmp_path / "artefactos")
    s = base_migrada("head")()
    lab.asegurar_experimentos_base(s)
    mid = registro.registrar_modelo(s, "jer", "v1", artefacto["art"], None, None)
    modelo = s.get(registro.MlModelo, mid)
    modelo.estado = "activo"
    s.commit()
    registro.escribir_puntero(modelo)                                # el laboratorio lee el modelo vigente por el puntero en disco, sin sesion
    equipos = sorted(artefacto["art"]["ligas"]["AAA"]["estado"]["elo"])
    conocidos = set(equipos)

    def resolutor(datos, modelo_id=None):                              # solo la liga cubierta y con equipos que el modelo conoce
        if datos.get("liga") == LIGA_CUBIERTA and datos["local"] in conocidos and datos["visitante"] in conocidos:
            return "AAA", datos["local"], datos["visitante"]
        return None

    monkeypatch.setattr(servicio, "_resolver_real", resolutor)
    monkeypatch.setattr(lab, "_now", lambda: AHORA.isoformat())       # el corte de datos lo sella el laboratorio con su reloj
    monkeypatch.setattr(modelo_historico, "validar_historico", lambda d: (False, "sin datos historicos en la prueba"))
    s.equipos = equipos
    yield s
    s.close()


def _agregar(db, match_id, liga, local, visitante, fecha, hora, status="scheduled"):
    db.add(PartidoDia(fecha=fecha, match_id=match_id, liga_nombre=liga, local=local, visitante=visitante, hora_chile=hora, status=status))


def _preparar(db):
    e = db.equipos
    cubiertos = [(f"c{i}", e[i], e[i + 1]) for i in range(6)]                       # 6 partidos de la liga cubierta, dentro de las proximas 48 h
    for i, (mid, local, visita) in enumerate(cubiertos):
        _agregar(db, mid, LIGA_CUBIERTA, local, visita, "2026-11-10" if i < 3 else "2026-11-11", "18:00" if i % 2 else "20:30")
    ajenos = [(f"x{i}", f"Ajeno{i}", f"Otro{i}") for i in range(4)]                  # liga sin cobertura: nunca entran
    for mid, local, visita in ajenos:
        _agregar(db, mid, LIGA_AJENA, local, visita, "2026-11-10", "19:00")
    _agregar(db, "lejos", LIGA_CUBIERTA, e[7], e[8], "2026-11-14", "18:00")           # cubierta pero fuera del horizonte de 48 h
    _agregar(db, "terminado", LIGA_CUBIERTA, e[8], e[9], "2026-11-10", "20:00", status="finished")
    _agregar(db, "empezado", LIGA_CUBIERTA, e[0], e[2], "2026-11-10", "08:00")        # ya empezo (08:00 en Chile, antes del «ahora»)
    db.commit()
    return {m for m, _, _ in cubiertos}, {m for m, _, _ in ajenos} | {"lejos", "terminado", "empezado"}


def _estado(db):
    filas = sorted((f.partido_id, f.variante) for f in db.query(PronosticoExperimental))
    return filas, db.query(MlPrediccion).count()


def test_registra_todos_los_de_la_liga_cubierta_y_ninguno_fuera_de_ella(db):
    cubiertos, excluidos = _preparar(db)
    r = lab.registrar_proximos(db, AHORA)
    registrados = {f.partido_id for f in db.query(PronosticoExperimental).filter_by(variante="laplace_modelo")}
    assert registrados == cubiertos, r
    assert r["registrados"] == len(cubiertos) and r["sin_cobertura"] == 4
    en_algun_registro = {f.partido_id for f in db.query(PronosticoExperimental)}
    assert en_algun_registro.isdisjoint(excluidos)                                   # ni el modelo ni ninguna otra variante tocaron lo excluido


def test_una_segunda_corrida_no_duplica_nada(db):
    _preparar(db)
    lab.registrar_proximos(db, AHORA)
    antes = _estado(db)
    segunda = lab.registrar_proximos(db, AHORA)
    assert segunda["registrados"] == 0
    assert _estado(db) == antes
    assert len(antes[0]) == len(set(antes[0]))                                       # ningun (partido, variante) repetido


def test_cada_registro_se_sella_antes_del_inicio_del_partido(db):
    _preparar(db)
    lab.registrar_proximos(db, AHORA)
    for f in db.query(PronosticoExperimental).filter_by(variante="laplace_modelo"):
        assert f.corte_datos_en <= f.hora_kickoff, (f.partido_id, f.corte_datos_en, f.hora_kickoff)


def _orden_de_proceso(db, monkeypatch, ranking):
    """El orden en que `registrar_proximos` toma los partidos (se anota cada vez que consulta al módulo histórico)."""
    from backend.api.services import prioridad_evidencia

    visto: list[str] = []
    def espia(datos):
        visto.append(f"{datos['liga']}|{datos['local']}")
        return False, "sin datos historicos en la prueba"    # no encadena con la llamada anterior

    monkeypatch.setattr(modelo_historico, "validar_historico", espia)
    monkeypatch.setattr(prioridad_evidencia, "ranking", lambda _db: ranking)
    lab.registrar_proximos(db, AHORA)
    return visto


def test_los_partidos_de_las_ligas_mejor_evaluadas_se_toman_primero_dentro_de_cada_fecha(db, monkeypatch):
    """AUT-5: con la liga ajena mejor evaluada que la cubierta, sus partidos de hoy se toman antes aunque empiecen más tarde; con ranking vacío rige la hora de siempre."""
    _preparar(db)
    sin_ranking = _orden_de_proceso(db, monkeypatch, {})
    primeros_sin = [v.split("|")[0] for v in sin_ranking[:3]]
    assert LIGA_CUBIERTA in primeros_sin                                                    # a las 18:00 y 19:00 hay partidos de la cubierta antes que los ajenos de las 19:00 en adelante

    db.query(PronosticoExperimental).delete()
    db.commit()
    ranking = {"ligaajena": {"grupo": 0, "puntaje": 0.1, "n": 100, "origen": "en vivo", "log_loss": 0.9}, "ligacubierta": {"grupo": 2, "puntaje": -0.1, "n": 100, "origen": "en vivo", "log_loss": 1.2}}
    con_ranking = _orden_de_proceso(db, monkeypatch, ranking)
    hoy = [v for v in con_ranking if v.startswith(LIGA_AJENA)]
    assert len(hoy) == 4 and [v.split("|")[0] for v in con_ranking[:4]] == [LIGA_AJENA] * 4   # los 4 de hoy de la liga mejor evaluada, primero
    assert sorted(con_ranking) == sorted(sin_ranking)                                         # nada se excluyó ni se repitió: solo cambió el orden
