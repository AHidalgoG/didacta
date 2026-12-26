class ErrorAplicacion(Exception):
    def __init__(self, estado: int, codigo: str, mensaje: str):
        super().__init__(mensaje)
        self.estado = estado
        self.codigo = codigo

    def datos(self):
        return {"codigo": self.codigo, "mensaje": str(self)}


def inexistente(entidad):
    return ErrorAplicacion(404, "no_encontrado", f"{entidad} no existe.")


def ocupado():
    return ErrorAplicacion(409, "procesamiento_activo", "El equipo está ocupado. Intenta al terminar el trabajo activo.")
