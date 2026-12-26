import csv
from random import SystemRandom
from uuid import uuid4

from .resultados import escribir_json


CRITERIOS = {
    "exactitud_y_adecuacion": (
        "4 Alineada y correcta · 3 Imprecisiones menores · 2 Errores relevantes con una base correcta · "
        "1 Errores graves o desajuste curricular · 0 Incorrecta, ajena al tema o vacía."
    ),
    "cumplimiento": (
        "4 Incluye todos los requisitos · 3 Omite un aspecto menor · 2 Cumple una parte sustancial · "
        "1 Incluye muy pocos requisitos · 0 No responde."
    ),
    "claridad_y_organizacion": (
        "4 Clara y coherente · 3 Defectos menores · 2 Organización o lenguaje deficientes · "
        "1 Difícil de comprender · 0 Incomprensible o vacía."
    ),
    "utilidad_pedagogica": (
        "4 Utilizable con revisión habitual · 3 Requiere ajustes menores · 2 Requiere cambios importantes · "
        "1 Requiere rehacerse casi por completo · 0 Inaplicable."
    ),
}


def preparar_evaluacion(experimento, carpeta):
    diario = experimento.leer()
    unidades = [unidad for unidad in experimento.plan if unidad.repeticion == 1]
    SystemRandom().shuffle(unidades)
    carpeta.mkdir(parents=True, exist_ok=False)
    filas = []
    correspondencia = {}
    for unidad in unidades:
        codigo = uuid4().hex
        evento = diario.resultados.get(unidad.clave, {})
        respuesta = evento.get("respuesta_api") or {}
        texto = respuesta.get("texto") or ""
        estado = evento.get("estado")
        if estado is None:
            disponibilidad = "sin respuesta registrada"
        elif estado == "completado" and evento.get("motivo_finalizacion") == "length":
            disponibilidad = "truncada"
        elif estado != "completado":
            disponibilidad = "parcial por fallo o interrupción" if texto else "fallo o interrupción sin respuesta"
        else:
            disponibilidad = "disponible" if texto else "respuesta vacía"
        filas.append({"codigo": codigo, "solicitud": unidad.solicitud["mensaje"],
                      "curso": unidad.solicitud.get("curso"), "asignatura": unidad.solicitud.get("asignatura"),
                      "disponibilidad": disponibilidad, "respuesta": texto})
        correspondencia[codigo] = list(unidad.clave)
    escribir_json(carpeta / "correspondencia_privada.json", {
        "id_experimento": experimento.manifiesto["id_experimento"],
        "computador": experimento.manifiesto["computador"], "codigos": correspondencia,
    })
    instrucciones = (
        "# Rúbrica de evaluación\n\n"
        "Consulta respuestas.json y registra tus puntuaciones por código en rubrica.csv.\n"
        "Puntúa cada criterio con un entero de 0 a 4. Evalúa de forma independiente y conserva tus observaciones. "
        "Consulta el programa curricular cuando corresponda y acepta alternativas pedagógicas válidas.\n\n"
        "Evalúa solo el texto recibido cuando haya truncamiento o salida parcial. Una generación completada "
        "con respuesta vacía recibe 0. Si falta la respuesta por un fallo, interrupción o ejecución pendiente, "
        "deja las puntuaciones vacías y registra la disponibilidad en observaciones.\n\n"
        + "\n".join(f"- **{criterio.replace('_', ' ').capitalize()}** · {definicion}"
                    for criterio, definicion in CRITERIOS.items()) + "\n"
    )
    for docente in ("docente_1", "docente_2"):
        destino = carpeta / docente
        destino.mkdir()
        escribir_json(destino / "respuestas.json", filas)
        (destino / "instrucciones.md").write_text(instrucciones, encoding="utf-8")
        with (destino / "rubrica.csv").open("x", encoding="utf-8-sig", newline="") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=["codigo", *CRITERIOS, "observaciones"])
            escritor.writeheader()
            escritor.writerows({"codigo": fila["codigo"]} for fila in filas)
