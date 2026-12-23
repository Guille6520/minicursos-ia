"""Imágenes del curso: la portada, una por lección y una por sección.

Las descripciones las escribe Claude en inglés al generar el temario y las lecciones.
Aquí les añado un mismo estilo a todas para que el curso no parezca un collage.
"""

from __future__ import annotations

from pathlib import Path

from minicursos.esquemas import Curso, Imagen, Leccion
from minicursos.generacion.curso import guardar_curso
from minicursos.proveedores.base import ProveedorImagen, llamar_registrando
from minicursos.registro import Registro

# flux-1-schnell no admite prompt negativo, así que lo que no quiero lo pido en positivo.
# El texto dentro de las imágenes sale casi siempre ilegible, de ahí la insistencia.
ESTILO = (
    "Realistic documentary photograph, natural light, consistent warm color palette, "
    "no text, no letters, no logos, no signs with writing."
)


def prompt_imagen(descripcion: str) -> str:
    return f"{descripcion.strip().rstrip('.')}. {ESTILO}"


def generar_imagen_pieza(
    pieza: str, descripcion: str, carpeta: Path, registro: Registro, proveedor: ProveedorImagen
) -> Imagen:
    prompt = prompt_imagen(descripcion)
    r = llamar_registrando(
        registro, f"{pieza}.imagen", "imagen", proveedor,
        lambda: proveedor.generar_imagen(prompt),
    )
    destino = carpeta / "imagenes"
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / f"{pieza}.{r.extension}"
    ruta.write_bytes(r.datos)
    return Imagen(
        pieza=pieza,
        archivo=ruta.relative_to(carpeta).as_posix(),
        prompt=prompt,
        ancho=r.uso.ancho,
        alto=r.uso.alto,
    )


def encargos_leccion(leccion: Leccion) -> list[tuple[str, str]]:
    """(pieza, descripción) de cada imagen de la lección. Las secciones sin descripción no
    llevan imagen propia: el vídeo y la web usan entonces la de la lección."""
    base = f"leccion_{leccion.numero}"
    return [(base, leccion.descripcion_imagen)] + [
        (f"{base}_seccion_{i}", s.descripcion_imagen)
        for i, s in enumerate(leccion.secciones, start=1)
        if s.descripcion_imagen.strip()
    ]


def generar_imagenes_curso(
    curso: Curso, carpeta: Path, registro: Registro, proveedor: ProveedorImagen
) -> Curso:
    encargos = [("portada", curso.temario.descripcion_portada)]
    for x in curso.lecciones:
        encargos += encargos_leccion(x)
    for pieza, descripcion in encargos:
        imagen = generar_imagen_pieza(pieza, descripcion, carpeta, registro, proveedor)
        curso.imagenes = [x for x in curso.imagenes if x.pieza != pieza] + [imagen]
        guardar_curso(curso, carpeta)
    return curso
