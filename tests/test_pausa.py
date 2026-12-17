import pytest

import asistente
from asistente import (
    ConfirmacionPendiente,
    clave_de_accion,
    confirmar_web,
    peticiones_pendientes,
    responder_con_control,
)
from test_responder import ClienteFalso, pide_herramientas, responde_texto, usa


@pytest.mark.parametrize(
    "aceptar, llamadas_esperadas",
    [(True, [1]), (False, [])],
)
def test_pausa_y_reanuda_un_borrado(monkeypatch, aceptar, llamadas_esperadas):
    llamadas = []

    def espia(id_tarea):
        llamadas.append(id_tarea)
        return "borrada"

    monkeypatch.setitem(asistente.FUNCIONES, "borrar_tarea", espia)

    cliente = ClienteFalso(
        [
            pide_herramientas(usa("toolu_1", "borrar_tarea", {"id_tarea": 1})),
            responde_texto("Hecho"),
        ]
    )
    decisiones = {}
    historial = []

    # PASO 1: el modelo pide borrar y el turno se para sin ejecutar nada.
    with pytest.raises(ConfirmacionPendiente):
        responder_con_control(
            cliente, "borra la 1", confirmar_web(decisiones), historial
        )
    assert llamadas == []
    assert len(peticiones_pendientes(historial)) == 1

    # PASO 2: el usuario decide y se reanuda sin pregunta nueva.
    decisiones[clave_de_accion("borrar_tarea", {"id_tarea": 1})] = aceptar
    respuesta = responder_con_control(
        cliente, None, confirmar_web(decisiones), historial
    )

    assert respuesta == "Hecho"
    assert llamadas == llamadas_esperadas
    assert len(cliente.mensajes_recibidos) == 2  # no se repitió ninguna llamada
    assert peticiones_pendientes(historial) == []
