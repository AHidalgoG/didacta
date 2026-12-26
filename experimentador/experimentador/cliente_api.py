import httpx


class ErrorAPI(Exception):
    def __init__(self, codigo, mensaje, *, estado_http=None, detalle=None, incierto=False):
        super().__init__(mensaje)
        self.datos = {"codigo": codigo, "mensaje": mensaje, "estado_http": estado_http,
                      "detalle": detalle, "incierto": incierto}


class ClienteAPI:
    def __init__(self, config, transporte=None):
        self.http = httpx.AsyncClient(
            base_url=config.url_api.rstrip("/") + "/", trust_env=False,
            timeout=httpx.Timeout(config.timeout_s, connect=5.0), transport=transporte,
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.http.aclose()

    async def _solicitar(self, metodo, ruta, *, plazo=None, **kwargs):
        try:
            respuesta = await self.http.request(metodo, ruta, **kwargs, **(
                {"timeout": plazo} if plazo is not None else {}
            ))
        except httpx.RequestError as exc:
            raise ErrorAPI("fallo_transporte", f"No se recibió respuesta HTTP ({type(exc).__name__}).",
                           incierto=metodo == "POST") from exc
        try:
            datos = respuesta.json()
        except ValueError:
            datos = None
        if not respuesta.is_success:
            error = datos.get("error") if isinstance(datos, dict) else None
            error = error if isinstance(error, dict) else {}
            raise ErrorAPI(error.get("codigo") or "error_http",
                           error.get("mensaje") or f"El backend devolvió HTTP {respuesta.status_code}.",
                           estado_http=respuesta.status_code, detalle=datos,
                           incierto=metodo == "POST" and (
                               respuesta.status_code in (500, 502, 504) or respuesta.status_code >= 500 and not error
                           ))
        return datos

    async def estado(self):
        estado = await self._solicitar("GET", "estado", plazo=10)
        if (not isinstance(estado, dict) or estado.get("backend") != "disponible"
                or not isinstance(estado.get("ollama"), dict) or not isinstance(estado.get("rag"), dict)):
            raise ErrorAPI("contrato_invalido", "La respuesta de /estado no corresponde a Didacta.")
        return estado

    async def documentos(self):
        return await self._solicitar("GET", "documentos", plazo=10)

    async def ejecutar(self, unidad):
        datos = await self._solicitar("POST", "experimentos/ejecutar", json=unidad.peticion)
        if (not isinstance(datos, dict) or datos.get("id_solicitud") != unidad.clave[0]
                or datos.get("condicion") != unidad.condicion
                or datos.get("estado") not in ("completado", "error", "detenido")
                or not isinstance(datos.get("texto"), str)):
            raise ErrorAPI("contrato_invalido", "El backend devolvió un resultado incompatible.",
                           detalle=datos, incierto=True)
        return datos
