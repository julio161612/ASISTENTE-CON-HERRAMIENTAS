import pytest

from herramientas import calcular


@pytest.mark.parametrize(
    "expresion, esperado",
    [
        ("240 / 3", "80.0"),
        ("(120 + 45) * 2", "330"),
        ("2 + 3 * 4", "14"),
        ("-5 + 2", "-3"),
    ],
)
def test_calcular_devuelve_el_resultado(expresion, esperado):
    assert calcular(expresion) == esperado


@pytest.mark.parametrize(
    "expresion, error",
    [
        ("10 / 0", ZeroDivisionError),
        ("borrar_todo()", ValueError),
        ("2 ** 8", ValueError),
        ("True + 1", ValueError),
        ("abc", ValueError),
    ],
)
def test_calcular_rechaza(expresion, error):
    with pytest.raises(error):
        calcular(expresion)
