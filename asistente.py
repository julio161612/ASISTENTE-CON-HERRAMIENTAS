import functools
import inspect
import json
from concurrent.futures import ThreadPoolExecutor

import anthropic
from dotenv import load_dotenv

from herramientas import (
    DEFINICION_ANADIR,
    DEFINICION_BORRAR,
    DEFINICION_CALCULAR,
    DEFINICION_TIEMPO,
    DEFINICION_VER,
    anadir_tarea,
    borrar_tarea,
    calcular,
    consultar_tiempo,
    ver_tareas,
)

MODELO = "claude-haiku-5-5"
MAX_VUELTAS = 10

FUNCIONES = {
    "calcular": calcular,
    "consultar_tiempo": consultar_tiempo,
    "anadir_tarea": anadir_tarea,
    "ver_tareas": ver_tareas,
    "borrar_tarea": borrar_tarea,
}
DEFINICIONES = [
    DEFINICION_CALCULAR,
    DEFINICION_TIEMPO,
    DEFINICION_ANADIR,
    DEFINICION_VER,
    DEFINICION_BORRAR,
]

# Herramientas que leen o escriben la lista de tareas (necesitan saber en qué archivo).
USAN_LISTA = {"anadir_tarea", "ver_tareas", "borrar_tarea"}

# Piden permiso al usuario antes de ejecutarse.
DESTRUCTIVAS = {"borrar_tarea"}
# No modifican nada, así que pueden ejecutarse a la vez.
EN_PARALELO = {"calcular", "consultar_tiempo", "ver_tareas"}


def funciones_de_sesion(ruta) -> dict:
    """Copia de FUNCIONES cuyas herramientas de tareas usan SIEMPRE el archivo `ruta`."""
    return {
        nombre: functools.partial(funcion, ruta=ruta) if nombre in USAN_LISTA else funcion
        for nombre, funcion in FUNCIONES.items()
    }


def ejecutar_herramienta(
    nombre, datos, funciones=FUNCIONES, definiciones=DEFINICIONES
) -> tuple:
    """Ejecuta una herramienta. Devuelve (texto, ha_fallado); nunca lanza errores."""
    funcion = funciones.get(nombre)
    if funcion is None:
        return f"Herramienta desconocida: {nombre}", True

    # Solo se admiten los datos que la ficha declara (el modelo no puede colar otros).
    permitidos = set()
    for definicion in definiciones:
        if definicion["name"] == nombre:
            permitidos = set(definicion["input_schema"]["properties"])
    sobrantes = set(datos) - permitidos
    if sobrantes:
        return f"Datos incorrectos para {nombre}: sobra {sorted(sobrantes)}", True

    try:
        inspect.signature(funcion).bind(**datos)
    except TypeError as error:
        return f"Datos incorrectos para {nombre}: {error}", True

    try:
        return str(funcion(**datos)), False
    except Exception as error:
        return f"{type(error).__name__}: {error}", True


def pedir_confirmacion(nombre, datos, preguntar=input) -> bool:
    """Pregunta al usuario si permite la acción. Solo un sí claro cuenta como sí."""
    try:
        respuesta = preguntar(
            f"El asistente quiere ejecutar {nombre} con {datos}. ¿Lo permites? (s/n) "
        )
    except EOFError:  # no hay terminal desde la que contestar
        return False
    return respuesta.strip().lower() in ("s", "si", "sí")


class ConfirmacionPendiente(Exception):
    """Para el turno: falta que el usuario confirme una acción."""

    def __init__(self, nombre, datos):
        super().__init__(f"Falta confirmar {nombre} con {datos}")
        self.nombre = nombre
        self.datos = datos


def clave_de_accion(nombre, datos) -> tuple:
    """Identifica una acción exacta: la herramienta y sus datos, en texto ordenado."""
    return (nombre, json.dumps(datos, sort_keys=True, ensure_ascii=False))


def confirmar_web(decisiones: dict):
    """Devuelve una función 'confirmar' que consulta decisiones ya tomadas o para el turno."""

    def confirmar(nombre, datos) -> bool:
        clave = clave_de_accion(nombre, datos)
        if clave not in decisiones:
            raise ConfirmacionPendiente(nombre, datos)
        return decisiones[clave]

    return confirmar


def ejecutar_herramientas(bloques, confirmar=pedir_confirmacion, funciones=FUNCIONES) -> list:
    """Ejecuta todas las peticiones de un turno: confirma, paraleliza y devuelve en orden."""
    resultados = {}  # posición -> (texto, ha_fallado)
    pendientes = []

    # 1. Preguntar por las destructivas, una a una, antes de ejecutar nada.
    for posicion, bloque in enumerate(bloques):
        if bloque.name in DESTRUCTIVAS and not confirmar(bloque.name, bloque.input):
            resultados[posicion] = ("El usuario ha rechazado esta acción. No insistas.", False)
        else:
            pendientes.append(posicion)

    en_paralelo = [p for p in pendientes if bloques[p].name in EN_PARALELO]
    en_serie = [p for p in pendientes if p not in en_paralelo]

    def ejecutar(posicion):
        bloque = bloques[posicion]
        return ejecutar_herramienta(bloque.name, bloque.input, funciones)

    # 2. Las que no modifican nada, a la vez.
    with ThreadPoolExecutor() as hilos:
        for posicion, resultado in zip(en_paralelo, hilos.map(ejecutar, en_paralelo)):
            resultados[posicion] = resultado

    # 3. El resto, una detrás de otra.
    for posicion in en_serie:
        resultados[posicion] = ejecutar(posicion)

    # 4. Devolver en el mismo orden en que se pidieron.
    salida = []
    for posicion, bloque in enumerate(bloques):
        texto, ha_fallado = resultados[posicion]
        print(f"  [herramienta] {bloque.name}({bloque.input}) -> {texto}")
        salida.append(
            {
                "type": "tool_result",
                "tool_use_id": bloque.id,
                "content": texto,
                "is_error": ha_fallado,
            }
        )
    return salida


def peticiones_pendientes(historial) -> list:
    """Peticiones de herramienta sin resultado: solo si la última respuesta es del modelo."""
    if not historial or historial[-1]["role"] != "assistant":
        return []
    contenido = historial[-1]["content"]
    if isinstance(contenido, str):
        return []
    return [b for b in contenido if getattr(b, "type", None) == "tool_use"]


def buscar_corte(historial, conservar=6):
    """Posición donde resumir lo anterior sin romper la conversación, o None.

    Solo se corta al inicio de una pregunta real del usuario (texto), nunca entre
    una petición de herramienta y su resultado. Se dejan al menos `conservar` mensajes.
    """
    for posicion in range(len(historial) - conservar, 0, -1):
        mensaje = historial[posicion]
        if mensaje["role"] == "user" and isinstance(mensaje["content"], str):
            return posicion
    return None


INSTRUCCIONES_RESUMEN = (
    "Resume en español, en menos de 200 palabras, esta conversación entre un usuario y "
    "un asistente de viajes. Conserva destinos y fechas, número de viajeros, "
    "presupuestos y cálculos, preferencias, decisiones y lo que se hizo con la lista "
    "de tareas. No inventes nada ni añadas consejos."
)


def resumir_historial(cliente, historial, umbral=30, conservar=6) -> bool:
    """Sustituye la parte antigua del historial por un resumen. Modifica la lista en sitio."""
    if len(historial) <= umbral:
        return False
    corte = buscar_corte(historial, conservar)
    if corte is None:
        return False

    def valor(bloque, campo):  # los bloques pueden ser diccionarios u objetos del SDK
        if isinstance(bloque, dict):
            return bloque.get(campo)
        return getattr(bloque, campo, None)

    def como_texto(mensaje):
        contenido = mensaje["content"]
        if isinstance(contenido, str):
            quien = "Usuario" if mensaje["role"] == "user" else "Asistente"
            return [f"{quien}: {contenido}"]
        lineas = []
        for bloque in contenido:
            tipo = valor(bloque, "type")
            if tipo == "text":
                lineas.append(f"Asistente: {valor(bloque, 'text')}")
            elif tipo == "tool_use":
                lineas.append(f"Asistente usó {valor(bloque, 'name')} con {valor(bloque, 'input')}")
            elif tipo == "tool_result":
                lineas.append(f"Resultado: {str(valor(bloque, 'content'))[:500]}")
        return lineas

    transcripcion = "\n".join(
        linea for mensaje in historial[:corte] for linea in como_texto(mensaje)
    )
    respuesta = cliente.messages.create(
        model=MODELO,
        max_tokens=1000,
        system=INSTRUCCIONES_RESUMEN,
        messages=[{"role": "user", "content": transcripcion}],
    )
    resumen = "".join(b.text for b in respuesta.content if b.type == "text").strip()
    if not resumen:
        return False

    primero = historial[corte]
    primero["content"] = f"[Resumen de la conversación anterior: {resumen}]\n\n{primero['content']}"
    del historial[:corte]
    return True


def responder(
    cliente, texto, confirmar=pedir_confirmacion, historial=None, funciones=FUNCIONES
) -> str:
    """Conversa con el modelo, ejecutando las herramientas que pida.

    Si se pasa `historial`, los mensajes se apuntan en esa lista y así se recuerdan.
    Con `texto=None` no hay pregunta nueva: reanuda un turno que quedó parado.
    """
    mensajes = [] if historial is None else historial
    if texto is not None:
        mensajes.append({"role": "user", "content": texto})

    pendientes = peticiones_pendientes(mensajes)
    if pendientes:
        mensajes.append({"role": "user", "content": ejecutar_herramientas(pendientes, confirmar, funciones)})

    for _ in range(MAX_VUELTAS):
        respuesta = cliente.messages.create(
            model=MODELO,
            max_tokens=4000,
            tools=DEFINICIONES,
            messages=mensajes,
        )
        mensajes.append({"role": "assistant", "content": respuesta.content})

        if respuesta.stop_reason != "tool_use":
            final = "".join(b.text for b in respuesta.content if b.type == "text")
            if respuesta.stop_reason != "end_turn":
                final += f"\n[Respuesta incompleta: {respuesta.stop_reason}]"
            return final

        peticiones = [b for b in respuesta.content if b.type == "tool_use"]
        resultados = ejecutar_herramientas(peticiones, confirmar, funciones)
        mensajes.append({"role": "user", "content": resultados})

    return "No he podido terminar: demasiadas vueltas."


def responder_con_control(
    cliente, texto, confirmar=pedir_confirmacion, historial=None, funciones=FUNCIONES
) -> str:
    """Como responder, pero convierte los fallos de conexión en mensajes claros."""
    historial = [] if historial is None else historial
    if texto is not None:
        try:
            resumir_historial(cliente, historial)
        except anthropic.APIError:
            pass  # ahorrar nunca debe romper el chat: se sigue sin resumir
    largo_inicial = len(historial)
    try:
        return responder(cliente, texto, confirmar, historial, funciones)
    except anthropic.AuthenticationError:
        mensaje = "Revisa tu clave de API en el archivo .env: el servicio la rechaza."
    except anthropic.RateLimitError:
        mensaje = "Demasiadas peticiones seguidas. Espera un momento y reinténtalo."
    except anthropic.APIConnectionError:
        mensaje = "No puedo conectar con el modelo. Revisa tu conexión a internet."
    except anthropic.APIStatusError as error:
        mensaje = f"El servicio del modelo ha fallado (código {error.status_code})."

    # Si ya se ejecutó alguna herramienta, su resultado se CONSERVA: lo hecho no se
    # puede deshacer y olvidarlo haría que un reintento lo repitiera.
    # Solo se descarta la pregunta si el turno no llegó a tener efectos.
    if historial and historial[-1]["role"] == "user" and isinstance(historial[-1]["content"], str):
        del historial[largo_inicial:]
    return mensaje


def conversar(cliente, entrada=input, salida=print) -> None:
    """Chat por terminal con memoria. Termina con 'salir', una línea vacía o Ctrl+Z."""
    historial = []

    def confirmar(nombre, datos):
        return pedir_confirmacion(nombre, datos, entrada)

    while True:
        try:
            texto = entrada("Tú: ").strip()
        except EOFError:
            break
        if texto.lower() in ("", "salir"):
            break
        salida(responder_con_control(cliente, texto, confirmar, historial))


if __name__ == "__main__":
    load_dotenv()
    cliente = anthropic.Anthropic()
    print("Asistente de viajes. Escribe 'salir' (o una línea vacía) para terminar.")
    conversar(cliente)
