"""Diagnostico de la configuracion, sin arrancar el bot.

Comprueba, en orden:
  1. que las variables imprescindibles existan (sin mostrar sus valores),
  2. que el proveedor de IA acepte la key y liste modelos,
  3. que el modelo configurado exista de verdad,
  4. que una peticion de chat real responda,
  5. opcionalmente (--discord) que el token del bot sea valido.

Uso:
    python check.py
    python check.py --discord
"""

from __future__ import annotations

import asyncio
import sys
import time

import aiohttp

import config
from ai import AIClient, AIError


def ok(texto: str) -> None:
    print(f"  [ok]     {texto}")


def aviso(texto: str) -> None:
    print(f"  [aviso]  {texto}")


def fallo(texto: str) -> None:
    print(f"  [FALLO]  {texto}")


def estado(nombre: str, valor: str) -> None:
    print(f"  {nombre:<13} {'configurada' if valor else 'FALTA'}")


async def comprobar_ia() -> bool:
    print("\n== Configuracion ==")
    print(f"  AI_BASE_URL   {config.AI_BASE_URL}")
    print(f"  AI_MODEL      {config.AI_MODEL}")
    print(f"  AI_RESPALDOS  {', '.join(config.AI_MODEL_FALLBACK) or 'ninguno'}")
    estado("AI_API_KEY", config.AI_API_KEY)
    estado("DISCORD_TOKEN", config.DISCORD_TOKEN)
    print(f"  MAX_HISTORY   {config.MAX_HISTORY}")
    print(f"  AI_TIMEOUT    {config.AI_TIMEOUT}s")

    from_personalidad = config.cargar_personalidad() != config.AI_SYSTEM_PROMPT
    print(f"  PERSONALIDAD  {'personalidad.txt' if from_personalidad else 'AI_SYSTEM_PROMPT'}")
    modo = config.AI_REASONING_EFFORT or "default"
    pensamiento = (
        "on" if config.AI_THINKING is True else "off" if config.AI_THINKING is False else "default"
    )
    print(f"  RAZONAMIENTO {modo} | thinking: {pensamiento}")
    if config.AI_REASONING_EFFORT and config.AI_MAX_TOKENS < 1024:
        aviso("AI_MAX_TOKENS bajo para un modelo con razonamiento: usa 2048 o mas")

    cliente = AIClient(
        api_key=config.AI_API_KEY,
        base_url=config.AI_BASE_URL,
        model=config.AI_MODEL,
        # Prueba neutral: sin personalidad, para que el test sea determinista.
        system_prompt="Responde de forma literal y muy breve, sin adoptar ningun personaje.",
        timeout=config.AI_TIMEOUT,
        max_tokens=config.AI_MAX_TOKENS,
        retries=config.AI_RETRIES,
        modelos_respaldo=config.AI_MODEL_FALLBACK,
        reasoning_effort=config.AI_REASONING_EFFORT,
        thinking=config.AI_THINKING,
    )

    try:
        print("\n== Modelos del proveedor ==")
        try:
            modelos = await cliente.listar_modelos()
        except AIError as exc:
            aviso(f"el proveedor no listo modelos: {exc}")
            modelos = []

        if modelos:
            ok(f"{len(modelos)} modelos disponibles")
            if config.AI_MODEL in modelos:
                ok(f"'{config.AI_MODEL}' existe")
            else:
                fallo(f"'{config.AI_MODEL}' NO esta en la lista")
                sufijo = config.AI_MODEL.split("/", 1)[-1]
                sugerencias = [m for m in modelos if m.endswith(sufijo)]
                if sugerencias:
                    print("           quisiste decir:")
                    for modelo in sugerencias[:5]:
                        print(f"             - {modelo}")
                print("           IDs disponibles:")
                for modelo in modelos[:40]:
                    print(f"             - {modelo}")
                if len(modelos) > 40:
                    print(f"             ... y {len(modelos) - 40} mas")

        print("\n== Peticion de chat ==")
        inicio = time.perf_counter()
        respuesta = await cliente.chat(
            [{"role": "user", "content": "Responde solo con la palabra: ok"}]
        )
        ms = (time.perf_counter() - inicio) * 1000
        ok(f"respuesta en {ms:.0f} ms: {respuesta[:160]!r}")
        if cliente.modelo_activo != config.AI_MODEL:
            aviso(f"respondio el respaldo '{cliente.modelo_activo}', no el principal")
        return True

    except AIError as exc:
        fallo(str(exc))
        return False
    finally:
        await cliente.close()


async def comprobar_discord() -> bool:
    print("\n== Token de Discord ==")
    if not config.DISCORD_TOKEN:
        fallo("DISCORD_TOKEN vacio")
        return False

    headers = {"Authorization": f"Bot {config.DISCORD_TOKEN}"}
    try:
        async with aiohttp.ClientSession() as sesion:
            async with sesion.get(
                "https://discord.com/api/v10/users/@me", headers=headers
            ) as resp:
                if resp.status != 200:
                    fallo(f"Discord respondio {resp.status} (token invalido o revocado)")
                    return False
                datos = await resp.json()
                ok(f"token valido, bot: {datos.get('username')} ({datos.get('id')})")
                return True
    except aiohttp.ClientError as exc:
        fallo(f"no pude conectar con Discord: {exc}")
        return False


async def main() -> int:
    print("Diagnostico del bot de Discord")
    try:
        config.validar()
    except SystemExit as exc:
        print(exc)
        return 2

    ia_ok = await comprobar_ia()
    discord_ok = True
    if "--discord" in sys.argv:
        discord_ok = await comprobar_discord()

    print("\n== Resultado ==")
    print(f"  IA:       {'lista' if ia_ok else 'con problemas'}")
    if "--discord" in sys.argv:
        print(f"  Discord:  {'listo' if discord_ok else 'con problemas'}")

    return 0 if ia_ok and discord_ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
