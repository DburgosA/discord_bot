# Bot de Discord con IA

Bot en Python (`discord.py`) con comandos de barra y chat con IA mediante cualquier
API compatible con OpenAI (OpenAI, Groq, OpenRouter, DeepSeek, Ollama local...).

## Que incluye

| Comando | Que hace |
| --- | --- |
| `/chat <pregunta>` | Habla con la IA. Recuerda el contexto de cada usuario. |
| `/reset` | Borra tu historial de conversacion. |
| `/ping` | Latencia del bot. |
| `/modelo` | Muestra el modelo y proveedor configurados. |

Ademas responde cuando mencionas al bot en un canal: `@MiBot explicame que es un decorador`.

## Estructura

```
discord_bot/
  bot.py           # eventos y comandos
  ai.py            # cliente HTTP para el proveedor de IA
  config.py        # lectura y validacion del .env
  requirements.txt
  .env.example     # plantilla de configuracion
  start.bat        # arranque en Windows (crea el venv la primera vez)
```

## Puesta en marcha

### 1. Crear la aplicacion en Discord

1. Entra en <https://discord.com/developers/applications> y pulsa **New Application**.
2. Pestana **Bot** -> **Reset Token** y copia el token (no lo compartas).
3. En la misma pestana, activa **MESSAGE CONTENT INTENT** (necesario para las menciones).
4. Pestana **OAuth2 > URL Generator**:
   - Scopes: `bot` y `applications.commands`
   - Permisos: *Send Messages*, *Read Message History*, *Use Slash Commands*
5. Abre la URL generada y anade el bot a tu servidor.

### 2. Configurar el proyecto

Copia `.env.example` a `.env` y rellena los valores:

```
DISCORD_TOKEN=tu_token
GUILD_ID=id_de_tu_servidor   # opcional, pero hace que /chat aparezca al instante
AI_API_KEY=sk-...
AI_BASE_URL=https://api.openai.com/v1
AI_MODEL=gpt-4o-mini
```

El `GUILD_ID` lo obtienes con clic derecho en el servidor (con *Modo desarrollador* activado)
> *Copiar ID del servidor*.

Ejemplos de proveedor:

| Proveedor | `AI_BASE_URL` | `AI_MODEL` |
| --- | --- | --- |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| Ollama local | `http://localhost:11434/v1` | `llama3.2` |

### 3. Instalar dependencias y arrancar (tu, cuando quieras)

Requiere Python 3.10 o superior.

```powershell
cd discord_bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python bot.py
```

En Windows tambien puedes hacer doble clic en `start.bat`: crea el entorno virtual,
instala las dependencias y arranca el bot.

## Notas

- El historial vive en memoria: si reinicias el bot, se pierde.
- Cada usuario tiene su propio contexto (maximo `MAX_HISTORY` mensajes).
- Hay un cooldown de 3 s por usuario en `/chat` para no saturar la API.
- Si cambias el prompt de personalidad, edita `AI_SYSTEM_PROMPT` en el `.env`.
- `.env` esta en `.gitignore`: nunca subas el token a un repositorio.
