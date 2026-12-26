import asyncio
from time import monotonic

from .cliente_api import ErrorAPI
from .resultados import es_incidencia


def configuracion_efectiva(respuesta):
    return {campo: respuesta.get(campo) for campo in ("modelo", "parametros_inferencia")} | {
        "rag": (respuesta.get("rag") or {}).get("configuracion"),
    }


class Ejecutor:
    def __init__(self):
        self.pausar = asyncio.Event()
        self.en_curso = None
        self.inicio = None
        self.diario = None
        self.ultima_incidencia = ""

    def progreso(self):
        if self.diario is None:
            return 0, 0, 0, None, 0
        hechos = len(self.diario.resultados)
        total = len(self.diario.plan)
        segundos = self.diario.segundos
        en_curso = monotonic() - self.inicio if self.inicio is not None else 0
        eta = max(0, segundos / self.diario.medidas * (total - hechos) - en_curso) if self.diario.medidas else None
        return hechos, total, segundos + en_curso, eta, self.diario.incidencias

    async def ejecutar(self, experimento, cliente, diagnostico):
        if experimento.importado:
            raise ValueError("El intercambio importado se abre para consulta y exportación.")
        if diagnostico["problemas"]:
            raise ValueError("\n".join(diagnostico["problemas"]))
        inicial = experimento.manifiesto["entorno"]
        campos_equipo = ("equipo_detectado", "sistema", "cpu", "nucleos_logicos", "ram_total_bytes")
        if any(inicial["hardware"].get(c) != diagnostico["hardware"].get(c) for c in campos_equipo):
            raise ValueError("La reanudación requiere el entorno de hardware original.")
        if inicial["corpus"] != diagnostico["corpus"]:
            raise ValueError("La biblioteca difiere de la registrada en el manifiesto.")
        with experimento.bloqueo():
            return await self._ejecutar(experimento, cliente, diagnostico)

    async def _ejecutar(self, experimento, cliente, diagnostico):
        diario = self.diario = experimento.leer(reparar=True)
        registrar = experimento.registrar
        perfiles = {}
        for clave, evento in diario.resultados.items():
            if evento.get("respuesta_api") is not None:
                perfiles.setdefault(clave[1], configuracion_efectiva(evento["respuesta_api"]))

        registrar(diario, "sesion", entorno=diagnostico)
        if diario.activa:
            registrar(diario, "resultado", unidad=diario.activa["unidad"],
                      fecha_inicio=diario.activa["fecha"], estado="indeterminado",
                      motivo_finalizacion="interrupcion_local", duracion_cliente_s=None,
                      respuesta_api=None,
                      error_cliente={"codigo": "interrupcion_local",
                                     "mensaje": "El intento quedó sin respuesta confirmada y no se repitió."})
            self.ultima_incidencia = "Se recuperó un intento interrumpido sin respuesta confirmada."

        motivo_pausa = None
        for unidad in experimento.plan[len(diario.resultados):]:
            if self.pausar.is_set():
                motivo_pausa = "pausa_solicitada"
                break
            inicio = registrar(diario, "inicio", unidad=list(unidad.clave))
            self.en_curso = unidad
            self.inicio = monotonic()
            perfil_distinto = False
            try:
                respuesta = await cliente.ejecutar(unidad)
            except ErrorAPI as exc:
                respuesta = None
                error = exc.datos
                estado = "indeterminado" if error["incierto"] else "error"
                motivo = error["codigo"]
                if error["incierto"] or error["estado_http"] in (404, 409, 503):
                    motivo_pausa = motivo
            else:
                error = None
                estado = respuesta["estado"]
                motivo = respuesta.get("motivo_finalizacion")
                efectivo = configuracion_efectiva(respuesta)
                perfil_distinto = perfiles.setdefault(unidad.condicion, efectivo) != efectivo
                if perfil_distinto:
                    motivo_pausa = "configuracion_efectiva_distinta"
            finally:
                duracion = round(monotonic() - self.inicio, 4)
                self.inicio = self.en_curso = None

            evento = registrar(diario, "resultado", unidad=list(unidad.clave), fecha_inicio=inicio["fecha"],
                               duracion_cliente_s=duracion, respuesta_api=respuesta, error_cliente=error,
                               estado=estado, motivo_finalizacion=motivo,
                               advertencias_cliente=["configuracion_efectiva_distinta"] if perfil_distinto else [])
            if es_incidencia(evento):
                api = respuesta or {}
                problema = (error or api.get("error") or {}).get("mensaje")
                if motivo == "length":
                    problema = "Salida truncada por el límite de generación"
                advertencias = evento["advertencias_cliente"] or api.get("advertencias") or []
                detalle = problema or ", ".join(advertencias) or "El backend no devolvió texto"
                self.ultima_incidencia = f"{unidad.clave[0]} · {unidad.condicion} · R{unidad.repeticion} · {detalle}"
            if motivo_pausa:
                break
        if len(diario.resultados) == len(diario.plan):
            motivo = "con_incidencias" if diario.incidencias else "plan_agotado"
            registrar(diario, "fin", motivo=motivo)
            return f"Experimento finalizado. Incidencias: {diario.incidencias}."
        registrar(diario, "pausa", motivo=motivo_pausa)
        return f"Experimento pausado ({motivo_pausa})."
