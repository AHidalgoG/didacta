import json

from app.errores import ErrorAplicacion, inexistente
from .conexion import ahora, conectar, identificador
from .modelos import ESQUEMA


def serializar(fila):
    datos = dict(fila)
    if "fuentes_json" in datos:
        datos["fuentes"] = json.loads(datos.pop("fuentes_json") or "[]")
    datos.pop("ruta_archivo", None)
    return datos


def obtener(db, consulta, parametros, entidad):
    fila = db.execute(consulta, parametros).fetchone()
    if fila is None:
        raise inexistente(entidad)
    return fila


class Repositorio:
    def __init__(self, config):
        self.config = config
        self.ruta = config.ruta

    def inicializar(self):
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.config.carpeta_documentos.mkdir(parents=True, exist_ok=True)
        with conectar(self.ruta) as db:
            db.execute("PRAGMA journal_mode=DELETE")
            db.executescript(ESQUEMA)

    def lista_conversaciones(self):
        with conectar(self.ruta) as db:
            return [dict(fila) for fila in db.execute(
                "SELECT * FROM conversaciones ORDER BY fecha_actualizacion DESC, rowid DESC"
            )]

    def crear_conversacion(self, datos):
        ident, fecha = identificador(), ahora()
        with conectar(self.ruta, escritura=True) as db:
            db.execute("INSERT INTO conversaciones VALUES (?,?,?,?,?,?)", (
                ident, datos["titulo"], datos["curso"], datos["asignatura"], fecha, fecha
            ))
            return dict(self.conversacion(db, ident))

    def conversacion(self, db, ident):
        return obtener(db, "SELECT * FROM conversaciones WHERE id_conversacion=?", (ident,), "La conversación")

    def actualizar_conversacion(self, ident, cambios):
        with conectar(self.ruta, escritura=True) as db:
            datos = dict(self.conversacion(db, ident))
            datos.update(cambios)
            db.execute(
                "UPDATE conversaciones SET titulo=?, curso=?, asignatura=?, fecha_actualizacion=? WHERE id_conversacion=?",
                (datos["titulo"], datos["curso"], datos["asignatura"], ahora(), ident)
            )
            return dict(self.conversacion(db, ident))

    def borrar_conversacion(self, ident):
        with conectar(self.ruta, escritura=True) as db:
            self.conversacion(db, ident)
            db.execute("DELETE FROM conversaciones WHERE id_conversacion=?", (ident,))

    def historial(self, ident):
        with conectar(self.ruta) as db:
            self.conversacion(db, ident)
            return self._historial(db, ident)

    def _historial(self, db, ident):
        return [serializar(fila) for fila in db.execute(
            "SELECT * FROM mensajes WHERE id_conversacion=? ORDER BY rowid", (ident,)
        )]

    def preparar_turno(self, ident, datos, id_origen=None):
        with conectar(self.ruta, escritura=True) as db:
            conversacion = self.conversacion(db, ident)
            historial = self._historial(db, ident)
            if id_origen is None:
                id_origen = identificador()
                mensaje = datos["mensaje"]
                self._insertar(db, id_origen, ident, None, "docente", mensaje, "completado")
            else:
                posicion = next((i for i, m in enumerate(historial)
                                 if m["id_mensaje"] == id_origen and m["origen"] == "docente"), None)
                if posicion is None:
                    raise inexistente("El mensaje docente")
                intentos = historial[posicion + 1:]
                if any(m["origen"] == "docente" for m in intentos):
                    raise ErrorAplicacion(409, "reintento_fuera_de_turno", "Solo se puede reintentar el último turno.")
                if intentos and intentos[-1]["estado"] == "completado":
                    raise ErrorAplicacion(409, "turno_completado", "El último intento ya se completó.")
                mensaje = historial[posicion]["contenido"]
                historial = historial[:posicion]
            contexto = {clave: datos.get(clave, conversacion[clave]) for clave in ("curso", "asignatura")}
            return id_origen, mensaje, contexto, historial

    def guardar_respuesta(self, ident, conversacion, origen, contenido, estado, fuentes):
        with conectar(self.ruta, escritura=True) as db:
            self._insertar(db, ident, conversacion, origen, "llm", contenido, estado, fuentes)

    def _insertar(self, db, ident, conversacion, id_origen, origen, contenido, estado, fuentes=None):
        fecha = ahora()
        db.execute(
            """INSERT INTO mensajes
               (id_mensaje,id_conversacion,id_mensaje_origen,origen,contenido,estado,fecha_creacion,fuentes_json)
               VALUES (?,?,?,?,?,?,?,?)""",
            (ident, conversacion, id_origen, origen, contenido, estado, fecha,
             json.dumps(fuentes, ensure_ascii=False) if fuentes is not None else None)
        )
        db.execute("UPDATE conversaciones SET fecha_actualizacion=? WHERE id_conversacion=?", (fecha, conversacion))

    def listar_recursos(self):
        with conectar(self.ruta) as db:
            return [serializar(fila) for fila in db.execute("SELECT * FROM recursos ORDER BY rowid DESC")]

    def recurso(self, db, ident):
        return obtener(db, "SELECT * FROM recursos WHERE id_recurso=?", (ident,), "El recurso")

    def ver_recurso(self, ident):
        with conectar(self.ruta) as db:
            return serializar(self.recurso(db, ident))

    def crear_recurso(self, id_mensaje, titulo):
        with conectar(self.ruta, escritura=True) as db:
            mensaje = obtener(db, "SELECT * FROM mensajes WHERE id_mensaje=? AND origen='llm'",
                              (id_mensaje,), "La respuesta")
            if not mensaje["contenido"].strip():
                raise ErrorAplicacion(422, "respuesta_vacia", "La respuesta no contiene material para guardar.")
            ident, fecha = identificador(), ahora()
            db.execute("INSERT INTO recursos VALUES (?,?,?,?,?,?,?)", (
                ident, id_mensaje, titulo, mensaje["contenido"], fecha, fecha, mensaje["fuentes_json"]
            ))
            return serializar(self.recurso(db, ident))

    def renombrar_recurso(self, ident, titulo):
        with conectar(self.ruta, escritura=True) as db:
            self.recurso(db, ident)
            db.execute("UPDATE recursos SET titulo=?, fecha_actualizacion=? WHERE id_recurso=?",
                       (titulo, ahora(), ident))
            return serializar(self.recurso(db, ident))

    def borrar_recurso(self, ident):
        with conectar(self.ruta, escritura=True) as db:
            self.recurso(db, ident)
            db.execute("DELETE FROM recursos WHERE id_recurso=?", (ident,))

    def preferencias(self, tema=None):
        with conectar(self.ruta, escritura=tema is not None) as db:
            if tema is not None:
                db.execute("INSERT INTO preferencias VALUES ('tema',?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                           (tema,))
            fila = db.execute("SELECT valor FROM preferencias WHERE clave='tema'").fetchone()
            return {"tema": fila[0] if fila else "claro"}
