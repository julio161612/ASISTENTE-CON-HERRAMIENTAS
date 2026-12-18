import os
import secrets

import anthropic
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from asistente import (
    ConfirmacionPendiente,
    clave_de_accion,
    confirmar_web,
    responder_con_control,
)


class PeticionChat(BaseModel):
    sesion: str = Field(min_length=1, max_length=64)
    mensaje: str = Field(min_length=1, max_length=2000)


class PeticionConfirmar(BaseModel):
    sesion: str = Field(min_length=1, max_length=64)
    aceptar: bool


def crear_app(cliente, clave_acceso) -> FastAPI:
    """Construye la API del asistente. El cliente y la clave llegan desde fuera."""
    app = FastAPI(title="Asistente de viajes")
    # id de sesión -> {"historial": [...], "decisiones": {...}, "pendiente": {...} o None}
    sesiones = {}

    def verificar_clave(x_clave_acceso: str = Header(default="")):
        """Rechaza la petición si no trae la clave de acceso correcta."""
        if not secrets.compare_digest(
            x_clave_acceso.encode("utf-8"), clave_acceso.encode("utf-8")
        ):
            raise HTTPException(status_code=401, detail="Clave de acceso incorrecta")

    def avanzar_turno(sesion, texto):
        """Hace avanzar la conversación: devuelve una respuesta o una confirmación."""
        try:
            respuesta = responder_con_control(
                cliente,
                texto,
                confirmar_web(sesion["decisiones"]),
                sesion["historial"],
            )
        except ConfirmacionPendiente as parada:
            sesion["pendiente"] = {"accion": parada.nombre, "datos": parada.datos}
            return {"tipo": "confirmacion", "accion": parada.nombre, "datos": parada.datos}
        return {"tipo": "respuesta", "texto": respuesta}

    @app.get("/salud")
    def salud():
        return {"estado": "ok"}

    @app.post("/chat", dependencies=[Depends(verificar_clave)])
    def chat(peticion: PeticionChat):
        sesion = sesiones.setdefault(
            peticion.sesion, {"historial": [], "decisiones": {}, "pendiente": None}
        )
        if sesion["pendiente"]:
            raise HTTPException(
                status_code=409,
                detail="Hay una acción pendiente: confirma o rechaza antes de continuar",
            )
        # Un mensaje nuevo es un turno nuevo: las decisiones viejas ya no valen.
        sesion["decisiones"].clear()
        return avanzar_turno(sesion, peticion.mensaje)

    @app.post("/confirmar", dependencies=[Depends(verificar_clave)])
    def confirmar(peticion: PeticionConfirmar):
        sesion = sesiones.get(peticion.sesion)
        if sesion is None or not sesion["pendiente"]:
            raise HTTPException(status_code=409, detail="No hay ninguna acción pendiente")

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
    clave_acceso = os.environ.get("CLAVE_ACCESO", "")
    if len(clave_acceso) < 16:
        raise RuntimeError("Falta CLAVE_ACCESO o es demasiado corta (mínimo 16 caracteres).")

    return crear_app(anthropic.Anthropic(), clave_acceso)
