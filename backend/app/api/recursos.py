from uuid import UUID

from fastapi import APIRouter, Request, Response

from .esquemas import NuevoRecurso, Recurso, Renombrar

router = APIRouter(prefix="/recursos")


@router.get("", response_model=list[Recurso])
def listar(request: Request):
    return request.app.state.servicio.listar_recursos()


@router.get("/{ident}", response_model=Recurso)
def ver(ident: UUID, request: Request):
    return request.app.state.servicio.ver_recurso(str(ident))


@router.post("", status_code=201, response_model=Recurso)
def crear(entrada: NuevoRecurso, request: Request):
    return request.app.state.servicio.crear_recurso(str(entrada.id_mensaje), entrada.titulo)


@router.patch("/{ident}", response_model=Recurso)
def actualizar(ident: UUID, entrada: Renombrar, request: Request):
    return request.app.state.servicio.renombrar_recurso(str(ident), entrada.titulo)


@router.delete("/{ident}", status_code=204)
def borrar(ident: UUID, request: Request):
    request.app.state.servicio.borrar_recurso(str(ident))
    return Response(status_code=204)
