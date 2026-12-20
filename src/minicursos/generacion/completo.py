"""El curso entero de una vez: texto, voz, imágenes y vídeo."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from minicursos.esquemas import Curso
from minicursos.generacion.curso import generar_texto_curso
from minicursos.generacion.imagenes import generar_imagenes_curso
from minicursos.generacion.prueba_test import probar_tests_curso
from minicursos.generacion.voz import generar_voz_curso
from minicursos.proveedores.fabrica import Proveedores
from minicursos.registro import Registro


def generar_curso_completo(
    tema: str,
    publico: str,
    carpeta: Path,
    registro: Registro,
    proveedores: Proveedores,
    avisar: Callable[[str], None] = print,
) -> Curso:
    from minicursos.video import generar_videos_curso

    carpeta.mkdir(parents=True, exist_ok=True)
    avisar("Temario, lecciones y test")
    curso = generar_texto_curso(
        tema, publico, carpeta, registro, proveedores.texto, proveedores.texto_test
    )
    avisar("Prueba del test con otro modelo")
    curso = probar_tests_curso(curso, carpeta, registro, proveedores.revisor)
    avisar("Narración")
    curso = generar_voz_curso(curso, carpeta, registro, proveedores.voz)
    avisar("Imágenes")
    curso = generar_imagenes_curso(curso, carpeta, registro, proveedores.imagen)
    avisar("Vídeos")
    generar_videos_curso(curso, carpeta, registro)
    return curso
