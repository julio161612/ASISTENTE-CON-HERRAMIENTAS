import anthropic
from dotenv import load_dotenv

from herramientas import DEFINICION_CALCULAR, calcular

MODELO = "claude-haiku-5-5"
MAX_VUELTAS = 10


def responder(cliente, texto) -> str:
    """Conversa con el modelo, ejecutando las herramientas que pida."""
    mensajes = [{"role": "user", "content": texto}]

    for _ in range(MAX_VUELTAS):
        respuesta = cliente.messages.create(
            model=MODELO,
            max_tokens=16000,
            tools=[DEFINICION_CALCULAR],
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
                if bloque.name != "calcular":
                    raise ValueError(f"Herramienta desconocida: {bloque.name}")
                resultado = calcular(**bloque.input)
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
    print(responder(cliente, "El hotel cuesta 240 € y vamos 3. ¿Cuánto paga cada uno?"))
