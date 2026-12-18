import time
from collections import deque


class Limitador:
    """Cuenta usos por clave dentro de una ventana de tiempo deslizante.

    Ejemplo: Limitador(maximo=30, ventana=3600) deja 30 usos por clave cada hora.
    El reloj se inyecta para poder probarlo sin esperar de verdad.
    """

    def __init__(self, maximo: int, ventana: float, reloj=time.monotonic):
        self.maximo = maximo
        self.ventana = ventana
        self.reloj = reloj
        self.usos = {}  # clave -> instantes de los usos recientes

    def permitir(self, clave: str) -> tuple:
        """Intenta apuntar un uso. Devuelve (permitido, segundos_hasta_poder_reintentar)."""
        ahora = self.reloj()
        usos = self.usos.setdefault(clave, deque())
        # Olvidar los usos que ya salieron de la ventana.
        while usos and ahora - usos[0] >= self.ventana:
            usos.popleft()
        if len(usos) >= self.maximo:
            return False, max(1, int(self.ventana - (ahora - usos[0])) + 1)
        usos.append(ahora)
        return True, 0

    def limpiar(self) -> None:
        """Quita las claves sin usos recientes para que el diccionario no crezca sin fin."""
        ahora = self.reloj()
        for clave in [c for c, u in self.usos.items() if not u or ahora - u[-1] >= self.ventana]:
            del self.usos[clave]
