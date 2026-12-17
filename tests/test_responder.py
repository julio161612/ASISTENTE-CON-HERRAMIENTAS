from types import SimpleNamespace

from asistente import responder


class ClienteFalso:
    """Imita al cliente de Anthropic: devuelve respuestas guionizadas y apunta lo recibido."""

    def __init__(self, guion):
        self.guion = list(guion)
        self.mensajes_recibidos = []  # una copia de los mensajes en cada llamada
        self.messages = self  # así existe cliente.messages.create(...)

    def create(self, **kwargs):
        self.mensajes_recibidos.append(list(kwargs["messages"]))
        siguiente = self.guion.pop(0)
        if isinstance(siguiente, Exception):  # simula un fallo del servicio
            raise siguiente
        return siguiente


def pide_herramientas(*bloques):
    return SimpleNamespace(content=list(bloques), stop_reason="tool_use")


def usa(id_, nombre, datos):
    return SimpleNamespace(type="tool_use", id=id_, name=nombre, input=datos)


def responde_texto(texto):
    bloque = SimpleNamespace(type="text", text=texto)
    return SimpleNamespace(content=[bloque], stop_reason="end_turn")


def test_responder_devuelve_todos_los_resultados_en_un_mensaje():
    cliente = ClienteFalso(
        [
            pide_herramientas(
                usa("toolu_A", "calcular", {"expresion": "240 / 3"}),
                usa("toolu_B", "calcular", {"expresion": "10 + 5"}),
            ),
            responde_texto("Listo: 80 y 15"),
        ]
    )

    respuesta = responder(cliente, "Haz dos cuentas")

    assert respuesta == "Listo: 80 y 15"
    assert len(cliente.mensajes_recibidos) == 2  # el bucle dio dos vueltas

    ultimo = cliente.mensajes_recibidos[1][-1]  # lo que se envió en la 2.ª llamada
    assert ultimo["role"] == "user"
    assert [r["tool_use_id"] for r in ultimo["content"]] == ["toolu_A", "toolu_B"]
    assert [r["content"] for r in ultimo["content"]] == ["80.0", "15"]
