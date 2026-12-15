"""Cliente minimo para cualquier API compatible con OpenAI (chat/completions).

Soporta una lista de modelos de respaldo: si el principal esta caido
(DEGRADED, no existe, cuota agotada...), prueba con el siguiente.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import aiohttp

log = logging.getLogger("ai")

# Marcadores que NVIDIA (y otros) devuelven cuando la instancia del modelo no sirve.
MARCADORES_CAIDA = (
    "degraded",
    "cannot be invoked",
    "temporarily",
    "overloaded",
    "unavailable",
    "no instances",
)


class AIError(Exception):
    """Error controlado al hablar con el proveedor de IA."""


class _Fallo(AIError):
    """Fallo que permite reintentar o probar otro modelo."""

    def __init__(self, mensaje: str, espera: float = 0.0) -> None:
        super().__init__(mensaje)
        self.espera = espera


class AIClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        system_prompt: str,
        timeout: int = 60,
        max_tokens: int = 800,
        retries: int = 1,
        modelos_respaldo: list[str] | None = None,
        reasoning_effort: str = "",
        thinking: bool | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.modelos_respaldo = [m for m in (modelos_respaldo or []) if m]
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.retries = max(0, retries)
        self.reasoning_effort = reasoning_effort.strip().lower()
        self.thinking = thinking
        self._ultimo_bueno: str | None = None
        self._session: aiohttp.ClientSession | None = None

    # ------------------------------------------------------------------ #
    # Infraestructura
    # ------------------------------------------------------------------ #
    @property
    def modelos(self) -> list[str]:
        """Modelo principal + respaldos, con el ultimo que funciono primero."""
        todos = [self.model, *self.modelos_respaldo]
        if self._ultimo_bueno and self._ultimo_bueno in todos:
            todos.remove(self._ultimo_bueno)
            todos.insert(0, self._ultimo_bueno)
        return list(dict.fromkeys(todos))

    @property
    def modelo_activo(self) -> str:
        """Modelo que respondio por ultima vez (o el principal si aun no hubo suerte)."""
        return self._ultimo_bueno or self.model

    async def _session_activa(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout)
            )
        return self._session

    def _cabeceras(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()

    # ------------------------------------------------------------------ #
    # Chat
    # ------------------------------------------------------------------ #
    async def chat(
        self,
        messages: list[dict[str, str]],
        system_prompt: str | None = None,
        log_fallos: bool = True,
    ) -> str:
        fallos: list[str] = []
        sistema = system_prompt or self.system_prompt

        for modelo in self.modelos:
            for intento in range(self.retries + 1):
                try:
                    texto = await self._chat_una_vez(modelo, messages, sistema)
                    self._ultimo_bueno = modelo
                    return texto
                except _Fallo as exc:
                    fallos.append(f"{modelo}: {exc}")
                    if exc.espera and intento < self.retries:
                        await asyncio.sleep(exc.espera)
                        continue
                    if log_fallos:
                        log.warning("Modelo %s no disponible: %s", modelo, exc)
                    else:
                        log.debug("Modelo %s no disponible: %s", modelo, exc)
                    break

        detalle = " | ".join(fallos[-4:]) if fallos else "sin detalle"
        raise AIError(f"Ningun modelo respondio. {detalle}")

    async def _chat_una_vez(
        self, modelo: str, messages: list[dict[str, str]], system_prompt: str
    ) -> str:
        payload: dict[str, Any] = {
            "model": modelo,
            "messages": [{"role": "system", "content": system_prompt}, *messages],
            "temperature": 0.7,
            "max_tokens": self.max_tokens,
        }
        opcionales: list[str] = []

        if self.reasoning_effort:
            payload["reasoning_effort"] = self.reasoning_effort
            opcionales.append("reasoning_effort")
        if self.thinking is not None:
            payload["chat_template_kwargs"] = {"enable_thinking": self.thinking}
            opcionales.append("chat_template_kwargs")

        session = await self._session_activa()
        try:
            status, reason, data, headers = await self._post(session, payload)

            # Si el proveedor no acepta los controles de razonamiento, se quitan
            # y se reintenta una vez; asi el mismo cliente sirve para cualquier modelo.
            if status == 400 and opcionales:
                texto = str(data).lower()
                if any(clave in texto for clave in (*opcionales, "thinking", "reasoning")):
                    log.info(
                        "El proveedor no acepta %s; lo desactivo para este cliente",
                        ", ".join(opcionales),
                    )
                    for clave in opcionales:
                        payload.pop(clave, None)
                    self.reasoning_effort = ""
                    self.thinking = None
                    status, reason, data, headers = await self._post(session, payload)

            if status == 200:
                return self._extraer_texto(data)

            detalle = self._detalle_error(status, reason, data)
            raise self._clasificar(status, reason, data, detalle, headers)

        except asyncio.TimeoutError as exc:
            raise _Fallo(
                f"el proveedor tardo mas de {self.timeout} s", espera=1.0
            ) from exc
        except aiohttp.ClientError as exc:
            raise _Fallo(f"fallo de conexion: {exc}", espera=1.0) from exc

    async def _post(
        self, session: aiohttp.ClientSession, payload: dict[str, Any]
    ) -> tuple[int, str | None, Any, dict[str, str]]:
        async with session.post(
            f"{self.base_url}/chat/completions",
            json=payload,
            headers=self._cabeceras(),
        ) as resp:
            try:
                data = await resp.json(content_type=None)
            except ValueError:
                data = {"detail": (await resp.text())[:300]}
            return resp.status, resp.reason, data, dict(resp.headers)

    # ------------------------------------------------------------------ #
    # Utilidades
    # ------------------------------------------------------------------ #
    async def listar_modelos(self) -> list[str]:
        """Devuelve los IDs de modelo que expone el proveedor (si lo soporta)."""
        session = await self._session_activa()
        try:
            async with session.get(
                f"{self.base_url}/models", headers=self._cabeceras()
            ) as resp:
                data = await resp.json(content_type=None)
                if resp.status != 200:
                    raise AIError(self._detalle_error(resp.status, resp.reason, data))
                return sorted(m.get("id", "") for m in data.get("data", []) if m.get("id"))
        except asyncio.TimeoutError as exc:
            raise AIError("El listado de modelos tardo demasiado.") from exc
        except aiohttp.ClientError as exc:
            raise AIError(f"No pude conectar con el proveedor de IA: {exc}") from exc

    @staticmethod
    def _clasificar(
        status: int,
        reason: str | None,
        data: Any,
        detalle: str,
        headers: Any,
    ) -> AIError:
        """Decide si el error permite reintentar / cambiar de modelo."""
        texto = str(data).lower() + " " + detalle.lower()

        if status == 429:
            return _Fallo(detalle, espera=AIClient._espera_reintento(headers))

        if status == 503 or any(m in texto for m in MARCADORES_CAIDA):
            return _Fallo(detalle, espera=2.0)

        if status in (403, 404):
            return _Fallo(detalle)

        return AIError(detalle)

    @staticmethod
    def _extraer_texto(data: Any) -> str:
        try:
            eleccion = data["choices"][0]
            mensaje = eleccion["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIError(f"Respuesta inesperada del proveedor: {data}") from exc

        contenido = (mensaje.get("content") or "").strip()
        if contenido:
            return contenido

        # Modelos con modo "thinking" a veces ponen todo en reasoning_content.
        razonamiento = (
            mensaje.get("reasoning_content") or mensaje.get("reasoning") or ""
        ).strip()
        if razonamiento and eleccion.get("finish_reason") != "length":
            return razonamiento

        if eleccion.get("finish_reason") == "length":
            raise _Fallo(
                "el modelo gasto todo el presupuesto en razonar: sube AI_MAX_TOKENS "
                "(2048 o mas) o baja AI_REASONING_EFFORT"
            )

        return (
            "El modelo no devolvio texto. Suele pasar con modelos que activan "
            "razonamiento por defecto: prueba con otro modelo."
        )

    @staticmethod
    def _espera_reintento(headers: Any) -> float:
        valor = headers.get("Retry-After") if headers else None
        try:
            return min(max(float(valor), 1.0), 10.0)
        except (TypeError, ValueError):
            return 3.0

    @staticmethod
    def _detalle_error(status: int, reason: str | None, data: object) -> str:
        detalle = ""
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                detalle = str(error.get("message", ""))
            elif error:
                detalle = str(error)

            if not detalle:
                for clave in ("detail", "message", "msg"):
                    valor = data.get(clave)
                    if valor:
                        detalle = str(valor)
                        break

            if not detalle:
                detalle = str(data)

        base = f"el proveedor respondio {status} {reason or ''}".strip()
        pistas = {
            400: "peticion rechazada",
            401: "revisa AI_API_KEY",
            403: "la key no tiene permiso para ese modelo",
            404: "el modelo no existe",
            422: "parametros rechazados",
            429: "sin cuota o demasiadas peticiones",
        }
        if status in pistas:
            base += f" ({pistas[status]})"

        detalle = detalle.strip().replace("\n", " ")[:300]
        return f"{base}: {detalle}" if detalle else base
