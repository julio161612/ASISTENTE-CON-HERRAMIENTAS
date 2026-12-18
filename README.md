# Asistente de viajes con herramientas

Asistente conversacional que usa el SDK de Anthropic con un **bucle de herramientas propio, sin framework**. Puede consultar el tiempo de un destino, hacer cálculos de presupuesto y gestionar una lista de tareas del viaje. Antes de borrar algo pide confirmación al usuario, y ejecuta en paralelo las herramientas que solo leen.

## Qué incluye

| Herramienta | Qué hace | Tipo |
|---|---|---|
| `consultar_tiempo` | Previsión de 1 a 16 días (Open-Meteo) | Solo lectura, en paralelo |
| `calcular` | Aritmética segura (`+ - * /`) con `ast`, sin `eval` | Solo lectura, en paralelo |
| `ver_tareas` | Lista las tareas | Solo lectura, en paralelo |
| `anadir_tarea` | Añade una tarea | Escritura, en serie |
| `borrar_tarea` | Borra una tarea | **Destructiva: pide confirmación** |

## Cómo funciona el bucle

```
usuario ──► responder() ──► modelo
                              │
              stop_reason == "tool_use"?
                 │ sí                         │ no
                 ▼                            ▼
   ¿alguna herramienta destructiva?      respuesta final
        │ sí: pedir confirmación ANTES de ejecutar nada
        ▼
   ejecutar (lecturas en paralelo, escrituras en serie)
        │
        ▼
   todos los tool_result en UN mensaje de usuario ──► vuelve al modelo
```

Decisiones de diseño:
- Las herramientas nunca lanzan excepciones al bucle: devuelven `(texto, ha_fallado)` y el error vuelve al modelo con `is_error`.
- Solo se aceptan los argumentos declarados en el esquema de cada herramienta, así el modelo no puede inyectar parámetros internos.
- La confirmación falla cerrada: solo `s`, `si` o `sí` cuentan como aceptar.
- Máximo de 10 vueltas por pregunta (`MAX_VUELTAS`).
- Si el historial pasa de 30 mensajes, se resume lo antiguo para reducir el coste.
- Si falla la API tras ejecutar herramientas, sus resultados se conservan: no se puede deshacer un borrado.

## Estructura

```
herramientas.py   funciones y definiciones de las 5 herramientas
asistente.py      bucle, paralelo, confirmación, resumen del historial, chat por terminal
api.py            API FastAPI (chat, confirmación, clave de acceso)
tests/            tests con un cliente falso (no gastan API)
Dockerfile        imagen para Cloud Run
```

## Ejecutar en local

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
pip install -r requirements-dev.txt
```

Crea un `.env` con tu clave (no se sube a Git):

```
ANTHROPIC_API_KEY=...
CLAVE_ACCESO=una-clave-de-al-menos-16-caracteres
```

Chat por terminal:

```bash
python asistente.py
```

API:

```bash
uvicorn api:crear_app_desde_entorno --factory --port 8090
```

Tests:

```bash
pytest
```

## API

Todas las rutas excepto `/salud` exigen la cabecera `X-Clave-Acceso`.

| Ruta | Descripción |
|---|---|
| `GET /salud` | Comprobación de estado, sin clave |
| `POST /chat` | `{"sesion": "...", "mensaje": "..."}` |
| `POST /confirmar` | `{"sesion": "...", "aceptar": true}` |

Flujo de confirmación:
1. El usuario pide borrar. `/chat` responde `{"tipo": "confirmacion", "accion": "borrar_tarea", "datos": {...}}`.
2. Mientras haya una acción pendiente, `/chat` devuelve **409**.
3. `/confirmar` con `aceptar=true` ejecuta el borrado. Con `false`, el modelo recibe que fue rechazado y la tarea se conserva.
4. Las decisiones se borran al empezar cada turno nuevo, para que una aprobación antigua no autorice un borrado posterior.

## Docker

```bash
docker build -t asistente-viajes .
docker run --rm -p 8090:8080 --env-file .env asistente-viajes
```

La imagen usa `python:3.12-slim`, corre con un usuario sin privilegios y no contiene `.env`, tests ni `tareas.json`.

## Despliegue en Cloud Run

Servicio `asistente-viajes` en `europe-west1`. Los secretos (`ANTHROPIC_API_KEY`, `CLAVE_ACCESO`) viven en Secret Manager y se inyectan en ejecución. El servicio corre con una cuenta de servicio propia que solo puede leer esos dos secretos.

```bash
gcloud run deploy asistente-viajes --source . --region europe-west1 \
  --max-instances 1 --min-instances 0 \
  --service-account <cuenta-de-servicio> \
  --set-secrets ANTHROPIC_API_KEY=<secreto>:latest,CLAVE_ACCESO=<secreto>:latest
```

`.gcloudignore` excluye `.env`, tests, `tareas.json`, etc. de lo que se sube.

## Limitaciones conocidas

- **Lista de tareas única:** `tareas.json` es un solo archivo compartido por todas las sesiones, y en Cloud Run el disco es efímero (se pierde al reiniciar). Para producción real habría que usar una base de datos con tareas por usuario.
- **Sesiones en memoria sin caducidad:** crecen sin límite y obligan a usar una sola instancia (`--max-instances 1`). Una sesión con confirmación pendiente tampoco caduca.
- **`/docs` y `/openapi.json` son públicos** (FastAPI los expone por defecto).
- **Coste:** cada mensaje llama al modelo `claude-haiku-5-5`. El resumen del historial limita el crecimiento, pero no hay límite de peticiones por usuario.
- **Sin verificar con datos reales:** la calidad de los resúmenes del historial en conversaciones largas.
