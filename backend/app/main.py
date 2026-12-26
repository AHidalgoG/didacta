import json
from contextlib import asynccontextmanager
from html import escape
from pathlib import Path

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import HTMLResponse, JSONResponse
from starlette.staticfiles import StaticFiles

from app.api import conversaciones, documentos, mensajes, preferencias, recursos
from app.configuracion.cargador import cargar
from app.errores import ErrorAplicacion
from app.gestion_datos.repositorio import Repositorio
from app.llm.ollama import Ollama
from app.rag.service import Biblioteca
from app.service import Servicio

_RAIZ = Path(__file__).resolve().parents[2]
# En el monorepo la interfaz está en "frontend/"; se conserva el nombre del repositorio original.
FRONTEND = next((_RAIZ / nombre / "dist" for nombre in ("frontend", "frontend-didacta")
                 if (_RAIZ / nombre / "dist").exists()), _RAIZ / "frontend" / "dist")


def crear_app(config=None, *, motor=None, embeddings=None, frontend=FRONTEND):
    config = config if config is not None else cargar()

    @asynccontextmanager
    async def ciclo_vida(api):
        async with httpx.AsyncClient(base_url=config.llm.url, trust_env=False,
                                     timeout=httpx.Timeout(config.llm.timeout_s, connect=5.0)) as cliente:
            servicio = Servicio(config, Repositorio(config.base_datos), Biblioteca(config.rag, config.base_datos, embeddings),
                                motor if motor is not None else Ollama(config.llm, cliente))
            api.state.servicio = servicio
            await servicio.iniciar()
            try:
                yield
            finally:
                await servicio.cerrar()

    api = FastAPI(title="Didacta", version="0.1.0", lifespan=ciclo_vida, docs_url=None, redoc_url=None,
                  telemetry={"tracing": False, "metrics": False, "logs": False, "auto_configure": False})
    api.add_middleware(CORSMiddleware, allow_origins=list(config.servidor.origenes),
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])

    origenes_api = {*config.servidor.origenes, f"http://{config.servidor.host}:{config.servidor.puerto}"}

    async def validar_origen(request: Request):
        origen = request.headers.get("origin")
        if origen is not None and origen not in origenes_api:
            raise ErrorAplicacion(403, "origen_no_permitido", "El origen del navegador no está autorizado.")

    @api.exception_handler(ErrorAplicacion)
    async def error_aplicacion(_request, exc):
        return JSONResponse({"error": exc.datos()}, status_code=exc.estado)

    @api.exception_handler(RequestValidationError)
    async def error_validacion(_request, exc):
        campos = [{"campo": ".".join(map(str, err["loc"])), "tipo": err["type"]} for err in exc.errors()]
        return JSONResponse({"error": {"codigo": "entrada_invalida", "mensaje": "Revisa los datos enviados.",
                                       "campos": campos}}, status_code=422)

    @api.exception_handler(HTTPException)
    async def error_http(_request, exc):
        return JSONResponse({"error": {"codigo": "error_http", "mensaje": str(exc.detail)}},
                            status_code=exc.status_code, headers=exc.headers)

    @api.exception_handler(Exception)
    async def error_interno(_request, _exc):
        return JSONResponse({"error": {"codigo": "error_interno", "mensaje": "No se pudo completar la operación local."}},
                            status_code=500)

    @api.get("/api/estado")
    async def estado(request: Request):
        return await request.app.state.servicio.estado()

    @api.get("/docs", include_in_schema=False, response_class=HTMLResponse)
    def documentacion():
        esquema = api.openapi()
        operaciones = []
        for ruta, metodos in esquema["paths"].items():
            for metodo, operacion in metodos.items():
                detalle = json.dumps(operacion, ensure_ascii=False, indent=2)
                operaciones.append(f"<details><summary>{escape(metodo.upper())} {escape(ruta)}</summary>"
                                   f"<pre>{escape(detalle)}</pre></details>")
        return ("<!doctype html><html lang='es'><meta charset='utf-8'><title>API Didacta</title>"
                "<h1>API Didacta</h1><p><a href='/openapi.json'>Esquema OpenAPI</a></p>"
                + "".join(operaciones) + "</html>")

    for modulo in (conversaciones, mensajes, documentos, recursos, preferencias):
        api.include_router(modulo.router, prefix="/api", dependencies=[Depends(validar_origen)])
    if frontend is not None and (frontend / "index.html").is_file():
        api.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    return api


app = crear_app()
