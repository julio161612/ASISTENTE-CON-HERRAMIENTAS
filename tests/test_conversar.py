from types import SimpleNamespace

import anthropic

from asistente import conversar, peticiones_pendientes, responder_con_control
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


def test_fallo_tras_ejecutar_una_herramienta_conserva_su_resultado():
    cliente = ClienteFalso(
        [
            pide_herramientas(usa("toolu_1", "calcular", {"expresion": "1 + 1"})),
            anthropic.APIConnectionError(request=SimpleNamespace()),
        ]
    )
    historial = []

    respuesta = responder_con_control(cliente, "¿Cuánto es 1 + 1?", historial=historial)

    assert "No puedo conectar" in respuesta
    # La herramienta ya se ejecutó: su resultado se conserva y el historial es coherente.
    assert [m["role"] for m in historial] == ["user", "assistant", "user"]
    assert historial[-1]["content"][0]["tool_use_id"] == "toolu_1"
    assert peticiones_pendientes(historial) == []


def test_fallo_sin_efectos_descarta_la_pregunta():
    cliente = ClienteFalso([anthropic.APIConnectionError(request=SimpleNamespace())])
    historial = []

    respuesta = responder_con_control(cliente, "Hola", historial=historial)

    assert "No puedo conectar" in respuesta
    assert historial == []  # no se hizo nada: la pregunta no queda en la conversación
