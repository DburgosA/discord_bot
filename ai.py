"""Cliente minimo para cualquier API compatible con OpenAI (chat/completions)."""

from __future__ import annotations

import asyncio

import aiohttp


class AIError(Exception):
    """Error controlado al hablar con el proveedor de IA."""


class AIClient:
    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        system_prompt: str,
        timeout: int = 60,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.system_prompt = system_prompt
        self.timeout = timeout
        self._session: aiohttp.ClientSession | None = None

    async def _session_activa(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout)
            )
        return self._session

    async def chat(self, messages: list[dict[str, str]]) -> str:
        """Envia el historial y devuelve la respuesta del modelo."""
        payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": self.system_prompt}, *messages],
            "temperature": 0.7,
            "max_tokens": 800,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        session = await self._session_activa()
        try:
            async with session.post(
                f"{self.base_url}/chat/completions", json=payload, headers=headers
            ) as resp:
                data = await resp.json(content_type=None)

                if resp.status != 200:
                    raise AIError(self._detalle_error(resp.status, resp.reason, data))

                try:
                    contenido = data["choices"][0]["message"]["content"]
                except (KeyError, IndexError, TypeError) as exc:
                    raise AIError(f"Respuesta inesperada del proveedor: {data}") from exc

                return (contenido or "").strip() or "El modelo no devolvio texto."

        except asyncio.TimeoutError as exc:
            raise AIError("El proveedor de IA tardo demasiado en responder.") from exc
        except aiohttp.ClientError as exc:
            raise AIError(f"No pude conectar con el proveedor de IA: {exc}") from exc

    @staticmethod
    def _detalle_error(status: int, reason: str | None, data: object) -> str:
        detalle = ""
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                detalle = str(error.get("message", ""))
            elif error:
                detalle = str(error)

        base = f"El proveedor de IA respondio {status} {reason or ''}".strip()
        if status == 401:
            base += " (revisa AI_API_KEY)"
        elif status == 429:
            base += " (sin cuota o demasiadas peticiones)"
        return f"{base}: {detalle}" if detalle else base

    async def close(self) -> None:
        if self._session and not self._session.closed:
            await self._session.close()
