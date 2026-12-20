"""Editar o regenerar una sola pieza del curso desde la app de revisión.

Cada función deja el curso guardado. Lo que haya que hacer con las piezas que dependen
de la cambiada (desactualizarlas, avisar) lo decide revision.py, no este módulo.
"""

from __future__ import annotations

from pathlib import Path

from minicursos.esquemas import Curso, Leccion, Temario, TestLeccion
from minicursos.generacion import prompts
from minicursos.generacion.curso import guardar_curso, repartir_correctas
from minicursos.generacion.imagenes import generar_imagen_pieza
from minicursos.generacion.prueba_test import probar_test_y_guardar
from minicursos.generacion.validado import generar_validado
from minicursos.generacion.voz import generar_voz_leccion
from minicursos.proveedores.fabrica import Proveedores
from minicursos.registro import Registro


class NoRegenerable(ValueError):
    pass


def _indice(lista, numero: int) -> int:
    return next(i for i, x in enumerate(lista) if x.numero == numero)


# --- Ediciones a mano ---------------------------------------------------------------
# Pasan por las mismas validaciones que lo que genera el modelo: una lección editada
# también tiene que tener entre 320 y 520 palabras y puntos clave cortos.

def editar_temario(curso: Curso, carpeta: Path, nuevo: Temario) -> None:
    # Validar otra vez por si llega un model_copy sin validar
    curso.temario = Temario.model_validate(nuevo.model_dump())
    guardar_curso(curso, carpeta)


def editar_leccion(curso: Curso, carpeta: Path, nueva: Leccion) -> None:
    nueva = Leccion.model_validate(nueva.model_dump())
    curso.lecciones[_indice(curso.lecciones, nueva.numero)] = nueva
    guardar_curso(curso, carpeta)


def editar_test(curso: Curso, carpeta: Path, nuevo: TestLeccion) -> None:
    nuevo = TestLeccion.model_validate(nuevo.model_dump())
    curso.tests[_indice(curso.tests, nuevo.numero)] = nuevo
    guardar_curso(curso, carpeta)


def editar_descripcion_imagen(curso: Curso, carpeta: Path, pieza: str, texto: str) -> None:
    """Cambia la descripción de una imagen. No la regenera: eso lo decide quien revisa."""
    if pieza == "portada":
        curso.temario.descripcion_portada = texto
    else:
        n = int(pieza.removeprefix("leccion_"))
        curso.lecciones[_indice(curso.lecciones, n)].descripcion_imagen = texto
    guardar_curso(curso, carpeta)


def descripcion_imagen(curso: Curso, pieza: str) -> str:
    if pieza == "portada":
        return curso.temario.descripcion_portada
    n = int(pieza.removeprefix("leccion_"))
    return curso.lecciones[_indice(curso.lecciones, n)].descripcion_imagen


# --- Regeneraciones -----------------------------------------------------------------

def regenerar_leccion(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores,
    indicaciones: str = "",
) -> None:
    plan = next(x for x in curso.temario.lecciones if x.numero == numero)
    anteriores = [x for x in curso.lecciones if x.numero < numero]
    mensaje = prompts.leccion(curso.temario, plan, anteriores, curso.publico)
    leccion = generar_validado(
        registro, f"leccion_{numero}.texto", proveedores.texto, Leccion, prompts.SISTEMA,
        prompts.con_indicaciones(mensaje, indicaciones),
    )
    leccion.numero = numero
    curso.lecciones[_indice(curso.lecciones, numero)] = leccion
    guardar_curso(curso, carpeta)


def regenerar_test(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores,
    indicaciones: str = "",
) -> None:
    leccion = curso.lecciones[_indice(curso.lecciones, numero)]
    test = generar_validado(
        registro, f"leccion_{numero}.test", proveedores.texto_test, TestLeccion,
        prompts.SISTEMA,
        prompts.con_indicaciones(prompts.test(curso.temario, leccion), indicaciones),
    )
    test.numero = numero
    curso.tests[_indice(curso.tests, numero)] = repartir_correctas(
        test, f"{curso.tema}-{numero}"
    )
    guardar_curso(curso, carpeta)
    # Un test nuevo necesita su propia prueba; la anterior era de otras preguntas
    probar_test_y_guardar(curso, numero, carpeta, registro, proveedores.revisor)


def probar_test(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    """Vuelve a dar el test al otro modelo, por ejemplo después de editarlo a mano."""
    probar_test_y_guardar(curso, numero, carpeta, registro, proveedores.revisor)


def regenerar_imagen(
    curso: Curso, pieza: str, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    """pieza es "portada" o "leccion_N". Usa la descripción que haya en el curso, que
    quien revisa puede haber editado antes."""
    nueva = generar_imagen_pieza(
        pieza, descripcion_imagen(curso, pieza), carpeta, registro, proveedores.imagen
    )
    curso.imagenes = [x for x in curso.imagenes if x.pieza != pieza] + [nueva]
    guardar_curso(curso, carpeta)


def regenerar_voz(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    audio = generar_voz_leccion(curso, numero, carpeta, registro, proveedores.voz)
    curso.audios = sorted(
        [x for x in curso.audios if x.numero != numero] + [audio], key=lambda x: x.numero
    )
    guardar_curso(curso, carpeta)


def regenerar_video(curso: Curso, numero: int, carpeta: Path, registro: Registro) -> None:
    from minicursos.video import generar_video_leccion

    ruta = generar_video_leccion(curso, numero, carpeta, registro)
    relativa = ruta.relative_to(carpeta).as_posix()
    if relativa not in curso.videos:
        curso.videos = sorted(curso.videos + [relativa])
    guardar_curso(curso, carpeta)


def regenerar(
    pieza: str, curso: Curso, carpeta: Path, registro: Registro, proveedores: Proveedores,
    indicaciones: str = "",
) -> None:
    """Punto de entrada único para la app: 'leccion_2.test', 'portada.imagen'..."""
    if pieza == "temario":
        # Un temario nuevo cambiaría las lecciones de arriba abajo: eso es un curso
        # nuevo, no una corrección. El temario se edita a mano.
        raise NoRegenerable("El temario se edita a mano; para otro temario, genera otro curso")
    if pieza == "portada.imagen":
        return regenerar_imagen(curso, "portada", carpeta, registro, proveedores)
    n_texto, tipo = pieza.removeprefix("leccion_").split(".")
    n = int(n_texto)
    if tipo == "texto":
        return regenerar_leccion(curso, n, carpeta, registro, proveedores, indicaciones)
    if tipo == "test":
        return regenerar_test(curso, n, carpeta, registro, proveedores, indicaciones)
    if tipo == "imagen":
        return regenerar_imagen(curso, f"leccion_{n}", carpeta, registro, proveedores)
    if tipo == "voz":
        return regenerar_voz(curso, n, carpeta, registro, proveedores)
    if tipo == "video":
        return regenerar_video(curso, n, carpeta, registro)
    raise NoRegenerable(f"No sé regenerar {pieza}")
