from types import SimpleNamespace

import asistente
from asistente import ejecutar_herramientas


def peticion(id_, nombre, datos):
    """Imita un bloque tool_use de la respuesta del modelo."""
    return SimpleNamespace(id=id_, name=nombre, input=datos)


def test_rechazo_no_ejecuta_la_herramienta(monkeypatch):
    llamadas = []

    def espia(id_tarea):
        llamadas.append(id_tarea)
        return "borrada"

    monkeypatch.setitem(asistente.FUNCIONES, "borrar_tarea", espia)

    resultados = ejecutar_herramientas(
        [peticion("toolu_1", "borrar_tarea", {"id_tarea": 1})],
        confirmar=lambda nombre, datos: False,
    )

    assert llamadas == []  # no se ejecutó
    assert "rechazado" in resultados[0]["content"]
    assert resultados[0]["is_error"] is False
    assert resultados[0]["tool_use_id"] == "toolu_1"


def test_confirmacion_ejecuta_la_herramienta(monkeypatch):
    llamadas = []

    def espia(id_tarea):
        llamadas.append(id_tarea)
        return "borrada"

    monkeypatch.setitem(asistente.FUNCIONES, "borrar_tarea", espia)

    resultados = ejecutar_herramientas(
        [peticion("toolu_1", "borrar_tarea", {"id_tarea": 1})],
        confirmar=lambda nombre, datos: True,
    )

    assert llamadas == [1]  # se ejecutó una vez, con ese número
    assert "borrada" in resultados[0]["content"]
    assert resultados[0]["is_error"] is False
