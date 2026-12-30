"""El curso entero de una vez: texto, voz, imágenes y vídeo."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from minicursos.esquemas import Curso
from minicursos.generacion.contraste import contrastar_lo_que_falte
from minicursos.generacion.curso import cargar_curso, generar_texto_curso, guardar_curso
from minicursos.generacion.imagenes import (
    encargos_leccion,
    generar_imagen_pieza,
    generar_imagenes_curso,
)
from minicursos.generacion.prueba_test import (
    probar_test_y_guardar,
    probar_tests_curso,
    prueba_vigente,
)
from minicursos.generacion.regenerar import regenerar_video, regenerar_voz
from minicursos.generacion.voz import generar_voz_curso
from minicursos.normas import Norma
from minicursos.proveedores.fabrica import Proveedores
from minicursos.registro import Registro


def generar_curso_completo(
    tema: str,
    publico: str,
    carpeta: Path,
    registro: Registro,
    proveedores: Proveedores,
    avisar: Callable[[str], None] = print,
    normas: list[Norma] | None = None,
) -> Curso:
    from minicursos.video import generar_videos_curso

    carpeta.mkdir(parents=True, exist_ok=True)
    avisar("Temario, lecciones, prácticas y test")
    curso = generar_texto_curso(
        tema, publico, carpeta, registro, proveedores.texto, proveedores.texto_test,
        Curso(tema=tema, publico=publico, normas=normas or []),
    )
    contrastar_lo_que_falte(curso, carpeta, registro, proveedores.revisor)
    avisar("Prueba del test con otro modelo")
    curso = probar_tests_curso(curso, carpeta, registro, proveedores.revisor)
    avisar("Narración")
    curso = generar_voz_curso(curso, carpeta, registro, proveedores.voz)
    avisar("Imágenes")
    curso = generar_imagenes_curso(curso, carpeta, registro, proveedores.imagen)
    avisar("Vídeos")
    generar_videos_curso(curso, carpeta, registro)
    return curso


def continuar_curso(
    carpeta: Path,
    registro: Registro,
    proveedores: Proveedores,
    avisar: Callable[[str], None] = print,
) -> Curso:
    """Termina un curso que se quedó a medias (un corte de red, el tope de gasto) sin volver
    a pagar lo que ya está hecho. Va en serie: suele faltar poco y así es fácil de seguir."""
    curso = cargar_curso(carpeta)
    avisar("Texto que falta")
    generar_texto_curso(
        curso.tema, curso.publico, carpeta, registro, proveedores.texto,
        proveedores.texto_test, curso,
    )
    contrastar_lo_que_falte(curso, carpeta, registro, proveedores.revisor)
    avisar("Imágenes que faltan")
    encargos = [("portada", curso.temario.descripcion_portada)]
    for x in curso.lecciones:
        encargos += encargos_leccion(x)
    for pieza, descripcion in encargos:
        if curso.imagen(pieza) is None:
            curso.imagenes.append(
                generar_imagen_pieza(pieza, descripcion, carpeta, registro, proveedores.imagen)
            )
            guardar_curso(curso, carpeta)
    for x in curso.lecciones:
        n = x.numero
        avisar(f"Lección {n}: prueba del test, narración y vídeo que falten")
        if prueba_vigente(curso, n) is None:
            probar_test_y_guardar(curso, n, carpeta, registro, proveedores.revisor)
        if not any(a.numero == n for a in curso.audios):
            regenerar_voz(curso, n, carpeta, registro, proveedores)
        if f"leccion_{n}/video_leccion_{n}.mp4" not in curso.videos:
            regenerar_video(curso, n, carpeta, registro)
    return curso
