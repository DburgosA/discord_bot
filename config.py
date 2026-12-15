"""Carga y validacion de la configuracion desde el archivo .env."""

from __future__ import annotations

import os
from pathlib import Path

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

# Control de razonamiento para modelos "thinking" (GLM, DeepSeek, Qwen...).
# AI_REASONING_EFFORT: low | high | max (vacio = lo que decida el proveedor).
# AI_THINKING: off | on (vacio = no se envia nada).
# Ojo: GLM-5.3 / 5.3-Flash / 5.4 no permiten apagar el razonamiento; usa low.
AI_REASONING_EFFORT: str = os.getenv("AI_REASONING_EFFORT", "").strip().lower()
AI_THINKING: bool | None = {"on": True, "off": False}.get(
    os.getenv("AI_THINKING", "").strip().lower()
)

# Personalidad: se lee de este archivo si existe; si no, de AI_SYSTEM_PROMPT.
PERSONALIDAD_PATH: Path = Path(os.getenv("PERSONALIDAD_PATH", "personalidad.txt"))

# Extraer datos del usuario automaticamente tras cada respuesta (1/0).
# Desactivalo si te preocupa el cupo de la API: cada mensaje gasta 2 llamadas.
MEMORIA_AUTO: bool = os.getenv("MEMORIA_AUTO", "1").strip().lower() not in ("0", "false", "no")


def cargar_personalidad() -> str:
    """Prioridad: personalidad.txt > AI_SYSTEM_PROMPT > valor por defecto."""
    try:
        texto = PERSONALIDAD_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        texto = ""
    return texto or AI_SYSTEM_PROMPT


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
