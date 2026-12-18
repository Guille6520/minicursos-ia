"""Generación del texto del curso: temario, lecciones y tests, en ese orden.

Después de cada pieza se guarda curso.json. Si algo falla a mitad, lo ya generado
(y pagado) se queda en disco.
"""

from __future__ import annotations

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
        leccion = generar_validado(
            registro, f"leccion_{plan.numero}.texto", texto, Leccion, prompts.SISTEMA,
            prompts.leccion(curso.temario, plan, curso.lecciones, publico),
        )
        # El modelo a veces renumera; mando yo
        leccion.numero = plan.numero
        curso.lecciones.append(leccion)
        guardar_curso(curso, carpeta)

    for leccion in curso.lecciones:
        test = generar_validado(
            registro, f"leccion_{leccion.numero}.test", texto_test, TestLeccion,
            prompts.SISTEMA, prompts.test(curso.temario, leccion),
        )
        test.numero = leccion.numero
        curso.tests.append(test)
        guardar_curso(curso, carpeta)

    return curso
