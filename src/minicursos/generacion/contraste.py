"""Mirar si cada sección dice lo mismo que las citas en las que se apoya.

Que la cita exista lo comprueba el código al sacar las normas. Que la lección la cuente bien
no se puede comprobar así, y se lo pregunto a un modelo. Es un aviso para quien revisa, no un
filtro: puede equivocarse igual que el que escribió la lección.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from minicursos.esquemas import Contraste, Curso, Desacuerdos, Leccion
from minicursos.generacion import prompts
from minicursos.generacion.curso import guardar_curso
from minicursos.generacion.validado import generar_validado
from minicursos.proveedores.base import ProveedorTexto
from minicursos.registro import Registro


def huella_contraste(curso: Curso, leccion: Leccion) -> str:
    """De la lección y de sus normas: si cambia cualquiera, el contraste ya no vale."""
    h = hashlib.sha256()
    for s in leccion.secciones:
        h.update(f"\0{s.titulo}\0{s.texto}\0{s.puntos_clave}".encode())
        for n in curso.normas_de(s.normas):
            h.update(f"\0{n.id}\0{n.que}\0{n.cita}".encode())
    return h.hexdigest()[:16]


def contrastar(
    curso: Curso, numero: int, registro: Registro, revisor: ProveedorTexto
) -> Contraste:
    leccion = next(x for x in curso.lecciones if x.numero == numero)
    contraste = Contraste(
        numero=numero, modelo=revisor.modelo, huella=huella_contraste(curso, leccion)
    )
    # Lo que no tiene normas ya lleva su propio aviso: aquí no hay con qué compararlo
    if not any(curso.normas_de(s.normas) for s in leccion.secciones):
        return contraste
    respuesta = generar_validado(
        registro, f"leccion_{numero}.contraste", revisor, Desacuerdos,
        prompts.SISTEMA_CONTRASTE, prompts.contraste(leccion, curso), max_tokens=4000,
    )
    contraste.desacuerdos = [
        d for d in respuesta.desacuerdos if d.seccion <= len(leccion.secciones)
    ]
    return contraste


def contrastar_y_guardar(
    curso: Curso, numero: int, carpeta: Path, registro: Registro, revisor: ProveedorTexto
) -> Contraste:
    contraste = contrastar(curso, numero, registro, revisor)
    curso.contrastes = sorted(
        [x for x in curso.contrastes if x.numero != numero] + [contraste],
        key=lambda x: x.numero,
    )
    guardar_curso(curso, carpeta)
    return contraste


def contraste_vigente(curso: Curso, numero: int) -> Contraste | None:
    contraste = next((x for x in curso.contrastes if x.numero == numero), None)
    leccion = next((x for x in curso.lecciones if x.numero == numero), None)
    if contraste is None or leccion is None:
        return None
    return contraste if contraste.huella == huella_contraste(curso, leccion) else None


def contrastar_lo_que_falte(
    curso: Curso, carpeta: Path, registro: Registro, revisor: ProveedorTexto
) -> None:
    if not curso.normas:
        return
    for x in curso.lecciones:
        if contraste_vigente(curso, x.numero) is None:
            contrastar_y_guardar(curso, x.numero, carpeta, registro, revisor)
