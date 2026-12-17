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
            try:
                if bloque.name not in FUNCIONES:
                    raise ValueError(f"Herramienta desconocida: {bloque.name}")
                resultado = FUNCIONES[bloque.name](**bloque.input)
                ha_fallado = False
            except Exception as error:
                resultado = f"{type(error).__name__}: {error}"
                ha_fallado = True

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


if __name__ == "__main__":
    load_dotenv()
    cliente = anthropic.Anthropic()
    print(
        responder(
            cliente,
            "Apunta que tengo que llevar el pasaporte y dime qué tareas tengo.",
        )
    )
