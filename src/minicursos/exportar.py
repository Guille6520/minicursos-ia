"""Exportación de lo aprobado: web estática, preguntas para Moodle y paquete SCORM 1.2.

Solo sale lo que alguien ha aprobado en la revisión. Si una pieza está pendiente, la
exportación la deja fuera y lo dice; no se cuela nada sin revisar.

Las mismas páginas HTML sirven para las dos cosas: abiertas en el navegador son una
web normal, y dentro de un LMS buscan la API de SCORM 1.2 y apuntan la nota del test.
"""

from __future__ import annotations

import json
import shutil
import zipfile
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from minicursos.esquemas import Curso, Leccion, TestLeccion
from minicursos.generacion.curso import nombre_carpeta
from minicursos.revision import Revision

CARPETA = "exportado"
# Nota para aprobar el test en el LMS: 4 de 5 preguntas
NOTA_MINIMA = 80


class NadaQueExportar(ValueError):
    pass


@dataclass
class Exportacion:
    carpeta: Path
    lecciones: list[int] = field(default_factory=list)
    omitidas: list[str] = field(default_factory=list)
    preguntas_moodle: int = 0
    scorm: Path | None = None
    moodle: Path | None = None


def _aprobada(revision: Revision, pieza: str) -> bool:
    e = revision.piezas.get(pieza)
    return bool(e and e.estado == "aprobada" and not e.desactualizada)


# --- Plantillas ------------------------------------------------------------------------

ESTILOS = """\
:root { --tinta: #1c2026; --suave: #5b6270; --acento: #c98f00; --fondo: #f5f2ec; }
* { box-sizing: border-box; }
body { margin: 0; font-family: "Segoe UI", system-ui, sans-serif; color: var(--tinta);
       background: var(--fondo); line-height: 1.6; }
main { max-width: 820px; margin: 0 auto; padding: 32px 20px 64px; background: #fff;
       min-height: 100vh; }
h1 { line-height: 1.2; margin-top: 0; }
h2 { margin-top: 40px; border-bottom: 3px solid var(--acento); padding-bottom: 4px; }
.etiqueta { color: var(--acento); font-weight: 700; letter-spacing: .08em;
            text-transform: uppercase; font-size: .85em; }
.portada { width: 100%; max-height: 360px; object-fit: cover; border-radius: 8px; }
video, audio { width: 100%; border-radius: 8px; margin: 12px 0; }
.navegacion { display: flex; justify-content: space-between; margin-bottom: 24px; }
.navegacion a, a.boton { color: var(--tinta); }
.lecciones li { margin-bottom: 12px; }
.puntos { color: var(--suave); font-size: .95em; }
.pregunta { border: 1px solid #ddd; border-radius: 8px; padding: 12px 16px; margin: 16px 0; }
.pregunta label { display: block; padding: 4px 0; cursor: pointer; }
.pregunta .explicacion { display: none; color: var(--suave); margin-top: 8px; }
.pregunta.corregida .explicacion { display: block; }
.pregunta.acierto { border-color: #2e7d32; }
.pregunta.fallo { border-color: #c62828; }
button { background: var(--acento); color: #fff; border: 0; border-radius: 6px;
         padding: 10px 18px; font-size: 1em; cursor: pointer; }
.resultado { font-weight: 700; margin-top: 12px; }
html.en-lms .navegacion { display: none; }
footer { margin-top: 48px; color: var(--suave); font-size: .85em; }
"""

# Corrige el test en el navegador y, si hay LMS, le pasa la nota por SCORM 1.2
SCRIPT = """\
(function () {
  function buscarApi(w) {
    var saltos = 0;
    while (w && !w.API && w.parent && w.parent !== w && saltos < 10) {
      w = w.parent;
      saltos++;
    }
    return w && w.API ? w.API : null;
  }
  var api = buscarApi(window) || (window.opener ? buscarApi(window.opener) : null);
  var test = document.querySelector(".test");

  if (api) {
    api.LMSInitialize("");
    document.documentElement.classList.add("en-lms");
    if (!test) {
      api.LMSSetValue("cmi.core.lesson_status", "completed");
    } else if (api.LMSGetValue("cmi.core.lesson_status") === "not attempted") {
      api.LMSSetValue("cmi.core.lesson_status", "incomplete");
    }
    api.LMSCommit("");
    var cerrado = false;
    window.addEventListener("pagehide", function () {
      if (!cerrado) { cerrado = true; api.LMSFinish(""); }
    });
  }

  if (!test) return;
  var soluciones = JSON.parse(document.getElementById("soluciones").textContent);
  test.querySelector("button").addEventListener("click", function () {
    var aciertos = 0;
    test.querySelectorAll(".pregunta").forEach(function (p, i) {
      var marcada = p.querySelector("input:checked");
      var bien = marcada && Number(marcada.value) === soluciones[i];
      if (bien) aciertos++;
      p.classList.add("corregida");
      p.classList.toggle("acierto", !!bien);
      p.classList.toggle("fallo", !bien);
    });
    var nota = Math.round(100 * aciertos / soluciones.length);
    var minima = Number(test.dataset.notaMinima);
    test.querySelector(".resultado").textContent =
      aciertos + " de " + soluciones.length + " correctas" +
      (nota >= minima ? ". Test superado." : ". Repasa la lección y vuelve a intentarlo.");
    if (api) {
      api.LMSSetValue("cmi.core.score.min", "0");
      api.LMSSetValue("cmi.core.score.max", "100");
      api.LMSSetValue("cmi.core.score.raw", String(nota));
      api.LMSSetValue("cmi.core.lesson_status", nota >= minima ? "passed" : "failed");
      api.LMSCommit("");
    }
  });
})();
"""


def _pagina(titulo: str, cuerpo: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(titulo)}</title>
<link rel="stylesheet" href="estilos.css">
</head>
<body>
<main>
{cuerpo}
<footer>Curso generado con IA y revisado por una persona antes de publicarse.</footer>
</main>
<script src="curso.js"></script>
</body>
</html>
"""


def _lista(elementos: list[str]) -> str:
    return "<ul>" + "".join(f"<li>{escape(x)}</li>" for x in elementos) + "</ul>"


def _html_test(test: TestLeccion) -> str:
    preguntas = []
    for i, p in enumerate(test.preguntas):
        opciones = "".join(
            f'<label><input type="radio" name="p{i}" value="{j}"> {escape(o)}</label>'
            for j, o in enumerate(p.opciones)
        )
        preguntas.append(
            f'<div class="pregunta"><p><strong>{i + 1}. {escape(p.enunciado)}</strong></p>'
            f'{opciones}<p class="explicacion">{escape(p.explicacion)}</p></div>'
        )
    soluciones = json.dumps([p.correcta for p in test.preguntas])
    return (
        f'<section class="test" data-nota-minima="{NOTA_MINIMA}"><h2>Test</h2>'
        + "".join(preguntas)
        + '<button type="button">Corregir</button><p class="resultado"></p>'
        + f'<script type="application/json" id="soluciones">{soluciones}</script></section>'
    )


def _html_leccion(
    curso: Curso, x: Leccion, revision: Revision, recursos: dict[str, str],
    anterior: int | None, siguiente: int | None,
) -> str:
    n = x.numero
    enlaces = ['<a href="index.html">Índice del curso</a>']
    if anterior:
        enlaces.insert(0, f'<a href="leccion_{anterior}.html">Lección anterior</a>')
    if siguiente:
        enlaces.append(f'<a href="leccion_{siguiente}.html">Lección siguiente</a>')
    partes = [f'<nav class="navegacion">{"".join(enlaces)}</nav>',
              f'<p class="etiqueta">Lección {n}</p><h1>{escape(x.titulo)}</h1>']

    imagen = recursos.get(f"leccion_{n}.imagen")
    if f"leccion_{n}.video" in recursos:
        # Sin póster: el primer fotograma ya es la portada de la lección en 16:9, y la
        # imagen cuadrada dejaba el reproductor demasiado alto antes de darle al play
        partes.append(
            f'<video controls preload="metadata" '
            f'src="{recursos[f"leccion_{n}.video"]}#t=0.1"></video>'
        )
    else:
        if imagen:
            partes.append(f'<img class="portada" src="{imagen}" alt="">')
        if f"leccion_{n}.voz" in recursos:
            partes.append(
                f'<p>Escucha la lección:</p><audio controls src="{recursos[f"leccion_{n}.voz"]}">'
                "</audio>"
            )

    plan = next(p for p in curso.temario.lecciones if p.numero == n)
    partes.append("<h2>Qué vas a aprender</h2>" + _lista(plan.objetivos))
    for s in x.secciones:
        partes.append(
            f"<h2>{escape(s.titulo)}</h2><p>{escape(s.texto)}</p>"
            f'<div class="puntos"><strong>Para recordar:</strong>{_lista(s.puntos_clave)}</div>'
        )
    test = next((t for t in curso.tests if t.numero == n), None)
    if test and _aprobada(revision, f"leccion_{n}.test"):
        partes.append(_html_test(test))
    return _pagina(f"Lección {n}. {x.titulo}", "\n".join(partes))


def _html_indice(curso: Curso, lecciones: list[Leccion], portada: str | None) -> str:
    t = curso.temario
    partes = []
    if portada:
        partes.append(f'<img class="portada" src="{portada}" alt="">')
    partes += [
        f'<p class="etiqueta">Minicurso para {escape(curso.publico)}</p>',
        f"<h1>{escape(t.titulo)}</h1>",
        f"<p>{escape(t.descripcion)}</p>",
        "<h2>Objetivos</h2>" + _lista(t.objetivos),
        "<h2>Lecciones</h2><ol class=\"lecciones\">"
        + "".join(
            f'<li><a href="leccion_{x.numero}.html">{escape(x.titulo)}</a></li>'
            for x in lecciones
        )
        + "</ol>",
    ]
    return _pagina(t.titulo, "\n".join(partes))


# --- Moodle y SCORM -------------------------------------------------------------------

def _texto(padre: ET.Element, etiqueta: str, valor: str, formato: str | None = None) -> None:
    nodo = ET.SubElement(padre, etiqueta)
    if formato:
        nodo.set("format", formato)
    ET.SubElement(nodo, "text").text = valor


def moodle_xml(curso: Curso, tests: list[TestLeccion]) -> bytes:
    """Preguntas en formato XML de Moodle, una categoría por lección."""
    quiz = ET.Element("quiz")
    for test in tests:
        leccion = next(x for x in curso.lecciones if x.numero == test.numero)
        categoria = ET.SubElement(quiz, "question", type="category")
        ET.SubElement(ET.SubElement(categoria, "category"), "text").text = (
            f"$course$/top/{curso.temario.titulo}/Lección {test.numero}. {leccion.titulo}"
        )
        for i, p in enumerate(test.preguntas, start=1):
            q = ET.SubElement(quiz, "question", type="multichoice")
            _texto(q, "name", f"L{test.numero} P{i}. {p.enunciado[:60]}")
            _texto(q, "questiontext", p.enunciado, "html")
            _texto(q, "generalfeedback", p.explicacion, "html")
            for etiqueta, valor in (
                ("defaultgrade", "1"), ("penalty", "0.3333333"), ("hidden", "0"),
                ("single", "true"), ("shuffleanswers", "true"), ("answernumbering", "abc"),
            ):
                ET.SubElement(q, etiqueta).text = valor
            for j, opcion in enumerate(p.opciones):
                respuesta = ET.SubElement(
                    q, "answer", fraction="100" if j == p.correcta else "0", format="html"
                )
                ET.SubElement(respuesta, "text").text = opcion
                _texto(respuesta, "feedback", "", "html")
    ET.indent(quiz)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(quiz, encoding="utf-8")


def manifiesto_scorm(curso: Curso, lecciones: list[Leccion], archivos: list[str]) -> bytes:
    """imsmanifest.xml de SCORM 1.2: un SCO por lección y los recursos comunes aparte."""
    ns = {
        "": "http://www.imsproject.org/xsd/imscp_rootv1p1p2",
        "adlcp": "http://www.adlnet.org/xsd/adlcp_rootv1p2",
        "xsi": "http://www.w3.org/2001/XMLSchema-instance",
    }
    for prefijo, uri in ns.items():
        ET.register_namespace(prefijo, uri)
    adlcp = "{" + ns["adlcp"] + "}"
    m = ET.Element(
        "{" + ns[""] + "}manifest",
        {"identifier": f"minicurso-{nombre_carpeta(curso.tema)}", "version": "1.0",
         "{" + ns["xsi"] + "}schemaLocation": (
             "http://www.imsproject.org/xsd/imscp_rootv1p1p2 imscp_rootv1p1p2.xsd "
             "http://www.adlnet.org/xsd/adlcp_rootv1p2 adlcp_rootv1p2.xsd")},
    )
    q = "{" + ns[""] + "}"
    metadatos = ET.SubElement(m, q + "metadata")
    ET.SubElement(metadatos, q + "schema").text = "ADL SCORM"
    ET.SubElement(metadatos, q + "schemaversion").text = "1.2"

    organizaciones = ET.SubElement(m, q + "organizations", default="org")
    org = ET.SubElement(organizaciones, q + "organization", identifier="org")
    ET.SubElement(org, q + "title").text = curso.temario.titulo
    recursos = ET.SubElement(m, q + "resources")
    for x in lecciones:
        item = ET.SubElement(
            org, q + "item", identifier=f"item_{x.numero}", identifierref=f"res_{x.numero}"
        )
        ET.SubElement(item, q + "title").text = f"Lección {x.numero}. {x.titulo}"
        ET.SubElement(item, adlcp + "masteryscore").text = str(NOTA_MINIMA)
        r = ET.SubElement(
            recursos, q + "resource",
            {"identifier": f"res_{x.numero}", "type": "webcontent",
             adlcp + "scormtype": "sco", "href": f"leccion_{x.numero}.html"},
        )
        ET.SubElement(r, q + "file", href=f"leccion_{x.numero}.html")
        ET.SubElement(r, q + "dependency", identifierref="comunes")
    comunes = ET.SubElement(
        recursos, q + "resource",
        {"identifier": "comunes", "type": "webcontent", adlcp + "scormtype": "asset"},
    )
    for archivo in archivos:
        if not archivo.startswith("leccion_"):
            ET.SubElement(comunes, q + "file", href=archivo)
    ET.indent(m)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(m, encoding="utf-8")


# --- Exportación ----------------------------------------------------------------------

def exportar(curso: Curso, carpeta: Path, revision: Revision) -> Exportacion:
    if not curso.temario or not _aprobada(revision, "temario"):
        raise NadaQueExportar("Aprueba al menos el temario antes de exportar")

    destino = carpeta / CARPETA
    if destino.exists():
        shutil.rmtree(destino)
    (destino / "recursos").mkdir(parents=True)
    resultado = Exportacion(carpeta=destino)

    def copiar(pieza: str, origen: str | None) -> None:
        if origen and _aprobada(revision, pieza):
            nombre = f"recursos/{pieza.replace('.', '_')}{Path(origen).suffix}"
            shutil.copy2(carpeta / origen, destino / nombre)
            recursos[pieza] = nombre
        elif origen:
            resultado.omitidas.append(pieza)

    recursos: dict[str, str] = {}
    portada = curso.imagen("portada")
    copiar("portada.imagen", portada.archivo if portada else None)

    lecciones = []
    for x in curso.lecciones:
        n = x.numero
        if not _aprobada(revision, f"leccion_{n}.texto"):
            resultado.omitidas.append(f"leccion_{n} (el texto no está aprobado)")
            continue
        lecciones.append(x)
        imagen = curso.imagen(f"leccion_{n}")
        audio = next((a for a in curso.audios if a.numero == n), None)
        video = f"leccion_{n}/video_leccion_{n}.mp4"
        copiar(f"leccion_{n}.imagen", imagen.archivo if imagen else None)
        copiar(f"leccion_{n}.voz", audio.archivo if audio else None)
        copiar(f"leccion_{n}.video", video if video in curso.videos else None)
        if any(t.numero == n for t in curso.tests) and not _aprobada(
            revision, f"leccion_{n}.test"
        ):
            resultado.omitidas.append(f"leccion_{n}.test")
    if not lecciones:
        raise NadaQueExportar("No hay ninguna lección con el texto aprobado")

    (destino / "estilos.css").write_text(ESTILOS, encoding="utf-8")
    (destino / "curso.js").write_text(SCRIPT, encoding="utf-8")
    (destino / "index.html").write_text(
        _html_indice(curso, lecciones, recursos.get("portada.imagen")), encoding="utf-8"
    )
    numeros = [x.numero for x in lecciones]
    for i, x in enumerate(lecciones):
        anterior = numeros[i - 1] if i > 0 else None
        siguiente = numeros[i + 1] if i + 1 < len(numeros) else None
        (destino / f"leccion_{x.numero}.html").write_text(
            _html_leccion(curso, x, revision, recursos, anterior, siguiente), encoding="utf-8"
        )
    resultado.lecciones = numeros

    tests = [
        t for t in curso.tests
        if t.numero in numeros and _aprobada(revision, f"leccion_{t.numero}.test")
    ]
    if tests:
        resultado.moodle = carpeta / "preguntas_moodle.xml"
        resultado.moodle.write_bytes(moodle_xml(curso, tests))
        resultado.preguntas_moodle = sum(len(t.preguntas) for t in tests)

    archivos = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file())
    resultado.scorm = carpeta / "curso_scorm12.zip"
    with zipfile.ZipFile(resultado.scorm, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("imsmanifest.xml", manifiesto_scorm(curso, lecciones, archivos))
        for archivo in archivos:
            z.write(destino / archivo, archivo)
    return resultado
