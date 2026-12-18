from fastapi.testclient import TestClient

from api import crear_app
from test_responder import ClienteFalso, pide_herramientas, responde_texto, usa


class RelojFalso:
    def __init__(self):
        self.ahora = 1000.0

    def __call__(self):
        return self.ahora


def web_abierta(guion, **limites):
    cliente_ia = ClienteFalso(guion)
    return TestClient(crear_app(cliente_ia, None, **limites)), cliente_ia


def chat(web, sesion="s1", mensaje="hola", ip="1.1.1.1"):
    return web.post(
        "/chat",
        json={"sesion": sesion, "mensaje": mensaje},
        headers={"X-Forwarded-For": ip},
    )


def test_demo_abierta_no_pide_clave():
    web, _ = web_abierta([responde_texto("hola")])

    r = chat(web)

    assert r.status_code == 200
    assert web.get("/salud").json()["requiere_clave"] is False


def test_limite_por_visitante_devuelve_429_con_espera():
    web, _ = web_abierta([responde_texto("a")] * 3, mensajes_por_ip=2)

    assert chat(web, mensaje="1").status_code == 200
    assert chat(web, mensaje="2").status_code == 200
    r = chat(web, mensaje="3")

    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_otro_visitante_no_queda_bloqueado_por_el_primero():
    web, _ = web_abierta([responde_texto("a")] * 3, mensajes_por_ip=1)

    assert chat(web, ip="1.1.1.1").status_code == 200
    assert chat(web, ip="1.1.1.1").status_code == 429
    assert chat(web, sesion="s2", ip="2.2.2.2").status_code == 200


def test_limite_diario_global_protege_el_gasto():
    web, _ = web_abierta([responde_texto("a")] * 3, mensajes_por_dia=2)

    assert chat(web, ip="1.1.1.1").status_code == 200
    assert chat(web, sesion="s2", ip="2.2.2.2").status_code == 200
    r = chat(web, sesion="s3", ip="3.3.3.3")

    assert r.status_code == 429
    assert "diario" in r.json()["detail"]


def test_la_ip_es_la_ultima_de_x_forwarded_for():
    # Un cliente puede inventarse las primeras IP; Cloud Run añade la verdadera al final.
    web, _ = web_abierta([responde_texto("a")] * 3, mensajes_por_ip=1)

    assert chat(web, ip="9.9.9.9, 1.1.1.1").status_code == 200
    assert chat(web, ip="8.8.8.8, 1.1.1.1").status_code == 429


def test_cada_sesion_tiene_su_propia_lista_de_tareas():
    web, cliente_ia = web_abierta(
        [
            pide_herramientas(usa("t1", "anadir_tarea", {"texto": "Pasaporte"})),
            responde_texto("anotada"),
            pide_herramientas(usa("t2", "ver_tareas", {})),
            responde_texto("vacía"),
        ]
    )

    chat(web, sesion="ana", mensaje="apunta pasaporte")
    chat(web, sesion="luis", mensaje="qué tareas tengo")

    resultado_de_luis = cliente_ia.mensajes_recibidos[3][-1]["content"][0]["content"]
    assert "Pasaporte" not in resultado_de_luis


def test_sesion_inactiva_caduca_y_se_borra_su_lista():
    reloj = RelojFalso()
    web, cliente_ia = web_abierta(
        [
            pide_herramientas(usa("t1", "anadir_tarea", {"texto": "Pasaporte"})),
            responde_texto("anotada"),
            pide_herramientas(usa("t2", "ver_tareas", {})),
            responde_texto("vacía"),
        ],
        caducidad_sesion=60,
        reloj=reloj,
    )
    chat(web, sesion="ana", mensaje="apunta pasaporte")

    reloj.ahora += 61  # la sesión pasa 61 s sin usarse
    chat(web, sesion="ana", mensaje="qué tareas tengo")

    resultado = cliente_ia.mensajes_recibidos[3][-1]["content"][0]["content"]
    assert "Pasaporte" not in resultado


def test_demo_llena_devuelve_503_pero_las_activas_siguen():
    web, _ = web_abierta([responde_texto("a")] * 3, max_sesiones=1)

    assert chat(web, sesion="ana").status_code == 200
    assert chat(web, sesion="luis", ip="2.2.2.2").status_code == 503
    assert chat(web, sesion="ana").status_code == 200


def test_no_se_expone_la_documentacion_automatica():
    web, _ = web_abierta([])

    assert web.get("/docs").status_code == 404
    assert web.get("/openapi.json").status_code == 404


def test_la_pagina_de_inicio_se_sirve_con_cabeceras_de_seguridad():
    web, _ = web_abierta([])

    r = web.get("/")

    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/html")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
