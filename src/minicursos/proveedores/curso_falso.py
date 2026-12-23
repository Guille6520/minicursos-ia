"""Respuestas falsas pero válidas para generar un curso entero sin red.

Sirven para los tests y para la orden "generar --simulado", que deja ver el flujo
completo y el formato de curso.json sin gastar nada.
"""

from __future__ import annotations

import re

from minicursos.esquemas import (
    Caso,
    Decision,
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


def responder(sistema: str, mensaje: str, esquema: dict | None) -> str:
    """Decide qué devolver según el esquema que se pide."""
    titulo = (esquema or {}).get("title")
    numero = int(m.group(1)) if (m := re.search(r"lecci[oó]n (\d)", mensaje)) else 1
    if titulo == "Temario":
        tema = re.search(r"Tema: (.+)", mensaje)
        return temario_falso(tema.group(1) if tema else "Curso de prueba").model_dump_json()
    if titulo == "Leccion":
        return leccion_falsa(numero).model_dump_json()
    if titulo == "Practica":
        return practica_falsa(numero).model_dump_json()
    if titulo == "TestLeccion":
        return test_falso(numero).model_dump_json()
    if titulo == "RespuestasTest":
        # Con la lección elige siempre la buena. Sin ella elige siempre la primera
        # opción, así que acierta solo las preguntas que tienen la buena en primer lugar
        if "Texto de la lección" in mensaje:
            buenas = re.findall(rf"  (\d)\. {OPCION_BUENA}$", mensaje, flags=re.MULTILINE)
            return RespuestasTest(respuestas=[int(x) for x in buenas]).model_dump_json()
        return RespuestasTest(respuestas=[0] * 5).model_dump_json()
    return "Texto de prueba."
