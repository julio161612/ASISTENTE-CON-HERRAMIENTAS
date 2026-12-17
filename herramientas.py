import ast
import json
import operator
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

RUTA_TAREAS = Path(__file__).parent / "tareas.json"

OPERACIONES = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


def calcular(expresion: str) -> str:
    """Calcula una cuenta con + - * / sin ejecutar código."""

    def evaluar(nodo):
        if isinstance(nodo, ast.Constant) and type(nodo.value) in (int, float):
            return nodo.value
        if isinstance(nodo, ast.BinOp) and type(nodo.op) in OPERACIONES:
            return OPERACIONES[type(nodo.op)](evaluar(nodo.left), evaluar(nodo.right))
        if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, ast.USub):
            return -evaluar(nodo.operand)
        raise ValueError("Operación no permitida")

    arbol = ast.parse(expresion, mode="eval")
    return str(evaluar(arbol.body))


DEFINICION_CALCULAR = {
    "name": "calcular",
    "description": (
        "Hace cuentas exactas, como presupuestos o reparto de gastos de un viaje. "
        "Úsala siempre que haya que calcular. "
        "Solo admite números, paréntesis y las operaciones + - * /."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "expresion": {
                "type": "string",
                "description": "La cuenta, por ejemplo: (120 + 45) * 2",
            }
        },
        "required": ["expresion"],
    },
}


def consultar_tiempo(ciudad: str, dias: int = 7) -> str:
    """Devuelve la previsión diaria de una ciudad usando Open-Meteo."""
    if not 1 <= dias <= 16:
        raise ValueError("Los días deben estar entre 1 y 16")

    def pedir(url, parametros):
        with urlopen(f"{url}?{urlencode(parametros)}", timeout=10) as respuesta:
            return json.load(respuesta)

    lugares = pedir(
        "https://geocoding-api.open-meteo.com/v1/search",
        {"name": ciudad, "count": 1, "language": "es"},
    )
    if not lugares.get("results"):
        raise ValueError(f"No encuentro la ciudad: {ciudad}")
    lugar = lugares["results"][0]

    prevision = pedir(
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": lugar["latitude"],
            "longitude": lugar["longitude"],
            "daily": "temperature_2m_min,temperature_2m_max,precipitation_probability_max",
            "timezone": "auto",
            "forecast_days": dias,
        },
    )["daily"]

    lineas = [f"{lugar['name']}, {lugar.get('country', '')}"]
    for fecha, minima, maxima, lluvia in zip(
        prevision["time"],
        prevision["temperature_2m_min"],
        prevision["temperature_2m_max"],
        prevision["precipitation_probability_max"],
    ):
        texto_lluvia = "sin dato" if lluvia is None else f"{lluvia} %"
        lineas.append(f"{fecha}: {minima} a {maxima} °C, lluvia {texto_lluvia}")
    return "\n".join(lineas)


DEFINICION_TIEMPO = {
    "name": "consultar_tiempo",
    "description": (
        "Da la previsión del tiempo de una ciudad: temperatura mínima y máxima "
        "y probabilidad de lluvia por día. El primer día es hoy. "
        "Úsala para saber qué tiempo hará en un destino. "
        "Solo llega hasta 16 días vista."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "ciudad": {
                "type": "string",
                "description": "Nombre de la ciudad, por ejemplo: Roma",
            },
            "dias": {
                "type": "integer",
                "description": "Días de previsión, de 1 a 16. Por defecto 7",
            },
        },
        "required": ["ciudad"],
    },
}


def cargar_tareas(ruta=RUTA_TAREAS) -> list:
    """Lee la lista de tareas guardada; si el archivo no existe, devuelve []."""
    if not Path(ruta).exists():
        return []
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def guardar_tareas(tareas: list, ruta=RUTA_TAREAS) -> None:
    """Escribe la lista de tareas completa en el archivo."""
    Path(ruta).write_text(
        json.dumps(tareas, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def anadir_tarea(texto: str, ruta=RUTA_TAREAS) -> str:
    """Apunta una tarea nueva con el siguiente número libre."""
    texto = texto.strip()
    if not texto:
        raise ValueError("La tarea no puede estar vacía")

    tareas = cargar_tareas(ruta)
    nuevo_id = max((tarea["id"] for tarea in tareas), default=0) + 1
    tareas.append({"id": nuevo_id, "texto": texto})
    guardar_tareas(tareas, ruta)
    return f"Tarea {nuevo_id} añadida: {texto}"


def ver_tareas(ruta=RUTA_TAREAS) -> str:
    """Devuelve la lista de tareas, una por línea."""
    tareas = cargar_tareas(ruta)
    if not tareas:
        return "No hay tareas."
    return "\n".join(f"{tarea['id']}. {tarea['texto']}" for tarea in tareas)


def borrar_tarea(id_tarea: int, ruta=RUTA_TAREAS) -> str:
    """Borra la tarea con ese número. No pregunta: la confirmación la hace el bucle."""
    tareas = cargar_tareas(ruta)
    for tarea in tareas:
        if tarea["id"] == id_tarea:
            tareas.remove(tarea)
            guardar_tareas(tareas, ruta)
            return f"Tarea {id_tarea} borrada: {tarea['texto']}"
    raise ValueError(f"No existe la tarea {id_tarea}")


DEFINICION_ANADIR = {
    "name": "anadir_tarea",
    "description": (
        "Apunta una tarea nueva en la lista del viaje, como 'comprar el seguro' "
        "o 'llevar el pasaporte'. Úsala cuando el usuario pida apuntar o recordar algo."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "texto": {
                "type": "string",
                "description": "La tarea, redactada de forma breve",
            }
        },
        "required": ["texto"],
    },
}

DEFINICION_BORRAR = {
    "name": "borrar_tarea",
    "description": (
        "Borra una tarea de la lista del viaje por su número. "
        "Antes de usarla, consulta la lista con ver_tareas para conocer el número "
        "correcto. El usuario tendrá que confirmar el borrado."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "id_tarea": {
                "type": "integer",
                "description": "Número de la tarea, tal como aparece en la lista",
            }
        },
        "required": ["id_tarea"],
    },
}

DEFINICION_VER = {
    "name": "ver_tareas",
    "description": (
        "Muestra la lista de tareas del viaje, cada una con su número. "
        "Úsala cuando el usuario pregunte qué tiene pendiente."
    ),
    "input_schema": {"type": "object", "properties": {}},
}
