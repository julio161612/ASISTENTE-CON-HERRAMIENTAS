from types import SimpleNamespace

import anthropic

from asistente import resumir_historial, responder_con_control
from test_responder import ClienteFalso, responde_texto


def pregunta(texto):
    return {"role": "user", "content": texto}


def resultado(texto):
    return {
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": "x", "content": texto}],
    }


def usa(nombre, datos):
    bloque = SimpleNamespace(type="tool_use", id="x", name=nombre, input=datos)
    return {"role": "assistant", "content": [bloque]}


def texto(contenido):
    bloque = SimpleNamespace(type="text", text=contenido)
    return {"role": "assistant", "content": [bloque]}


def historial_de_ejemplo():
    return [
        pregunta("Voy a Roma, somos 3"),
        usa("consultar_tiempo", {"ciudad": "Roma"}),
        resultado("Roma, Italia 2026-12-17: 5.3 a 14.1 °C"),
        texto("Hará fresco."),
        pregunta("El hotel cuesta 240 €"),
        usa("calcular", {"expresion": "240 / 3"}),
        resultado("80.0"),
        texto("80 € cada uno."),
        pregunta("¿Y el viernes?"),
        texto("Lloverá."),
        pregunta("Apunta el pasaporte"),
        texto("Hecho."),
    ]


def test_resumir_historial_sustituye_lo_antiguo():
    historial = historial_de_ejemplo()
    ultimos = historial[-3:]
    cliente = ClienteFalso([responde_texto("Viaje a Roma para 3; hotel 240 €.")])

    hecho = resumir_historial(cliente, historial, umbral=6, conservar=4)

    assert hecho is True
    assert len(historial) == 4
    assert historial[0]["role"] == "user"
    assert historial[0]["content"].startswith(
        "[Resumen de la conversación anterior: Viaje a Roma para 3; hotel 240 €.]"
    )
    assert historial[0]["content"].endswith("¿Y el viernes?")
    assert historial[-3:] == ultimos  # lo reciente queda intacto

    transcripcion = cliente.mensajes_recibidos[0][0]["content"]
    assert "Asistente usó calcular" in transcripcion
    assert "Resultado: 80.0" in transcripcion


def test_historial_corto_no_se_resume():
    historial = historial_de_ejemplo()
    cliente = ClienteFalso([])  # si se llamara al modelo, fallaría

    assert resumir_historial(cliente, historial, umbral=50) is False
    assert len(historial) == 12
    assert cliente.mensajes_recibidos == []


def test_un_fallo_del_resumen_no_rompe_el_chat():
    historial = historial_de_ejemplo() * 3  # 36 mensajes: supera el umbral por defecto
    antes = len(historial)
    cliente = ClienteFalso(
        [
            anthropic.APIConnectionError(request=SimpleNamespace()),  # falla el resumen
            responde_texto("Hola"),
        ]
    )

    respuesta = responder_con_control(cliente, "¿Qué tal?", historial=historial)

    assert respuesta == "Hola"
    assert len(historial) == antes + 2  # no se perdió nada: pregunta nueva y respuesta
