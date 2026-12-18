import os
import secrets
import tempfile
import time
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from asistente import (
    ConfirmacionPendiente,
    clave_de_accion,
    confirmar_web,
    funciones_de_sesion,
    responder_con_control,
)
from limites import Limitador

PAGINA = Path(__file__).parent / "index.html"


class PeticionChat(BaseModel):
    sesion: str = Field(min_length=1, max_length=64)
    mensaje: str = Field(min_length=1, max_length=2000)


class PeticionConfirmar(BaseModel):
    sesion: str = Field(min_length=1, max_length=64)
    aceptar: bool


def ip_del_visitante(peticion: Request) -> str:
    """IP real del visitante. Cloud Run añade la suya AL FINAL de X-Forwarded-For."""
    reenviada = peticion.headers.get("x-forwarded-for", "")
    if reenviada:
        return reenviada.split(",")[-1].strip()
    return peticion.client.host if peticion.client else "desconocida"


def crear_app(
    cliente,
    clave_acceso=None,
    *,
    mensajes_por_ip=30,
    mensajes_por_dia=300,
    max_sesiones=200,
    caducidad_sesion=1800,
    reloj=time.monotonic,
) -> FastAPI:
    """Construye la API del asistente. El cliente y la clave llegan desde fuera.

    Con clave_acceso=None la demo es abierta: no se pide clave, pero hay límites de uso.
    """
    # Sin /docs ni /openapi.json: no hace falta enseñar el mapa de la API.
    app = FastAPI(title="Asistente de viajes", docs_url=None, redoc_url=None, openapi_url=None)
    # id de sesión -> {"historial", "decisiones", "pendiente", "ruta", "ultimo_uso"}
    sesiones = {}
    carpeta_tareas = Path(tempfile.mkdtemp(prefix="tareas_"))
    limite_ip = Limitador(mensajes_por_ip, 3600, reloj)
    limite_dia = Limitador(mensajes_por_dia, 86400, reloj)

    def verificar_clave(x_clave_acceso: str = Header(default="")):
        """Rechaza la petición si no trae la clave de acceso correcta (si se exige una)."""
        if clave_acceso is None:
            return
        if not secrets.compare_digest(
            x_clave_acceso.encode("utf-8"), clave_acceso.encode("utf-8")
        ):
            raise HTTPException(status_code=401, detail="Clave de acceso incorrecta")

    def aplicar_limites(peticion: Request):
        """Cuenta el mensaje contra el cupo del visitante y contra el global del día."""
        permitido, espera = limite_ip.permitir(ip_del_visitante(peticion))
        if not permitido:
            raise HTTPException(
                status_code=429,
                detail="Has llegado al límite de mensajes por hora. Vuelve más tarde.",
                headers={"Retry-After": str(espera)},
            )
        permitido, espera = limite_dia.permitir("global")
        if not permitido:
            raise HTTPException(
                status_code=429,
                detail="La demo ha llegado a su límite diario. Vuelve mañana.",
                headers={"Retry-After": str(espera)},
            )

    def purgar_sesiones():
        """Borra las sesiones inactivas (y su lista de tareas) para no crecer sin límite."""
        ahora = reloj()
        for id_sesion in [
            i for i, s in sesiones.items() if ahora - s["ultimo_uso"] >= caducidad_sesion
        ]:
            sesiones.pop(id_sesion)["ruta"].unlink(missing_ok=True)
        limite_ip.limpiar()

    def obtener_sesion(id_sesion):
        """Devuelve la sesión (creándola si es nueva) o 503 si la demo está llena."""
        purgar_sesiones()
        sesion = sesiones.get(id_sesion)
        if sesion is None:
            if len(sesiones) >= max_sesiones:
                raise HTTPException(
                    status_code=503, detail="La demo está llena ahora mismo. Inténtalo en unos minutos."
                )
            sesion = {
                "historial": [],
                "decisiones": {},
                "pendiente": None,
                "ruta": carpeta_tareas / f"{secrets.token_hex(16)}.json",
            }
            sesiones[id_sesion] = sesion
        sesion["ultimo_uso"] = reloj()
        return sesion

    def avanzar_turno(sesion, texto):
        """Hace avanzar la conversación: devuelve una respuesta o una confirmación."""
        try:
            respuesta = responder_con_control(
                cliente,
                texto,
                confirmar_web(sesion["decisiones"]),
                sesion["historial"],
                funciones_de_sesion(sesion["ruta"]),
            )
        except ConfirmacionPendiente as parada:
            sesion["pendiente"] = {"accion": parada.nombre, "datos": parada.datos}
            return {"tipo": "confirmacion", "accion": parada.nombre, "datos": parada.datos}
        return {"tipo": "respuesta", "texto": respuesta}

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        return HTMLResponse(
            PAGINA.read_text(encoding="utf-8"),
            headers={
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
            },
        )

    @app.get("/salud")
    def salud():
        return {"estado": "ok", "requiere_clave": clave_acceso is not None}

    @app.post("/chat", dependencies=[Depends(verificar_clave)])
    def chat(peticion: PeticionChat, solicitud: Request):
        # Primero el cupo: así un abusón no llena el servidor de sesiones nuevas.
        aplicar_limites(solicitud)
        sesion = obtener_sesion(peticion.sesion)
        if sesion["pendiente"]:
            raise HTTPException(
                status_code=409,
                detail="Hay una acción pendiente: confirma o rechaza antes de continuar",
            )
        # Un mensaje nuevo es un turno nuevo: las decisiones viejas ya no valen.
        sesion["decisiones"].clear()
        return avanzar_turno(sesion, peticion.mensaje)

    @app.post("/confirmar", dependencies=[Depends(verificar_clave)])
    def confirmar(peticion: PeticionConfirmar, solicitud: Request):
        purgar_sesiones()
        sesion = sesiones.get(peticion.sesion)
        if sesion is None or not sesion["pendiente"]:
            raise HTTPException(status_code=409, detail="No hay ninguna acción pendiente")
        sesion["ultimo_uso"] = reloj()
        aplicar_limites(solicitud)

        accion = sesion["pendiente"]
        clave = clave_de_accion(accion["accion"], accion["datos"])
        sesion["decisiones"][clave] = peticion.aceptar
        sesion["pendiente"] = None

        return avanzar_turno(sesion, None)

    return app


def crear_app_desde_entorno() -> FastAPI:
    """Construye la app real leyendo la configuración del entorno. Falla pronto si falta algo."""
    load_dotenv()  # en tu ordenador lee .env; en la nube las variables ya vienen puestas

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("Falta la variable ANTHROPIC_API_KEY (la clave del modelo).")
    if os.environ.get("DEMO_ABIERTA") == "1":
        # Demo pública: sin clave, protegida por los límites de uso.
        return crear_app(anthropic.Anthropic(), None)

    clave_acceso = os.environ.get("CLAVE_ACCESO", "")
    if len(clave_acceso) < 16:
        raise RuntimeError("Falta CLAVE_ACCESO o es demasiado corta (mínimo 16 caracteres).")

    return crear_app(anthropic.Anthropic(), clave_acceso)
