import anthropic
from dotenv import load_dotenv

MODELO = "claude-haiku-5-5"


def preguntar(cliente, texto) -> str:
    """Envía una pregunta al modelo y devuelve el texto de su respuesta."""
    respuesta = cliente.messages.create(
        model=MODELO,
        max_tokens=16000,
        messages=[{"role": "user", "content": texto}],
    )
    return "".join(bloque.text for bloque in respuesta.content if bloque.type == "text")


if __name__ == "__main__":
    load_dotenv()
    cliente = anthropic.Anthropic()
    print(preguntar(cliente, "Voy a Roma en mayo. Dime una cosa que no deba olvidar."))
