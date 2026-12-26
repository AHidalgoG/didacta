# 04 · Indexar documentos

## 1. Descargar el corpus

```powershell
python datos/corpus/descargar_programas.py
```

Descarga los 6 programas de estudio desde curriculumnacional.cl a `datos/corpus/pdf/` y verifica que sean la misma versión usada en la tesis.

## 2. Cargarlos en Didacta

**Desde la interfaz:** en **Biblioteca curricular**, sube los 6 PDF y espera el estado **Disponible**.

**Desde PowerShell** (con el servidor iniciado):

```powershell
$pdf = Get-ChildItem datos\corpus\pdf\*.pdf | ForEach-Object { "-F", "archivos=@$($_.FullName)" }
curl.exe @pdf http://127.0.0.1:8000/api/documentos
```

## 3. Comprobar

```powershell
curl.exe http://127.0.0.1:8000/api/documentos
```

Deben aparecer **6 documentos en estado `disponible`**. Con R01 se generan 3.526 fragmentos en total.

> **Importante:** si faltan documentos, el RAG igual responde, pero solo con lo indexado. En la tesis, una corrida inicial con 2 de 6 PDF tuvo que repetirse. Comprueba siempre los 6 antes de un experimento.

Para eliminar un documento: `curl.exe -X DELETE http://127.0.0.1:8000/api/documentos/<id>`.
