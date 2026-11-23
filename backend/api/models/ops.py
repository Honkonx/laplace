"""models/ops.py — eventos operativos del coordinador (`ops_eventos`) y su estado compartido (`ops_estado`: latido, cuotas, revisiones pesadas del modelo).

Un evento es UNA situación que quien opera el sistema debe conocer (una cuota casi agotada, una fuente caída, un trabajo atrasado): se abre cuando aparece, se actualiza mientras dure y se resuelve cuando
se normaliza; `clave` identifica la situación (no se duplica). Lo escribe el coordinador (proceso del agente) y lo leen el backend y las pantallas de administración.
"""
from __future__ import annotations

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.api.db.session import Base


class OpsEvento(Base):
    __tablename__ = "ops_eventos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clave: Mapped[str] = mapped_column(String(96), nullable=False, index=True)             # p. ej. «cuota:livescore6», «backend_vivo», «trabajo:verificar_partidos»
    nivel: Mapped[str] = mapped_column(String(10), nullable=False)                          # critico | aviso | info
    estado: Mapped[str] = mapped_column(String(10), nullable=False, default="abierto", index=True)   # abierto | resuelto
    titulo: Mapped[str] = mapped_column(String(160), nullable=False)
    detalle: Mapped[str | None] = mapped_column(Text, nullable=True)
    veces: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sanos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)                  # ciclos seguidos sin la señal (para no resolver por un parpadeo)
    primera_vez: Mapped[str] = mapped_column(String(24), nullable=False)
    ultima_vez: Mapped[str] = mapped_column(String(24), nullable=False)
    resuelto_en: Mapped[str | None] = mapped_column(String(24), nullable=True)
    avisado_en: Mapped[str | None] = mapped_column(String(24), nullable=True)               # último aviso enviado
    nivel_avisado: Mapped[str | None] = mapped_column(String(10), nullable=True)
    accion: Mapped[str | None] = mapped_column(Text, nullable=True)                         # lo que el coordinador hizo o propuso, en una línea
    accion_en: Mapped[str | None] = mapped_column(String(24), nullable=True)
    pendiente: Mapped[str | None] = mapped_column(String(40), nullable=True)                # acción que espera el «sí» de quien opera (nombre de la acción)
    decision: Mapped[str | None] = mapped_column(String(10), nullable=True)                 # si | no | vencida


class OpsEstado(Base):
    __tablename__ = "ops_estado"

    clave: Mapped[str] = mapped_column(String(64), primary_key=True)
    valor_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    actualizado_en: Mapped[str] = mapped_column(String(24), nullable=False)
