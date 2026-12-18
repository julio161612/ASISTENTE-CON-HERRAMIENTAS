from types import SimpleNamespace

import anthropic
import pytest
from fastapi.testclient import TestClient

import asistente
from api import crear_app
from test_responder import ClienteFalso, pide_herramientas, responde_texto, usa

CLAVE = {"X-Clave-Acceso": "secreta"}


def crear_web(guion):
    """Prepara la API con un cliente de IA falso. Devuelve (web, cliente_ia)."""
    cliente_ia = ClienteFalso(guion)
    return TestClient(crear_app(cliente_ia, "secreta")), cliente_ia


def poner_espia_de_borrado(monkeypatch):
    """Sustituye borrar_tarea por una función que solo apunta cómo la llaman."""
    llamadas = []

    def espia(id_tarea, ruta=None):
        llamadas.append(id_tarea)
        return "borrada"

    monkeypatch.setitem(asistente.FUNCIONES, "borrar_tarea", espia)
    return llamadas


@pytest.mark.parametrize("aceptar, llamadas_esperadas", [(True, [1]), (False, [])])
def test_flujo_de_confirmacion_completo(monkeypatch, aceptar, llamadas_esperadas):
    llamadas = poner_espia_de_borrado(monkeypatch)
    web, _ = crear_web(
        [
            pide_herramientas(usa("toolu_1", "borrar_tarea", {"id_tarea": 1})),
            responde_texto("Hecho"),
        ]
    )

    # 1. El modelo pide borrar: el servidor para y pregunta, sin ejecutar nada.
    r = web.post("/chat", json={"sesion": "ana", "mensaje": "borra la 1"}, headers=CLAVE)
    assert r.json() == {
        "tipo": "confirmacion",
        "accion": "borrar_tarea",
        "datos": {"id_tarea": 1},
    }
    assert llamadas == []

    # 2. El usuario decide y el turno se reanuda.
    r = web.post("/confirmar", json={"sesion": "ana", "aceptar": aceptar}, headers=CLAVE)
    assert r.json() == {"tipo": "respuesta", "texto": "Hecho"}
    assert llamadas == llamadas_esperadas

    # 3. Ya no queda nada pendiente.
    r = web.post("/confirmar", json={"sesion": "ana", "aceptar": True}, headers=CLAVE)
    assert r.status_code == 409


def test_decision_vieja_no_autoriza_otro_borrado(monkeypatch):
    llamadas = poner_espia_de_borrado(monkeypatch)
    web, _ = crear_web(
        [
            pide_herramientas(usa("toolu_1", "borrar_tarea", {"id_tarea": 1})),
            responde_texto("Hecho"),
            pide_herramientas(usa("toolu_2", "borrar_tarea", {"id_tarea": 1})),
        ]
    )

    web.post("/chat", json={"sesion": "ana", "mensaje": "borra la 1"}, headers=CLAVE)
    web.post("/confirmar", json={"sesion": "ana", "aceptar": True}, headers=CLAVE)
    assert llamadas == [1]

    # Mensaje nuevo: el modelo pide el MISMO borrado. Hay que volver a preguntar.
    r = web.post("/chat", json={"sesion": "ana", "mensaje": "otra vez"}, headers=CLAVE)

    assert r.json()["tipo"] == "confirmacion"
    assert llamadas == [1]  # no se ejecutó una segunda vez


@pytest.mark.parametrize(
    "ruta, cuerpo",
    [
        ("/chat", {"sesion": "ana", "mensaje": "hola"}),
        ("/confirmar", {"sesion": "ana", "aceptar": True}),
    ],
)
@pytest.mark.parametrize(
    "cabeceras",
    [
        {},
        {"X-Clave-Acceso": "mala"},
        {"X-Clave-Acceso": ""},
        {"X-Clave-Acceso": "secretá".encode("utf-8")},
    ],
    ids=["sin cabecera", "clave mala", "clave vacía", "clave con tilde"],
)
def test_rutas_protegidas_rechazan_claves_incorrectas(ruta, cuerpo, cabeceras):
    web, cliente_ia = crear_web([])

    r = web.post(ruta, json=cuerpo, headers=cabeceras)

    assert r.status_code == 401
    assert cliente_ia.mensajes_recibidos == []  # el modelo ni se tocó


def test_salud_no_pide_clave():
    web, _ = crear_web([])

    r = web.get("/salud")

    assert r.status_code == 200
    assert r.json() == {"estado": "ok", "requiere_clave": True}


def test_fallo_al_reanudar_no_repite_el_borrado(monkeypatch):
    llamadas = poner_espia_de_borrado(monkeypatch)
    web, _ = crear_web(
        [
            pide_herramientas(usa("toolu_1", "borrar_tarea", {"id_tarea": 1})),
            anthropic.APIConnectionError(request=SimpleNamespace()),
            responde_texto("Hecho"),
        ]
    )

    web.post("/chat", json={"sesion": "ana", "mensaje": "borra la 1"}, headers=CLAVE)

    # El usuario acepta, se ejecuta el borrado y justo después cae la conexión.
    r = web.post("/confirmar", json={"sesion": "ana", "aceptar": True}, headers=CLAVE)
    assert "No puedo conectar" in r.json()["texto"]
    assert llamadas == [1]

    # La conversación sigue: el modelo sabe qué se hizo y el borrado no se repite.
    r = web.post("/chat", json={"sesion": "ana", "mensaje": "continúa"}, headers=CLAVE)
    assert r.json() == {"tipo": "respuesta", "texto": "Hecho"}
    assert llamadas == [1]

    # Y no queda nada pendiente de confirmar.
    r = web.post("/confirmar", json={"sesion": "ana", "aceptar": True}, headers=CLAVE)
    assert r.status_code == 409
