import inspect

import anthropic
from dotenv import load_dotenv

from herramientas import (
    DEFINICION_ANADIR,
    DEFINICION_CALCULAR,
    DEFINICION_TIEMPO,
    DEFINICION_VER,
    anadir_tarea,
    calcular,
    consultar_tiempo,
    ver_tareas,
)

MODELO = "claude-haiku-5-5"
MAX_VUELTAS = 10

FUNCIONES = {
    "calcular": calcular,
    "consultar_tiempo": consultar_tiempo,
    "anadir_tarea": anadir_tarea,
    "ver_tareas": ver_tareas,
}
DEFINICIONES = [
    DEFINICION_CALCULAR,
    DEFINICION_TIEMPO,
    DEFINICION_ANADIR,
    DEFINICION_VER,
]


def ejecutar_herramienta(
    nombre, datos, funciones=FUNCIONES, definiciones=DEFINICIONES
) -> tuple:
    """Ejecuta una herramienta. Devuelve (texto, ha_fallado); nunca lanza errores."""
    funcion = funciones.get(nombre)
    if funcion is None:
        return f"Herramienta desconocida: {nombre}", True

    # Solo se admiten los datos que la ficha declara (el modelo no puede colar otros).
    permitidos = set()
    for definicion in definiciones:
        if definicion["name"] == nombre:
            permitidos = set(definicion["input_schema"]["properties"])
    sobrantes = set(datos) - permitidos
    if sobrantes:
        return f"Datos incorrectos para {nombre}: sobra {sorted(sobrantes)}", True

    try:
        inspect.signature(funcion).bind(**datos)
    except TypeError as error:
        return f"Datos incorrectos para {nombre}: {error}", True

    try:
        return str(funcion(**datos)), False
    except Exception as error:
        return f"{type(error).__name__}: {error}", True


def responder(cliente, texto) -> str:
    """Conversa con el modelo, ejecutando las herramientas que pida."""
    mensajes = [{"role": "user", "content": texto}]

    for _ in range(MAX_VUELTAS):
        respuesta = cliente.messages.create(
            model=MODELO,
            max_tokens=16000,
            tools=DEFINICIONES,
            messages=mensajes,
        )
        mensajes.append({"role": "assistant", "content": respuesta.content})

        if respuesta.stop_reason != "tool_use":
            final = "".join(b.text for b in respuesta.content if b.type == "text")
            if respuesta.stop_reason != "end_turn":
                final += f"\n[Respuesta incompleta: {respuesta.stop_reason}]"
            return final

        resultados = []
        for bloque in respuesta.content:
            if bloque.type != "tool_use":
                continue
            resultado, ha_fallado = ejecutar_herramienta(bloque.name, bloque.input)
            print(f"  [herramienta] {bloque.name}({bloque.input}) -> {resultado}")
            resultados.append(
                {
                    "type": "tool_result",
                    "tool_use_id": bloque.id,
                    "content": resultado,
                    "is_error": ha_fallado,
                }
            )

        mensajes.append({"role": "user", "content": resultados})

    return "No he podido terminar: demasiadas vueltas."


def responder_con_control(cliente, texto) -> str:
    """Como responder, pero convierte los fallos de conexión en mensajes claros."""
    try:
        return responder(cliente, texto)
    except anthropic.AuthenticationError:
        return "Revisa tu clave de API en el archivo .env: el servicio la rechaza."
    except anthropic.RateLimitError:
        return "Demasiadas peticiones seguidas. Espera un momento y reinténtalo."
    except anthropic.APIConnectionError:
        return "No puedo conectar con el modelo. Revisa tu conexión a internet."
    except anthropic.APIStatusError as error:
        return f"El servicio del modelo ha fallado (código {error.status_code})."


if __name__ == "__main__":
    load_dotenv()
    cliente = anthropic.Anthropic()
    print(
        responder_con_control(
            cliente,
            "Apunta que tengo que llevar el pasaporte y dime qué tareas tengo.",
        )
    )
