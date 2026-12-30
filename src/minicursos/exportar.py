"""Exportación de lo aprobado: web estática, preguntas para Moodle y paquete SCORM 1.2.

Solo sale lo que alguien ha aprobado en la revisión. Si una pieza está pendiente, la
exportación la deja fuera y lo dice; no se cuela nada sin revisar.

Para ver cómo queda un curso antes de aprobarlo está la vista previa: la misma web con todo
dentro, pero con un aviso de borrador en cada página y sin Moodle ni SCORM, para que no se
pueda publicar por descuido.

Las mismas páginas sirven abiertas en el navegador y dentro de un LMS: el estilo y la
interacción están en la carpeta plantilla.
"""

from __future__ import annotations

import json
import re
import shutil
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

from minicursos.archivos import dentro_del_curso
from minicursos.esquemas import AudioLeccion, Curso, Leccion, Practica, TestLeccion
from minicursos.generacion.curso import nombre_carpeta
from minicursos.normas import Norma
from minicursos.revision import Revision, aprobacion_vigente, piezas_del_curso
from minicursos.subtitulos import frases_leccion, inicio_de_cada_seccion, webvtt

CARPETA = "exportado"
CARPETA_VISTA_PREVIA = "vista_previa"
PLANTILLA = Path(__file__).with_name("plantilla")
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


# --- Páginas ---------------------------------------------------------------------------

@dataclass
class _Web:
    """Lo que comparten todas las páginas de una exportación."""

    curso: Curso
    lecciones: list[Leccion]
    recursos: dict[str, str]
    vale: Callable[[str], bool]
    borrador: bool
    hay_guia: bool = False

    def pagina(self, titulo: str, cuerpo: str, leccion: int | None = None) -> str:
        numeros = ",".join(str(x.numero) for x in self.lecciones)
        datos = f'data-curso="{nombre_carpeta(self.curso.tema)}" data-lecciones="{numeros}"'
        if leccion:
            datos += f' data-leccion="{leccion}"'
        aviso = (
            '<div class="borrador"><p>Borrador hecho con IA. Nadie lo ha revisado todavía: '
            "no lo uses para formar a nadie.</p></div>"
            if self.borrador else ""
        )
        pie = (
            "Vista previa sin revisar." if self.borrador
            else "Curso generado con IA y revisado por una persona antes de publicarse."
        )
        return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>{escape(titulo)}</title>
<link rel="stylesheet" href="estilos.css">
</head>
<body {datos}>
{aviso}
<header class="barra"><div><a href="index.html">{escape(self.curso.temario.titulo)}</a>
<span id="avance-texto"></span></div><div class="avance" style="padding:0;min-height:5px;\
max-width:none"><i></i></div></header>
<main>
{cuerpo}
</main>
<footer>{pie}</footer>
<script src="curso.js"></script>
</body>
</html>
"""


def _json_en_pagina(identificador: str, datos: object) -> str:
    # Sin "<" no hay forma de cerrar la etiqueta desde dentro de un texto
    texto = json.dumps(datos, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/json" id="{identificador}">{texto}</script>'


def _lista(elementos: list[str], clase: str = "") -> str:
    atributo = f' class="{clase}"' if clase else ""
    return f"<ul{atributo}>" + "".join(f"<li>{escape(x)}</li>" for x in elementos) + "</ul>"


def _fuentes(normas: list[Norma]) -> str:
    """De qué documento sale lo que se acaba de leer. Vacío en un curso sin documentos."""
    if not normas:
        return ""
    filas = "".join(
        "<li>" + (f"<q>{escape(n.cita)}</q>" if n.cita else f"<span>{escape(n.que)}</span>")
        + f"<cite>{escape(n.origen)}</cite></li>"
        for n in normas
    )
    return f'<details class="fuentes"><summary>De dónde sale</summary><ul>{filas}</ul></details>'


def _html_test(test: TestLeccion, secciones: list[str], curso: Curso) -> str:
    preguntas = []
    for i, p in enumerate(test.preguntas):
        opciones = "".join(
            f'<label class="opcion"><input type="radio" name="p{i}" value="{j}">'
            f"<span>{escape(o)}</span></label>"
            for j, o in enumerate(p.opciones)
        )
        repasa = (
            f'<p class="repasa" hidden><a href="#seccion-{p.seccion}">Repasa: '
            f"{escape(secciones[p.seccion - 1])}</a></p>"
            if p.seccion and p.seccion <= len(secciones) else ""
        )
        preguntas.append(
            f'<fieldset class="pregunta"><legend>{escape(p.enunciado)}</legend>{opciones}'
            f'<div class="explicacion" hidden><p>{escape(p.explicacion)}</p>{repasa}'
            f"{_fuentes(curso.normas_de([p.norma]))}</div>"
            "</fieldset>"
        )
    return (
        f'<section class="test" id="test" data-nota-minima="{NOTA_MINIMA}">'
        '<div><p class="numero" id="contador"></p><h2>Comprueba lo que sabes</h2></div>'
        + "".join(preguntas)
        + '<div class="final" tabindex="-1" hidden><p class="nota"></p>'
        '<p class="veredicto"></p></div>'
        '<p class="aviso-test" role="status"></p>'
        '<div class="acciones"><button type="button" id="comprobar">Comprobar</button>'
        '<button type="button" id="siguiente" hidden>Siguiente pregunta</button>'
        '<button type="button" id="repetir" class="hueco" hidden>Repetir el test</button></div>'
        + _json_en_pagina("soluciones", [p.correcta for p in test.preguntas])
        + "</section>"
    )


def _haz_y_no_hagas(p: Practica) -> str:
    return (
        f'<section class="dos"><div class="haz"><h3>Haz</h3>{_lista(p.haz)}</div>'
        f'<div class="no-hagas"><h3>No hagas</h3>{_lista(p.no_hagas)}</div></section>'
    )


def _html_caso(p: Practica) -> str:
    botones = "".join(
        f'<button type="button" aria-pressed="false" data-adecuada="{int(d.adecuada)}" '
        f'data-consecuencia="{escape(d.consecuencia)}">{escape(d.texto)}</button>'
        for d in p.caso.decisiones
    )
    return (
        '<section class="caso"><h2>Te toca decidir</h2>'
        f'<p class="situacion">{escape(p.caso.situacion)}</p>'
        f'<p class="pregunta-caso">{escape(p.caso.pregunta)}</p>'
        f'<div class="decisiones">{botones}</div>'
        '<p class="consecuencia" role="status">Elige una y mira qué pasa. No puntúa.</p></section>'
    )


def _para_el_puesto(p: Practica) -> str:
    casillas = "".join(
        f'<label><input type="checkbox"><span>{escape(x)}</span></label>' for x in p.lista
    )
    terminos = "".join(
        f"<details><summary>{escape(t.termino)}</summary><p>{escape(t.definicion)}</p></details>"
        for t in p.terminos
    )
    return (
        '<section class="dos"><div class="bloque"><h2>En tu puesto</h2>'
        f'<div class="lista">{casillas}</div></div>'
        '<div class="bloque"><h2>Pregunta en tu centro</h2>'
        "<p>Esto cambia de una empresa a otra. Pregúntaselo a tu encargado.</p>"
        f'{_lista(p.pregunta_en_tu_centro, "preguntas-centro")}</div></section>'
        f'<section class="bloque"><h2>Palabras del oficio</h2><div>{terminos}</div></section>'
    )


def _html_video(web: _Web, x: Leccion, audio: AudioLeccion | None) -> str:
    n = x.numero
    if f"leccion_{n}.video" in web.recursos:
        inicios = inicio_de_cada_seccion(audio) if audio else {}
        capitulos = "".join(
            f'<button type="button" data-segundo="{inicios[i]}">{escape(s.titulo)}</button>'
            for i, s in enumerate(x.secciones, start=1) if i in inicios
        )
        frases = frases_leccion(audio, x, web.curso.temario) if audio else []
        # Sin póster: el primer fotograma ya es la portada de la lección
        return (
            '<section class="video"><video controls playsinline preload="metadata" '
            f'src="{web.recursos[f"leccion_{n}.video"]}#t=0.1"></video>'
            f'<nav class="capitulos" aria-label="Partes del vídeo">{capitulos}</nav>'
            '<p>¿Sin sonido? El vídeo lleva subtítulos y el texto completo está debajo.</p>'
            + _json_en_pagina(
                "subtitulos",
                [[round(f.inicio_s, 2), round(f.fin_s, 2), f.texto] for f in frases],
            )
            + "</section>"
        )
    if f"leccion_{n}.voz" in web.recursos:
        return (
            '<section class="video"><p>Escucha la lección:</p>'
            f'<audio controls src="{web.recursos[f"leccion_{n}.voz"]}"></audio></section>'
        )
    return ""


def _html_leccion(web: _Web, x: Leccion, anterior: int | None, siguiente: int | None) -> str:
    n = x.numero
    plan = next(p for p in web.curso.temario.lecciones if p.numero == n)
    audio = next((a for a in web.curso.audios if a.numero == n), None)
    practica = web.curso.practica(n)
    if practica and not web.vale(f"leccion_{n}.practica"):
        practica = None
    test = next((t for t in web.curso.tests if t.numero == n), None)

    partes = [
        f'<section class="entrada"><div><p class="numero">Lección {n} de '
        f"{len(web.curso.temario.lecciones)}</p><h1>{escape(x.titulo)}</h1></div>"
        f'{_lista(plan.objetivos, "puntos")}</section>',
        _html_video(web, x, audio),
    ]
    if practica:
        partes.append(_haz_y_no_hagas(practica))

    con_video = f"leccion_{n}.video" in web.recursos
    secciones = []
    for i, s in enumerate(x.secciones, start=1):
        imagen = web.recursos.get(f"leccion_{n}_seccion_{i}")
        if not imagen and i == 1 and not con_video:
            imagen = web.recursos.get(f"leccion_{n}")
        foto = f'<img src="{imagen}" alt="" loading="lazy">' if imagen else ""
        secciones.append(
            f'<section class="seccion{" con-imagen" if foto else ""}" id="seccion-{i}">'
            f"<div><h2>{escape(s.titulo)}</h2><p>{escape(s.texto)}</p>"
            f'{_lista(s.puntos_clave, "puntos")}{_fuentes(web.curso.normas_de(s.normas))}</div>'
            f"{foto}</section>"
        )
    partes.append(f'<article class="texto">{"".join(secciones)}</article>')
    if practica:
        partes += [_html_caso(practica), _para_el_puesto(practica)]
    if test and web.vale(f"leccion_{n}.test"):
        partes.append(_html_test(test, [s.titulo for s in x.secciones], web.curso))

    enlaces = [
        f'<a class="boton hueco" href="leccion_{anterior}.html">Lección anterior</a>'
        if anterior else '<a class="boton hueco" href="index.html">Índice del curso</a>'
    ]
    if siguiente:
        enlaces.append(f'<a class="boton" href="leccion_{siguiente}.html">Lección siguiente</a>')
    elif web.hay_guia:
        enlaces.append('<a class="boton" href="guia.html">Guía para llevar</a>')
    partes.append(f'<nav class="pie" aria-label="Lecciones">{"".join(enlaces)}</nav>')
    return web.pagina(f"Lección {n}. {x.titulo}", "\n".join(p for p in partes if p), n)


def _html_indice(web: _Web) -> str:
    t = web.curso.temario
    portada = web.recursos.get("portada")
    foto = f'<img src="{portada}" alt="">' if portada else ""
    primera = web.lecciones[0].numero
    tarjetas = []
    for x in web.lecciones:
        n = x.numero
        audio = next((a for a in web.curso.audios if a.numero == n), None)
        # Leer el texto y hacer el test lleva más o menos lo mismo que ver el vídeo
        minutos = f"Vídeo de {audio.duracion_s / 60:.0f} min y test" if audio else "Texto y test"
        imagen = web.recursos.get(f"leccion_{n}")
        tarjetas.append(
            f'<li><a href="leccion_{n}.html">'
            + (f'<img src="{imagen}" alt="" loading="lazy">' if imagen else "<span></span>")
            + f"<div><h3>{n}. {escape(x.titulo)}</h3><small>{minutos}</small>"
            f'<small class="hecha" data-estado-leccion="{n}" hidden>Hecha</small></div></a></li>'
        )
    guia = (
        '<a class="boton hueco" href="guia.html">Guía para llevar</a>' if web.hay_guia else ""
    )
    cuerpo = (
        f'<section class="portada"><div class="entrada"><div><p class="numero">Minicurso para '
        f"{escape(web.curso.publico)}</p><h1>{escape(t.titulo)}</h1></div>"
        f"<p>{escape(t.descripcion)}</p>"
        f'<div class="acciones"><a class="boton" id="seguir" href="leccion_{primera}.html">'
        f"Empezar el curso</a>{guia}</div></div>{foto}</section>"
        f'<section class="bloque"><h2>Lecciones</h2><ol class="lecciones">{"".join(tarjetas)}'
        "</ol></section>"
        f'<section class="bloque"><h2>Al acabar sabrás</h2>{_lista(t.objetivos, "puntos")}'
        "</section>"
    )
    return web.pagina(t.titulo, cuerpo)


def _html_guia(web: _Web, practicas: list[tuple[Leccion, Practica]]) -> str:
    """Todo lo que sirve en el puesto, en una hoja que se puede imprimir."""
    partes = [
        '<section class="entrada"><h1>Guía para llevar</h1>'
        "<p>Lo que conviene tener a mano los primeros días.</p>"
        '<div class="acciones"><button type="button" data-imprimir>Imprimir</button></div>'
        "</section>"
    ]
    for x, p in practicas:
        partes.append(
            f'<section class="bloque guia"><h2>{x.numero}. {escape(x.titulo)}</h2>'
            f"{_haz_y_no_hagas(p)}<h3>Comprueba</h3>{_lista(p.lista, 'puntos')}"
            f"<h3>Pregunta en tu centro</h3>{_lista(p.pregunta_en_tu_centro, 'puntos')}</section>"
        )
    return web.pagina("Guía para llevar", "\n".join(partes))


# --- Moodle y SCORM -------------------------------------------------------------------

def _limpio(texto: str) -> str:
    """Los caracteres de control no pueden ir en un XML: uno solo impide importarlo."""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", texto)


def _html(texto: str) -> str:
    """Moodle interpreta estos campos como HTML, así que el texto va escapado."""
    return escape(_limpio(texto), quote=False)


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
        # La barra separa categorías; dentro de un título se escribe doble
        titulos = [
            _limpio(x).replace("/", "//")
            for x in (curso.temario.titulo, f"Lección {test.numero}. {leccion.titulo}")
        ]
        ET.SubElement(ET.SubElement(categoria, "category"), "text").text = (
            "$course$/top/" + "/".join(titulos)
        )
        for i, p in enumerate(test.preguntas, start=1):
            q = ET.SubElement(quiz, "question", type="multichoice")
            _texto(q, "name", _limpio(f"L{test.numero} P{i}. {p.enunciado[:60]}"))
            _texto(q, "questiontext", _html(p.enunciado), "html")
            comentario = _html(p.explicacion)
            for n in curso.normas_de([p.norma]):
                cita = f" «{_html(n.cita)}»" if n.cita else ""
                comentario += f"<br>De dónde sale: {_html(n.origen)}.{cita}"
            _texto(q, "generalfeedback", comentario, "html")
            for etiqueta, valor in (
                ("defaultgrade", "1"), ("penalty", "0.3333333"), ("hidden", "0"),
                ("single", "true"), ("shuffleanswers", "true"), ("answernumbering", "abc"),
            ):
                ET.SubElement(q, etiqueta).text = valor
            for j, opcion in enumerate(p.opciones):
                respuesta = ET.SubElement(
                    q, "answer", fraction="100" if j == p.correcta else "0", format="html"
                )
                ET.SubElement(respuesta, "text").text = _html(opcion)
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
    ET.SubElement(org, q + "title").text = _limpio(curso.temario.titulo)
    recursos = ET.SubElement(m, q + "resources")
    for x in lecciones:
        item = ET.SubElement(
            org, q + "item", identifier=f"item_{x.numero}", identifierref=f"res_{x.numero}"
        )
        ET.SubElement(item, q + "title").text = _limpio(
            f"Lección {x.numero}. {x.titulo}"
        )
        ET.SubElement(item, adlcp + "masteryscore").text = str(NOTA_MINIMA)
        r = ET.SubElement(
            recursos, q + "resource",
            {"identifier": f"res_{x.numero}", "type": "webcontent",
             adlcp + "scormtype": "sco", "href": f"leccion_{x.numero}.html"},
        )
        ET.SubElement(r, q + "file", href=f"leccion_{x.numero}.html")
        ET.SubElement(r, q + "dependency", identifierref="comunes")
    if "guia.html" in archivos:
        item = ET.SubElement(org, q + "item", identifier="item_guia", identifierref="res_guia")
        ET.SubElement(item, q + "title").text = "Guía para llevar"
        r = ET.SubElement(
            recursos, q + "resource",
            {"identifier": "res_guia", "type": "webcontent", adlcp + "scormtype": "asset",
             "href": "guia.html"},
        )
        ET.SubElement(r, q + "file", href="guia.html")
        ET.SubElement(r, q + "dependency", identifierref="comunes")
    comunes = ET.SubElement(
        recursos, q + "resource",
        {"identifier": "comunes", "type": "webcontent", adlcp + "scormtype": "asset"},
    )
    for archivo in archivos:
        if not archivo.startswith(("leccion_", "guia.html")):
            ET.SubElement(comunes, q + "file", href=archivo)
    ET.indent(m)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(m, encoding="utf-8")


# --- Exportación ----------------------------------------------------------------------

def exportar(curso: Curso, carpeta: Path, revision: Revision) -> Exportacion:
    def vale(pieza: str) -> bool:
        return aprobacion_vigente(revision, curso, carpeta, pieza)

    if not curso.temario or not vale("temario"):
        raise NadaQueExportar("Aprueba al menos el temario antes de exportar")
    if curso.normas and not vale("normas"):
        raise NadaQueExportar("Aprueba la lista de normas de la empresa antes de exportar")
    # Se comprueba antes de borrar la exportación anterior
    if not any(vale(f"leccion_{x.numero}.texto") for x in curso.lecciones):
        raise NadaQueExportar("No hay ninguna lección con el texto aprobado")

    web, resultado = _escribir_web(curso, carpeta, carpeta / CARPETA, vale, borrador=False)
    tests = [
        t for t in curso.tests
        if t.numero in resultado.lecciones and vale(f"leccion_{t.numero}.test")
    ]
    moodle = carpeta / "preguntas_moodle.xml"
    # Si ya no hay tests aprobados, no puede quedarse el archivo de la exportación anterior
    moodle.unlink(missing_ok=True)
    if tests:
        resultado.moodle = moodle
        resultado.moodle.write_bytes(moodle_xml(curso, tests))
        resultado.preguntas_moodle = sum(len(t.preguntas) for t in tests)

    destino = resultado.carpeta
    archivos = sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file())
    resultado.scorm = carpeta / "curso_scorm12.zip"
    with zipfile.ZipFile(resultado.scorm, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("imsmanifest.xml", manifiesto_scorm(curso, web.lecciones, archivos))
        for archivo in archivos:
            z.write(destino / archivo, archivo)
    return resultado


def vista_previa(curso: Curso, carpeta: Path) -> Path:
    """La web con todo lo que haya, aprobado o no, y con el aviso de borrador."""
    if not curso.temario or not curso.lecciones:
        raise NadaQueExportar("El curso todavía no tiene lecciones")
    _, r = _escribir_web(
        curso, carpeta, carpeta / CARPETA_VISTA_PREVIA, lambda pieza: True, borrador=True
    )
    return r.carpeta / "index.html"


def _escribir_web(
    curso: Curso, carpeta: Path, destino: Path, vale: Callable[[str], bool], borrador: bool
) -> tuple[_Web, Exportacion]:
    if destino.exists():
        shutil.rmtree(destino)
    (destino / "recursos").mkdir(parents=True)
    resultado = Exportacion(carpeta=destino)
    lecciones = [x for x in curso.lecciones if vale(f"leccion_{x.numero}.texto")]
    numeros = [x.numero for x in lecciones]
    resultado.lecciones = numeros
    recursos: dict[str, str] = {}

    def copiar(clave: str, origen: str) -> None:
        nombre = f"recursos/{clave.replace('.', '_')}{Path(origen).suffix}"
        shutil.copy2(dentro_del_curso(carpeta, origen), destino / nombre)
        recursos[clave] = nombre

    for pieza in piezas_del_curso(curso):
        nombre, _, tipo = pieza.partition(".")
        n = int(nombre.removeprefix("leccion_")) if nombre.startswith("leccion_") else 0
        if not vale(pieza):
            motivo = " (el texto no está aprobado)" if tipo == "texto" else ""
            resultado.omitidas.append(pieza + motivo)
        elif n and n not in numeros:
            continue
        elif tipo == "imagen":
            for x in curso.imagenes_leccion(n) if n else [curso.imagen("portada")]:
                copiar(x.pieza, x.archivo)
        elif tipo == "voz":
            audio = next(a for a in curso.audios if a.numero == n)
            copiar(pieza, audio.archivo)
            leccion = next(x for x in lecciones if x.numero == n)
            (destino / f"recursos/leccion_{n}.vtt").write_text(
                webvtt(frases_leccion(audio, leccion, curso.temario)), encoding="utf-8"
            )
        elif tipo == "video":
            copiar(pieza, f"leccion_{n}/video_leccion_{n}.mp4")

    for archivo in PLANTILLA.iterdir():
        shutil.copy2(archivo, destino / archivo.name)
    practicas = [
        (x, p) for x in lecciones
        if (p := curso.practica(x.numero)) and vale(f"leccion_{x.numero}.practica")
    ]
    web = _Web(curso, lecciones, recursos, vale, borrador, hay_guia=bool(practicas))
    (destino / "index.html").write_text(_html_indice(web), encoding="utf-8")
    if practicas:
        (destino / "guia.html").write_text(_html_guia(web, practicas), encoding="utf-8")
    for i, x in enumerate(lecciones):
        anterior = numeros[i - 1] if i > 0 else None
        siguiente = numeros[i + 1] if i + 1 < len(numeros) else None
        (destino / f"leccion_{x.numero}.html").write_text(
            _html_leccion(web, x, anterior, siguiente), encoding="utf-8"
        )
    return web, resultado
