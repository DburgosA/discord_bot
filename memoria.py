"""Memoria del bot: historial, datos del usuario y personalidad por servidor.

Todo se guarda en un JSON local (por defecto `memoria.json`) para sobrevivir a
reinicios del proceso. En Colab eso alcanza mientras la sesion siga viva; al
reciclarse el runtime hay que empezar de cero.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger("memoria")

RUTA_POR_DEFECTO = Path(os.getenv("MEMORIA_PATH", "memoria.json"))


class Memoria:
    def __init__(
        self,
        ruta: Path = RUTA_POR_DEFECTO,
        max_historial: int = 12,
        max_datos: int = 20,
    ) -> None:
        self.ruta = Path(ruta)
        self.max_historial = max_historial
        self.max_datos = max_datos
        self._lock = threading.Lock()
        self._datos: dict[str, Any] = self._cargar()

    # ------------------------------------------------------------------ #
    # Persistencia
    # ------------------------------------------------------------------ #
    def _cargar(self) -> dict[str, Any]:
        try:
            contenido = self.ruta.read_text(encoding="utf-8")
            datos = json.loads(contenido)
            if not isinstance(datos, dict):
                raise ValueError("formato inesperado")
        except FileNotFoundError:
            return {"usuarios": {}, "personalidades": {}}
        except (OSError, ValueError) as exc:
            log.warning("No pude leer %s (%s); empiezo con memoria vacia", self.ruta, exc)
            return {"usuarios": {}, "personalidades": {}}

        datos.setdefault("usuarios", {})
        datos.setdefault("personalidades", {})
        return datos

    def _guardar(self) -> None:
        temporal = self.ruta.with_suffix(".tmp")
        try:
            with self._lock:
                temporal.write_text(
                    json.dumps(self._datos, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                temporal.replace(self.ruta)
        except OSError as exc:
            log.warning("No pude guardar la memoria: %s", exc)

    def _usuario(self, clave: str) -> dict[str, Any]:
        usuarios = self._datos.setdefault("usuarios", {})
        return usuarios.setdefault(clave, {"historial": [], "datos": []})

    # ------------------------------------------------------------------ #
    # Historial
    # ------------------------------------------------------------------ #
    def historial(self, clave: str) -> list[dict[str, str]]:
        return list(self._usuario(clave).get("historial", []))

    def agregar(self, clave: str, rol: str, contenido: str) -> None:
        usuario = self._usuario(clave)
        historial = usuario.setdefault("historial", [])
        historial.append({"role": rol, "content": contenido})

        exceso = len(historial) - self.max_historial
        if exceso > 0:
            del historial[:exceso]

        self._guardar()

    def quitar_ultimo(self, clave: str) -> None:
        historial = self._usuario(clave).setdefault("historial", [])
        if historial:
            historial.pop()
            self._guardar()

    def limpiar(self, clave: str) -> int:
        """Borra historial y datos del usuario. Devuelve cuantos mensajes habia."""
        usuario = self._usuario(clave)
        borrados = len(usuario.get("historial", []))
        usuario["historial"] = []
        usuario["datos"] = []
        self._guardar()
        return borrados

    # ------------------------------------------------------------------ #
    # Datos recordados ("memoria" propiamente dicha)
    # ------------------------------------------------------------------ #
    def datos_usuario(self, clave: str) -> list[str]:
        return list(self._usuario(clave).get("datos", []))

    def recordar(self, clave: str, dato: str) -> None:
        usuario = self._usuario(clave)
        datos = usuario.setdefault("datos", [])
        dato = dato.strip()
        if not dato:
            return
        if dato not in datos:
            datos.append(dato)
        del datos[: max(0, len(datos) - self.max_datos)]
        self._guardar()

    # ------------------------------------------------------------------ #
    # Personalidad por servidor
    # ------------------------------------------------------------------ #
    def personalidad(self, guild_id: int) -> str | None:
        return self._datos.get("personalidades", {}).get(str(guild_id))

    def set_personalidad(self, guild_id: int, texto: str | None) -> None:
        personalidades = self._datos.setdefault("personalidades", {})
        if texto:
            personalidades[str(guild_id)] = texto.strip()
        else:
            personalidades.pop(str(guild_id), None)
        self._guardar()
