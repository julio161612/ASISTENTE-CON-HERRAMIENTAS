import pytest

from asistente import pedir_confirmacion


@pytest.mark.parametrize(
    "respuesta, esperado",
    [
        ("s", True),
        ("si", True),
        ("sí", True),
        ("S", True),
        (" SÍ ", True),
        ("n", False),
        ("no", False),
        ("", False),
        ("quizá", False),
        ("sí, borra todo", False),
    ],
)
def test_pedir_confirmacion(respuesta, esperado):
    resultado = pedir_confirmacion(
        "borrar_tarea", {"id_tarea": 1}, lambda pregunta: respuesta
    )
    assert resultado is esperado
