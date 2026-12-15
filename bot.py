"""Bot de Discord con chat de IA.

Comandos:
    /chat <pregunta>  -> habla con la IA (recuerda el contexto por usuario)
    /reset            -> borra tu historial y tus datos guardados
    /recordar <dato>  -> guarda un dato tuyo para que la IA lo recuerde
    /memoria          -> muestra lo que el bot recuerda de ti
    /personalidad     -> define como habla el bot en este servidor (admins)
    /ping             -> latencia del bot
    /modelo           -> muestra el modelo configurado
    /log              -> ultimas lineas del log (solo admins)

Tambien responde cuando lo mencionas en un canal.
"""

from __future__ import annotations

import logging
from pathlib import Path

import discord
from discord import app_commands
from discord.ext import commands

import config
from ai import AIClient, AIError
from memoria import Memoria

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("bot")

LIMITE_MENSAJE = 1900  # Discord corta en 2000 caracteres

# Lo que ve el usuario. El detalle tecnico va solo al log.
MENSAJE_ERROR = (
    "No pude responder ahora mismo. El servicio de IA esta fallando; "
    "intenta de nuevo en unos segundos."
)
LINEAS_LOG = 25


def dividir_texto(texto: str, limite: int = LIMITE_MENSAJE) -> list[str]:
    """Parte una respuesta larga en trozos que quepan en un mensaje."""
    partes: list[str] = []
    while len(texto) > limite:
        corte = texto.rfind("\n", 0, limite)
        if corte <= 0:
            corte = limite
        partes.append(texto[:corte].rstrip())
        texto = texto[corte:].lstrip("\n")
    if texto:
        partes.append(texto)
    return partes


class BotIA(commands.Bot):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        # Necesario para leer el texto cuando mencionan al bot.
        intents.message_content = True
        super().__init__(command_prefix="!", intents=intents)

        self.ai = AIClient(
            api_key=config.AI_API_KEY,
            base_url=config.AI_BASE_URL,
            model=config.AI_MODEL,
            system_prompt=config.AI_SYSTEM_PROMPT,
            timeout=config.AI_TIMEOUT,
            max_tokens=config.AI_MAX_TOKENS,
            retries=config.AI_RETRIES,
            modelos_respaldo=config.AI_MODEL_FALLBACK,
        )
        self.memoria = Memoria(max_historial=config.MAX_HISTORY)

    async def setup_hook(self) -> None:
        if config.GUILD_ID:
            guild = discord.Object(id=int(config.GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Comandos sincronizados al instante en el servidor %s", config.GUILD_ID)
        else:
            await self.tree.sync()
            log.info("Comandos globales sincronizados (pueden tardar hasta 1 hora)")

    async def close(self) -> None:
        await self.ai.close()
        await super().close()

    # ------------------------------------------------------------------ #
    # Historial y personalidad
    # ------------------------------------------------------------------ #
    @staticmethod
    def clave(interaction: discord.Interaction) -> str:
        return f"{interaction.guild_id or 0}:{interaction.user.id}"

    def system_prompt(self, clave: str, guild_id: int | None) -> str:
        base = self.memoria.personalidad(guild_id or 0) or config.AI_SYSTEM_PROMPT
        datos = self.memoria.datos_usuario(clave)
        if datos:
            base = base.rstrip() + "\n\nDatos que debes recordar de este usuario:\n" + "\n".join(
                f"- {dato}" for dato in datos
            )
        return base

    async def preguntar(self, clave: str, pregunta: str, guild_id: int | None = None) -> str:
        """Anade la pregunta al historial, consulta a la IA y guarda la respuesta."""
        self.memoria.agregar(clave, "user", pregunta)

        try:
            respuesta = await self.ai.chat(
                self.memoria.historial(clave),
                system_prompt=self.system_prompt(clave, guild_id),
            )
        except AIError:
            # No dejamos la pregunta huerfana en el historial.
            self.memoria.quitar_ultimo(clave)
            raise

        self.memoria.agregar(clave, "assistant", respuesta)
        return respuesta

    async def on_ready(self) -> None:
        log.info("Conectado como %s (id %s)", self.user, getattr(self.user, "id", "?"))
        log.info("Modelo de IA: %s en %s", config.AI_MODEL, config.AI_BASE_URL)
        if config.AI_MODEL_FALLBACK:
            log.info("Respaldos: %s", ", ".join(config.AI_MODEL_FALLBACK))


bot = BotIA()


# ---------------------------------------------------------------------- #
# Comandos de barra
# ---------------------------------------------------------------------- #
@bot.tree.command(name="chat", description="Habla con la IA")
@app_commands.describe(pregunta="Lo que quieres preguntar")
@app_commands.checks.cooldown(1, 3.0, key=lambda i: i.user.id)
async def chat(interaction: discord.Interaction, pregunta: str) -> None:
    await interaction.response.defer(thinking=True)

    try:
        respuesta = await bot.preguntar(
            bot.clave(interaction), pregunta, interaction.guild_id
        )
    except AIError as exc:
        log.warning("Error de IA: %s", exc)
        await interaction.followup.send(MENSAJE_ERROR)
        return

    partes = dividir_texto(respuesta)
    await interaction.followup.send(partes[0])
    for parte in partes[1:]:
        await interaction.followup.send(parte)


@bot.tree.command(name="reset", description="Borra tu historial y los datos que el bot recuerda de ti")
async def reset(interaction: discord.Interaction) -> None:
    borrados = bot.memoria.limpiar(bot.clave(interaction))
    if borrados:
        await interaction.response.send_message(
            f"Listo, olvide los {borrados} mensajes y los datos que tenia de ti.",
            ephemeral=True,
        )
    else:
        await interaction.response.send_message("No tenia nada guardado sobre ti.", ephemeral=True)


@bot.tree.command(name="recordar", description="Guarda un dato tuyo para que la IA lo recuerde siempre")
@app_commands.describe(dato="Ej: me llamo Daniel, soy de Chile, prefiero respuestas cortas")
async def recordar(interaction: discord.Interaction, dato: str) -> None:
    bot.memoria.recordar(bot.clave(interaction), dato)
    await interaction.response.send_message(
        f"Anotado: {dato[:200]}", ephemeral=True
    )


@bot.tree.command(name="memoria", description="Muestra lo que el bot recuerda de ti")
async def ver_memoria(interaction: discord.Interaction) -> None:
    clave = bot.clave(interaction)
    datos = bot.memoria.datos_usuario(clave)
    historial = bot.memoria.historial(clave)

    if not datos and not historial:
        await interaction.response.send_message(
            "Todavia no se nada de ti. Usa `/recordar` para darme datos.",
            ephemeral=True,
        )
        return

    lineas = [f"Contexto: {len(historial)}/{config.MAX_HISTORY} mensajes"]
    if datos:
        lineas.append("Datos guardados:")
        lineas.extend(f"- {dato}" for dato in datos)

    texto = "\n".join(lineas)[:1800]
    await interaction.response.send_message(f"```\n{texto}\n```", ephemeral=True)


@bot.tree.command(name="personalidad", description="Define como habla el bot en este servidor (admins)")
@app_commands.describe(texto="Instrucciones de personalidad. Vacio = volver a la del .env")
@app_commands.checks.has_permissions(manage_guild=True)
async def personalidad(interaction: discord.Interaction, texto: str | None = None) -> None:
    guild_id = interaction.guild_id or 0
    if texto:
        bot.memoria.set_personalidad(guild_id, texto)
        await interaction.response.send_message(
            f"Personalidad actualizada para este servidor:\n> {texto[:400]}", ephemeral=True
        )
    else:
        bot.memoria.set_personalidad(guild_id, None)
        await interaction.response.send_message(
            "Personalidad propia eliminada; vuelvo a la del `.env`.", ephemeral=True
        )


@bot.tree.command(name="ping", description="Muestra la latencia del bot")
async def ping(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(f"Pong! {round(bot.latency * 1000)} ms", ephemeral=True)


@bot.tree.command(name="modelo", description="Muestra el modelo de IA en uso")
async def modelo(interaction: discord.Interaction) -> None:
    respaldos = ", ".join(config.AI_MODEL_FALLBACK) or "ninguno"
    await interaction.response.send_message(
        f"Modelo: `{config.AI_MODEL}`\n"
        f"Respaldos: `{respaldos}`\n"
        f"Proveedor: `{config.AI_BASE_URL}`",
        ephemeral=True,
    )


@bot.tree.command(name="log", description="Ultimas lineas del log del bot (solo admins)")
@app_commands.checks.has_permissions(manage_guild=True)
async def ver_log(interaction: discord.Interaction) -> None:
    ruta = Path("bot.log")
    if not ruta.exists():
        await interaction.response.send_message(
            "No encuentro `bot.log` en el directorio del bot.", ephemeral=True
        )
        return

    try:
        lineas = ruta.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        await interaction.response.send_message(
            f"No pude leer el log: {exc}", ephemeral=True
        )
        return

    recorte = "\n".join(lineas[-LINEAS_LOG:]) or "(log vacio)"
    if len(recorte) > LIMITE_MENSAJE - 10:
        recorte = recorte[-(LIMITE_MENSAJE - 10):]
    await interaction.response.send_message(f"```\n{recorte}\n```", ephemeral=True)


@bot.tree.error
async def on_tree_error(interaction: discord.Interaction, error: app_commands.AppCommandError) -> None:
    if isinstance(error, app_commands.CommandOnCooldown):
        await interaction.response.send_message(
            f"Espera {error.retry_after:.1f} s antes de volver a usar el comando.", ephemeral=True
        )
        return

    if isinstance(error, app_commands.MissingPermissions):
        await interaction.response.send_message(
            "Necesitas el permiso de administrar el servidor para eso.", ephemeral=True
        )
        return

    log.exception("Error en comando: %s", error)
    mensaje = "Ocurrio un error inesperado."
    if interaction.response.is_done():
        await interaction.followup.send(mensaje, ephemeral=True)
    else:
        await interaction.response.send_message(mensaje, ephemeral=True)


# ---------------------------------------------------------------------- #
# Menciones en el canal
# ---------------------------------------------------------------------- #
@bot.event
async def on_message(message: discord.Message) -> None:
    if message.author.bot or bot.user is None or bot.user not in message.mentions:
        return

    # Quitamos las menciones del texto para quedarnos con la pregunta.
    texto = message.content
    for mencionado in message.mentions:
        texto = texto.replace(f"<@{mencionado.id}>", "").replace(f"<@!{mencionado.id}>", "")
    pregunta = texto.strip()

    if not pregunta:
        await message.reply(
            "Hola! Escribeme tu pregunta despues de mencionarme, o usa el comando `/chat`."
        )
        return

    clave = f"{message.guild.id if message.guild else 0}:{message.author.id}"
    async with message.channel.typing():
        try:
            respuesta = await bot.preguntar(
                clave, pregunta, message.guild.id if message.guild else None
            )
        except AIError as exc:
            log.warning("Error de IA: %s", exc)
            await message.reply(MENSAJE_ERROR, mention_author=False)
            return

    partes = dividir_texto(respuesta)
    await message.reply(partes[0], mention_author=False)
    for parte in partes[1:]:
        await message.channel.send(parte)


def main() -> None:
    config.validar()
    bot.run(config.DISCORD_TOKEN, log_handler=None)


if __name__ == "__main__":
    main()
