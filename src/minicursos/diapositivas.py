"""De una lección a sus diapositivas: una de portada y una por sección.

La voz y el vídeo leen de aquí, así que lo que se narra y lo que se ve salen siempre
del mismo sitio.
"""

from __future__ import annotations

from minicursos.esquemas import Diapositiva, Leccion, Temario


def diapositivas(leccion: Leccion, temario: Temario) -> list[Diapositiva]:
    plan = next(x for x in temario.lecciones if x.numero == leccion.numero)
    portada = Diapositiva(
        indice=0,
        titulo=leccion.titulo,
        puntos=plan.objetivos,
        narracion=f"Lección {leccion.numero}. {leccion.titulo}.",
    )
    return [portada] + [
        Diapositiva(indice=i, titulo=s.titulo, puntos=s.puntos_clave, narracion=s.texto)
        for i, s in enumerate(leccion.secciones, start=1)
    ]
