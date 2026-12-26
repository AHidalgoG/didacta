from uuid import UUID

from fastapi import APIRouter, Request, Response

from .esquemas import Conversacion, EditarConversacion, MensajePersistido, NuevaConversacion

router = APIRouter(prefix="/conversaciones")


@router.get("", response_model=list[Conversacion])
def listar(request: Request):
    return request.app.state.servicio.lista_conversaciones()


@router.post("", status_code=201, response_model=Conversacion)
def crear(entrada: NuevaConversacion, request: Request):
    return request.app.state.servicio.crear_conversacion(entrada.model_dump())


@router.patch("/{ident}", response_model=Conversacion)
def actualizar(ident: UUID, entrada: EditarConversacion, request: Request):
    return request.app.state.servicio.actualizar_conversacion(
        str(ident), entrada.model_dump(exclude_unset=True)
    )


@router.delete("/{ident}", status_code=204)
async def borrar(ident: UUID, request: Request):
    await request.app.state.servicio.borrar_conversacion(str(ident))
    return Response(status_code=204)


@router.get("/{ident}/mensajes", response_model=list[MensajePersistido])
def mensajes(ident: UUID, request: Request):
    return request.app.state.servicio.historial(str(ident))
