from uuid import UUID

from fastapi import APIRouter, Request, Response
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException, MultiPartParser
from starlette.requests import ClientDisconnect
from starlette.responses import JSONResponse

from app.errores import ErrorAplicacion
from .esquemas import Documento, ResultadoCarga

router = APIRouter(prefix="/documentos")


class CargaExcedida(MultiPartException):
    pass


async def cuerpo_limitado(request, limite):
    total = 0
    try:
        async for bloque in request.stream():
            total += len(bloque)
            if total > limite:
                raise CargaExcedida("El lote supera el límite permitido.")
            yield bloque
    except ClientDisconnect as exc:
        raise MultiPartException("La carga fue interrumpida.") from exc


@router.get("", response_model=list[Documento])
def listar(request: Request):
    return request.app.state.servicio.listar_documentos()


@router.get("/{ident}", response_model=Documento)
def ver(ident: UUID, request: Request):
    return request.app.state.servicio.ver_documento(str(ident))


@router.post("", status_code=202, response_model=ResultadoCarga, openapi_extra={
    "requestBody": {"required": True, "content": {"multipart/form-data": {"schema": {
        "type": "object", "required": ["archivos"], "properties": {"archivos": {
            "type": "array", "items": {"type": "string", "format": "binary"}
        }}
    }}}}
})
async def cargar(request: Request):
    servicio = request.app.state.servicio
    max_pdf, max_bytes = servicio.limites_carga()
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise ErrorAplicacion(415, "formato_carga", "Envía los PDF mediante multipart/form-data.")
    limite = max_pdf * (max_bytes + 16384)
    parser = MultiPartParser(request.headers, cuerpo_limitado(request, limite),
                            max_files=max_pdf, max_fields=0, max_part_size=16384)
    try:
        formulario = await parser.parse()
    except CargaExcedida as exc:
        raise ErrorAplicacion(413, "lote_demasiado_grande", str(exc)) from exc
    except MultiPartException as exc:
        raise ErrorAplicacion(422, "carga_invalida", "La carga multipart está incompleta o excede el número de archivos.") from exc
    try:
        archivos = formulario.getlist("archivos")
        if not archivos or len(archivos) != len(formulario.multi_items()) or not all(
            isinstance(archivo, UploadFile) for archivo in archivos
        ):
            raise ErrorAplicacion(422, "carga_invalida", "Incluye los PDF en el campo archivos.")
        resultado = await servicio.cargar_documentos((archivo.file, archivo.filename) for archivo in archivos)
        datos = ResultadoCarga.model_validate(resultado).model_dump(mode="json")
        return JSONResponse(datos, status_code=202 if resultado["documentos"] else 422)
    finally:
        await formulario.close()


@router.delete("/{ident}", status_code=204)
async def borrar(ident: UUID, request: Request):
    await request.app.state.servicio.borrar_documento(str(ident))
    return Response(status_code=204)
