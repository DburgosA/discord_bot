# README — Bot de Discord con IA

> **Documento escrito para que lo lea un agente de IA dentro de Google Colab.**
> Si eres una IA ejecutando este notebook: sigue las secciones en orden, no inventes pasos
> y pide al usuario solo lo que no puedas obtener por tu cuenta (token y API key).
>
> Atajo: abre **[`colab_inicio.ipynb`](colab_inicio.ipynb)** en Colab
> (`https://colab.research.google.com/github/DburgosA/discord_bot/blob/main/colab_inicio.ipynb`)
> y ejecuta las celdas en orden.

Bot de Discord en Python (`discord.py` 2.x) con chat de IA contra cualquier API compatible
con OpenAI. Responde por comando `/chat` y cuando lo mencionan en un canal.

Configuración por defecto en el repo: **NVIDIA NIM**
(`https://integrate.api.nvidia.com/v1` + `nvidia/nemotron-3.5-bolt-e4b`), que es gratis para
prototipos. Cambiar de proveedor es solo tocar `AI_BASE_URL` y `AI_MODEL`.

---

## 1. Reglas para el agente

1. **Nunca escribas el `DISCORD_TOKEN` ni la `AI_API_KEY` en la salida, en el repo, ni en un `.env`
   que se vaya a subir.** En Colab van en *Secrets* (`🔑` en la barra izquierda) y se leen con `userdata`.
2. **No importes `bot.py` dentro de una celda.** Jupyter ya tiene un event loop activo y `asyncio` falla.
   Siempre se ejecuta como proceso: `!python bot.py`.
3. **No bloquees el notebook.** Arranca el bot en segundo plano con `nohup` y revisa el log.
4. **No intentes mantener la sesión viva 24/7** (scripts de ping, `while True`, pestañas abiertas).
   Colab no es un host de producción y eso va contra sus términos.
5. Si algo falla, consulta la tabla de la sección 6 antes de cambiar código.

---

## 2. Requisitos previos (los consigue el usuario, no el agente)

- Token del bot: <https://discord.com/developers/applications> → tu app → **Bot** → *Reset Token*.
- En esa misma pestaña: **MESSAGE CONTENT INTENT** activado (necesario para responder a menciones).
- Bot invitado al servidor con scopes `bot` + `applications.commands` y permisos
  *Send Messages*, *Read Message History*, *Use Slash Commands*.
- API key del proveedor de IA (OpenAI, Groq, OpenRouter, DeepSeek…). Ollama local no necesita key.
- Opcional pero recomendado: `GUILD_ID` (clic derecho en el servidor → *Copiar ID del servidor*,
  con *Modo desarrollador* activo) para que los `/comandos` aparezcan al instante.

Solicita al usuario estos tres valores: `DISCORD_TOKEN`, `AI_API_KEY`, `GUILD_ID`.
Indícale que los añada en **Secrets** de Colab con esos nombres exactos.

---

## 3. Arranque paso a paso

### Celda 1 — código y dependencias

```python
!git clone https://github.com/DburgosA/discord_bot.git
%cd discord_bot
!pip install -q -r requirements.txt
```

Comprobación: `!ls` debe mostrar `bot.py`, `ai.py`, `config.py`, `requirements.txt`.

### Celda 2 — cargar secretos

```python
import os
from google.colab import userdata

for clave in ("DISCORD_TOKEN", "AI_API_KEY", "AI_BASE_URL", "AI_MODEL", "GUILD_ID"):
    try:
        valor = userdata.get(clave)
    except Exception:
        valor = None
    if valor:
        os.environ[clave] = valor.strip()
    else:
        print(f"AVISO: falta el secret {clave}")

# Proveedor de IA (ajusta si el usuario usa otro)
os.environ.setdefault("AI_BASE_URL", "https://integrate.api.nvidia.com/v1")
os.environ.setdefault("AI_MODEL", "nvidia/nemotron-3.5-bolt-e4b")

# Verificación sin exponer valores
print({k: ("ok" if os.getenv(k) else "FALTA") for k in ("DISCORD_TOKEN", "AI_API_KEY", "AI_BASE_URL", "AI_MODEL")})
```

### Celda 3 — diagnosticar antes de arrancar

```python
!python check.py --discord
```

Valida la key, lista los modelos, comprueba que `AI_MODEL` exista, lanza una petición
de chat real y verifica el token de Discord. Todo sin imprimir secretos.
Si algo sale `[FALLO]`, arréglalo antes de seguir: el bot arrancaría igual pero fallaría
en cada mensaje.

### Celda 4 — lanzar el bot

```python
!nohup python bot.py > bot.log 2>&1 &
!sleep 8
!tail -n 30 bot.log
```

Salida esperada (si aparece, está funcionando):

```
INFO     bot: Comandos sincronizados al instante en el servidor 123456789
INFO     bot: Conectado como MiBot#1234 (id 123456789)
INFO     bot: Modelo de IA: nvidia/nemotron-3.5-bolt-e4b en https://integrate.api.nvidia.com/v1
```

### Celda 4 — comprobación rápida

```python
!grep -i "Conectado como" bot.log || echo "NO CONECTADO"
!pgrep -af "python bot.py" || echo "PROCESO NO VIVO"
```

Si falla, ve a la sección 6. Para detener el bot: `!pkill -f "python bot.py"`.

---

## 4. Verificación funcional (pídesela al usuario)

El agente no puede hablar por Discord. Pide al usuario que, en el servidor:

1. Use `/ping` → debe responder `Pong! ... ms` (efímero).
2. Use `/chat pregunta:Hola, ¿quién eres?` → respuesta de la IA.
3. Mencione al bot: `@MiBot explícame qué es un decorador` → respuesta en el canal.
4. Use `/reset` → confirma que borró el historial.
5. Use `/modelo` → muestra modelo y proveedor.
6. Use `/recordar dato:me llamo Daniel` y luego `/memoria` → el dato aparece guardado.
7. Use `/personalidad` (admin) con un prompt corto → el tono cambia en los siguientes mensajes.

Si el 1 y 2 fallan, es token/permisos. Si el 3 falla, falta el *Message Content Intent*.

---

## 5. Personalidad y memoria

### Personalidad

Hay dos niveles, del más general al más específico:

1. **Global** (`AI_SYSTEM_PROMPT` en `.env` o en Secrets): define el tono por defecto.
2. **Por servidor** (`/personalidad` + texto, solo admins): sobrescribe la global en ese guild.
   `/personalidad` sin texto borra el override.

Ejemplos de prompt que funcionan bien:

```
Eres el asistente del servidor. Habla en espanol neutro, con humor seco y sin emojis.
Respuestas de una o dos frases. Si no sabes algo, dilo sin inventar.
```

```
Eres un gato llamado Michi que vive en el servidor. Responde en tercera persona,
con pereza y algun "miau" ocasional, pero da informacion correcta.
```

```
Eres un profesor tecnico. Explica paso a paso, con ejemplos cortos de codigo,
y termina siempre con una pregunta de comprobacion.
```

Consejos: di el idioma, el largo máximo y el tono. Evita prompts de 50 líneas: gastan
contexto en cada mensaje y el modelo los diluye.

### Memoria

| Tipo | Qué guarda | Dónde vive | Comando |
| --- | --- | --- | --- |
| Contexto | Últimos `MAX_HISTORY` mensajes (12 por defecto) | `memoria.json` | `/chat`, mención |
| Datos | Frases fijas que el usuario pide recordar | `memoria.json` | `/recordar <dato>` |
| Personalidad | Prompt por servidor | `memoria.json` | `/personalidad` |

- `/memoria` muestra contexto y datos del usuario; `/reset` borra ambos.
- Los datos se inyectan en el system prompt como "Datos que debes recordar de este usuario".
- `memoria.json` está en `.gitignore` y sobrevive a reinicios del proceso, pero **no** a un
  runtime de Colab reciclado: en ese caso se empieza de cero.
- Ruta configurable con `MEMORIA_PATH`.

Para memoria realmente duradera haría falta una base de datos (SQLite en disco persistente,
Postgres o Turso). Es el siguiente paso natural si esto te sirve de verdad.

---

## 6. Mapa del código

| Archivo | Responsabilidad |
| --- | --- |
| `bot.py` | `BotIA` (historial en memoria), comandos `/chat`, `/reset`, `/ping`, `/modelo`, `/log` (solo `manage_guild`), listener de menciones, cooldown 3 s por usuario. |
| `ai.py` | `AIClient`: `POST {AI_BASE_URL}/chat/completions` con `aiohttp`; rota por la lista de modelos de respaldo cuando el principal esta caido, reintenta ante 429 respetando `Retry-After`, usa `reasoning_content` si `content` viene vacío y traduce errores HTTP (`400`, `401`, `403`, `404`, `429`) a `AIError` con mensaje claro. |
| `memoria.py` | `Memoria`: historial, datos y personalidad persistidos en `memoria.json` (escritura atómica). |
| `check.py` | Diagnóstico sin arrancar el bot: valida la key, lista modelos, comprueba que `AI_MODEL` exista, lanza un chat de prueba y (con `--discord`) verifica el token. `python check.py --discord`. |
| `config.py` | Lee `.env` + variables de entorno, y `validar()` aborta si falta `DISCORD_TOKEN` o la key (salvo host local). |
| `requirements.txt` | `discord.py`, `python-dotenv`, `aiohttp`. |
| `start.bat` | Arranque en Windows: crea `.venv`, instala deps, ejecuta. Irrelevante en Colab. |
| `colab_inicio.ipynb` | Notebook listo para abrir en Colab: clonar, cargar secretos, diagnosticar y arrancar. |

Comportamiento relevante:

- Historial por usuario y servidor, recortado a `MAX_HISTORY` mensajes (por defecto 12). Vive en RAM:
  se pierde al reiniciar el proceso (normal y aceptable en Colab).
- Respuestas largas se parten en trozos de 1900 caracteres.
- Variables de entorno admitidas: `DISCORD_TOKEN`, `GUILD_ID`, `AI_API_KEY`, `AI_BASE_URL`,
  `AI_MODEL`, `AI_MODEL_FALLBACK`, `AI_SYSTEM_PROMPT`, `MAX_HISTORY`, `AI_MAX_TOKENS`,
  `AI_RETRIES`, `AI_TIMEOUT`.
- Si el modelo principal devuelve `DEGRADED`, `404`, `503` o `429`, se prueba el siguiente de
  `AI_MODEL_FALLBACK` y se recuerda el que funcionó.
- Los errores que ve el usuario son genéricos; el detalle técnico queda en `bot.log` y se
  consulta con `/log` (admins) o `!tail -n 50 bot.log`.

---

## 7. Problemas frecuentes

| Síntoma | Causa y solución |
| --- | --- |
| `Faltan variables en el archivo .env: DISCORD_TOKEN` | El secret no llegó al proceso. Revisa la celda 2 y que los nombres sean exactos. |
| `LoginFailure: Improper token has been passed` | Token mal copiado o revocado. Que el usuario genere uno nuevo. |
| `PrivilegedIntentsRequired` | Falta activar **MESSAGE CONTENT INTENT** en el portal. |
| El bot conecta pero no responde a menciones | Mismo intent anterior, o el bot no tiene permiso *Read Message History*. |
| `/chat` no aparece en Discord | Sin `GUILD_ID` la sincronización global tarda hasta 1 hora. Añade `GUILD_ID` y reinicia. |
| `401` del proveedor de IA | `AI_API_KEY` inválida. Revisa la clave o cambia de proveedor. |
| `429` | Sin cuota o demasiadas peticiones. Espera o cambia de modelo/key. |
| `404 model not found` | `AI_MODEL` descontinuado. `python check.py` lista los IDs vivos. |
| Varias respuestas por cada mensaje | Hay procesos del bot duplicados (misma sesión u otra pestaña). Rota el token en el portal, actualiza el secret y arranca una sola instancia. |
| Respuesta vacía / `El modelo no devolvio texto` | El modelo usa modo razonamiento. Usa uno sin thinking (p. ej. un Lightning/Flash). |
| `No pude conectar con el proveedor de IA` | `AI_BASE_URL` incorrecta o sin salida a internet. NVIDIA: `https://integrate.api.nvidia.com/v1`. |
| `RuntimeError: asyncio.run() cannot be called from a running event loop` | Intentaste importar `bot.py` en una celda. Ejecútalo con `!python bot.py`. |
| El proceso muere solo | Sesión de Colab reciclada por inactividad (~90 min) o límite de ~12 h. Es esperado: relanza la celda 3. |

---

## 8. Límites de Colab (dilo claro si el usuario pregunta)

- Máximo ~12 h de sesión en el plan gratuito y desconexión tras ~90 min inactiva.
- Sin persistencia, sin reinicio automático, sin IP fija. El bot deja de existir al cerrar el runtime.
- Sirve para probar unas horas, no para tenerlo online. Para 24/7: VM de Oracle Cloud (free tier),
  Railway, Fly.io o un VPS barato.

---

## 9. Anexo para humanos (uso local en Windows)

Requiere Python 3.10+.

```powershell
cd discord_bot
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env   # rellena DISCORD_TOKEN y AI_API_KEY
python bot.py
```

O doble clic en `start.bat`. Proveedores habituales:

| Proveedor | `AI_BASE_URL` | `AI_MODEL` |
| --- | --- | --- |
| NVIDIA NIM (gratis, prototipos) | `https://integrate.api.nvidia.com/v1` | `nvidia/nemotron-3.5-bolt-e4b` |
| Gemini (gratis) | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-3.8-flash` |
| Groq (gratis) | `https://api.groq.com/openai/v1` | `openai/gpt-oss-120b` |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| Ollama local | `http://localhost:11434/v1` | `llama3.2` |

`.env` está en `.gitignore`: nunca se sube al repo.

### Elegir modelo en NVIDIA NIM

En <https://build.nvidia.com> el catálogo se filtra por *Use Case*. Para este bot sirve
**Retrieval Augmented Generation** (son LLM de chat) o, sin filtro, cualquier modelo de
*Text Generation* con el badge **Free Endpoint**. No sirven: Image Generation,
Speech-to-Text, Text-to-Image, Text-to-Speech, Image-to-Text, Text-to-Embedding,
Object Detection, OCR, Synthetic Data Generation, Text Translation, Drug Discovery,
Route Optimization, Weather Simulation.

Requisitos para que funcione con `ai.py`:

1. `POST /chat/completions` (todos los chat de NIM lo tienen).
2. Texto → texto, sin depender de tool calling.
3. Que no active razonamiento por defecto: si responde vacío, `ai.py` cae a
   `reasoning_content`, pero es mejor un modelo directo (Lightning, Flash).

Los IDs cambian y los retiran sin avisar. La fuente de verdad es:

```python
!python check.py        # lista candidatos si AI_MODEL ya no existe
```
