import json

import herramientas
from herramientas import consultar_tiempo


class RespuestaFalsa:
    """Imita lo que devuelve urlopen: se usa con 'with' y se lee con json.load."""

    def __init__(self, datos):
        self.contenido = json.dumps(datos).encode("utf-8")

    def read(self, *args):
        return self.contenido

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_consultar_tiempo_formatea_la_prevision(monkeypatch):
    def urlopen_falso(url, timeout):
        if "geocoding" in url:
            return RespuestaFalsa(
                {
                    "results": [
                        {
                            "name": "Roma",
                            "country": "Italia",
                            "latitude": 41.9,
                            "longitude": 12.5,
                        }
                    ]
                }
            )
        return RespuestaFalsa(
            {
                "daily": {
                    "time": ["2026-12-17", "2026-12-18"],
                    "temperature_2m_min": [5.0, 6.0],
                    "temperature_2m_max": [14.0, 13.0],
                    "precipitation_probability_max": [20, None],
                }
            }
        )

    monkeypatch.setattr(herramientas, "urlopen", urlopen_falso)

    assert consultar_tiempo("Roma", 2) == (
        "Roma, Italia\n"
        "2026-12-17: 5.0 a 14.0 °C, lluvia 20 %\n"
        "2026-12-18: 6.0 a 13.0 °C, lluvia sin dato"
    )
