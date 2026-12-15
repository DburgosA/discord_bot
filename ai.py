"""Cliente minimo para cualquier API compatible con OpenAI (chat/completions)."""

from __future__ import annotations

import asyncio
from typing import Any

import aiohttp


class AIError(Exception):
    """Error controlado al hablar con el proveedor de IA."""


class _Reintentable(AIError):
    """Error temporal (429) que merece un reintento con espera."""

    def __init__(self, mensaje: str, espera: float) -> None:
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
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.retries = max(0, retries)
        self._session: aiohttp.ClientSession | None = None

    # ------------------------------------------------------------------ #
    # Infraestructura HTTP
    # ------------------------------------------------------------------ #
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
    async def chat(self, messages: list[dict[str, str]]) -> str:
        """Envia el historial y devuelve la respuesta del modelo."""
        for intento in range(self.retries + 1):
            try:
                return await self._chat_una_vez(messages)
            except _Reintentable as exc:
                if intento >= self.retries:
                    raise AIError(str(exc)) from exc
                await asyncio.sleep(exc.espera)

        raise AIError("No pude obtener respuesta del proveedor de IA.")

    async def _chat_una_vez(self, messages: list[dict[str, str]]) -> str:
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": self.system_prompt}, *messages],
            "temperature": 0.7,
            "max_tokens": self.max_tokens,
        }

        session = await self._session_activa()
        try:
            async with session.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=self._cabeceras(),
            ) as resp:
                data = await resp.json(content_type=None)

                if resp.status == 429:
                    espera = self._espera_reintento(resp.headers)
                    raise _Reintentable(
                        self._detalle_error(resp.status, resp.reason, data)
                        + f" Reintento en {espera:.0f} s.",
                        espera,
                    )

                if resp.status != 200:
                    raise AIError(self._detalle_error(resp.status, resp.reason, data))

                return self._extraer_texto(data)

        except asyncio.TimeoutError as exc:
            raise AIError(
                f"El proveedor de IA tardo mas de {self.timeout} s en responder."
            ) from exc
        except aiohttp.ClientError as exc:
            raise AIError(f"No pude conectar con el proveedor de IA: {exc}") from exc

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
    def _extraer_texto(data: Any) -> str:
        try:
            mensaje = data["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise AIError(f"Respuesta inesperada del proveedor: {data}") from exc

        contenido = (mensaje.get("content") or "").strip()
        if contenido:
            return contenido

        # Modelos con modo "thinking" a veces ponen todo en reasoning_content.
        razonamiento = (mensaje.get("reasoning_content") or "").strip()
        if razonamiento:
            return razonamiento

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

        base = f"El proveedor de IA respondio {status} {reason or ''}".strip()
        if status == 400:
            base += " (peticion rechazada: modelo o parametros no validos)"
        elif status == 401:
            base += " (revisa AI_API_KEY)"
        elif status == 403:
            base += " (la key no tiene permiso para ese modelo)"
        elif status == 404:
            base += f" (modelo '{detalle or 'desconocido'}' no existe; usa check.py para listar los disponibles)"
        elif status == 429:
            base += " (sin cuota o demasiadas peticiones)"
        elif status == 422:
            base += " (parametros rechazados por el proveedor)"

        detalle = detalle.strip().replace("\n", " ")[:300]
        return f"{base}: {detalle}" if detalle else base
