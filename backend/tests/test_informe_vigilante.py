"""`backend/scripts/informe_vigilante.py`: lee el CSV del vigilante de Termux y juzga una operación continua contra criterios escritos."""
from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "backend" / "scripts"))

import informe_vigilante as iv  # noqa: E402

CABECERA = "ts_utc,backend_http,backend_ms,agente_http,agente_ms,rss_backend_mb,rss_agente_mb,disco_libre_mb,bateria_pct,bateria_c,reinicios_total"


def _csv(tmp_path, filas: list[str]) -> Path:
    ruta = tmp_path / "vigilante.csv"
    ruta.write_text("\n".join([CABECERA, *filas]) + "\n", encoding="utf-8")
    return ruta


def _serie(n=300, caida=(), hueco=None, rss0=180, rss1=185, temp=33.0):
    """n vueltas de 60 s. `caida`: rango de índices con backend 503; `hueco`: (inicio, largo) de vueltas que faltan (aparato apagado)."""
    t0 = datetime(2026, 12, 10, 0, 0, tzinfo=timezone.utc)
    filas = []
    for i in range(n):
        if hueco and hueco[0] <= i < hueco[0] + hueco[1]:
            continue
        t = (t0 + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")
        cod = "503" if i in caida else "200"
        rss = rss0 + (rss1 - rss0) * i / max(1, n - 1)
        filas.append(f"{t},{cod},{100 + i % 20},200,{50 + i % 10},{rss:.0f},100,{4000 - i},{90 - i // 50},{temp},0")
    return filas


def _analizar(tmp_path, **kw):
    return iv.analizar(iv.leer_csv(_csv(tmp_path, _serie(**kw))), [])


def test_una_operacion_sana_cumple_todos_los_criterios(tmp_path):
    r = _analizar(tmp_path)
    assert r["muestras"] == 300 and r["huecos"] == 0
    assert r["backend"]["disponibilidad_tiempo_pct"] == 100.0 and r["backend"]["p50_ms"] is not None
    assert {estado for _, _, estado in iv.veredicto(r)} == {"OK"}


def test_una_caida_del_backend_baja_la_disponibilidad_y_falla_el_criterio(tmp_path):
    r = _analizar(tmp_path, caida=range(100, 130))
    assert abs(r["backend"]["disponibilidad_tiempo_pct"] - 90.0) < 0.5
    assert ("FALLO" in {e for c, _, e in iv.veredicto(r) if c.startswith("Disponibilidad")})


def test_un_hueco_por_aparato_apagado_cuenta_como_caida_aunque_ninguna_vuelta_fallo(tmp_path):
    r = _analizar(tmp_path, hueco=(100, 60))
    assert r["huecos"] == 1 and 55 <= r["hueco_max_min"] <= 65
    assert r["backend"]["disponibilidad_muestras_pct"] == 100.0, "las vueltas que sí hubo respondieron bien"
    assert r["backend"]["disponibilidad_tiempo_pct"] < 85.0, "pero el tiempo esperado incluye el hueco"
    assert r["cobertura_pct"] < 85.0


def test_la_deriva_de_memoria_y_la_temperatura_se_avisan(tmp_path):
    r = _analizar(tmp_path, n=400, rss0=150, rss1=250, temp=41.0)
    estados = {c.split(" ")[0] + c.split(" ")[1]: e for c, _, e in iv.veredicto(r)}
    assert r["memoria"]["deriva_pct"] > 50
    assert any(c.startswith("Deriva") and e == "AVISO" for c, _, e in iv.veredicto(r)), estados
    assert any(c.startswith("Temperatura") and e == "AVISO" for c, _, e in iv.veredicto(r))
    r2 = _analizar(tmp_path, temp=46.0)
    assert any(c.startswith("Temperatura") and e == "FALLO" for c, _, e in iv.veredicto(r2))


def test_el_informe_markdown_dice_el_periodo_y_lo_que_no_mide(tmp_path):
    texto = iv.a_markdown(iv.analizar(iv.leer_csv(_csv(tmp_path, _serie())), ["2026-12-10T01:00:00Z REINICIO motivo=x", "2026-12-10T01:01:00Z FALLO servicio=backend http=503 seguidos=1"]))
    assert "# Informe de operación continua" in texto and "## Veredicto frente a los criterios" in texto
    assert "REINICIO: 1" in texto and "FALLO: 1" in texto
    assert "Lo que este informe no mide" in texto


def test_con_menos_de_dos_vueltas_lo_dice_en_vez_de_inventar(tmp_path):
    assert "al menos 2" in iv.a_markdown(iv.analizar(iv.leer_csv(_csv(tmp_path, _serie(n=1))), []))


def test_las_lineas_rotas_o_con_campos_vacios_no_rompen_el_informe(tmp_path):
    filas = _serie(n=50) + ["no es una linea", "2026-12-10T05:00:00Z,000,,,,,,,,,", ",,,,,,,,,,"]
    r = iv.analizar(iv.leer_csv(_csv(tmp_path, filas)), [])
    assert r["muestras"] >= 50 and "backend" in r
