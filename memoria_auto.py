"""Extraccion automatica de datos del usuario a partir del chat.

Se lanza despues de cada respuesta: le pide al modelo que saque solo datos
duraderos (nombre, ubicacion, preferencias, proyectos) en formato JSON.
"""

from __future__ import annotations

import json
import logging

from ai import AIClient, AIError

log = logging.getLogger("memoria_auto")

PROMPT = """Eres un extractor de datos. A partir del intercambio que recibes, lista
SOLO datos duraderos y utiles sobre el usuario: nombre, ciudad o pais, profesion,
gustos, preferencias de trato, proyectos o herramientas que usa.

Reglas:
- No inventes nada que no este dicho.
- No incluyas preguntas, saludos ni datos efimeros ("hoy", "ahora", "este mensaje").
- Cada dato debe ser una frase corta en espanol, en tercera persona.
- Si no hay nada que guardar, responde [].

Formato de respuesta: un JSON array de strings. Solo el JSON, sin explicaciones.
Ejemplo: ["se llama Daniel", "vive en Chile", "prefiere respuestas cortas"]"""


def _parsear(texto: str) -> list[str]:
    limpio = texto.strip()
    if limpio.startswith("```"):
        limpio = limpio.strip("`")
        if "\n" in limpio:
            limpio = limpio.split("\n", 1)[1]

    inicio, fin = limpio.find("["), limpio.rfind("]")
    if inicio == -1 or fin == -1:
        return []

    try:
        datos = json.loads(limpio[inicio : fin + 1])
    except json.JSONDecodeError:
        return []

    if not isinstance(datos, list):
        return []

    validos: list[str] = []
    for dato in datos:
        if isinstance(dato, str):
            dato = dato.strip()
            if dato and len(dato) <= 160:
                validos.append(dato)
    return validos[:5]


async def extraer_datos(cliente: AIClient, pregunta: str, respuesta: str) -> list[str]:
    """Devuelve los datos nuevos detectados (puede ser lista vacia)."""
    intercambio = f"Usuario: {pregunta[:1500]}\nAsistente: {respuesta[:1500]}"
    try:
        texto = await cliente.chat(
            [{"role": "user", "content": intercambio}],
            system_prompt=PROMPT,
            log_fallos=False,
        )
    except AIError as exc:
        log.debug("No pude extraer memoria: %s", exc)
        return []

    return _parsear(texto)
