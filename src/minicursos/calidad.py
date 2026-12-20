"""Avisos de calidad que el código puede detectar solo y que la revisión humana debe ver.

No bloquean la generación: son pistas para quien revisa. El caso que me encontré al
probar con modelos reales es que la opción correcta suele ser la más larga, y eso
regala la respuesta. Ni Haiku 5.5 ni Sonnet 5.5 lo evitan aunque el prompt lo pida.

Los avisos de la prueba con otro modelo (generacion/prueba_test.py) van aquí también,
para que la línea de comandos y la app enseñen exactamente lo mismo.
"""

from __future__ import annotations

from minicursos.esquemas import Pregunta, PruebaTest, TestLeccion

# La correcta se marca si mide un 25 % más que la media de las otras tres
UMBRAL_LONGITUD = 1.25


def correcta_destaca_por_longitud(p: Pregunta) -> bool:
    largos = [len(o) for o in p.opciones]
    correcta = largos[p.correcta]
    otras = [x for i, x in enumerate(largos) if i != p.correcta]
    return correcta == max(largos) and correcta > UMBRAL_LONGITUD * (sum(otras) / len(otras))


AVISO_LONGITUD = "la opción correcta es bastante más larga que las demás y puede dar la respuesta"
AVISO_SIN_LECCION = "otro modelo la acertó sin leer la lección: puede ser demasiado obvia"
AVISO_CON_LECCION = (
    "otro modelo la falló con la lección delante: revisa si es ambigua o si la clave está bien"
)


def aciertos(test: TestLeccion, respuestas: list[int]) -> int:
    return sum(r == p.correcta for r, p in zip(respuestas, test.preguntas, strict=True))


def todo_se_acierta_sin_leccion(test: TestLeccion, prueba: PruebaTest | None) -> bool:
    return prueba is not None and aciertos(test, prueba.sin_leccion) == len(test.preguntas)


AVISO_TEST_SIN_LECCION = (
    "otro modelo acertó todas las preguntas sin leer la lección: el test mide sobre todo "
    "sentido común"
)


def avisos_pregunta(test: TestLeccion, i: int, prueba: PruebaTest | None = None) -> list[str]:
    """Avisos de la pregunta i (desde 0). La prueba solo cuenta si es de este mismo test.

    Si se aciertan todas sin la lección, ese aviso va una sola vez para el test entero
    (avisos_test o la app): cinco avisos iguales solo taparían los demás.
    """
    p = test.preguntas[i]
    avisos = []
    if correcta_destaca_por_longitud(p):
        avisos.append(AVISO_LONGITUD)
    if prueba is not None:
        if prueba.sin_leccion[i] == p.correcta and not todo_se_acierta_sin_leccion(test, prueba):
            avisos.append(AVISO_SIN_LECCION)
        if prueba.con_leccion[i] != p.correcta:
            avisos.append(AVISO_CON_LECCION)
    return avisos


def avisos_test(test: TestLeccion, prueba: PruebaTest | None = None) -> list[str]:
    avisos = []
    if todo_se_acierta_sin_leccion(test, prueba):
        avisos.append("Test: " + AVISO_TEST_SIN_LECCION)
    return avisos + [
        f"Pregunta {i + 1}: {aviso}"
        for i in range(len(test.preguntas))
        for aviso in avisos_pregunta(test, i, prueba)
    ]
