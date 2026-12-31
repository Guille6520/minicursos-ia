"""Editar o regenerar una sola pieza del curso desde la app de revisión.

Cada función deja el curso guardado. Lo que haya que hacer con las piezas que dependen
de la cambiada (desactualizarlas, avisar) lo decide revision.py, no este módulo.
"""

from __future__ import annotations

import contextlib
from pathlib import Path

from minicursos.edicion_normas import norma_a_mano
from minicursos.esquemas import Curso, Leccion, Practica, Seccion, Temario, TestLeccion
from minicursos.generacion.contraste import contrastar_lo_que_falte, contrastar_y_guardar
from minicursos.generacion.curso import (
    generar_leccion,
    generar_practica,
    generar_test,
    guardar_curso,
)
from minicursos.generacion.imagenes import encargos_leccion, generar_imagen_pieza
from minicursos.generacion.prueba_test import probar_test_y_guardar
from minicursos.generacion.voz import generar_voz_leccion
from minicursos.normas import cargar_normas, guardar_normas, ruta_normas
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


def editar_practica(curso: Curso, carpeta: Path, nueva: Practica) -> None:
    nueva = Practica.model_validate(nueva.model_dump())
    curso.practicas[_indice(curso.practicas, nueva.numero)] = nueva
    guardar_curso(curso, carpeta)


def _con_descripcion(curso: Curso, pieza: str) -> Leccion | Seccion:
    """La lección o la sección que lleva la descripción de "leccion_2" o
    "leccion_2_seccion_3"."""
    n, _, seccion = pieza.removeprefix("leccion_").partition("_seccion_")
    leccion = curso.lecciones[_indice(curso.lecciones, int(n))]
    return leccion.secciones[int(seccion) - 1] if seccion else leccion


def editar_descripcion_imagen(curso: Curso, carpeta: Path, pieza: str, texto: str) -> None:
    """Cambia la descripción de una imagen. No la regenera: eso lo decide quien revisa."""
    if pieza == "portada":
        curso.temario.descripcion_portada = texto
    else:
        _con_descripcion(curso, pieza).descripcion_imagen = texto
    guardar_curso(curso, carpeta)


def descripcion_imagen(curso: Curso, pieza: str) -> str:
    if pieza == "portada":
        return curso.temario.descripcion_portada
    return _con_descripcion(curso, pieza).descripcion_imagen


def editar_norma(
    curso: Curso, carpeta: Path, id_norma: str, que: str, quien: str, cuando: str, cita: str
) -> None:
    """Corrige una norma de un curso ya generado, y también en la lista de la que salió. Las
    lecciones no cambian solas: vuelven a pendiente para que alguien las regenere."""
    lista = cargar_normas(carpeta) if ruta_normas(carpeta).exists() else None
    i = next(i for i, n in enumerate(curso.normas) if n.id == id_norma)
    nueva = norma_a_mano(
        id_norma, que, quien, cuando, cita, lista.fragmentos if lista else [], curso.normas[i]
    )
    curso.normas[i] = nueva
    guardar_curso(curso, carpeta)
    if lista and (vieja := lista.norma(id_norma)):
        lista.normas[lista.normas.index(vieja)] = nueva
        guardar_normas(lista, carpeta)


# --- Regeneraciones -----------------------------------------------------------------

def regenerar_leccion(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores,
    indicaciones: str = "",
) -> None:
    curso.lecciones[_indice(curso.lecciones, numero)] = generar_leccion(
        curso, numero, registro, proveedores.texto, indicaciones
    )
    guardar_curso(curso, carpeta)
    # Como con la prueba del test: si falla, la lección nueva ya está guardada
    with contextlib.suppress(Exception):
        contrastar_lo_que_falte(curso, carpeta, registro, proveedores.revisor)


def regenerar_test(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores,
    indicaciones: str = "",
) -> None:
    leccion = curso.lecciones[_indice(curso.lecciones, numero)]
    curso.tests[_indice(curso.tests, numero)] = generar_test(
        curso, leccion, registro, proveedores.texto_test, indicaciones
    )
    guardar_curso(curso, carpeta)
    # Un test nuevo necesita su propia prueba; la anterior era de otras preguntas. Si falla,
    # el test ya está guardado y la app tiene que enterarse de que ha cambiado: el error
    # queda en el registro y la app ofrece repetir la prueba.
    with contextlib.suppress(Exception):
        probar_test_y_guardar(curso, numero, carpeta, registro, proveedores.revisor)


def probar_test(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    """Vuelve a dar el test al otro modelo, por ejemplo después de editarlo a mano."""
    probar_test_y_guardar(curso, numero, carpeta, registro, proveedores.revisor)


def contrastar(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    """Vuelve a comparar una lección con sus normas, por ejemplo después de editarla."""
    contrastar_y_guardar(curso, numero, carpeta, registro, proveedores.revisor)


def regenerar_practica(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores,
    indicaciones: str = "",
) -> None:
    leccion = curso.lecciones[_indice(curso.lecciones, numero)]
    nueva = generar_practica(curso, leccion, registro, proveedores.texto, indicaciones)
    curso.practicas = sorted(
        [x for x in curso.practicas if x.numero != numero] + [nueva], key=lambda x: x.numero
    )
    guardar_curso(curso, carpeta)


def regenerar_imagenes_leccion(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    """Todas las de la lección. Las que ya no toquen (una sección que ha desaparecido al
    regenerar el texto) se quitan del curso."""
    encargos = encargos_leccion(curso.lecciones[_indice(curso.lecciones, numero)])
    nuevas = [
        generar_imagen_pieza(pieza, descripcion, carpeta, registro, proveedores.imagen)
        for pieza, descripcion in encargos
    ]
    viejas = curso.imagenes_leccion(numero)
    curso.imagenes = [x for x in curso.imagenes if x not in viejas] + nuevas
    guardar_curso(curso, carpeta)


def regenerar_imagen(
    curso: Curso, pieza: str, carpeta: Path, registro: Registro, proveedores: Proveedores
) -> None:
    """pieza es "portada", "leccion_N" o "leccion_N_seccion_M". Usa la descripción que haya
    en el curso, que quien revisa puede haber editado antes."""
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
    if pieza == "normas":
        raise NoRegenerable("La lista de normas sale de los documentos con la orden normas")
    if pieza == "portada.imagen":
        return regenerar_imagen(curso, "portada", carpeta, registro, proveedores)
    n_texto, tipo = pieza.removeprefix("leccion_").split(".")
    n = int(n_texto)
    if tipo == "texto":
        return regenerar_leccion(curso, n, carpeta, registro, proveedores, indicaciones)
    if tipo == "test":
        return regenerar_test(curso, n, carpeta, registro, proveedores, indicaciones)
    if tipo == "practica":
        return regenerar_practica(curso, n, carpeta, registro, proveedores, indicaciones)
    if tipo == "imagen":
        return regenerar_imagenes_leccion(curso, n, carpeta, registro, proveedores)
    if tipo == "voz":
        return regenerar_voz(curso, n, carpeta, registro, proveedores)
    if tipo == "video":
        return regenerar_video(curso, n, carpeta, registro)
    raise NoRegenerable(f"No sé regenerar {pieza}")
