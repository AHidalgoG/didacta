import uvicorn

from app.configuracion.cargador import cargar


if __name__ == "__main__":
    servidor = cargar().servidor
    uvicorn.run("app.main:app", host=servidor.host, port=servidor.puerto, workers=1)
