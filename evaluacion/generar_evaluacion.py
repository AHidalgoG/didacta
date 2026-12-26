"""Genera el material de evaluación ciega a partir del CSV exportado por el experimentador.

Uso: python generar_evaluacion.py <resultados.csv> <carpeta_salida>
Produce correspondencia_privada.csv, cuadernillo.html y crear_formulario.gs.
"""
import csv, json, random, re, sys, html
from pathlib import Path
import markdown
csv.field_size_limit(10**9)
SEMILLA = 20261221
origen, salida = sys.argv[1], sys.argv[2]
filas = [r for r in csv.DictReader(open(origen, encoding='utf-8-sig')) if r['repeticion'] == '1']
assert len(filas) == 60, len(filas)
rng = random.Random(SEMILLA)
while True:  # orden aleatorio sin dos respuestas seguidas de la misma solicitud
    rng.shuffle(filas)
    if all(a['id_solicitud'] != b['id_solicitud'] for a, b in zip(filas, filas[1:])):
        break
for i, r in enumerate(filas, 1):
    r['codigo'] = f"{i:02d}"

with open(f"{salida}/correspondencia_privada.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.writer(f)
    w.writerow(["codigo", "id_solicitud", "condicion", "curso", "asignatura", "motivo_finalizacion", "id_experimento", "computador", "semilla_orden"])
    for r in filas:
        w.writerow([r['codigo'], r['id_solicitud'], r['condicion'], r['curso'], r['asignatura'], r['motivo_finalizacion'], r['id_experimento'], r['computador'], SEMILLA])

CRITERIOS = [
    ("Exactitud y adecuación curricular", "4 Alineada y correcta · 3 Imprecisiones menores · 2 Errores relevantes con una base correcta · 1 Errores graves o desajuste curricular · 0 Incorrecta, ajena al tema o vacía"),
    ("Cumplimiento de lo solicitado", "4 Incluye todos los requisitos · 3 Omite un aspecto menor · 2 Cumple una parte sustancial · 1 Incluye muy pocos requisitos · 0 No responde"),
    ("Claridad y organización", "4 Clara y coherente · 3 Defectos menores · 2 Organización o lenguaje deficientes · 1 Difícil de comprender · 0 Incomprensible o vacía"),
    ("Utilidad pedagógica", "4 Utilizable con revisión habitual · 3 Requiere ajustes menores · 2 Requiere cambios importantes · 1 Requiere rehacerse casi por completo · 0 Inaplicable"),
]

# ---------- cuadernillo HTML -> PDF ----------
css = """body{font-family:'DejaVu Sans',sans-serif;font-size:10.5pt;line-height:1.45;color:#111}
h1{font-size:20pt;margin-top:120px} .resp{page-break-before:always}
.cab{border-bottom:2px solid #333;margin-bottom:10px} .cab h2{font-size:16pt;margin:0 0 4px}
.sol{background:#f1f1f1;border-left:4px solid #555;padding:8px 12px;margin:10px 0 14px}
.txt h1,.txt h2,.txt h3,.txt h4{font-size:11.5pt;margin:10px 0 4px} table{border-collapse:collapse;margin:6px 0}
td,th{border:1px solid #999;padding:3px 6px;font-size:9.5pt} li{margin:2px 0} .rub li{margin:6px 0}"""
partes = [f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>",
          "<h1>Cuadernillo de evaluación<br>Respuestas generadas por Didacta</h1>",
          "<p>Este cuadernillo contiene 60 respuestas numeradas del 01 al 60. Cada respuesta se evalúa en la sección del formulario con el mismo número.</p>",
          "<p>Evalúe cada respuesta de forma independiente. Considere solo el texto que aparece, aunque esté incompleto. Puede consultar los programas de estudio del MINEDUC y aceptar alternativas pedagógicas válidas.</p>",
          "<h3>Rúbrica (0 a 4 por criterio)</h3><ul class='rub'>"]
partes += [f"<li><b>{n}</b>: {d}.</li>" for n, d in CRITERIOS]
partes.append("</ul>")
for r in filas:
    cuerpo = markdown.markdown(r['texto'] or "(respuesta vacía)", extensions=["tables", "sane_lists"])
    partes.append(f"<div class='resp'><div class='cab'><h2>Respuesta {r['codigo']}</h2></div>"
                  f"<div class='sol'><b>Curso:</b> {html.escape(r['curso'])} &nbsp;·&nbsp; <b>Asignatura:</b> {html.escape(r['asignatura'])}<br>"
                  f"<b>Solicitud del docente:</b> {html.escape(r['mensaje'])}</div><div class='txt'>{cuerpo}</div></div>")
partes.append("</body></html>")
open(f"{salida}/cuadernillo.html", "w", encoding="utf-8").write("".join(partes))

# ---------- Apps Script ----------
def plano(t):
    """Convierte el Markdown a texto plano legible en Google Forms."""
    t = t or "(respuesta vacía)"
    lineas = []
    for linea in t.splitlines():
        l = linea.rstrip()
        m = re.match(r"^\s*#{1,6}\s*(.+)$", l)
        if m:  # títulos en mayúsculas con espacio antes
            titulo = re.sub(r"[*_]", "", m.group(1)).strip()
            lineas += ["", titulo.upper()]
            continue
        if re.match(r"^\s*\|?\s*:?-{3,}", l):  # separador de tabla
            continue
        if l.strip().startswith("|"):  # fila de tabla
            celdas = [c.strip() for c in l.strip().strip("|").split("|")]
            l = "   ".join(celdas)
        l = re.sub(r"^(\s*)[-*+]\s+", lambda m: m.group(1) + "• ", l)
        l = re.sub(r"\*\*(.+?)\*\*", r"\1", l)
        l = re.sub(r"__(.+?)__", r"\1", l)
        l = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", l)
        lineas.append(l)
    t = "\n".join(lineas)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()
datos = [{"codigo": r['codigo'], "curso": r['curso'], "asignatura": r['asignatura'],
          "solicitud": r['mensaje'], "respuesta": plano(r['texto'])} for r in filas]
gs = open(Path(__file__).with_name("plantilla_formulario.gs"), encoding="utf-8").read()
gs = gs.replace("__DATOS__", json.dumps(datos, ensure_ascii=False, indent=1))
open(f"{salida}/crear_formulario.gs", "w", encoding="utf-8").write(gs)
print("ok", [r['codigo']+r['condicion'] for r in filas[:6]], "largo max respuesta:", max(len(d['respuesta']) for d in datos))
