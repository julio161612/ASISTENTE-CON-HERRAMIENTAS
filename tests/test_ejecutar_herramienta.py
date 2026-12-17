import pytest

from asistente import ejecutar_herramienta


@pytest.mark.parametrize(
    "nombre, datos, fragmento",
    [
        ("calcular", {}, "Datos incorrectos"),
        ("calcular", {"expresion": "1 + 1", "extra": 1}, "sobra"),
        ("volar", {}, "desconocida"),
        ("calcular", {"expresion": "10 / 0"}, "ZeroDivisionError"),
    ],
)
def test_ejecutar_herramienta_rechaza_datos_incorrectos(nombre, datos, fragmento):
    texto, ha_fallado = ejecutar_herramienta(nombre, datos)

    assert ha_fallado is True
    assert fragmento in texto


def test_ejecutar_herramienta_ignora_la_ruta_del_modelo(tmp_path):
    ruta = tmp_path / "colada.json"

    texto, ha_fallado = ejecutar_herramienta(
        "anadir_tarea", {"texto": "x", "ruta": str(ruta)}
    )

    assert ha_fallado is True
    assert "sobra" in texto
    assert not ruta.exists()  # el modelo no pudo elegir dónde escribir
