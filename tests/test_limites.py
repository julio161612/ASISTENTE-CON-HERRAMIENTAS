from limites import Limitador


class RelojFalso:
    def __init__(self):
        self.ahora = 1000.0

    def __call__(self):
        return self.ahora


def test_bloquea_al_pasar_el_maximo_y_avisa_cuanto_esperar():
    reloj = RelojFalso()
    limite = Limitador(maximo=2, ventana=60, reloj=reloj)

    assert limite.permitir("1.1.1.1") == (True, 0)
    reloj.ahora += 10
    assert limite.permitir("1.1.1.1") == (True, 0)
    reloj.ahora += 10

    permitido, espera = limite.permitir("1.1.1.1")
    assert permitido is False
    assert espera == 41  # el primer uso sale de la ventana a los 60 s; han pasado 20


def test_cada_clave_tiene_su_propio_cupo():
    limite = Limitador(maximo=1, ventana=60, reloj=RelojFalso())

    assert limite.permitir("a")[0] is True
    assert limite.permitir("b")[0] is True
    assert limite.permitir("a")[0] is False


def test_se_recupera_cuando_pasa_la_ventana():
    reloj = RelojFalso()
    limite = Limitador(maximo=1, ventana=60, reloj=reloj)
    limite.permitir("a")
    assert limite.permitir("a")[0] is False

    reloj.ahora += 60

    assert limite.permitir("a")[0] is True


def test_un_uso_bloqueado_no_alarga_el_castigo():
    reloj = RelojFalso()
    limite = Limitador(maximo=1, ventana=60, reloj=reloj)
    limite.permitir("a")
    for _ in range(5):  # intentos rechazados
        reloj.ahora += 5
        assert limite.permitir("a")[0] is False

    reloj.ahora += 35  # 60 s desde el único uso real

    assert limite.permitir("a")[0] is True


def test_limpiar_quita_claves_viejas():
    reloj = RelojFalso()
    limite = Limitador(maximo=1, ventana=60, reloj=reloj)
    limite.permitir("a")
    reloj.ahora += 61

    limite.limpiar()

    assert limite.usos == {}
