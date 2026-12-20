"""Dar el test a otro modelo para encontrar preguntas que no miden nada.

Cada test se responde dos veces, sin ver nunca la solución:
- Sin la lección. Si acierta, la pregunta se puede responder por sentido común o por
  una pista en las opciones, y no comprueba que se haya leído la lección.
- Con la lección delante. Si falla, puede que la pregunta sea ambigua o que la opción
  marcada como correcta no lo sea.

Con cuatro opciones, acertar sin la lección también puede ser suerte (una de cada
cuatro). Por eso es un aviso para quien revisa, no un filtro automático.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from minicursos.esquemas import Curso, PruebaTest, RespuestasTest, TestLeccion
from minicursos.generacion import prompts
from minicursos.generacion.curso import guardar_curso
from minicursos.generacion.validado import generar_validado
from minicursos.proveedores.base import ProveedorTexto
from minicursos.registro import Registro


def huella_test(t: TestLeccion) -> str:
    return hashlib.sha256(t.model_dump_json().encode("utf-8")).hexdigest()[:16]


def probar_test(
    curso: Curso, numero: int, registro: Registro, revisor: ProveedorTexto
) -> PruebaTest:
    test = next(t for t in curso.tests if t.numero == numero)
    leccion = next(x for x in curso.lecciones if x.numero == numero)
    pieza = f"leccion_{numero}.prueba_test"

    sin = generar_validado(
        registro, pieza, revisor, RespuestasTest, prompts.SISTEMA_ALUMNO,
        prompts.alumno_sin_leccion(test), max_tokens=4000,
    )
    con = generar_validado(
        registro, pieza, revisor, RespuestasTest, prompts.SISTEMA_ALUMNO,
        prompts.alumno_con_leccion(test, leccion), max_tokens=4000,
    )
    return PruebaTest(
        numero=numero,
        modelo=revisor.modelo,
        huella=huella_test(test),
        sin_leccion=sin.respuestas,
        con_leccion=con.respuestas,
    )


def probar_test_y_guardar(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, revisor: ProveedorTexto
) -> PruebaTest:
    prueba = probar_test(curso, numero, registro, revisor)
    curso.pruebas_test = sorted(
        [x for x in curso.pruebas_test if x.numero != numero] + [prueba],
        key=lambda x: x.numero,
    )
    guardar_curso(curso, carpeta)
    return prueba


def probar_tests_curso(
    curso: Curso, carpeta: Path, registro: Registro, revisor: ProveedorTexto
) -> Curso:
    for t in curso.tests:
        probar_test_y_guardar(curso, t.numero, carpeta, registro, revisor)
    return curso


def prueba_vigente(curso: Curso, numero: int) -> PruebaTest | None:
    """La prueba del test tal como está ahora, o None si no hay o es de una versión anterior."""
    prueba = curso.prueba_test(numero)
    test = next((t for t in curso.tests if t.numero == numero), None)
    if prueba is None or test is None or prueba.huella != huella_test(test):
        return None
    return prueba
