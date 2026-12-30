"""Respuestas falsas pero válidas para generar un curso entero sin red.

Sirven para los tests y para la orden "generar --simulado", que deja ver el flujo
completo y el formato de curso.json sin gastar nada.
"""

from __future__ import annotations

import re

from minicursos.citas import igualar
from minicursos.esquemas import (
    Caso,
    Decision,
    Desacuerdos,
    Leccion,
    LeccionPlan,
    Practica,
    Pregunta,
    RespuestasTest,
    Seccion,
    Temario,
    Termino,
    TestLeccion,
)
from minicursos.normas import (
    Contradicciones,
    ContradiccionPropuesta,
    NormaPropuesta,
    TandaNormas,
)

# 4 secciones de 100 palabras = 400 palabras por lección
_FRASE = "Antes de mover una carga compruebo el peso, el camino y el punto de apoyo. "
_TEXTO_SECCION = " ".join([_FRASE.strip()] * 7) + " " + "Lo repaso cada mañana sin excepción."


def temario_falso(tema: str) -> Temario:
    return Temario(
        titulo=tema,
        descripcion=f"Curso de prueba sobre {tema}.",
        objetivos=["Identificar riesgos", "Aplicar medidas", "Comprobar el entorno"],
        lecciones=[
            LeccionPlan(
                numero=n, titulo=f"Lección de prueba {n}",
                objetivos=["Identificar un riesgo", "Aplicar una medida"],
            )
            for n in (1, 2, 3)
        ],
        descripcion_portada="A tidy warehouse aisle with safety markings",
    )


def leccion_falsa(numero: int) -> Leccion:
    return Leccion(
        numero=numero,
        titulo=f"Lección de prueba {numero}",
        secciones=[
            Seccion(
                titulo=f"Sección {i}", texto=_TEXTO_SECCION,
                puntos_clave=["Comprueba el peso", "Despeja el camino"],
                descripcion_imagen=f"Warehouse shelf number {i}, tidy and well lit",
            )
            for i in range(1, 5)
        ],
        descripcion_imagen="A warehouse worker lifting a box with straight back",
    )


def practica_falsa(numero: int) -> Practica:
    return Practica(
        numero=numero,
        caso=Caso(
            situacion="Quedan diez minutos de turno y te piden mover un palé con el paso cortado.",
            pregunta="¿Qué haces?",
            decisiones=[
                Decision(texto="Lo muevo deprisa", consecuencia="El palé roza la estantería.",
                         adecuada=False),
                Decision(texto="Despejo el paso", consecuencia="Tardas un minuto y llega entero.",
                         adecuada=True),
                Decision(texto="Lo dejo donde está", consecuencia="Alguien tropieza con él.",
                         adecuada=False),
            ],
        ),
        haz=["Comprueba el peso", "Despeja el camino"],
        no_hagas=["No corras", "No cargues sin mirar"],
        lista=["Mira el suelo", "Revisa los guantes", "Localiza la salida"],
        pregunta_en_tu_centro=["¿Dónde está el punto de reunión?", "¿Quién lleva el botiquín?"],
        terminos=[
            Termino(termino="Palé", definicion="Plataforma sobre la que se apila la carga."),
            Termino(termino="Muelle", definicion="Zona donde cargan y descargan los camiones."),
        ],
    )


# La correcta se llama distinto para que el alumno simulado sepa encontrarla aunque
# el orden de las opciones se baraje después. Mide lo mismo que las otras, para que el modo
# simulado no salte con el aviso de longitudes
OPCION_BUENA = "Opción válida"


def _opciones(correcta: int) -> list[str]:
    malas = iter(["Opción mala 1", "Opción mala 2", "Opción mala 3"])
    return [OPCION_BUENA if j == correcta else next(malas) for j in range(4)]


def test_falso(numero: int) -> TestLeccion:
    return TestLeccion(
        numero=numero,
        preguntas=[
            Pregunta(
                enunciado=f"Pregunta de prueba número {i}?",
                opciones=_opciones(i % 4),
                correcta=i % 4,
                explicacion="Porque lo dice la lección de prueba.",
            )
            for i in range(5)
        ],
    )


test_falso.__test__ = False  # que pytest no la confunda con un test


_OBLIGA = re.compile(
    r"\b(debe\w*|hay que|prohibid\w+|obligatori\w+|máxim\w+|mínim\w+|nunca|siempre"
    r"|no se puede\w*|no superar\w*)\b", re.I,
)


def normas_falsas(mensaje: str) -> TandaNormas:
    """Copia las frases que suenan a obligación. No entiende nada, pero las citas son de
    verdad, así que el resto del flujo se prueba con los documentos que se le den."""
    normas = []
    for m in re.finditer(
        r'<fragmento id="([^"]+)"[^>]*apartado="([^"]*)">\n(.*?)\n</fragmento>', mensaje, re.S
    ):
        texto = m.group(3).removeprefix(m.group(2))
        for frase in re.split(r"(?<=[.!?])\s+|\n\n+| \| ", texto):
            frase = frase.strip()
            if _OBLIGA.search(frase) and 8 <= len(frase) <= 300:
                normas.append(NormaPropuesta(
                    que=igualar(frase)[0], cita=frase, fragmento=m.group(1),
                    cifras=re.findall(r"\d+(?:[.,]\d+)* ?(?:metros|km/h|kg|minutos|horas)", frase),
                ))
    return TandaNormas(normas=normas)


def contradicciones_falsas(mensaje: str) -> Contradicciones:
    """Da por contradictorias las que solo cambian en la cifra."""
    grupos: dict[str, list[str]] = {}
    for m in re.finditer(r'<norma id="([^"]+)"[^>]*>.*?Cita: (.*?)</norma>', mensaje):
        grupos.setdefault(re.sub(r"\d+", "#", m.group(2).lower()), []).append(m.group(1))
    return Contradicciones(contradicciones=[
        ContradiccionPropuesta(normas=ids, motivo="Dicen lo mismo con cifras distintas")
        for frase, ids in grupos.items() if len(ids) > 1 and "#" in frase
    ])


def con_normas_falsas(respuesta, mensaje: str):
    """Reparte las normas del mensaje por el temario, las secciones o las preguntas."""
    normas = re.findall(r'<norma id="([^"]+)">(.*?) Cita: ', mensaje)
    if not normas:
        return respuesta
    ids = [x for x, _ in normas]
    if isinstance(respuesta, Temario):
        for i, plan in enumerate(respuesta.lecciones):
            plan.normas = ids[i::len(respuesta.lecciones)]
    elif isinstance(respuesta, Leccion):
        for i, s in enumerate(respuesta.secciones):
            s.normas = ids[i::len(respuesta.secciones)]
            for x, que in normas:
                # Lo justo para no pasarse del máximo de palabras de la lección
                if x in s.normas and len(que.split()) <= 25:
                    s.texto += f" {que}"
    elif isinstance(respuesta, TestLeccion):
        for i, p in enumerate(respuesta.preguntas):
            p.norma = ids[i % len(ids)]
    return respuesta


def responder(sistema: str, mensaje: str, esquema: dict | None) -> str:
    """Decide qué devolver según el esquema que se pide."""
    titulo = (esquema or {}).get("title")
    numero = int(m.group(1)) if (m := re.search(r"lecci[oó]n (\d)", mensaje)) else 1
    if titulo == "Temario":
        tema = re.search(r"Tema: (.+)", mensaje)
        temario = temario_falso(tema.group(1) if tema else "Curso de prueba")
        return con_normas_falsas(temario, mensaje).model_dump_json()
    if titulo == "Leccion":
        return con_normas_falsas(leccion_falsa(numero), mensaje).model_dump_json()
    if titulo == "Practica":
        return practica_falsa(numero).model_dump_json()
    if titulo == "TestLeccion":
        return con_normas_falsas(test_falso(numero), mensaje).model_dump_json()
    if titulo == "RespuestasTest":
        # Con la lección elige siempre la buena. Sin ella elige siempre la primera
        # opción, así que acierta solo las preguntas que tienen la buena en primer lugar
        if "Texto de la lección" in mensaje:
            buenas = re.findall(rf"  (\d)\. {OPCION_BUENA}$", mensaje, flags=re.MULTILINE)
            return RespuestasTest(respuestas=[int(x) for x in buenas]).model_dump_json()
        return RespuestasTest(respuestas=[0] * 5).model_dump_json()
    if titulo == "Desacuerdos":
        return Desacuerdos(desacuerdos=[]).model_dump_json()
    if titulo == "TandaNormas":
        return normas_falsas(mensaje).model_dump_json()
    if titulo == "Contradicciones":
        return contradicciones_falsas(mensaje).model_dump_json()
    return "Texto de prueba."
