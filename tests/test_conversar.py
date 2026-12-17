from types import SimpleNamespace

import anthropic

from asistente import conversar, responder_con_control
from test_responder import ClienteFalso, pide_herramientas, responde_texto, usa


def test_conversar_recuerda_lo_anterior():
    cliente = ClienteFalso([responde_texto("Hola, viajero"), responde_texto("Te llamas Ana")])
    lo_que_escribe_el_usuario = iter(["Me llamo Ana", "¿Cómo me llamo?", "salir"])
    mostrado = []

    conversar(
        cliente,
        entrada=lambda pregunta: next(lo_que_escribe_el_usuario),
        salida=mostrado.append,
    )

    assert mostrado == ["Hola, viajero", "Te llamas Ana"]
    assert len(cliente.mensajes_recibidos) == 2

    segunda_llamada = cliente.mensajes_recibidos[1]
    assert [m["role"] for m in segunda_llamada] == ["user", "assistant", "user"]
    assert segunda_llamada[0]["content"] == "Me llamo Ana"
    assert segunda_llamada[2]["content"] == "¿Cómo me llamo?"


def test_fallo_de_conexion_no_corrompe_el_historial():
    cliente = ClienteFalso(
        [
            pide_herramientas(usa("toolu_1", "calcular", {"expresion": "1 + 1"})),
            anthropic.APIConnectionError(request=SimpleNamespace()),
        ]
    )
    historial = []

    respuesta = responder_con_control(cliente, "¿Cuánto es 1 + 1?", historial=historial)

    assert "No puedo conectar" in respuesta
    assert historial == []  # el turno a medias se descartó
