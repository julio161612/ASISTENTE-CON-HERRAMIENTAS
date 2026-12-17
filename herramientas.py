import ast
import json
import operator
from urllib.parse import urlencode
from urllib.request import urlopen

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
