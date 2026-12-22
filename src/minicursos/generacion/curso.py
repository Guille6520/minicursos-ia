"""Generación del texto del curso: temario, lecciones y tests, en ese orden.

Después de cada pieza se guarda curso.json. Si algo falla a mitad, lo ya generado
(y pagado) se queda en disco.
"""

from __future__ import annotations

import random
import re
import unicodedata
from pathlib import Path

from minicursos.esquemas import Curso, Leccion, Temario, TestLeccion
from minicursos.generacion import prompts
from minicursos.generacion.validado import generar_validado
from minicursos.proveedores.base import ProveedorTexto
from minicursos.registro import Registro


def nombre_carpeta(tema: str) -> str:
    """'Prevención de riesgos en almacén' -> 'prevencion-de-riesgos-en-almacen'."""
    sin_tildes = unicodedata.normalize("NFKD", tema).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sin_tildes.lower()).strip("-") or "curso"


def repartir_correctas(test: TestLeccion, semilla: str) -> TestLeccion:
    """Recoloca la opción correcta de cada pregunta para que no caiga casi siempre en el
    mismo sitio. Los modelos tienden a ponerla en la segunda posición; pedírselo en el
    prompt no basta, así que lo hago en código.

    Las cuatro posiciones salen al menos una vez en cada test. La semilla hace que el
    resultado sea siempre el mismo para el mismo curso.
    """
    azar = random.Random(semilla)
    posiciones = [0, 1, 2, 3]
    azar.shuffle(posiciones)
    while len(posiciones) < len(test.preguntas):
        posiciones.append(azar.randrange(4))

    preguntas = []
    for pregunta, destino in zip(test.preguntas, posiciones, strict=False):
        correcta = pregunta.opciones[pregunta.correcta]
        resto = [o for i, o in enumerate(pregunta.opciones) if i != pregunta.correcta]
        resto.insert(destino, correcta)
        preguntas.append(pregunta.model_copy(update={"opciones": resto, "correcta": destino}))
    return test.model_copy(update={"preguntas": preguntas})


def guardar_curso(curso: Curso, carpeta: Path) -> Path:
    ruta = carpeta / "curso.json"
    ruta.write_text(curso.model_dump_json(indent=2), encoding="utf-8")
    return ruta


def cargar_curso(carpeta: Path) -> Curso:
    return Curso.model_validate_json((carpeta / "curso.json").read_text(encoding="utf-8"))


def generar_texto_curso(
    tema: str,
    publico: str,
    carpeta: Path,
    registro: Registro,
    texto: ProveedorTexto,
    texto_test: ProveedorTexto,
) -> Curso:
    """Genera todo el texto. texto_test es el proveedor de las preguntas, que puede ser
    un modelo mejor que el de los borradores."""
    curso = Curso(tema=tema, publico=publico)

    curso.temario = generar_validado(
        registro, "temario", texto, Temario, prompts.SISTEMA, prompts.temario(tema, publico),
        max_tokens=8000,
    )
    guardar_curso(curso, carpeta)

    for plan in curso.temario.lecciones:
        curso.lecciones.append(generar_leccion(curso, plan.numero, registro, texto))
        guardar_curso(curso, carpeta)

    for leccion in curso.lecciones:
        curso.tests.append(generar_test(curso, leccion, registro, texto_test))
        guardar_curso(curso, carpeta)

    return curso


def generar_leccion(
    curso: Curso, numero: int, registro: Registro, texto: ProveedorTexto
) -> Leccion:
    """Una lección. Le paso las anteriores para que no repita lo que ya contaron."""
    plan = next(x for x in curso.temario.lecciones if x.numero == numero)
    leccion = generar_validado(
        registro, f"leccion_{numero}.texto", texto, Leccion, prompts.SISTEMA,
        prompts.leccion(curso.temario, plan, curso.lecciones, curso.publico),
    )
    # El modelo a veces renumera; mando yo
    leccion.numero = numero
    return leccion


def generar_test(
    curso: Curso, leccion: Leccion, registro: Registro, texto_test: ProveedorTexto
) -> TestLeccion:
    test = generar_validado(
        registro, f"leccion_{leccion.numero}.test", texto_test, TestLeccion,
        prompts.SISTEMA, prompts.test(curso.temario, leccion),
    )
    test.numero = leccion.numero
    return repartir_correctas(test, f"{curso.tema}-{leccion.numero}")
