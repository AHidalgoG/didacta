ESQUEMA = """
CREATE TABLE IF NOT EXISTS conversaciones (
    id_conversacion TEXT PRIMARY KEY, titulo TEXT NOT NULL,
    curso TEXT, asignatura TEXT, fecha_creacion TEXT NOT NULL, fecha_actualizacion TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mensajes (
    id_mensaje TEXT PRIMARY KEY,
    id_conversacion TEXT NOT NULL REFERENCES conversaciones ON DELETE CASCADE,
    id_mensaje_origen TEXT REFERENCES mensajes(id_mensaje) ON DELETE CASCADE,
    origen TEXT NOT NULL CHECK(origen IN ('docente', 'llm')),
    contenido TEXT NOT NULL,
    estado TEXT NOT NULL CHECK(estado IN ('completado', 'detenido', 'error')),
    fecha_creacion TEXT NOT NULL, fuentes_json TEXT,
    CHECK((origen='docente' AND id_mensaje_origen IS NULL) OR (origen='llm' AND id_mensaje_origen IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS mensajes_conversacion ON mensajes(id_conversacion);
CREATE INDEX IF NOT EXISTS mensajes_origen ON mensajes(id_mensaje_origen);
CREATE TABLE IF NOT EXISTS recursos (
    id_recurso TEXT PRIMARY KEY, id_mensaje TEXT REFERENCES mensajes ON DELETE SET NULL,
    titulo TEXT NOT NULL, contenido TEXT NOT NULL,
    fecha_creacion TEXT NOT NULL, fecha_actualizacion TEXT NOT NULL, fuentes_json TEXT
);
CREATE TABLE IF NOT EXISTS documentos (
    id_documento TEXT PRIMARY KEY, nombre_archivo TEXT NOT NULL,
    ruta_archivo TEXT NOT NULL, tamano_archivo INTEGER NOT NULL CHECK(tamano_archivo > 0),
    sha256 TEXT NOT NULL UNIQUE,
    estado TEXT NOT NULL CHECK(estado IN ('pendiente', 'procesando', 'disponible', 'error')),
    mensaje_error TEXT, fecha_carga TEXT NOT NULL, fecha_indexacion TEXT
);
CREATE TABLE IF NOT EXISTS preferencias (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""
