"""Avisos de calidad que el código puede detectar solo y que la revisión humana debe ver.

No bloquean la generación: son pistas para quien revisa. El caso que me encontré al
probar con modelos reales es que la opción correcta suele ser la más larga, y eso
regala la respuesta. Ni Haiku 5.5 ni Sonnet 5.5 lo evitan aunque el prompt lo pida.
Al corregirlo a mano me pasé al otro lado, y la correcta quedó como la más corta. Mirando
las preguntas de una en una no se nota; se ve en el conjunto, y por eso hay dos avisos.

Los avisos de la prueba con otro modelo (generacion/prueba_test.py) van aquí también,
para que la línea de comandos y la app enseñen exactamente lo mismo.
"""

from __future__ import annotations

from math import comb

from minicursos.citas import cifras_que_faltan
from minicursos.esquemas import Contraste, Curso, Pregunta, PruebaTest, TestLeccion

# La correcta se marca si mide 1,25 veces la media de las otras tres, o si la media de las
# otras mide 1,25 veces lo que ella
UMBRAL_LONGITUD = 1.25

# Cuánto me arriesgo a avisar de un patrón que solo es casualidad, en cada sentido
FALSA_ALARMA = 0.025


def _largo_correcta_y_otras(p: Pregunta) -> tuple[int, list[int]]:
    largos = [len(o) for o in p.opciones]
    return largos[p.correcta], [x for i, x in enumerate(largos) if i != p.correcta]


def correcta_destaca_por_longitud(p: Pregunta) -> bool:
    correcta, otras = _largo_correcta_y_otras(p)
    return correcta >= max(otras) and correcta > UMBRAL_LONGITUD * (sum(otras) / len(otras))


def correcta_destaca_por_corta(p: Pregunta) -> bool:
    correcta, otras = _largo_correcta_y_otras(p)
    return correcta <= min(otras) and correcta * UMBRAL_LONGITUD < sum(otras) / len(otras)


def veces_mas_larga_y_mas_corta(tests: list[TestLeccion]) -> tuple[int, int]:
    """En cuántas preguntas la correcta es la más larga y en cuántas la más corta. Los empates
    no cuentan: si otra opción mide lo mismo, la longitud no señala a la correcta."""
    medidas = [_largo_correcta_y_otras(p) for t in tests for p in t.preguntas]
    return sum(c > max(o) for c, o in medidas), sum(c < min(o) for c, o in medidas)


def corte_del_patron(preguntas: int) -> int:
    """A partir de cuántas veces deja de parecer casualidad.

    Con cuatro opciones, la correcta es la más larga una de cada cuatro veces por azar.
    Devuelve la primera cantidad que por azar sale menos de FALSA_ALARMA: 8 de 15.
    """
    probabilidad = 0.0
    for k in range(preguntas, -1, -1):
        probabilidad += comb(preguntas, k) * 0.25**k * 0.75 ** (preguntas - k)
        if probabilidad >= FALSA_ALARMA:
            return k + 1
    return 0


def avisos_curso(tests: list[TestLeccion]) -> list[str]:
    """Patrones que solo se ven mirando todos los tests a la vez."""
    total = sum(len(t.preguntas) for t in tests)
    largas, cortas = veces_mas_larga_y_mas_corta(tests)
    return [
        f"en {veces} de {total} preguntas la correcta es la opción más {cual}: se puede "
        "acertar sin leer (por azar serían unas "
        f"{total / 4:.0f})"
        for veces, cual in ((largas, "larga"), (cortas, "corta"))
        if total and veces >= corte_del_patron(total)
    ]


AVISO_LONGITUD = "la opción correcta es bastante más larga que las demás y puede dar la respuesta"
AVISO_CORTA = "la opción correcta es bastante más corta que las demás y puede dar la respuesta"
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
    if correcta_destaca_por_corta(p):
        avisos.append(AVISO_CORTA)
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


# --- Cursos a partir de documentos


def avisos_documentos(curso: Curso) -> list[str]:
    """Lo que no cubren los documentos y lo que no ha entrado en el curso."""
    if not curso.normas:
        return []
    avisos = [
        f"los documentos no dicen nada de esto: {x}"
        for x in (curso.temario.sin_cubrir if curso.temario else [])
    ]
    contadas = {n for x in curso.lecciones for n in x.normas}
    if fuera := [n for n in curso.normas if n.id not in contadas]:
        avisos.append(
            "normas que no cuenta ninguna lección: "
            + "; ".join(f"{n.id} ({n.que})" for n in fuera)
        )
    return avisos


def avisos_normas(curso: Curso, numero: int, contraste: Contraste | None = None) -> list[str]:
    """Avisos de una lección y de su test en un curso con documentos. El contraste solo
    cuenta si es de esta misma versión de la lección."""
    if not curso.normas:
        return []
    avisos = []
    leccion = next(x for x in curso.lecciones if x.numero == numero)
    for i, s in enumerate(leccion.secciones, 1):
        normas = curso.normas_de(s.normas)
        if not normas:
            avisos.append(f"Sección {i}: no se apoya en ninguna norma de los documentos")
            continue
        texto = " ".join((s.texto, *s.puntos_clave))
        if sobran := cifras_que_faltan(texto, " ".join(n.cita for n in normas)):
            avisos.append(
                f"Sección {i}: dice {', '.join(sobran)} y sus citas no. Puede ser parte de un "
                "ejemplo o una cifra inventada"
            )
    if contraste is None:
        avisos.append("falta contrastar esta versión de la lección con sus normas")
    else:
        avisos += [
            f"Sección {d.seccion}: otro modelo cree que no cuadra con su norma. {d.motivo}"
            for d in contraste.desacuerdos
        ]
    test = next((t for t in curso.tests if t.numero == numero), None)
    for i, p in enumerate(test.preguntas if test else [], 1):
        if not p.norma:
            avisos.append(f"Pregunta {i}: no comprueba ninguna norma de los documentos")
        elif p.norma not in leccion.normas:
            avisos.append(f"Pregunta {i}: comprueba {p.norma}, que la lección ya no cuenta")
    return avisos
