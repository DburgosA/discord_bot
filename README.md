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
3. **No bloquees el notebook.** Arranca el bot en segundo plano con `subprocess.Popen` y
   `start_new_session=True` (celda 5), y revisa el log.
4. **Una sola instancia.** Antes de arrancar, mata cualquier `bot.py` previo: varios procesos con el
   mismo token producen varias respuestas por mensaje.
5. **No intentes mantener la sesión viva 24/7** (scripts de ping, `while True`, pestañas abiertas).
   Colab no es un host de producción y eso va contra sus términos.
6. Si algo falla, consulta la tabla de la sección 7 antes de cambiar código.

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

El notebook `colab_inicio.ipynb` ya trae estas seis celdas listas. Aquí está lo que hace
cada una, por si hay que rehacerlo a mano.

### Celda 1 — código y dependencias

```python
import os, subprocess

REPO = "https://github.com/DburgosA/discord_bot.git"
DEST = "/content/discord_bot"

if not os.path.isdir(DEST):
    subprocess.run(["git", "clone", REPO, DEST], check=True)
else:
    subprocess.run(["git", "-C", DEST, "pull", "--ff-only"], check=False)

os.chdir(DEST)
subprocess.run(["pip", "install", "-q", "-r", "requirements.txt"], check=True)
```

Comprobación: deben aparecer `bot.py`, `ai.py`, `config.py`, `memoria.py`, `memoria_auto.py`,
`check.py`.

### Celda 2 — cargar secretos

```python
import os
from google.colab import userdata

CLAVES = ("DISCORD_TOKEN", "AI_API_KEY", "GUILD_ID", "AI_MODEL", "AI_MODEL_FALLBACK")

for clave in CLAVES:
    try:
        valor = userdata.get(clave)
    except Exception:
        valor = None
    if valor:
        os.environ[clave] = valor.strip()

print({k: ("ok" if os.getenv(k) else "-") for k in CLAVES})
```

`AI_BASE_URL` ya trae `https://integrate.api.nvidia.com/v1` por defecto. Solo hace falta
definirlo si se usa otro proveedor.

### Modelos con razonamiento (GLM, DeepSeek, Qwen)

Dos variables controlan el razonamiento:

| Variable | Valores | Efecto |
| --- | --- | --- |
| `AI_REASONING_EFFORT` | `low`, `high`, `max` | Profundidad del razonamiento. `low` = lo mínimo. |
| `AI_THINKING` | `off`, `on` | Apaga/enciende el modo thinking (solo modelos que lo permiten). |

Aviso importante sobre **GLM-5.3 / 5.3-Flash / 5.4**: el razonamiento **no se puede apagar**.
NVIDIA y Z.ai coinciden: `enable_thinking: false` se ignora y `thinking.type: disabled`
devuelve error. Lo más cerca de "apagado" es `AI_REASONING_EFFORT=low`, y aun así gasta tokens
razonando. Como esos tokens cuentan en `max_tokens`, con GLM-5.3-Flash conviene:

```
AI_MODEL=z-ai/glm-5.3-flash
AI_REASONING_EFFORT=low
AI_MAX_TOKENS=2048
```

Si de verdad necesitas razonamiento desactivado, usa **GLM-5.2** con `AI_THINKING=off`,
que sí lo soporta.

El ID correcto lleva puntos: `z-ai/glm-5.3-flash`, no `glm-5-3-flash`. `check.py` lista los
IDs reales del proveedor.

### Celda 3 — personalidad

```python
from pathlib import Path

personalidad = """
Eres el asistente de este servidor de Discord. Habla en espanol neutro, con
humor seco y sin emojis. Responde en una o dos frases, directo y sin rodeos.
Si no sabes algo, dilo; no inventes datos ni fuentes.
"""

Path("/content/discord_bot/personalidad.txt").write_text(personalidad.strip() + "\n", encoding="utf-8")
```

Se lee al arrancar. Para cambiarla: editar el texto, ejecutar la celda y relanzar la celda 5.
Prioridad: `personalidad.txt` > `AI_SYSTEM_PROMPT` > valor por defecto. Plantilla en
`personalidad.ejemplo.txt`.

### Celda 4 — diagnosticar antes de arrancar

```python
!cd /content/discord_bot && python check.py --discord
```

Valida la key, lista los modelos, comprueba que `AI_MODEL` y los respaldos existan, lanza una
petición de chat real e indica de qué fuente sale la personalidad, sin imprimir secretos.
Si algo sale `[FALLO]`, arréglalo antes de seguir: el bot arrancaría igual pero fallaría en
cada mensaje.

### Celda 5 — arrancar (una sola instancia)

```python
import os, signal, subprocess, time

DEST = "/content/discord_bot"

def procesos_del_bot():
    encontrados = []
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            cmd = open(f"/proc/{pid}/cmdline").read().replace("\0", " ").strip()
        except OSError:
            continue
        if cmd and "bot.py" in cmd and "ipykernel" not in cmd:
            encontrados.append((int(pid), cmd))
    return encontrados

for pid, cmd in procesos_del_bot():
    os.kill(pid, signal.SIGKILL)

time.sleep(1)
os.chdir(DEST)
subprocess.Popen(["python", "bot.py"], stdout=open("bot.log", "w"),
                 stderr=subprocess.STDOUT, start_new_session=True)
time.sleep(10)
print(f"Procesos activos: {len(procesos_del_bot())}")
print(open(f"{DEST}/bot.log", encoding="utf-8", errors="replace").read()[-1200:])
```

Salida esperada:

```
INFO     bot: Comandos sincronizados al instante en el servidor 123456789
INFO     bot: Conectado como MiBot#1234 (id 123456789)
INFO     bot: Modelo de IA: nvidia/nemotron-3.5-bolt-e4b en https://integrate.api.nvidia.com/v1
INFO     bot: Respaldos: nvidia/nemotron-3.5-lightning-30b-a3b
```

Debe decir **Procesos activos: 1**. Si dice más, reiniciar la sesión de Colab y repetir.

### Celda 6 — monitorear

```python
!tail -n 40 /content/discord_bot/bot.log
!grep -c "no disponible" /content/discord_bot/bot.log   # veces que rotó al respaldo
!pgrep -af bot.py                                        # debe ser 1
```

Para detener el bot: `!pkill -f bot.py`. Si falla algo, ve a la sección 7.

---

## 4. Verificación funcional (pídesela al usuario)

El agente no puede hablar por Discord. Pide al usuario que, en el servidor:

1. Use `/ping` → debe responder `Pong! ... ms` (efímero).
2. Use `/chat pregunta:Hola, ¿quién eres?` → respuesta de la IA.
3. Mencione al bot: `@MiBot explícame qué es un decorador` → respuesta en el canal.
4. Use `/reset` → confirma que borró el historial.
5. Use `/modelo` → muestra modelo y proveedor.
6. Use `/recordar dato:me llamo Daniel` y luego `/memoria` → el dato aparece guardado.
7. Hable normal con el bot y revise `/memoria`: los datos se añaden solos, sin `/recordar`.

Si el 1 y 2 fallan, es token/permisos. Si el 3 falla, falta el *Message Content Intent*.

---

## 5. Personalidad y memoria

### Personalidad (desde consola)

Tres formas, por orden de prioridad:

1. **`personalidad.txt`** en el directorio del bot (ignorado por git). Es lo normal en Colab.
2. **`AI_SYSTEM_PROMPT`** en `.env` o en Secrets.
3. El valor por defecto del código.

```python
# Celda de Colab: escribe la personalidad y reinicia el bot
from pathlib import Path

Path("/content/discord_bot/personalidad.txt").write_text("""
Eres el asistente del servidor. Habla en espanol neutro, con humor seco y sin emojis.
Responde en una o dos frases. Si no sabes algo, dilo sin inventar.
""".strip(), encoding="utf-8")
```

Se lee al arrancar: después de editarla hay que relanzar el bot (celda 4). Plantilla en
`personalidad.ejemplo.txt`.

Consejos: di idioma, largo máximo y tono. No metas 50 líneas: gastan contexto en cada
mensaje y el modelo los diluye.

### Memoria (automática)

| Tipo | Cómo se llena | Dónde vive |
| --- | --- | --- |
| Contexto | Automático: últimos `MAX_HISTORY` mensajes (12) | `memoria.json` |
| Datos | Automático: tras cada respuesta, un extractor saca datos duraderos | `memoria.json` |

- El extractor corre en segundo plano con `max_tokens=250`, así que no retrasa la respuesta
  (solo añade una llamada extra a la API por mensaje).
- Guarda nombre, ubicación, preferencias, herramientas, proyectos. Ignora saludos y cosas
  efímeras. Máximo 20 datos por usuario, sin duplicados.
- Los datos se inyectan al prompt como "Datos que debes recordar de este usuario", así que
  siguen ahí cuando el historial ya se recortó.
- `/memoria` muestra qué sabe de ti; `/reset` lo borra; `/recordar` permite añadir algo a mano.
- `MEMORIA_AUTO=0` desactiva la extracción (vuelve al historial solo) si el cupo de la API aprieta.
- `memoria.json` sobrevive a reinicios del proceso, pero **no** a un runtime de Colab reciclado.
  Ruta configurable con `MEMORIA_PATH`.

Para memoria de verdad duradera hace falta una base de datos (SQLite en disco persistente,
Postgres o Turso). Es el siguiente paso si el bot te acaba sirviendo.

---

## 6. Mapa del código

| Archivo | Responsabilidad |
| --- | --- |
| `bot.py` | `BotIA`: historial en `memoria.json`, comandos `/chat`, `/reset`, `/memoria`, `/recordar`, `/ping`, `/modelo`, `/log` (solo `manage_guild`), listener de menciones, cooldown 3 s por usuario. |
| `ai.py` | `AIClient`: `POST {AI_BASE_URL}/chat/completions` con `aiohttp`; rota por la lista de modelos de respaldo cuando el principal esta caido, reintenta ante 429 respetando `Retry-After`, usa `reasoning_content` si `content` viene vacío y traduce errores HTTP (`400`, `401`, `403`, `404`, `429`) a `AIError` con mensaje claro. |
| `memoria.py` | `Memoria`: historial y datos persistidos en `memoria.json` (escritura atómica). |
| `memoria_auto.py` | Extractor en segundo plano: pide al modelo los datos duraderos y los devuelve como lista. |
| `personalidad.ejemplo.txt` | Plantilla de personalidad para copiar a `personalidad.txt`. |
| `check.py` | Diagnóstico sin arrancar el bot: valida la key, lista modelos, comprueba que `AI_MODEL` exista, lanza un chat de prueba e indica la fuente de la personalidad; con `--discord` verifica el token. `python check.py --discord`. |
| `config.py` | Lee `.env` + variables de entorno, resuelve la personalidad y `validar()` aborta si falta `DISCORD_TOKEN` o la key (salvo host local). |
| `requirements.txt` | `discord.py`, `python-dotenv`, `aiohttp`. |
| `start.bat` | Arranque en Windows: crea `.venv`, instala deps, ejecuta. Irrelevante en Colab. |
| `colab_inicio.ipynb` | Notebook listo para abrir en Colab: repo, secretos, personalidad, diagnóstico, arranque único y monitoreo. |

Comportamiento relevante:

- Historial por usuario y servidor, recortado a `MAX_HISTORY` mensajes (por defecto 12), y datos
  duraderos extraídos automáticamente. Ambos viven en `memoria.json` y sobreviven a reinicios del
  proceso (no a un runtime de Colab reciclado).
- Respuestas largas se parten en trozos de 1900 caracteres.
- Variables de entorno admitidas: `DISCORD_TOKEN`, `GUILD_ID`, `AI_API_KEY`, `AI_BASE_URL`,
  `AI_MODEL`, `AI_MODEL_FALLBACK`, `AI_REASONING_EFFORT`, `AI_THINKING`, `AI_SYSTEM_PROMPT`,
  `PERSONALIDAD_PATH`, `MAX_HISTORY`, `AI_MAX_TOKENS`, `AI_RETRIES`, `AI_TIMEOUT`,
  `MEMORIA_PATH`, `MEMORIA_AUTO`.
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
| GLM-5.3-Flash responde vacío o cortado | El razonamiento consumió `max_tokens`. Sube `AI_MAX_TOKENS=2048` y pon `AI_REASONING_EFFORT=low`. |
| `400 ... thinking` / `... enable_thinking` | Ese GLM no permite apagar el razonamiento. Usa `AI_REASONING_EFFORT=low` o cambia a GLM-5.2 con `AI_THINKING=off`. |
| `404 model not found` con GLM | El ID correcto usa puntos: `z-ai/glm-5.3-flash`. |
| `No pude conectar con el proveedor de IA` | `AI_BASE_URL` incorrecta o sin salida a internet. NVIDIA: `https://integrate.api.nvidia.com/v1`. |
| `RuntimeError: asyncio.run() cannot be called from a running event loop` | Intentaste importar `bot.py` en una celda. Ejecútalo con `!python bot.py`. |
| El proceso muere solo | Sesión de Colab reciclada por inactividad (~90 min) o límite de ~12 h. Es esperado: relanza la celda 5. |
| La personalidad no cambia | Se lee al arrancar: vuelve a ejecutar la celda 3 y luego la 5. |
| `/memoria` sale vacío | El mensaje fue muy corto (<8 caracteres) o el modelo no devolvió datos. Habla normal y revisa el log con `/log`. |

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
