# Asistente de viajes con herramientas

Asistente conversacional que usa el SDK de Anthropic con un **bucle de herramientas propio, sin framework**. Puede consultar el tiempo de un destino, hacer cálculos de presupuesto y gestionar una lista de tareas del viaje. Antes de borrar algo pide confirmación al usuario, y ejecuta en paralelo las herramientas que solo leen.

## Demo

La API sirve una página de chat en `/` (un único `index.html`, sin frameworks) pensada para enseñarla en una entrevista. Es una **demo abierta**: no pide clave, pero está protegida con límites de uso porque cada mensaje cuesta dinero (ver más abajo). Cada visita empieza una conversación nueva con su propia lista de tareas.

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
api.py            API FastAPI: página, chat, confirmación, límites, sesiones
limites.py        limitador de uso por ventana de tiempo
index.html        página de chat de la demo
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

Con `DEMO_ABIERTA=1` no se pide clave. Sin esa variable, `/chat` y `/confirmar` exigen la cabecera `X-Clave-Acceso` (la clave sale de `CLAVE_ACCESO`).

| Ruta | Descripción |
|---|---|
| `GET /` | Página de chat |
| `GET /salud` | Estado y si hace falta clave |
| `POST /chat` | `{"sesion": "...", "mensaje": "..."}` |
| `POST /confirmar` | `{"sesion": "...", "aceptar": true}` |

Códigos de error propios: **401** clave incorrecta, **409** acción pendiente de confirmar, **429** límite de uso (con `Retry-After`), **503** demo llena.

`/docs` y `/openapi.json` están desactivados.

### Límites de uso (protegen el gasto)

| Límite | Valor por defecto |
|---|---|
| Mensajes por visitante (IP) y hora | 30 |
| Mensajes al día entre todos los visitantes | 300 |
| Sesiones simultáneas en memoria | 200 |
| Caducidad de una sesión inactiva | 30 minutos (se borra también su lista de tareas) |
| Longitud de un mensaje | 2000 caracteres |
| Salida máxima por respuesta del modelo | 4000 tokens, con un máximo de 10 vueltas del bucle |

La IP se toma del **último** valor de `X-Forwarded-For`, que es el que añade Cloud Run; los anteriores los puede inventar el cliente. Además conviene fijar un límite de gasto mensual en la cuenta de Anthropic, que no depende del código.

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

Servicio `asistente-viajes` en `europe-west1`. Los secretos (`ANTHROPIC_API_KEY`, `CLAVE_ACCESO`) viven en Secret Manager y se inyectan en ejecución. La demo pública se activa con la variable `DEMO_ABIERTA=1`. El servicio corre con una cuenta de servicio propia que solo puede leer esos dos secretos.

```bash
gcloud run deploy asistente-viajes --source . --region europe-west1 \
  --max-instances 1 --min-instances 0 \
  --service-account <cuenta-de-servicio> --update-env-vars DEMO_ABIERTA=1 \
  --set-secrets ANTHROPIC_API_KEY=<secreto>:latest,CLAVE_ACCESO=<secreto>:latest
```

`.gcloudignore` excluye `.env`, tests, `tareas.json`, etc. de lo que se sube.

## Limitaciones conocidas

- **Todo vive en memoria de una instancia:** historiales, confirmaciones pendientes y listas de tareas (archivos temporales por sesión). Al reiniciarse el servicio se pierde, y por eso se usa `--max-instances 1`. Para escalar haría falta un almacén externo (Redis o una base de datos).
- **El límite por visitante es por IP:** varias personas tras la misma red comparten cupo, y quien cambie de IP consigue otro. El tope diario global es lo que acota el gasto de verdad.
- **Los límites se reinician con el servicio:** los contadores también están en memoria.
- **Coste:** cada mensaje llama a `claude-haiku-5-5`. El resumen del historial limita el crecimiento de las conversaciones largas.
- **Sin verificar con datos reales:** la calidad de los resúmenes del historial en conversaciones muy largas.
