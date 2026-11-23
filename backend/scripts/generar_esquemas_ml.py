"""backend/scripts/generar_esquemas_ml.py — escribe el esquema JSON de la ENTRADA de `POST /api/v1/ml/predict` a partir del código (plan B, MD-18).

El esquema de entrada sale de `routers/ml_modelo.EntradaPronostico` (pydantic) y se versiona en `docs/backend/esquemas/`. El de salida (`ml_predict_salida.schema.json`)
se mantiene a mano porque la respuesta es un diccionario, y `backend/tests/test_esquema_ml.py` lo contrasta con respuestas reales: si el contrato cambia sin tocar
el esquema, la prueba falla.

Uso:  python backend/scripts/generar_esquemas_ml.py          (reescribe ml_predict_entrada.schema.json)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from backend.api.routers.ml_modelo import VERSION_CONTRATO, EntradaPronostico  # noqa: E402

CARPETA = RAIZ / "docs" / "backend" / "esquemas"


def esquema_de_entrada() -> dict:
    return {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": f"laplace/ml/predict/entrada/{VERSION_CONTRATO}", **EntradaPronostico.model_json_schema()}


def main() -> None:
    CARPETA.mkdir(parents=True, exist_ok=True)
    destino = CARPETA / "ml_predict_entrada.schema.json"
    destino.write_text(json.dumps(esquema_de_entrada(), indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(f"escrito {destino.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
