"""Entradas (cuerpos de petición) de los endpoints del agente (plan C, DT-6): salen de `routers/agent.py` para bajarlo de 400 líneas; el router las vuelve a exponer con los mismos nombres."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ChatInput(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    session_id: str | None = None
    channel: str = Field(default="web", pattern="^(web|pwa|android|telegram_agent)$")
    usar_ia: bool = False
    incognito: bool = False


class TaskInput(BaseModel):
    kind: str
    payload: dict = Field(default_factory=dict)
    parent_id: str | None = None
    idempotency_key: str | None = Field(default=None, max_length=255)
    max_attempts: int = Field(default=2, ge=1, le=2)
    timeout_seconds: int = Field(default=60, ge=5, le=120)


class MemoryInput(BaseModel):
    agent_id: str = Field(default="laplace", min_length=1, max_length=100)
    scope: str = Field(default="usuario", pattern="^(usuario|global)$")
    kind: str = Field(default="preferencia", min_length=1, max_length=32)
    topic_key: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=4000)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    source: str = Field(default="usuario", max_length=255)
    sensibilidad: str = Field(default="normal", pattern="^(normal|sensible|privada)$")
    expira_en: str | None = None


class ToolInput(BaseModel):
    arguments: dict = Field(default_factory=dict)
