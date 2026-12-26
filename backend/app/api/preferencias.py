from fastapi import APIRouter, Request

from .esquemas import Preferencias

router = APIRouter(prefix="/preferencias")


@router.get("", response_model=Preferencias)
def leer(request: Request):
    return request.app.state.servicio.preferencias()


@router.patch("", response_model=Preferencias)
def editar(entrada: Preferencias, request: Request):
    return request.app.state.servicio.preferencias(entrada.tema)
