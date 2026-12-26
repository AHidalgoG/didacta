import asyncio
import json

import anyio
from fastapi import APIRouter, Request
from starlette.responses import StreamingResponse

from .esquemas import Experimento, Mensaje, Reintento
from uuid import UUID

router = APIRouter()


class RespuestaNDJSON(StreamingResponse):
    def __init__(self, sesion):
        self.sesion = sesion
        super().__init__(self._lineas(), media_type="application/x-ndjson",
                         headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    async def _lineas(self):
        while True:
            evento = await self.sesion.eventos.get()
            yield json.dumps(evento, ensure_ascii=False, allow_nan=False) + "\n"
            if evento["tipo"] == "fin":
                return

    async def __call__(self, scope, receive, send):
        # Escuchar el cierre también cuando Ollama aún no entrega contenido.
        async with anyio.create_task_group() as grupo:
            async def observar():
                while True:
                    if (await receive())["type"] == "http.disconnect":
                        grupo.cancel_scope.cancel()
                        return

            grupo.start_soon(observar)
            try:
                await self.stream_response(send)
            except OSError:
                pass
            finally:
                self.sesion.cancelar.set()
                grupo.cancel_scope.cancel()
                with anyio.CancelScope(shield=True):
                    await asyncio.shield(self.sesion.tarea)


NDJSON = {200: {"description": "Eventos inicio, estado, delta y fin",
                "content": {"application/x-ndjson": {"schema": {"type": "string"}}}}}


@router.post("/mensajes", response_class=StreamingResponse, responses=NDJSON, max_body_size=256 * 1024)
async def generar(entrada: Mensaje, request: Request):
    sesion = await request.app.state.servicio.iniciar_docente(
        str(entrada.id_conversacion), entrada.model_dump(exclude_unset=True, exclude={"id_conversacion"})
    )
    return RespuestaNDJSON(sesion)


@router.post("/mensajes/{id_mensaje}/reintentar", response_class=StreamingResponse, responses=NDJSON)
async def reintentar(id_mensaje: UUID, entrada: Reintento, request: Request):
    sesion = await request.app.state.servicio.iniciar_docente(
        str(entrada.id_conversacion), entrada.model_dump(exclude_unset=True, exclude={"id_conversacion"}),
        str(id_mensaje)
    )
    return RespuestaNDJSON(sesion)


@router.post("/mensajes/{id_mensaje}/cancelar", status_code=202)
async def cancelar(id_mensaje: UUID, request: Request):
    return request.app.state.servicio.cancelar(str(id_mensaje))


@router.post("/experimentos/ejecutar", max_body_size=256 * 1024)
async def experimentar(entrada: Experimento, request: Request):
    return await request.app.state.servicio.experimentar(entrada.model_dump())
