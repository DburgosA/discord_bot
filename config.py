"""Carga y validacion de la configuracion desde el archivo .env."""

from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()

DISCORD_TOKEN: str = os.getenv("DISCORD_TOKEN", "").strip()
GUILD_ID: str = os.getenv("GUILD_ID", "").strip()

AI_API_KEY: str = os.getenv("AI_API_KEY", "").strip()
AI_BASE_URL: str = os.getenv("AI_BASE_URL", "https://integrate.api.nvidia.com/v1").strip()
AI_MODEL: str = os.getenv("AI_MODEL", "nvidia/nemotron-3.5-bolt-e4b").strip()
AI_SYSTEM_PROMPT: str = os.getenv(
    "AI_SYSTEM_PROMPT",
    "Eres un asistente util y amable dentro de un servidor de Discord. "
    "Responde en espanol, de forma breve y clara.",
).strip()

MAX_HISTORY: int = int(os.getenv("MAX_HISTORY", "12"))
AI_TIMEOUT: int = int(os.getenv("AI_TIMEOUT", "60"))
AI_MAX_TOKENS: int = int(os.getenv("AI_MAX_TOKENS", "800"))
AI_RETRIES: int = int(os.getenv("AI_RETRIES", "1"))

# Modelos de respaldo, separados por coma. Si el principal esta caido
# (DEGRADED, 404, 503, 429...) se prueba el siguiente de la lista.
AI_MODEL_FALLBACK: list[str] = [
    m.strip()
    for m in os.getenv("AI_MODEL_FALLBACK", "").split(",")
    if m.strip()
]


def validar() -> None:
    """Lanza un error claro si falta algo imprescindible."""
    faltantes: list[str] = []

    if not DISCORD_TOKEN:
        faltantes.append("DISCORD_TOKEN")
    if not AI_API_KEY and "localhost" not in AI_BASE_URL and "127.0.0.1" not in AI_BASE_URL:
        faltantes.append("AI_API_KEY")

    if faltantes:
        raise SystemExit(
            "Faltan variables en el archivo .env: "
            + ", ".join(faltantes)
            + "\nCopia .env.example a .env y rellena los valores."
        )
